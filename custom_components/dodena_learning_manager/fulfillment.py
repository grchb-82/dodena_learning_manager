"""Conservative, source-scoped fulfillment ledger and previous-week calculation."""
from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
import json
from uuid import uuid4
from .models import day, digest, text
from .planning.budget import estimate
from .providers.homework import HomeworkPolicy, schulmanager_list_date, undated_filter
from .providers.homework_copy import marker_lines
from .providers.phase6 import binding, current_state, selected_week
from .providers.subjects import is_untaken, title_subject

WEIGHTS = {'learning': 35, 'homework': 30, 'phase6': 25, 'grades': 10}
DEFAULTS = {'mode': 'phase6', 'weights': WEIGHTS, 'samples': 2,
            'grade_reminders': True, 'child_reminder_days': 7, 'parent_reminder_days': 14,
            'grade_grace_days': 7, 'weekly_report': True, 'adaptive_budget': False,
            'exceptions': []}
REVIEWS = {'confirmed': 1, 'partial': .5, 'not_done': 0, 'excused': None, 'unclear': None}
RETENTION = 730


def validated_options(raw):
    if not isinstance(raw, dict) or set(raw) - DEFAULTS.keys():
        raise ValueError('Invalid fulfillment options')
    result = {**deepcopy(DEFAULTS), **deepcopy(raw)}
    if result['mode'] not in ('phase6', 'combined'):
        raise ValueError('Invalid fulfillment mode')
    weights = result['weights']
    if (not isinstance(weights, dict) or set(weights) != set(WEIGHTS)
            or any(type(v) is not int or not 0 <= v <= 100 for v in weights.values())
            or sum(weights.values()) != 100):
        raise ValueError('Weights must total 100')
    for key, low, high in [('samples', 0, 5), ('child_reminder_days', 1, 30),
                           ('parent_reminder_days', 1, 60), ('grade_grace_days', 1, 30)]:
        if type(result[key]) is not int or not low <= result[key] <= high:
            raise ValueError('Invalid reminder or sample setting')
    for key in ('grade_reminders', 'weekly_report', 'adaptive_budget'):
        if type(result[key]) is not bool:
            raise ValueError('Invalid switch')
    exceptions = result['exceptions']
    if not isinstance(exceptions, list) or len(exceptions) > 100:
        raise ValueError('Invalid exceptions')
    for row in exceptions:
        if (not isinstance(row, dict) or set(row) != {'start', 'end', 'kind'}
                or row['kind'] not in ('holiday', 'illness', 'excused')):
            raise ValueError('Invalid exception')
        start, end = date.fromisoformat(row['start']), date.fromisoformat(row['end'])
        if start.isoformat()!=row['start'] or end.isoformat()!=row['end'] or start > end or (end-start).days > 366:
            raise ValueError('Invalid exception date range')
    return result


def options(profile):
    return validated_options(profile.get('advanced', {}))


def excused(profile, when):
    """Only an actual learning exemption, not an ordinary school holiday."""
    iso = when.isoformat() if isinstance(when, date) else when
    return any(r['kind'] in ('illness', 'excused') and r['start'] <= iso <= r['end']
               for r in options(profile)['exceptions'])


def source_key(profile):
    return digest('fulfillment', profile['id'], profile.get('provider'), profile.get('homework'),
                  profile.get('todo'), profile.get('exams'), profile.get('timetable'),
                  profile.get('homework_model', 'home'))


def data_for(state, today):
    data = state.setdefault('fulfillment', {})
    data.setdefault('started', today.isoformat())
    for key in ('rows', 'coverage', 'grades', 'checks'):
        data.setdefault(key, {})
    return data


def cover(profile, state, today, kind):
    if kind not in ('plan', 'homework'):
        raise ValueError('Invalid coverage kind')
    data_for(state, today)['coverage'].setdefault(today.isoformat(), {})[kind] = source_key(profile)


