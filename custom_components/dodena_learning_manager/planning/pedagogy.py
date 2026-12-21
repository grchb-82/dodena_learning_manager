"""Conservative, configurable planning heuristics, not clinical or school rules."""
from dataclasses import dataclass
from datetime import timedelta
from statistics import median
from .budget import age_band, school_periods
from ..grades.book import match_subject, subject_key
from .preparation import context_for, decide

# Normal day by duration (<=4, <=6, <=8, >8 hours), Saturday, Sunday.
GUIDES = {
    "6-9": (30, 25, 15, 10, 20, 10),
    "10-12": (45, 40, 25, 15, 30, 15),
    "13-15": (60, 50, 30, 20, 40, 20),
    "16-18": (90, 75, 45, 30, 60, 30),
}
# Maximum extra minutes, per-session cap, maximum sessions per day.
LIMITS = {"6-9": (5, 10, 1), "10-12": (10, 15, 2),
          "13-15": (15, 20, 2), "16-18": (20, 30, 3)}
SCHOOL_MODELS = ("auto", "half", "full")
HOMEWORK_MODELS = ("home", "mixed", "school")
SCHOOL_TYPES = ("unknown", "primary", "basic", "intermediate", "community",
                "gymnasium", "vocational_gymnasium", "other")
LEVELS = ("auto", "G", "M", "E", "primary", "upper")
STRATEGIES = ("flexible", "strict")
REST_DAYS = ("auto", "saturday", "sunday", "none")


@dataclass(frozen=True)
class DayPlan:
    band: str
    guide: int
    ceiling: int
    session_cap: int
    task_cap: int
    school_minutes: int
    timetable_fallback: bool
    rest: bool


def home_fraction(profile):
    model = profile.get("homework_model", "home")
    return 0 if model == "school" else int(profile.get("homework_home_percent", 50)) if model == "mixed" else 100


def needs_homework_source(profile):
    return profile.get("homework_model", "home") != "school"


def measured_refinement(profile,state,today):
    """Optional conservative five-minute reduction with adequate observations."""
    if not profile.get('advanced',{}).get('adaptive_budget') or profile.get('budget_override'):
        return 0
    cutoff=(today-timedelta(days=90)).isoformat()
    rows=[r for r in state.get('journal',{}).get('activities',{}).values()
          if r.get('source')=='managed' and r.get('status')=='completed'
          and cutoff<=r.get('completed_on','')<=today.isoformat()
          and type(r.get('actual_minutes')) in (int,float) and r['actual_minutes']>0
          and type(r.get('estimated_minutes')) in (int,float) and r['estimated_minutes']>0]
    book=state.get('grade_book',{})
    targets=book.get('targets',{})
    grades=[g for g in book.get('grades',{}).values() if g.get('kind')=='exam'
            and cutoff<=g.get('date','')<=today.isoformat() and g.get('subject') in targets]
    if len(rows)<6 or len(grades)<3:
        return 0
    if median(r['actual_minutes']/r['estimated_minutes'] for r in rows)<=.8 and all(
            g['grade']<=targets[g['subject']] for g in grades):
        return -5
    return 0


def day_plan(profile, today, lessons, tz, active, state):
    band = age_band(profile.get("birthday"), profile.get("age_band", "13-15"), today)
    periods = school_periods(lessons, today, tz)
    fallback = not periods and today.weekday() < 5
    school_minutes = 0
    if periods:
        school_minutes = round((max(e for _, e in periods) - min(s for s, _ in periods)).total_seconds() / 60)
    elif fallback:
        school_minutes = int(profile.get("fallback_school_minutes", 0)) or (480 if profile.get("school_model") == "full" else 360)
    # Full-day care can be missing from the teaching calendar; explicit duration
    # provides a floor only in full-day mode, including known short lesson days.
    if periods and today.weekday() < 5 and profile.get("school_model") == "full":
        care_floor = int(profile.get("fallback_school_minutes", 0)) or 480
        if care_floor > school_minutes:
            school_minutes = care_floor
            fallback = True
    # A school event on a weekend also contributes load.
    index = 0 if school_minutes <= 240 else 1 if school_minutes <= 360 else 2 if school_minutes <= 480 else 3
    values = GUIDES[band]
    guide = min(values[index], values[4 if today.weekday() == 5 else 5]) if today.weekday() >= 5 else values[index]
    # Flexible headroom only on short/medium non-Sunday days with a near exam.
    extra, session_cap, task_cap = LIMITS[band]
    late = bool(periods and max(e for _, e in periods).hour >= 15)
    long = school_minutes > 360 or late or (profile.get("school_model") == "full" and today.weekday() < 5)
    if long and today.weekday() < 5:
        guide = min(guide, values[2])
    # School/education level can reduce a guide, never exceed the age/load cap.
    school=profile.get("school_type","unknown")
    level=profile.get("education_level","auto")
    factor=min({"primary":.75,"basic":.85,"intermediate":.95}.get(school,1.0),
               {"primary":.75,"G":.85,"M":.95}.get(level,1.0))
    guide=min(guide, round(guide*factor))
    baseline = guide
    override = int(profile.get("budget_override", 0))
    if override:
        guide = round(baseline * override / values[0])
    near = any(1 <= (exam.start.date()-today).days <= 7 for exam, _ in active)
    flexible = profile.get("budget_strategy", "flexible") == "flexible" and near and not long and today.weekday() != 6
    # The override scales the desired allowance; even a large legacy override
    # cannot bypass the age/day-specific overload guard.
    guide = max(0, min(guide, baseline)+measured_refinement(profile,state,today))
    ceiling = min(guide + (extra if flexible else 0), baseline + (extra if flexible else 0))
    rest_setting = profile.get("rest_day", "auto")
    history = state.get("learning_days", {})
    rest = ((rest_setting == "saturday" and today.weekday() == 5)
            or (rest_setting == "sunday" and today.weekday() == 6)
            or (rest_setting == "auto" and today.weekday() == 6 and all(
                history.get((today-timedelta(days=i)).isoformat()) for i in range(1, 7))))
    # Local import avoids a dependency loop with the fulfillment ledger.
    from ..fulfillment import excused
    if excused(profile,today):
        guide=ceiling=0
        rest=True
    return DayPlan(band, guide, ceiling, session_cap, task_cap, school_minutes, fallback, rest)


