"""Deadlines that the school does not name: written in the text, otherwise the next lesson of the subject."""
from collections import Counter
from datetime import datetime, timedelta
import re
from ..models import day, instant, text, cancelled, description_field, digest, DataError
from .homework import schulmanager_list_date
from .subjects import homework_subject, normalized_subject
from .written_deadline import written_deadline

PAST_DAYS = 45
FUTURE_DAYS = 56


def assignment(provider, row, tz):
    if provider == 'untis':
        value = row.get('date_assigned')
        assigned = day(value, tz) if value else None
    else:
        assigned = schulmanager_list_date(text(row.get('summary')))
    return assigned, homework_subject(provider, row)


def lesson_subject(row):
    title = text(row.get('summary'))
    description = row.get('description') or ''
    if (cancelled(title) or re.match(r'^X\s', title) or
            any(s in title for s in ('❌', '❎', '🚫', '✖')) or
            re.search(r'^Typ:\s*cancelledLesson\s*$', description, re.M | re.I)):
        return ''
    # Full subject label when provided; otherwise exact summary without room.
    explicit = description_field(description, 'Fach') or description_field(description, 'Subject')
    if explicit:
        return explicit
    subject = re.sub(r'^[^\w]+', '', re.split(r'\s+[–—-]\s+', title, maxsplit=1)[0])
    # Strip a clearly labelled room, not arbitrary parenthetical subject text.
    return re.sub(r'\s*\((?:Raum|Room)\s+[^()]+\)\s*$', '', subject, flags=re.I).strip()


def deadline_key(profile, row, assigned, subject):
    uid = row.get('homework_id') if profile['provider'] == 'untis' else row.get('uid')
    return digest(profile['provider'], profile.get('homework'), profile.get('timetable'), uid, assigned, subject)


def school_days(provider, source, tz):
    """Days on which the school listed homework, so there have been lessons."""
    found = set()
    for row in source:
        try:
            if assigned := assignment(provider, row, tz)[0]:
                found.add(assigned)
        except (DataError, ValueError, TypeError):
            continue
    return found


def usual_deadline(lessons, subject, assigned, covered, listed):
    """Next lesson after a day that the calendar does not contain any more, by the usual weekdays of the subject."""
    known = sorted(start.date() for start, name in lessons if name == subject and start.date() > assigned)
    weekdays = Counter(start.weekday() for start, name in lessons if name == subject)
    if not weekdays:
        return None
    # A single moved lesson does not make a usual weekday.
    usual = {weekday for weekday, count in weekdays.items() if 2*count >= max(weekdays.values())}
    due = next(when for when in (assigned+timedelta(days=i) for i in range(1, 8)) if when.weekday() in usual)
    # Lessons went on around that day; the holidays have no homework.
    if due < min(covered) and any(due <= when <= due+timedelta(days=7) for when in listed):
        return due
    # The calendar itself knows that day, or there has been no school since.
    if known and (due >= min(covered) or max(listed) <= assigned):
        return known[0]
    return None