def _observe(row, today, completed, when=None):
    """Late completion is not timely credit; an absent timestamp is not evidence."""
    iso = today.isoformat()
    if completed:
        if row.get('status') in ('completed', 'late') and row.get('completed_on'):
            return
        if when:
            row['completed_on'] = when
            row['status'] = 'completed' if when <= row['due'] else 'late'
        elif iso <= row['due']:
            row.update(status='completed', completed_on=iso)
        elif row.get('status') == 'late':
            row['completed_on'] = iso
        else:
            row.update(status='unknown', completed_on=iso)
    else:
        row.pop('completed_on', None)
        row['status'] = 'late' if iso > row['due'] else 'open'


def finish_homework(row, today, when=None):
    """Homework is done: in time, too late, or neutral if nobody knows its deadline."""
    if not row.get('undated'):
        _observe(row, today, True, when)
    elif row.get('legacy_deadline_unknown') or row.get('review',{}).get('result') in ('partial','not_done','unclear'):
        # There has been a deadline or a doubt once, so only the open list is cleared.
        row.update(status='unknown', completed_on=when or row.get('completed_on') or today.isoformat())
    else:
        # Without a deadline nobody can award timely credit in any particular week.
        row.update(status='excused', exclusion='completed_without_deadline')
        row.pop('completed_on', None)


def _timestamp(value, today, tz):
    if not value:
        return None
    try:
        when = day(value, tz)
        return when.isoformat() if when <= today else None
    except (ValueError, TypeError):
        return None


def _deadline_uncertain(row):
    """Never hide previously established deadlines or disputed evidence."""
    return (row.get('legacy_deadline_unknown') is True
            or row.get('ambiguous_deadline') is True
            or row.get('review',{}).get('result') in ('partial','not_done','unclear'))


def _listing_date(provider, title):
    return schulmanager_list_date(title) if provider == 'schulmanager' else None


def _weekly_homework_relevant(profile, row, required, policy):
    if not row.get('undated') or _deadline_uncertain(row):
        return row['due'] in required
    listed = _listing_date(profile.get('provider'), row.get('title',''))
    if listed is None:
        # Without a known listing date, the observation day remains the
        # only available period anchor; it is not a deadline.
        return row['due'] in required
    return any(undated_filter(listed, when, policy) is None for when in required.values())


