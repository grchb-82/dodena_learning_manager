"""School subjects as they are written: compared without case, spaces and punctuation."""
import re
from ..grades.book import subject_key
from ..models import text

MAX_SUBJECTS = 40

# Additional, unambiguous school abbreviations.
ALIASES = {
    "it": "informatik", "inf": "informatik", "informatik": "informatik",
    "sp": "sport", "bk": "bildende kunst", "ku": "bildende kunst",
    "mu": "musik", "ph": "physik", "eth": "ethik",
    "ewg": "erdkunde wirtschaft gemeinschaftskunde",
    "geo": "geografie", "nwt": "naturwissenschaft und technik",
}
# Short forms of single words, for example in "ev. Religion".
WORDS = {
    **dict.fromkeys(("ev", "evang", "evangelische", "evangelischer"), "evangelisch"),
    **dict.fromkeys(("kath", "katholische", "katholischer"), "katholisch"),
    **dict.fromkeys(("rel", "reli"), "religion"),
}


def subject_words(value):
    return frozenset(WORDS.get(word, word) for word in re.findall(r"[^\W_]+", text(value).casefold()))


def normalized_subject(value):
    """The same key for "EV.RELIGION", "ev. Religion" and "Religion, evangelisch"."""
    key = subject_key(value)
    return " ".join(sorted(subject_words(ALIASES.get(key, key))))


def title_subject(title):
    """Subject before the colon of a homework title, without its listing date."""
    subject, separator, _ = re.sub(r"^\[[^\]]+\]\s*", "", text(title)).partition(":")
    return subject.strip() if separator else ""


def homework_subject(provider, row):
    return text(row.get("subject")) if provider == "untis" else title_subject(row.get("summary"))


def parse_subjects(value):
    """Subjects as entered, separated by commas, semicolons or lines, without repetitions."""
    if not isinstance(value, str) or len(value) > 2000:
        raise ValueError("Invalid subjects")
    found = {}
    for subject in re.split(r"[,;\n]", value):
        if not (subject := text(subject)):
            continue
        if not (key := normalized_subject(subject)):
            raise ValueError("Invalid subject")
        found.setdefault(key, subject)
    if len(found) > MAX_SUBJECTS:
        raise ValueError("Too many subjects")
    return list(found.values())


def subjects_text(subjects):
    """For a form; after an error it already contains the entered text."""
    return subjects if isinstance(subjects, str) else ", ".join(subjects or ())


def is_untaken(profile, subject):
    """The child does not attend this subject, although the school lists its homework for the whole class."""
    try:
        return normalized_subject(subject) in map(normalized_subject, profile.get("untaken_subjects") or ())
    except ValueError:
        return False


def is_untaken_exam(profile, exam):
    """An exam without a subject of its own is recognized by all words of the subject in its title."""
    if exam.subject:
        return is_untaken(profile, exam.subject)
    title = subject_words(exam.title)
    return any(subject_words(subject) <= title for subject in profile.get("untaken_subjects") or ())
