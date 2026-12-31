"""Read school homework without allowing personal copies to revive stale work."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from ..models import DataError, Homework, day, text
from ..planning.budget import estimate

AGE_LIMITS = ("0", "3", "7", "14", "all")


@dataclass(frozen=True)
class HomeworkPolicy:
    deduct: bool = True
    max_age: str = "7"
    include_undated: bool = False

    @classmethod
    def from_profile(cls, profile):
        # Preserve an explicitly enabled legacy backlog preference.
        legacy = profile.get("include_backlog", False)
        policy = cls(profile.get("deduct_homework", True),
                     profile.get("homework_max_age", "all" if legacy else "7"),
                     profile.get("include_undated", legacy))
        if (policy.max_age not in AGE_LIMITS or type(policy.deduct) is not bool
                or type(policy.include_undated) is not bool):
            raise DataError("Invalid homework policy")
        return policy

    def fingerprint(self, profile):
        from ..models import digest
        return digest("homework-v2", profile["provider"], profile.get("homework", ""),
                      profile["todo"], self.deduct, self.max_age, self.include_undated,
                      profile.get("homework_model", "home"), profile.get("homework_home_percent", 50),
                      *profile.get("untaken_subjects") or ())


@dataclass
class HomeworkAssessment:
    items: list
    counts: dict

    @property
    def minutes(self):
        return sum(item.minutes for item in self.items)


def marker_states(items):
    result = {}
    for item in items:
        for line in (item.get("description") or "").splitlines():
            if line.startswith(("[Untis:", "Untis-ID: ", "[Schulmanager:")):
                result[line] = "completed" if item["status"] == "completed" or result.get(line) == "completed" else "needs_action"
    return result


def schulmanager_list_date(title):
    """A date in the source title is a listing date, not a proven due date."""
    match = re.match(r"^\[([^\]]+)\]", title)
    if match:
        for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
            try:
                return datetime.strptime(match.group(1), fmt).date()
            except ValueError:
                pass
    return None


def reference_filter(reference, today, policy):
    """Apply the configured age and missing-date filters to a reference date."""
    if reference is None:
        return None if policy.include_undated else "ignored_undated"
    if policy.max_age != "all" and reference < today - timedelta(days=int(policy.max_age)):
        return "ignored_old"
    return None


def undated_filter(listed, today, policy):
    """A listing date establishes relevance, never a submission deadline."""
    if listed is not None and listed > today:
        return "ignored_future"
    return reference_filter(listed, today, policy)


def assess_homework(provider, source, personal, today, tz, policy, evening=False, inferred=None):
    inferred = inferred or {}
    states = marker_states(personal)
    personal_due = {}
    for item in personal:
        if not item.get("due"):
            continue
        for line in (item.get("description") or "").splitlines():
            if line in states:
                try:
                    value = day(item["due"], tz)
                except DataError:
                    continue
                personal_due.setdefault(line, set()).add(value)
    results = []
    counts = dict(total=len(source), included=0, ignored_old=0, ignored_undated=0,
                  ignored_future=0, completed=0, duplicate=0, empty=0)
    seen = set()
    horizon = today + timedelta(days=0 if evening else 1)
    for row in source:
        if not isinstance(row, dict):
            raise DataError("Invalid homework record")
        listed = None
        if provider == "untis":
            uid = row.get("homework_id")
            if uid is None or not isinstance(row.get("completed"), bool):
                raise DataError("Invalid Untis homework")
            markers = (f"[Untis:{uid}]", f"Untis-ID: {uid}")
            title = text(row.get("subject")) + ": " + text(row.get("text"))
            done = row["completed"]
            due = day(row["due_date"], tz) if row.get("due_date") else None
        else:
            uid = row["uid"]
            markers = (f"[Schulmanager:{uid}]",)
            title = text(row["summary"])
            listed = schulmanager_list_date(title)
            done = row["status"] == "completed"
            due = day(row["due"], tz) if row.get("due") else None
        if uid in seen:
            counts["duplicate"] += 1
            continue
        seen.add(uid)
        status = [states[m] for m in markers if m in states]
        if done or "completed" in status:
            counts["completed"] += 1
            continue
        if not title.strip(": "):
            counts["empty"] += 1
            continue
        # Original dates or a stable timetable-derived date determine age.
        # Personal copies cannot turn old or unknown work into new work.
        derived = inferred.get(uid) if due is None else None
        reference = due or derived or listed
        if ((due or derived) and (due or derived) > horizon) or (due is None and listed and listed > today):
            counts["ignored_future"] += 1
            continue
        reason = reference_filter(reference, today, policy)
        if reason:
            counts[reason] += 1
            continue
        if due is None:
            due = derived
        if due is None:
            dates = set().union(*(personal_due.get(m, set()) for m in markers))
            if len(dates) == 1:
                due = dates.pop()
        if due is not None and due > horizon:
            counts["ignored_future"] += 1
            continue
        results.append(Homework(title[:220], due, estimate(title)))
        counts["included"] += 1
    return HomeworkAssessment(results, counts)


def select_homework(provider, source, personal, today, tz, include_backlog=False, evening=False):
    """Compatibility helper for callers using the legacy policy."""
    policy = HomeworkPolicy.from_profile({"include_backlog": include_backlog})
    return assess_homework(provider, source, personal, today, tz, policy, evening).items


def accounted_effort(state, profile, policy, assessment, today, reset=False):
    """Retain today's high-water estimate only within the same filter policy."""
    from ..planning.pedagogy import home_fraction
    fraction = home_fraction(profile)
    effort = (assessment.minutes * fraction + 99) // 100 if policy.deduct else 0
    fingerprint = policy.fingerprint(profile)
    if (reset or state.get("effort_day") != today.isoformat()
            or state.get("effort_policy") != fingerprint):
        state.update(effort_day=today.isoformat(), effort_policy=fingerprint, effort=effort)
    else:
        state["effort"] = max(effort, state.get("effort", 0)) if policy.deduct else 0
    return state["effort"]