def homework_observation(profile, state, source, personal, inferred, today, tz):
    """Validate first, then reconcile only uniquely identified school obligations."""
    provider = profile.get('provider', 'untis')
    policy = HomeworkPolicy.from_profile(profile)
    normalized = []
    for row in source:
        if not isinstance(row, dict):
            raise ValueError('Invalid homework')
        if provider == 'untis':
            uid = row.get('homework_id')
            if uid is None or type(row.get('completed')) is not bool:
                raise ValueError('Invalid Untis homework')
            markers = {f'[Untis:{uid}]', f'Untis-ID: {uid}'}
            title = text(row.get('subject')) + ': ' + text(row.get('text'))
            completed, explicit = row['completed'], row.get('due_date')
        elif provider == 'schulmanager':
            uid = row.get('uid')
            if uid is None or row.get('status') not in ('completed', 'needs_action'):
                raise ValueError('Invalid Schulmanager homework')
            markers = {f'[Schulmanager:{uid}]'}
            title, completed, explicit = text(row.get('summary')), row['status']=='completed', row.get('due')
        else:
            raise ValueError('Invalid homework provider')
        due = day(explicit, tz) if explicit else inferred.get(uid)
        normalized.append((str(uid), title, markers, completed, due, row))
    # Work against a detached ledger so invalid source rows cannot partly change it.
    data = deepcopy(state.get('fulfillment', {}))
    temp = {'fulfillment': data}
    data = data_for(temp, today)
    scope = source_key(profile)
    iso = today.isoformat()
    counts = Counter(r[0] for r in normalized)
    seen = set()
    issues = set()
    for uid, title, markers, completed, due, raw in normalized:
        key = 'hw_'+digest(scope, uid)
        if key in seen:
            continue
        seen.add(key)
        old = data['rows'].get(key, {})
        copies = [i for i in personal if markers & marker_lines(i)]
        copy = copies[0] if len(copies)==1 and marker_lines(copies[0]) <= markers else None
        if copy and (profile['todo']==profile.get('homework') or any(
                r.get('target')==profile['todo'] and r.get('uid')==copy.get('uid') for r in state.get('records',{}).values())):
            copy = None
        # Inference omits completed source entries. Preserve a previously
        # observed, genuinely dated obligation when its deadline disappears
        # from a subsequently completed source entry.
        if (due is None and completed and old.get('due')
                and old.get('undated') is False):
            due = day(old['due'], tz)
        if due is None and copy and copy.get('due'):
            due = day(copy['due'], tz)
        # For undated rows, the stored observation day remains an internal
        # placeholder, never a proven deadline.
        row = {**old, 'source':scope, 'category':'homework', 'title':title[:220],
               'due':due.isoformat() if due else old.get('due', iso), 'undated':due is None,
               'minutes':estimate(title), 'markers':sorted(markers)}
        row.pop('exclusion', None)
        row.pop('ambiguous_deadline', None)
        legacy_deadline_unknown = (
            (bool(old.get('due')) and old.get('undated') is not True)
            or old.get('legacy_deadline_unknown') is True
        )
        if due is None and legacy_deadline_unknown:
            row['legacy_deadline_unknown'] = True
        elif due is not None:
            row.pop('legacy_deadline_unknown', None)
        if copy and counts[uid]==1:
            row['copy_uid'] = copy['uid']
        else:
            row.pop('copy_uid', None)
        # The personal copy decides whether homework is done. Its last state counts when it has been
        # deleted, and the button in MATHEMARCH when there has never been one.
        marked = old.get('marked_done')
        if copy:
            marked = (marked or iso) if copy['status']=='completed' else None
        if marked:
            row['marked_done'] = marked
        else:
            row.pop('marked_done', None)
        done = bool(completed or marked)
        value = raw.get('completed_at') or (copy.get('completed') if copy else marked)
        if counts[uid] != 1:
            row['status'] = 'unknown'
            if due is None:
                row['ambiguous_deadline'] = True
            issues.add('duplicate_source')
        elif copies and copy is None and not marked:
            row['status'] = 'unknown'
            # A dated ambiguity is handled by the ledger for the week of its
            # actual deadline; an undated one cannot be scoped safely.
            if due is None:
                row['ambiguous_deadline'] = True
                issues.add('ambiguous_undated_copy')
        elif due is None:
            if done:
                finish_homework(row, today, _timestamp(value, today, tz))
            else:
                row['status'] = 'unknown'
                row.pop('completed_on', None)
            if row['status'] != 'excused':
                listed = _listing_date(provider, title)
                if (listed is None or _deadline_uncertain(row)
                        or undated_filter(listed, today, policy) is None):
                    issues.add('unresolved_deadline')
        else:
            if not copy and not done:
                # A missing personal copy cannot prove omitted work.
                if old.get('status')!='completed':
                    row['status']='unknown'
            else:
                _observe(row, today, done, _timestamp(value, today, tz))
        data['rows'][key] = row
    for key in [k for k,r in data['rows'].items() if r['source']==scope and r['category']=='homework'
                and is_untaken(profile, title_subject(r['title']))]:
        archive_check(data, key)
        data['checks'].pop(key, None)
        del data['rows'][key]
    for key, row in data['rows'].items():
        if row['source']==scope and row['category']=='homework' and key not in seen and row['status'] not in ('completed','excused'):
            if not row.get('completed_on'):
                row['status']='unknown'
    if not issues:
        cover(profile, temp, today, 'homework')
        data.get('homework_coverage_issues', {}).pop(iso, None)
    else:
        data['coverage'].setdefault(iso, {}).pop('homework', None)
        data.setdefault('homework_coverage_issues', {})[iso] = {
            'source': scope, 'reasons': sorted(issues)}
    # Preserve references used by the coordinator during a poll.
    target = data_for(state, today)
    target.clear()
    target.update(data)


