"""Local learning journal. Observations are evidence, not measurements of mastery."""
from datetime import date, timedelta
from math import ceil, isfinite
from ..models import digest

RETENTION_DAYS = 730
METHODS = {1:('orientation',), 2:('self_explanation','guided_study'),
           3:('retrieval','error_correction'), 4:('application','error_correction'), 5:('review',)}


def data_for(state):
    return state.setdefault('journal', {'activities': {}, 'exams': {}})


def exam_id(context):
    return digest(context['exam_key'], context['scope'])


def managed_effort(record):
    """Charge measured effort when available; retain estimates for legacy records."""
    seconds = record.get('actual_seconds')
    if type(seconds) in (int, float) and isfinite(seconds) and 0 <= seconds <= 43200:
        return ceil(seconds / 60)
    return record['minutes']


def sync_records(state, today):
    """Copy observed completions before the ownership ledger can be pruned.

    Never infer completion from disappearance. Reopening revokes the evidence.
    Old unknown fields remain unknown; repeat polling is idempotent.
    """
    journal = data_for(state)
    activities = journal['activities']
    changed = False
    cutoff = (today-timedelta(days=journal.get('retention_days',RETENTION_DAYS))).isoformat()
    for key, record in state.get('records', {}).items():
        activity_id = 'auto_' + key
        old = activities.get(activity_id)
        if not record.get('completed_on'):
            if old and old['status'] == 'completed':
                old['status'] = 'reopened'
                old.pop('feedback',None)
                changed = True
            continue
        if record['completed_on'] < cutoff:
            continue
        row = {**(old or {}), 'source':'managed', 'status':'completed',
               'exam':record['exam'], 'scope':record.get('scope'),
               'exam_day':record['exam_day'], 'completed_on':record['completed_on'],
               'phase':record['phase'], 'minutes':managed_effort(record),
               'completion_revision':record.get('completion_revision'),
               'estimated_minutes':record['minutes'], 'actual_minutes':(round(record['actual_seconds']/60,2) if type(record.get('actual_seconds')) in (int,float) and 0 <= record['actual_seconds'] <= 43200 else None),
               'title':record['title'], 'completed_at':record.get('completed_at'), 'method':record.get('method'),
               'goal':record.get('goal'), 'subject':record.get('subject')}
        if row['actual_minutes'] is not None:
            row['actual_seconds'] = record['actual_seconds']
        else:
            row.pop('actual_seconds', None)
        if old and (old.get('completed_on') != row['completed_on'] or old.get('completion_revision') != row['completion_revision']):
            row.pop('feedback', None)
        if row != old:
            activities[activity_id] = row
            changed = True
    for feedback in state.get('feedback', {}).get('history', []):
        if feedback.get('kind') == 'load':
            loads = journal.setdefault('load', {})
            day = feedback['day']
            if day >= cutoff and feedback['at'] > loads.get(day,{}).get('at',-1):
                loads[day] = {k:feedback[k] for k in ('answer','day','at')}
                changed = True
            continue
        if feedback.get('kind') != 'session':
            continue
        row = activities.get('auto_' + str(feedback.get('task')))
        if (row and row['status'] == 'completed' and row.get('scope') == feedback.get('scope')
                and row['completed_on'] == feedback.get('completed_on')
                and row.get('completion_revision') == feedback.get('completion_revision')):
            evidence = {k:feedback[k] for k in ('answer','day','at','evidence_type') if k in feedback}
            evidence.setdefault('evidence_type','confidence')
            if evidence != row.get('feedback') and evidence['at'] >= row.get('feedback',{}).get('at',0):
                row['feedback'] = evidence
                changed = True
    for day in list(journal.get('load',{})):
        if day < cutoff:
            del journal['load'][day]
            changed = True
    for key,row in list(activities.items()):
        if row['completed_on'] < cutoff:
            del activities[key]
            changed = True
    for key,row in list(journal['exams'].items()):
        if row['exam_date'] < cutoff:
            del journal['exams'][key]
            changed = True
        else:
            for day in list(row.get('history',{})):
                if day < cutoff:
                    del row['history'][day]
                    changed = True
    return changed


def records_for(state, context):
    """One observation per task; retain original records for legacy callers."""
    records = state.get('records', {})
    result = [r for r in records.values() if r['exam'] == context['exam_key']]
    for key,row in state.get('journal',{}).get('activities',{}).items():
        if (row['status'] != 'completed' or row.get('exam') != context['exam_key']
                or (key.startswith('auto_') and key[5:] in records)):
            continue
        result.append(row)
    return result


def completed_today(state, today):
    return {key:row['minutes'] for key,row in state.get('journal',{}).get('activities',{}).items()
            if row['source'] == 'manual' and row['status'] == 'completed' and row['completed_on'] == today.isoformat()}


def reconcile_manual_effort(spent_sessions, state, today):
    """Refresh editable journal entries, preserving observed managed effort.

    Managed task IDs are digests. Only the reserved manual_ namespace is
    replaced, so deleting or redating an entry cannot leave phantom minutes
    or consume a session slot for the wrong day.
    """
    current = completed_today(state, today)
    for key in list(spent_sessions):
        if key.startswith('manual_') and key not in current:
            del spent_sessions[key]
    spent_sessions.update(current)


def register_exam(state, context, today):
    journal = data_for(state)
    key = exam_id(context)
    row = journal['exams'].setdefault(key, {**context, 'first_seen':today.isoformat(), 'topics':list(context.get('source_topics',[])), 'history':{}, 'exemptions':{}})
    return row


def matching_activities(state, context, today):
    return [r for r in data_for(state)['activities'].values()
            if r['status'] == 'completed' and r.get('exam') == context['exam_key']
            and r.get('scope') == context['scope']
            and r['completed_on'] <= today.isoformat() and r['completed_on'] < context['exam_date']]