async def infer_deadlines(api, profile, source, today, tz, previous):
    """Return source-ID deadlines and a new bounded cache. Never mutate source."""
    provider = profile['provider']
    pending, result = [], {}
    id_field = 'homework_id' if provider == 'untis' else 'uid'
    counts = Counter(str(row.get(id_field)) for row in source if row.get(id_field) is not None)
    for row in source:
        uid = row.get('homework_id') if provider == 'untis' else row.get('uid')
        if uid is None or counts[str(uid)] != 1:
            continue
        if row.get('due_date' if provider == 'untis' else 'due') or row.get('completed') or row.get('status') == 'completed':
            continue
        try:
            assigned, subject = assignment(provider, row, tz)
            if written := written_deadline(text(row.get('text' if provider == 'untis' else 'summary')), assigned):
                result[uid] = written
                continue
            if assigned is None or assigned > today:
                continue
            normalized = normalized_subject(subject)
        except (DataError, ValueError, TypeError):
            continue
        key = deadline_key(profile, row, assigned, subject)
        # Date-only assignments cannot identify a same-day subsequent lesson.
        anchor_time = None
        if provider == 'untis':
            value = row.get('date_assigned')
            if isinstance(value, datetime) or (isinstance(value, str) and len(value) > 10):
                candidate = instant(value, tz)
                if candidate.hour or candidate.minute or candidate.second or candidate.microsecond:
                    anchor_time = candidate
        pending.append((row, assigned, normalized, key, anchor_time))
    iso = today.isoformat()
    cutoff = (today-timedelta(days=90)).isoformat()
    # Retain short-lived tombstones for temporarily missing/completed homework.
    cache = {k:v for k,v in previous.items() if v['last_seen'] >= cutoff}
    if not pending:
        return result, cache
    recent = [(r, a, s, k, t) for r, a, s, k, t in pending if a >= today-timedelta(days=PAST_DAYS)]
    events = []
    if recent:
        start = min(a for _, a, _, _, _ in recent)
        try:
            events = await api.calendar(profile['timetable'], start, tz, (today-start).days+FUTURE_DAYS+1)
        except Exception:
            events = []  # optional inference; cached deadlines remain valid
    covered, lessons, listed = set(), [], school_days(provider, source, tz)
    for event in events:
        try:
            start, end = instant(event['start'], tz), instant(event['end'], tz)
            if end <= start or (start.hour == end.hour == 0 and start.minute == end.minute == 0):
                continue
            if not today-timedelta(days=PAST_DAYS) <= start.date() <= today+timedelta(days=FUTURE_DAYS):
                continue
            covered.add(start.date())
            subject = lesson_subject(event)
            if subject:
                lessons.append((start, normalized_subject(subject)))
        except (DataError, KeyError, TypeError, ValueError):
            continue
    for row, assigned, subject, key, anchor_time in pending:
        old = cache.get(key, {})
        due = day(old['due'], tz) if old.get('due') else None
        anchor = day(old['anchor'], tz) if old.get('anchor') else assigned
        candidates = sorted({start.date() for start, s in lessons if s == subject
                             and (start > anchor_time if anchor_time is not None else start.date() > assigned)})
        # Never roll a known past deadline forward. A newly discovered earlier
        # lesson or a confirmed change on a covered future due day may revise it.
        if due is not None and due >= today:
            if candidates and candidates[0] < due:
                due = candidates[0]
            elif due in covered and due not in candidates:
                anchor = due
                due = candidates[0] if candidates else None
        elif due is None and assigned >= today-timedelta(days=PAST_DAYS):
            # With date-only assignment data, exclude same-day lessons.
            if anchor >= today-timedelta(days=1) or anchor in covered:
                due = candidates[0] if candidates else None
            else:
                due = usual_deadline(lessons, subject, anchor, covered, listed)
        cache[key] = {'due':due.isoformat() if due else None,
                      'anchor':anchor.isoformat(), 'last_seen':iso}
        if due is not None:
            uid = row.get('homework_id') if provider == 'untis' else row.get('uid')
            result[uid] = due
    return result, cache


def deadline_summary(profile, source, inferred, personal):
    """Report counts only: distinguish unavailable inference from missing copies."""
    from .homework_copy import marker_lines
    provider = profile['provider']
    uid_field, due_field = ('homework_id', 'due_date') if provider == 'untis' else ('uid', 'due')
    pending = [row for row in source if not row.get(due_field)
               and not row.get('completed') and row.get('status') != 'completed'
               and row.get(uid_field) is not None]
    counts = Counter(str(row[uid_field]) for row in pending)
    result = {'undated_source': len(pending), 'inferred': len(inferred),
              'unresolved': len(pending)-len(inferred), 'missing_copy': 0,
              'ambiguous_copy': 0, 'copy_without_date': 0, 'copy_with_date': 0}
    for row in pending:
        uid = row[uid_field]
        if uid not in inferred or counts[str(uid)] != 1:
            continue
        markers = ({f'[Untis:{uid}]', f'Untis-ID: {uid}'} if provider == 'untis'
                   else {f'[Schulmanager:{uid}]'})
        copies = [item for item in personal if markers & marker_lines(item)]
        if not copies:
            result['missing_copy'] += 1
        elif len(copies) != 1 or not marker_lines(copies[0]) <= markers:
            result['ambiguous_copy'] += 1
        elif copies[0]['status'] != 'completed':
            result['copy_with_date' if copies[0].get('due') else 'copy_without_date'] += 1
    return result