def unfinished(profile, state, source):
    """Homework of the school without what has been checked off only in MATHEMARCH."""
    rows, scope = state.get('fulfillment', {}).get('rows', {}), source_key(profile)
    uid = 'homework_id' if profile.get('provider', 'untis') == 'untis' else 'uid'
    return [row for row in source if not rows.get('hw_'+digest(scope, str(row.get(uid))), {}).get('marked_done')]


def learning_observation(profile, state, records, today):
    """Track planner-owned tasks without treating deletions as completions."""
    rows = data_for(state,today)['rows']
    scope = source_key(profile)
    for key, record in records.items():
        if record.get('target') != profile.get('todo') or not record.get('due'):
            continue
        if not (record.get('uid') or record.get('attempted')):
            continue
        slot = 'task_'+key
        if slot in rows and rows[slot].get('source') != scope:
            slot = 'task_'+digest(scope,key)
        row = rows.setdefault(slot, {})
        previous_status=row.get('status')
        previous_due=row.get('due')
        previous_revision=row.get('revision')
        archive_check(data_for(state,today),slot)
        row.update(category='learning', source=scope, title=record['title'],
                   due=record['due'], minutes=record['minutes'], record=key,
                   revision=record.get('completion_revision'))
        if record.get('completed_on'):
            # HA's date-of-observation fallback is not proof of timely completion
            # when first observed after the deadline.
            known_date=record['completed_on'] if (record.get('completed_at') or
                     record.get('verified_completion') or record['completed_on']<=row['due']) else None
            _observe(row,today,True,known_date)
        elif record.get('dismissed') or not record.get('uid') or record.get('pending_update'):
            row['status']='unknown'
        else:
            _observe(row,today,False)
        if previous_due and (previous_due!=row['due'] or previous_revision!=row.get('revision')
                             or previous_status=='completed' and not record.get('completed_on')):
            row.pop('review',None)
            data=data_for(state,today)
            archive_check(data,slot)
            data['checks'].pop(slot,None)


def retire_learning(profile,state,key,record,today):
    """A positively confirmed planner cancellation is not a learner failure."""
    if today is None or record.get('completed_on') or record.get('dismissed'):
        return
    rows=data_for(state,today)['rows']
    for row in rows.values():
        if row.get('record')==key and row.get('source')==source_key(profile):
            if row['due']>=today.isoformat():
                row['status']='excused'


def parent_review(data, key, result, reason, today):
    if (result not in REVIEWS or not isinstance(reason,str) or len(reason)>240
            or (result!='confirmed' and not reason.strip() and result!='unclear')):
        raise ValueError('Invalid task review')
    row=data['rows'][key]
    row['review']={'result':result,'reason':reason.strip(),'date':today.isoformat()}


def archived_check(data,key,check):
    """Snapshot the resolved sample independently of the mutable task record."""
    row=data.get('rows',{}).get(key,{})
    return {'id':check.get('history_id') or digest('legacy_check',key,check.get('requested','')),
            'task_id':key,'title':row.get('title',check.get('title','Lernkontrolle')),
            **{f:check.get(f) for f in ('status','requested','result','mastery','reason','date')}}


def archive_check(data,key,*,reviewer=None,resolved_at=None):
    check=data.get('checks',{}).get(key)
    if not check or check.get('status')!='resolved':
        return
    row=archived_check(data,key,check)
    if reviewer is not None:
        row.update(reviewer_id=reviewer['id'],reviewer_name=reviewer['name'],resolved_at=resolved_at)
    data.setdefault('check_history',{}).setdefault(row['id'],row)
    check['history_id']=row['id']


def completed_checks(data):
    history=dict(data.get('check_history',{}))
    # Legacy resolved rows remain visible immediately; archive when retired.
    for key,check in data.get('checks',{}).items():
        if check.get('status')=='resolved':
            row=archived_check(data,key,check)
            history.setdefault(row['id'],row)
    return sorted(history.values(),key=lambda r:(r.get('resolved_at') or r.get('date') or '',r['id']),reverse=True)


