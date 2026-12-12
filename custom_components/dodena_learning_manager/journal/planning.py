"""Connect evidence to the existing planner without changing workload limits."""
from ..planning.preparation import decide, SessionDecision
from ..feedback.history import latest_for
from .core import progress, records_for, matching_activities


def _latest(rows):
    return max(rows,key=lambda f:(f['day'],f['at']),default=None)


def assess(profile, state, context, today, band, cap):
    records = records_for(state, context)
    activities = matching_activities(state,context,today)
    adaptive = profile.get('feedback_adaptive', True)
    def eligible_feedback(row):
        return adaptive and row.get('feedback') and (row['source']=='manual' or profile.get('feedback_enabled'))
    result = progress(state,context,today,include_feedback=adaptive,include_auto_feedback=bool(profile.get('feedback_enabled')))
    if result['known_topics']:
        # Never transfer confidence from one topic to another. Today's work
        # still counts for the one-session-per-exam-per-day safety guard.
        remaining = [g for g in result['goals'] if not g['closed']]
        if not remaining:
            return records, None, SessionDecision(0,'preparation_complete','unknown','preparation_recorded'), None
        candidates = []
        for g in remaining:
            goal = g['goal']
            related = [r for r in records if r.get('goal') == goal or r.get('completed_on') == today.isoformat()]
            feedback = _latest([r['feedback'] for r in activities if r.get('goal')==goal and eligible_feedback(r)])
            decision = decide(context,today,related,feedback,band,cap)
            priority = (not bool(decision.minutes), g['state'] not in ('needs_help','needs_practice'),
                        g['worked'], goal.casefold())
            candidates.append((priority, related, feedback, decision, goal))
        _, related, feedback, decision, goal = min(candidates,key=lambda row:row[0])
        return related, feedback, decision, goal
    feedback = latest_for(profile,state,context['exam_key'],context['scope'],today)
    # Legacy feedback was exam-scoped. New topic-specific feedback is never
    # transferred back to the whole examination after a topic edit.
    if feedback and state.get('records',{}).get(feedback.get('task'),{}).get('goal'):
        feedback = None
    if adaptive:
        rows = [r['feedback'] for r in activities if not r.get('goal') and eligible_feedback(r)]
        feedback = _latest([*rows,*([feedback] if feedback else [])])
    if result['progress']==100:
        return records, feedback, SessionDecision(0,'preparation_complete',
            'secure' if feedback and feedback['answer']=='secure' else 'unknown','preparation_recorded'), None
    return records, feedback, decide(context,today,records,feedback,band,cap), None