def topic_state(rows):
    """Separate evidence types. A self-check is never externally verified."""
    rows = sorted(rows,key=lambda r:(r['completed_on'],r.get('feedback',{}).get('at',0)))
    latest = max((r['feedback'] for r in rows if r.get('feedback')),key=lambda f:(f['day'],f['at']),default={})
    practice = [r for r in rows if r.get('method') in ('retrieval','application','review','mixed_practice','error_correction','self_explanation')]
    negative = max(((r['feedback']['day'],r['feedback']['at']) for r in rows
                    if r.get('feedback',{}).get('answer') in ('practice','help')),default=('',0))
    checked = [r for r in rows if r.get('feedback',{}).get('evidence_type') in ('self_check','external_check')
               and r['feedback'].get('answer') == 'secure'
               and (r['feedback']['day'],r['feedback']['at']) > negative]
    delayed = bool(checked and any(r['completed_on'] < checked[-1]['completed_on'] for r in practice))
    if latest.get('answer') in ('practice','help'):
        return {'state':'needs_help' if latest['answer']=='help' else 'needs_practice', 'closed':False,
                'worked':bool(rows), 'checked':False,'verified':False}
    verified = any(r['feedback']['evidence_type']=='external_check' for r in checked)
    closed = delayed or verified
    confident = bool(practice and latest.get('answer') == 'secure')
    return {'state':('delayed_check' if delayed else 'reported_check' if checked else 'confident' if confident else
                     'practiced' if practice else 'worked' if rows else 'unknown'),
            'closed':closed,'worked':bool(rows),'checked':bool(checked),
            'verified':verified}


def progress(state, context, today, *, include_feedback=True, include_auto_feedback=True):
    exam = register_exam(state,context,today)
    rows = matching_activities(state,context,today)
    rows = [r if include_feedback and (include_auto_feedback or r['source']=='manual') else
            {k:v for k,v in r.items() if k!='feedback'} for r in rows]
    topics = exam['topics']
    goals = []
    if topics:
        for topic in topics:
            goal = {'goal':topic, **topic_state([r for r in rows if r.get('goal') == topic])}
            if topic in exam.get('exemptions',{}):
                goal.update(closed=True,state='exempt',reason=exam['exemptions'][topic])
            goal['milestones'] = (3 if goal['closed'] else int(goal['worked']) + int(goal['checked'] or goal['state'] in ('practiced','confident')))
            goals.append(goal)
    else:
        # Generic process objectives, not invented curriculum topics.
        practice = [r for r in rows if not r.get('goal') and r.get('phase') in (3,4,5)]
        review = topic_state(practice)
        worked = any(r.get('phase') == 1 for r in rows)
        substantive = any(r.get('phase') in (2,3,4,5) for r in rows)
        # A delayed check or explicitly externally checked result can finish
        # a generic preparation process. A single confidence answer cannot.
        finished = review['state']=='delayed_check' or review['verified']
        goals = [{'goal':'orientation','closed':worked or finished,'worked':worked},
                 {'goal':'development','closed':substantive,'worked':substantive},
                 {'goal':'practice','closed':bool(practice),'worked':bool(practice)},
                 {'goal':'check','closed':finished,'worked':bool(practice)}]
        if review['state'] in ('needs_help','needs_practice'):
            goals[-1]['closed'] = False
    percent = lambda count: round(100*count/len(goals))
    days = max(0,(date.fromisoformat(context['exam_date'])-today).days)
    # Orientation curve, not a workload quota; never forces catch-up tasks.
    start = max(date.fromisoformat(exam['first_seen']),date.fromisoformat(context['exam_date'])-timedelta(days=21))
    window = max(1,(date.fromisoformat(context['exam_date'])-start).days-1)
    target = round(100*max(0,min(window,(today-start).days))/window)
    if days <= 1:
        target = 100
    completion = (round(100*sum(g['milestones'] for g in goals)/(3*len(goals))) if topics else percent(sum(g['closed'] for g in goals)))
    result = {'progress':completion, 'target':target,
              'worked_percent':percent(sum(g['worked'] for g in goals)) if topics else None,
              'checked_percent':percent(sum(g.get('checked',False) for g in goals)) if topics else None,
              'verified_percent':percent(sum(g.get('verified',False) for g in goals)) if topics else None,
              'known_topics':bool(topics),'goals':goals,'closed_goals':sum(g['closed'] for g in goals),
              'open_goals':sum(not g['closed'] for g in goals)}
    return result


def snapshot(state, context, today):
    result = progress(state,context,today)
    row = register_exam(state,context,today)
    if today.isoformat() < context['exam_date']:
        row['history'][today.isoformat()] = {k:v for k,v in result.items() if k != 'goals'}
        row['latest_progress'] = result
    return result


def totals(state, today):
    rows = [r for r in state.get('journal',{}).get('activities',{}).values()
            if r['status']=='completed' and r['completed_on'] <= today.isoformat()]
    year = date(today.year if today.month >= 9 else today.year-1,9,1)
    boundaries = {'today':today,'week':today-timedelta(days=today.weekday()),'month':today.replace(day=1),'school_year':year}
    return {'estimated_minutes':sum(r.get('estimated_minutes') or 0 for r in rows),
            'reported_minutes':sum(r.get('actual_minutes') or 0 for r in rows),
            **{k:sum(r['minutes'] for r in rows if r['completed_on'] >= v.isoformat()) for k,v in boundaries.items()},
            'sessions':len(rows),'archived':sum(r['exam_date'] <= today.isoformat() for r in state.get('journal',{}).get('exams',{}).values())}
