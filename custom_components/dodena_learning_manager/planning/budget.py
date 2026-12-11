"""Conservative time estimates, not educational or medical limits."""
from datetime import date, datetime, time
from ..models import instant, cancelled, text

BUDGETS = {"6-9": (30,20,30,20), "10-12": (45,30,45,30), "13-15": (60,40,60,40), "16-18": (90,60,90,60)}


def age_band(birthday, fallback, today):
    if not birthday:
        return fallback
    birth = date.fromisoformat(birthday)
    age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return "6-9" if age < 10 else "10-12" if age < 13 else "13-15" if age < 16 else "16-18"


def school_day(events, today, tz):
    periods = []
    for item in events:
        start, end = instant(item.get("start"), tz), instant(item.get("end"), tz)
        if end <= start:
            from ..models import DataError
            raise DataError("Invalid lesson time")
        if start.date() == today and not cancelled(text(item.get("summary"))) and not (isinstance(item.get("start"), str) and len(item["start"]) == 10) and not (isinstance(item.get("start"), date) and not isinstance(item.get("start"), datetime)):
            periods.append((start, end))
    end = max((e for _, e in periods), default=None)
    long = bool(end and (end.time() >= time(15) or (end-min(s for s,_ in periods)).total_seconds() >= 7*3600))
    return long, end


def daily_budget(profile, today, long):
    band = age_band(profile.get("birthday"), profile.get("age_band", "13-15"), today)
    values = BUDGETS[band]
    index = 3 if today.weekday() == 6 else 2 if today.weekday() == 5 else 1 if long else 0
    override = int(profile.get("budget_override", 0))
    return round(override * values[index] / values[0]) if override else values[index]


def estimate(title):
    value = title.casefold()
    for words, minutes in [(("unterschrift", "unterschrieben"), 2), (("mitbringen", "einpacken"), 5), (("vokabel", "karteikarten"), 10), (("lesen", "arbeitsblatt"),15), (("aufsatz", "referat", "präsentation"),30)]:
        if any(word in value for word in words):
            return minutes
    return 20
