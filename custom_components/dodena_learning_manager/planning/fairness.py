"""Per-exam allocation fairness using real journal evidence and daily history."""
from ..journal.core import progress, records_for, register_exam
from .preparation import evidence


def order(candidates, assessments, state, today, selected, profile):
    iso = today.isoformat()

    def key(pair):
        exam, _ = pair
        days = (exam.start.date()-today).days
        context, _ = assessments[exam.key]
        row = register_exam(state, context, today)
        ev = evidence(context, records_for(state, context), today)
        p = progress(state, context, today, include_feedback=profile.get("feedback_adaptive", True),
                     include_auto_feedback=bool(profile.get("feedback_enabled")))
        # Only days of actual competition since last service. Same-day retries
        # do not increase priority or reset a previously earned waiting credit.
        last = max([ev['last_completed'] or '', *[d for d in row.get('assignment_days', []) if d < iso]])
        waits = sum(last < d < iso for d in row.get('deferred_days', []))
        late = max(0, p['target']-p['progress'])
        band = 0 if days == 1 else 1 if days <= 3 else 2 if days <= 7 else 3 if days <= 14 else 4
        # Tomorrow has absolute priority. Two eligible days of deferral lift
        # other exams into the next-most-urgent band, not into extra workload.
        effective = 1 if band and waits >= 2 else band
        already_today = exam.key in selected and selected[exam.key][1]['due'] == iso
        return (band != 0, effective, -waits, not already_today, -late,
                bool(ev['completed_sessions']))

    return sorted(candidates, key=key)


def record_deferrals(state, assessments, reasons, assigned, today, *, count=True):
    """Store final daily competition outcomes on the exact journal exam/scope.

    Journal retention automatically prunes the bounded 21-day exam history.
    Only confirmed assignments count as service, never an ambiguous creation.
    """
    iso = today.isoformat()
    result = {}
    for key, (context, _) in assessments.items():
        row = register_exam(state, context, today)
        days = row.setdefault('deferred_days', [])
        served = row.setdefault('assignment_days', [])
        if count and reasons.get(key) == 'other_exam_priority' and iso not in days:
            days.append(iso)
        if key in assigned:
            if iso not in served:
                served.append(iso)
            if iso in days:
                days.remove(iso)
        result[key] = list(days)
    return result