def check_result(state,key,result,mastery,reason,today,*,reviewer=None,resolved_at=None):
    data=data_for(state,today)
    check=data['checks'][key]
    if check['status']!='pending' or mastery not in ('unchecked','secure','practice','help'):
        raise ValueError('Invalid parent sample')
    # A resolved but inconclusive sample records the observation without
    # replacing other completion evidence. An explicit task review can flag it.
    if result=='unclear':
        if not isinstance(reason,str) or len(reason)>240:
            raise ValueError('Invalid sample observation')
    else:
        parent_review(data,key,result,reason,today)
    check.update(status='resolved',result=result,mastery=mastery,reason=reason.strip(),date=today.isoformat(),
                 history_id=uuid4().hex)
    archive_check(data,key,reviewer=reviewer,resolved_at=resolved_at)
    # Understanding is recorded separately; never treat an unclear or rejected
    # completion as externally verified proficiency.
    row=data['rows'][key]
    activity=state.get('journal',{}).get('activities',{}).get('auto_'+str(row.get('record')))
    if activity and activity.get('status')=='completed' and result=='confirmed' and mastery!='unchecked':
        activity['feedback']={'answer':mastery,'evidence_type':'external_check','day':today.isoformat(),
                              'at':(today-date(1970,1,1)).days*86400}


def select_sample(profile,state,today):
    data=data_for(state,today)
    start=(today-timedelta(days=today.weekday())).isoformat()
    iso=today.isoformat()
    checks=data['checks']
    cfg=options(profile)
    limit=cfg['samples']
    if not limit or excused(profile,today):
        return False
    observations=completed_checks(data)+[c for c in checks.values() if c.get('status')=='pending']
    if any((c.get('requested') or '')>=start and c.get('result') in ('partial','not_done','unclear') for c in observations):
        limit=min(5,limit+1)
    if sum((c.get('requested') or '')>=start for c in observations)>=limit or any(c.get('requested')==iso for c in observations):
        return False
    scope=source_key(profile)
    candidates=[k for k,r in data['rows'].items() if r['source']==scope and r.get('completed_on')==iso
                and r['status'] in ('completed','late') and k not in checks and not excused(profile,r['due'])]
    if not candidates:
        return False
    # Stable pseudo-random choice per profile and date; restart cannot reroll.
    key=min(candidates,key=lambda k:digest(profile['id'],iso,k))
    checks[key]={'status':'pending','requested':iso}
    return True


def prune(state,today):
    data=data_for(state,today)
    cutoff=(today-timedelta(days=RETENTION)).isoformat()
    changed=False
    for k in list(data['coverage']):
        if k<cutoff:
            del data['coverage'][k]
            changed=True
    for k in list(data.get('homework_coverage_issues', {})):
        if k<cutoff:
            del data['homework_coverage_issues'][k]
            changed=True
    for k,row in list(data['rows'].items()):
        if row['due']<cutoff and data['checks'].get(k,{}).get('status')!='pending':
            archive_check(data,k)
            data['rows'].pop(k)
            data['checks'].pop(k,None)
            changed=True
    return changed


def component(status,percent,weight):
    return {'status':status,'percent':percent,'weight':weight}


def row_component(rows,weight):
    scores=[]
    for row in rows:
        result=row.get('review',{}).get('result')
        if result=='excused':
            continue
        if row.get('undated'):
            # No due date means no dated denominator. A verified, closed
            # source entry is neutral unless an explicit review disputes it.
            if row.get('exclusion')=='completed_without_deadline' and result in (None,'confirmed'):
                continue
            return component('unknown',None,weight)
        if not result and row['status']=='excused':
            continue
        if result=='unclear' or (not result and row['status']=='unknown'):
            return component('unknown',None,weight)
        scores.append(REVIEWS[result] if result in REVIEWS else int(row['status']=='completed'))
    return component('known',round(100*sum(scores)/len(scores),1),weight) if scores else component('excluded',None,weight)


