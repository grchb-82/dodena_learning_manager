"""Conservative time estimates, not educational or medical limits."""
from datetime import date, datetime, time
from ..models import instant, cancelled, text

def age_band(birthday, fallback, today):
    if not birthday:
        return fallback
    birth = date.fromisoformat(birthday)
    age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
    return "6-9" if age < 10 else "10-12" if age < 13 else "13-15" if age < 16 else "16-18"


def school_periods(events, today, tz):
    periods = []
    for item in events:
        start, end = instant(item.get("start"), tz), instant(item.get("end"), tz)
        if end <= start:
            from ..models import DataError
            raise DataError("Invalid lesson time")
        if start.date() == today and not cancelled(text(item.get("summary"))) and not (isinstance(item.get("start"), str) and len(item["start"]) == 10) and not (isinstance(item.get("start"), date) and not isinstance(item.get("start"), datetime)):
            periods.append((start, end))
    return periods


def school_day(events, today, tz):
    periods = school_periods(events, today, tz)
    end = max((e for _, e in periods), default=None)
    long = bool(end and (end.time() >= time(15) or (end-min(s for s,_ in periods)).total_seconds() >= 7*3600))
    return long, end


def estimate(title):
    value = title.casefold()
    for words, minutes in [(("unterschrift", "unterschrieben"), 2), (("mitbringen", "einpacken"), 5), (("vokabel", "karteikarten"), 10), (("lesen", "arbeitsblatt"),15), (("aufsatz", "referat", "präsentation"),30)]:
        if any(word in value for word in words):
            return minutes
    return 20
