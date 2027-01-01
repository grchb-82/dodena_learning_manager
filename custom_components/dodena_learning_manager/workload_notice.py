"""Hint to the parents about repeated high workload, with its reasons."""
from datetime import date, timedelta

WEEKDAYS = ('Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag')
WINDOW = 7           # days that are looked at, including today
REPEATED = 2         # different days that make a high workload a repeated one


def spoken(days, today):
    """ "am Dienstag und heute" for days in ISO format within the last week."""
    names = ['heute' if day == today.isoformat() else 'am '+WEEKDAYS[date.fromisoformat(day).weekday()] for day in sorted(days)]
    return ' und '.join(filter(None, (', '.join(names[:-1]), names[-1])))


def overload_line(profile, state, today):
    """One line about a child, or None if the workload was not repeatedly high."""
    first = (today-timedelta(days=WINDOW-1)).isoformat()
    planned = {day for day in state.get('overload_days', {}) if day >= first}
    answered = {r['day'] for r in state.get('feedback', {}).get('history', [])
                if r['kind'] == 'load' and r['answer'] == 'over' and r['day'] >= first} if profile.get('load_feedback') else set()
    if len(planned | answered) < REPEATED:
        return None
    name = profile['name']
    reasons = []
    if answered:
        reasons.append(f"{name} hat „Zu viel“ angegeben: {spoken(answered, today)}.")
    if planned:
        reasons.append(f"Mehr Aufgaben, als in das Lernzeitbudget passen: {spoken(planned, today)}.")
    return ' '.join((f"{name}: Wiederholt hohe Lernbelastung.", *reasons, 'Entlastung und Prioritäten gemeinsam besprechen.'))
