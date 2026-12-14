"""Conservative, stable deadlines from actual timetable events, not weekdays."""
from datetime import timedelta
import re
from ..models import day, instant, text, cancelled, description_field, digest, DataError
from ..grades.book import subject_key
from .homework import schulmanager_list_date


def assignment(provider, row, tz):
    if provider == 'untis':
        value = row.get('date_assigned')
        return (day(value, tz) if value else None, text(row.get('subject')))
    title = text(row.get('summary'))
    subject, sep, _ = re.sub(r'^\[[^\]]+\]\s*', '', title).partition(':')
    return schulmanager_list_date(title), subject.strip() if sep else ''


def lesson_subject(row):
    title = text(row.get('summary'))
    description = row.get('description') or ''
    if (cancelled(title) or re.match(r'^X\s', title) or
            any(s in title for s in ('❌', '❎', '🚫', '✖')) or
            re.search(r'^Typ:\s*cancelledLesson\s*$', description, re.M | re.I)):
        return ''
    # Full subject label when provided; otherwise exact summary without room.
    return description_field(description, 'Fach') or re.sub(r'^[^\w]+', '', re.split(r'\s+[–—-]\s+', title, maxsplit=1)[0])


def deadline_key(profile, row, assigned, subject):
    uid = row.get('homework_id') if profile['provider'] == 'untis' else row.get('uid')
    return digest(profile['provider'], profile.get('homework'), profile.get('timetable'), uid, assigned, subject)


async def infer_deadlines(api, profile, source, today, tz, previous):
    """Return source-ID deadlines and a new bounded cache. Never mutate source."""
    provider = profile['provider']
    pending = []
    seen = set()
    for row in source:
        uid = row.get('homework_id') if provider == 'untis' else row.get('uid')
        if uid in seen:
            continue
        seen.add(uid)
        if row.get('due_date' if provider == 'untis' else 'due') or row.get('completed') or row.get('status') == 'completed':
            continue
        try:
            assigned, subject = assignment(provider, row, tz)
            if assigned is None or assigned > today:
                continue
            normalized = subject_key(subject)
        except (DataError, ValueError, TypeError):
            continue
        key = deadline_key(profile, row, assigned, subject)
        pending.append((row, assigned, normalized, key))
    result = {}
    iso = today.isoformat()
    cutoff = (today-timedelta(days=90)).isoformat()
    # Retain short-lived tombstones for temporarily missing/completed homework.
    cache = {k:v for k,v in previous.items() if v['last_seen'] >= cutoff}
    if not pending:
        return result, cache
    recent = [(r, a, s, k) for r, a, s, k in pending if a >= today-timedelta(days=45)]
    events = []
    if recent:
        start = min(a for _, a, _, _ in recent)
        try:
            events = await api.calendar(profile['timetable'], start, tz, (today-start).days+29)
        except Exception:
            events = []  # optional inference; cached deadlines remain valid
    covered, lessons = set(), []
    for event in events:
        try:
            start, end = instant(event['start'], tz), instant(event['end'], tz)
            if end <= start or (start.hour == end.hour == 0 and start.minute == end.minute == 0):
                continue
            if not today-timedelta(days=45) <= start.date() <= today+timedelta(days=28):
                continue
            covered.add(start.date())
            subject = lesson_subject(event)
            if subject:
                lessons.append((start.date(), subject_key(subject)))
        except (DataError, KeyError, TypeError, ValueError):
            continue
    for row, assigned, subject, key in pending:
        old = cache.get(key, {})
        due = day(old['due'], tz) if old.get('due') else None
        anchor = day(old['anchor'], tz) if old.get('anchor') else assigned
        candidates = sorted(d for d, s in lessons if d > assigned and s == subject)
        # Never roll a known past deadline forward. A newly discovered earlier
        # lesson or a confirmed change on a covered future due day may revise it.
        if due is not None and due >= today:
            if candidates and candidates[0] < due:
                due = candidates[0]
            elif due in covered and due not in candidates:
                anchor = due
                due = candidates[0] if candidates else None
        elif due is None and assigned >= today-timedelta(days=45):
            # With date-only assignment data, exclude same-day lessons.
            # If old calendar history is missing, do not resurrect backlog.
            if anchor >= today-timedelta(days=1) or anchor in covered:
                due = candidates[0] if candidates else None
        cache[key] = {'due':due.isoformat() if due else None,
                      'anchor':anchor.isoformat(), 'last_seen':iso}
        if due is not None:
            uid = row.get('homework_id') if provider == 'untis' else row.get('uid')
            result[uid] = due
    return result, cache