def homework_issue_messages(data, missing, scope):
    """Show only source-scoped reasons from days without verified coverage."""
    labels={'duplicate_source':'mehrdeutige Schulaufgaben-ID',
            'ambiguous_undated_copy':'mehrdeutige Kopie ohne Frist',
            'unresolved_deadline':'offene Aufgabe ohne geklärte Frist'}
    reasons=set()
    for d in missing:
        issue=data.get('homework_coverage_issues',{}).get(d,{})
        if issue.get('source')==scope:
            reasons.update(issue.get('reasons',[]))
    return ['Hausaufgaben: '+labels[reason]+'.' for reason in sorted(reasons & labels.keys())]


def previous_days(today):
    start=today-timedelta(days=today.weekday()+7)
    return [(start+timedelta(days=i)).isoformat() for i in range(7)]


def validated_review(week_start, excluded_days, today):
    """The manual correction is strictly scoped to the current previous week."""
    days=previous_days(today)
    if (week_start!=days[0] or not isinstance(excluded_days,list) or len(excluded_days)>7
            or any(not isinstance(d,str) or d not in days for d in excluded_days)
            or len(set(excluded_days))!=len(excluded_days)):
        raise ValueError('Invalid previous-week exclusion')
    return {'week_start':days[0], 'week_end':days[-1], 'excluded_days':sorted(excluded_days)}


def review_for(state,today):
    review=state.get('weekly_review',{})
    if review.get('week_start')!=previous_days(today)[0]:
        return {}
    try:
        validated_review(review['week_start'],review['excluded_days'],today)
    except (KeyError,ValueError,TypeError):
        return {}
    return review


def required_days(profile,state,today):
    excluded=set(review_for(state,today).get('excluded_days',[]))
    return [d for d in previous_days(today) if d not in excluded and not excused(profile,d)]


def phase6_week(profile,state,today):
    info=current_state(profile,state,today)
    if not review_for(state,today):
        return info.get('weekly')
    required=required_days(profile,state,today)
    result=selected_week(info,today,required) if binding(profile) else None
    # In the phase6-only model a deliberately excluded whole week, or a
    # verified zero-target remainder, has no unmet phase6 obligation.
    if result is not None:
        result={**result,'excluded_days':[d for d in previous_days(today) if d not in required]}
        if not result['target_cards']:
            result['percent']=100.0
    return result