def level_for(profile, exam):
    levels = profile.get("subject_levels", {})
    match = match_subject(exam.study_subject, levels)
    if match:
        return levels[match]
    level = profile.get("education_level", "auto")
    if level != "auto":
        return level
    school = profile.get("school_type", "unknown")
    if school in ("gymnasium", "vocational_gymnasium") and profile.get("grade_year", 0) >= 11:
        return "upper"
    return {"primary": "primary", "basic": "G", "intermediate": "M", "gymnasium": "E",
            "vocational_gymnasium": "E"}.get(school, "auto")


LEVEL_HINTS = {
    "primary": "Kurze konkrete Beispiele verwenden und die Lösung mündlich erklären.",
    "G": "Grundlagen anhand einfacher Beispiele schrittweise üben; bei Bedarf mit Hilfen.",
    "M": "Grundlagen selbstständig anwenden und mehrstufige Aufgaben am bekannten Stoff üben.",
    "E": "Zusammenhänge begründen und passende Transferaufgaben am angekündigten Stoff bearbeiten.",
    "upper": "Begründungen, Transfer und selbstständige Überprüfung am angekündigten Stoff vertiefen.",
}


def parse_levels(value):
    result = {}
    for line in value.replace(";", "\n").splitlines():
        if not line.strip():
            continue
        subject, sep, level = line.partition("=")
        if not sep or level.strip().upper() not in ("G", "M", "E"):
            raise ValueError("Invalid subject level")
        key = subject_key(subject.strip())
        if key in result or len(result) >= 40:
            raise ValueError("Duplicate or excessive subject levels")
        result[key] = level.strip().upper()
    return result


def session_need(exam, phase, today, records, feedback, day):
    """Compatibility helper for one purposeful, evidence-aware unit."""
    return decide(context_for(exam), today, records, feedback, day.band, day.session_cap).minutes


def allocate_needs(candidates, available, slots, needs, regular_remaining, today, *, parallel=False):
    result = {}
    for index, (exam, _) in enumerate(candidates):
        if slots <= 0 or available < 5:
            break
        days = (exam.start.date()-today).days
        room = available if days <= 7 else min(available, regular_remaining)
        reserve_regular = 0
        if parallel and days > 1 and slots > 1 and available >= 10:
            # Reserve one short session for the next eligible competitor.
            later = next((e for e, _ in candidates[index+1:] if needs.get(e.key,0) >= 5
                          and ((e.start.date()-today).days <= 7 or regular_remaining >= 5)), None)
            if later is not None:
                far_later = (later.start.date()-today).days > 7
                candidate_room = min(room, available-5)
                if far_later and days > 7:
                    candidate_room = min(candidate_room, regular_remaining-5)
                if candidate_room >= 5:
                    room = candidate_room
                    reserve_regular = 5 if far_later else 0
        value = min(needs.get(exam.key, 0), room // 5 * 5)
        if value >= 5:
            result[exam.key] = value
            available -= value
            # Near-exam flexible minutes may protect a distant exam's regular
            # allowance, but the distant exam itself never spends flex minutes.
            regular_used = min(value, max(0, regular_remaining-reserve_regular))
            regular_remaining -= regular_used
            slots -= 1
    return result
