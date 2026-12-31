"""Deadline that a teacher wrote into the text of a homework, for example "bis Mo, 18.01."."""
from datetime import date, timedelta
import re

LONGEST = timedelta(days=180)      # a date without a year that is further away is no deadline
MONTHS = ("januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november",
          "dezember")
WEEKDAYS = ("mo", "di", "mi", "do", "fr", "sa", "so")
DEADLINE = re.compile(
    r"\b(?P<lead>abgabe(?:termin|datum)?|abzugeben|abgeben|fällig|bis(?: spätestens)?|spätestens)\b:?"
    r"(?P<article> (?:am|zum|bis|bis zum))?"
    r"(?: (?P<weekday>mo|di|mi|do|fr|sa|so)(?:ntag|enstag|ttwoch|nnerstag|eitag|mstag|nntag)?\b[.,]*(?: de[nm])?)?"
    r" ?(?P<day>\d{1,2})\. ?(?:(?P<month>\d{1,2})(?:\.(?P<year>\d{4}|\d{2})?(?!\d)|(?!\d))|(?P<name>[a-zä]+)\b\.?(?: (?P<long>\d{4})\b)?)",
    re.I)


def month_of(match):
    if match["month"]:
        return int(match["month"])
    name = match["name"].casefold()
    return next((number for number, month in enumerate(MONTHS, 1) if len(name) >= 3 and month.startswith(name)), 0)


def resolve(match, assigned):
    """The date of one match, or None if it does not fit its weekday or the day of the assignment."""
    year = match["year"] or match["long"]
    try:
        if year:
            found = date(int(year) + (2000 if len(year) == 2 else 0), month_of(match), int(match["day"]))
        elif assigned is None:
            return None
        else:
            found = date(assigned.year, month_of(match), int(match["day"]))
            if found < assigned:
                found = found.replace(year=assigned.year + 1)
            if found - assigned > LONGEST:
                return None
    except ValueError:
        return None
    if assigned is not None and found < assigned:
        return None
    weekday = match["weekday"]
    return found if not weekday or WEEKDAYS[found.weekday()] == weekday.casefold() else None


def is_exercise(match, content):
    """"Nr. 4.1 bis 5.2" and "bis 5.2" count exercises: a bare "bis" needs more to name a date."""
    if match["lead"].casefold() != "bis" or match["article"] or match["weekday"] or match["year"] or match["name"]:
        return False
    counted = re.search(r"\d[a-z]?[).,]*\s*$", content[:match.start()], re.I)
    return bool(counted) or len(match["month"]) == 1 and not match[0].endswith(".")


def written_deadline(content, assigned):
    """The only deadline in the text; several different ones are ambiguous."""
    found = {resolve(match, assigned) for match in DEADLINE.finditer(content) if not is_exercise(match, content)}
    return found.pop() if len(found) == 1 else None