def weekly(profile,state,today):
    """Calculate the previous week only from sufficiently complete evidence."""
    days=previous_days(today)
    data=state.get('fulfillment',{})
    cfg=options(profile)
    weights=cfg['weights']
    scope=source_key(profile)
    required=required_days(profile,state,today)
    excluded=[d for d in days if d not in required]
    policy=HomeworkPolicy.from_profile(profile)
    required_dates={d:date.fromisoformat(d) for d in required}
    rows={k:r for k,r in data.get('rows',{}).items()
          if r['source']==scope and (
              _weekly_homework_relevant(profile,r,required_dates,policy)
              if r['category']=='homework' else r['due'] in required_dates)}
    coverage=data.get('coverage',{})
    components={}
    blockers=[]
    history_ok=bool(data.get('started')) and (not required or data['started']<=required[0])
    poll_ok=bool(data.get('poll_ok')) and data.get('poll_day')==today.isoformat()
    if not data.get('started'):
        blockers.append('Erfassungsbeginn der Aufgabennachweise fehlt.')
    elif not history_ok:
        blockers.append('Erfassung erst ab '+data['started']+' (Wochenbeginn: '+required[0]+').')
    if not poll_ok:
        blockers.append('Keine erfolgreiche aktuelle Abfrage der Aufgabennachweise.')
    for category,kind,label in [('learning','plan','Prüfungsvorbereitung'),
                                ('homework','homework','Hausaufgaben')]:
        w=weights[category]
        category_rows=[r for r in rows.values() if r['category']==category]
        missing=[d for d in required if coverage.get(d,{}).get(kind)!=scope]
        if category=='homework' and profile.get('homework_model')=='school':
            components[category]=component('excluded',None,w)
        elif missing:
            if (category=='homework' and poll_ok
                    and coverage.get(today.isoformat(),{}).get('homework')==scope):
                # A successful, source-scoped read today establishes whether
                # any homework in the evaluation period remains relevant.
                # Missing historical polls alone must not create an obligation.
                # Retain actual known tasks, disputed and undated evidence.
                current=row_component(category_rows,w)
                if current['status']=='excluded':
                    components[category]={**current,'basis':'current_source_no_obligations',
                                          'observed_on':today.isoformat(),
                                          'unobserved_days':missing}
                    # Do not backfill the ledger or award completion credit.
                    continue
            components[category]=component('unknown',None,w)
            components[category]['missing_days']=missing
            if w:
                blockers.append(label+': keine bestätigte Erfassung am '+', '.join(missing)+'.')
                if category=='homework':
                    blockers.extend(homework_issue_messages(data,missing,scope))
        else:
            components[category]=row_component(category_rows,w)
            if w and components[category]['status']=='unknown':
                blockers.append(label+': mindestens ein Aufgabennachweis ist unklar.')
    phase=current_state(profile,state,today)
    phase_week=selected_week(phase,today,required) if binding(profile) else None
    if not binding(profile) or not required or (phase_week is not None and not phase_week.get('target_cards')):
        components['phase6']=component('excluded',None,weights['phase6'])
    elif phase_week is not None:
        components['phase6']=component('known',phase_week['percent'],weights['phase6'])
    else:
        components['phase6']=component('unknown',None,weights['phase6'])
        if weights['phase6']:
            blockers.append('phase6: kein vollständiger Vorwochenwert für die zu berücksichtigenden Tage.')
            if excluded:
                blockers.append('phase6: Tageswerte fehlen oder stimmen nicht mit der Wochenquote überein.')
    grades={k:r for k,r in data.get('grades',{}).items() if r.get('due') in required and r['status'] not in ('waiting','excluded')}
    if any(r['status']=='reported' for r in grades.values()):
        components['grades']=component('unknown',None,weights['grades'])
        if weights['grades']:
            blockers.append('Notenrückmeldung: eine zurückgegebene Note ist noch nicht bestätigt.')
    elif grades:
        scores=[int(r['status']=='confirmed' and r.get('confirmed','9999')<=r['due']) for r in grades.values()]
        components['grades']=component('known',round(100*sum(scores)/len(scores),1),weights['grades'])
    else:
        components['grades']=component('excluded',None,weights['grades'])
    # A pending optional sample is not a missing source observation. Explicit
    # parent reviews still affect row_component, including unclear evidence.
    complete=(history_ok and poll_ok
              and all(c['status']!='unknown' for c in components.values() if c['weight']))
    known=[c for c in components.values() if c['status']=='known' and c['weight']]
    total=sum(c['weight'] for c in known)
    percent=(round(sum(c['percent']*c['weight'] for c in known)/total,1) if total else 100.0) if complete else None
    # Fingerprint individual evidence and configuration, not just the score.
    evidence={'source':scope,'week':days[0],'options':cfg,'screen':profile.get('screen_time',{}),
              'rows':rows,'coverage':{d:coverage.get(d,{}) for d in required},
              'grades':{k:{f:v for f,v in r.items() if not f.startswith('last_')} for k,r in grades.items()},
              'checks':{k:{f:v for f,v in c.items() if f not in ('notified','history_id')} for k,c in data.get('checks',{}).items() if k in rows},
              'phase6':phase_week,'phase6_binding':phase.get('binding'),'phase6_empty':phase.get('weekly_empty'),
              'excluded_days':excluded,'complete':complete}
    if components['homework'].get('basis')=='current_source_no_obligations':
        evidence['homework_no_obligations']={k:components['homework'][k]
                                             for k in ('basis','observed_on','unobserved_days')}
    return {'week_start':days[0],'week_end':days[-1],'components':components,
            'complete':complete,'percent':percent,'blockers':blockers,'excluded_days':excluded,
            'token':digest(json.dumps(evidence,sort_keys=True))}
