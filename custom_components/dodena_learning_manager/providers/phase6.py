"""Optional phase6 snapshot import, daily reconciliation and bounded study planning."""
from copy import deepcopy
from datetime import date, timedelta
from importlib import import_module
from math import ceil, isfinite
from ..models import digest, text
from ..journal.core import data_for, RETENTION_DAYS
from ..grades.book import subject_key

DOMAIN = 'dodena_phase6'
START_SECONDS = 20  # per card, until phase6 has measured the child with this book
ROUNDING = 1e-6


def binding(profile):
    value = profile.get('phase6')
    return value if isinstance(value, dict) and value.get('entry_id') and value.get('learner_id') else None


def identity(config):
    return digest(config['entry_id'],config['learner_id'])


def current_state(profile,state,today):
    """Do not reuse another binding's cached plan or weekly result after edits."""
    config = binding(profile)
    info = state.get('phase6',{})
    return info if (config and info.get('binding') == identity(config)
                    and info.get('date') == today.isoformat()) else {}


async def read_snapshot(hass, entry_id):
    """Use the optional versioned local API, never log in or poll phase6 directly."""
    try:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            return None
        module = await hass.async_add_executor_job(import_module, 'custom_components.dodena_phase6.learning_api')
        data = module.async_get_learning_snapshot(hass, entry_id)
        if (isinstance(data, dict) and data.get('schema_version') == 1
                and data.get('entry_id') == entry_id and isinstance(data.get('learners'), list)):
            return data
    except Exception:
        pass
    return None


async def choices(hass):
    """Discover accounts and children using opaque identifiers, never names as keys."""
    result = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        snapshot = await read_snapshot(hass, entry.entry_id)
        if snapshot:
            for row in snapshot['learners']:
                if isinstance(row, dict) and valid_id(row.get('learner_id')):
                    result.append((entry.entry_id, row))
    return result


def valid_id(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and not any(ord(c) < 32 for c in value)


def number(value, limit=1_000_000):
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError('Invalid phase6 count')
    return value


def measured_seconds(value):
    """Learning time of one card as measured by phase6; None if the book was not practiced lately."""
    if value is None:
        return None
    if type(value) not in (int,float) or not isfinite(value) or not 0 < value <= 86400:
        raise ValueError('Invalid phase6 pace')
    return value


def collection_key(collection_id, owner_id):
    return digest(collection_id, owner_id)


def collection_subject(config, book):
    return text(config.get('subjects', {}).get(collection_key(book['collection_id'], book['owner_id']), ''))[:80]


def parse_day(row, today):
    when = date.fromisoformat(row['date'])
    if when > today:
        raise ValueError('Future phase6 activity')
    values = {k:number(row[k], 86400 if k == 'learning_seconds' else 1_000_000)
              for k in ('due_cards','open_cards','regular_cards','test_cards','new_cards','learning_seconds','target_cards','credited_cards')}
    if values['credited_cards'] > min(values['regular_cards'], values['target_cards']):
        raise ValueError('Invalid credited reviews')
    return when, values


def weekly_result(snapshot, learner, today):
    start = today - timedelta(days=today.weekday()+7)
    end = start + timedelta(days=6)
    week = learner.get('previous_week')
    if (snapshot.get('week_start') != start.isoformat() or snapshot.get('week_end') != end.isoformat()
            or not isinstance(week, dict) or week.get('coverage_complete') is not True):
        return None
    try:
        target = number(week['target_cards'], 100_000_000)
        credited = number(week['credited_cards'], target)
        percent = week['percent']
        if not target or type(percent) not in (int,float) or not isfinite(percent) or percent != round(100*credited/target,1):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    return {'week_start':start.isoformat(), 'week_end':end.isoformat(), 'percent':percent,
            'target_cards':target, 'credited_cards':credited}


def verified_empty_week(snapshot, learner, today):
    """Distinguish a verified zero-target week from missing activity coverage."""
    start=today-timedelta(days=today.weekday()+7)
    week=learner.get('previous_week')
    return (snapshot.get('week_start')==start.isoformat()
            and snapshot.get('week_end')==(start+timedelta(days=6)).isoformat()
            and isinstance(week,dict) and week.get('coverage_complete') is True
            and type(week.get('target_cards')) is int and week['target_cards']==0
            and type(week.get('credited_cards')) is int and week['credited_cards']==0
            and (week.get('percent') is None or (type(week['percent']) in (int,float) and week['percent']==0)))


def verified_week_days(rows, week, empty, today):
    """Accept daily totals only when they reconcile with the verified aggregate.

    Include zero-practice days, which are deliberately not journal entries.
    The validated counts are nonnegative; an omitted zero-count collection/day
    cannot change the denominator when both totals reconcile exactly.
    """
    if not week and not empty:
        return {}
    start = today - timedelta(days=today.weekday()+7)
    days = {(start+timedelta(days=i)).isoformat(): {'target_cards':0,'credited_cards':0}
            for i in range(7)}
    for rows_by_date in rows:
        for when, row in rows_by_date.items():
            totals = days.get(when.isoformat())
            if totals is not None:
                for key in totals:
                    totals[key] += row[key]
    if any(sum(row[key] for row in days.values()) != (week or {}).get(key,0)
           for key in ('target_cards','credited_cards')):
        return {}
    return days


def selected_week(info, today, required):
    """Calculate a subset only from validated per-day target and credit totals."""
    start = today-timedelta(days=today.weekday()+7)
    days = [(start+timedelta(days=i)).isoformat() for i in range(7)]
    if not set(required) <= set(days):
        return None
    if not required:
        return {'week_start':days[0],'week_end':days[-1],
                'target_cards':0,'credited_cards':0,'percent':None}
    if info.get('status')!='available' or info.get('date')!=today.isoformat():
        return None
    week = info.get('weekly')
    if info.get('weekly_empty') is True:
        return {'week_start':days[0],'week_end':days[-1],
                'target_cards':0,'credited_cards':0,'percent':None}
    if (not week or week.get('week_start')!=days[0] or week.get('week_end')!=days[-1]
            or type(week.get('percent')) not in (int,float) or not 0<=week['percent']<=100):
        return None
    if len(required)==7:
        return week
    daily = info.get('weekly_days',{})
    if set(daily)!=set(days):
        return None
    try:
        for row in daily.values():
            number(row['credited_cards'],number(row['target_cards'],100_000_000))
        if any(sum(row[key] for row in daily.values())!=week[key]
               for key in ('target_cards','credited_cards')):
            return None
        target = sum(daily[d]['target_cards'] for d in required)
        credited = sum(daily[d]['credited_cards'] for d in required)
    except (ValueError,TypeError,KeyError):
        return None
    return {'week_start':days[0],'week_end':days[-1],'target_cards':target,
            'credited_cards':credited,'percent':round(100*credited/target,1) if target else None}


def import_snapshot(profile, state, snapshot, today):
    """Validate all selected rows before committing a detached, cumulative import."""
    config = binding(profile)
    if (not config or not isinstance(snapshot,dict) or snapshot.get('date') != today.isoformat()
            or snapshot.get('schema_version') != 1 or snapshot.get('entry_id') != config['entry_id'] or not isinstance(snapshot.get('learners'),list)):
        return None
    matches = [r for r in snapshot['learners'] if isinstance(r,dict) and r.get('learner_id') == config['learner_id']]
    if len(matches) != 1:
        return None
    learner = matches[0]
    journal = data_for(state)
    cutoff = today-timedelta(days=journal.get('retention_days',RETENTION_DAYS))
    updates, recommendations, collections, seen = {}, [], [], set()
    activity_by_book = []
    covered_today = 0
    try:
        books = learner['collections']
        if not isinstance(books,list):
            raise ValueError('Invalid collections')
        for book in books:
            cid, oid = book['collection_id'], book['owner_id']
            if not valid_id(cid) or not valid_id(oid) or (cid,oid) in seen:
                raise ValueError('Invalid collection identity')
            seen.add((cid,oid))
            name = text(book['name'])[:160]
            subject = collection_subject(config,book)
            if not name:
                raise ValueError('Invalid collection name')
            rows = {}
            for raw in book['activity']:
                when, row = parse_day(raw,today)
                if when in rows and row != rows[when]:
                    raise ValueError('Conflicting phase6 day')
                rows[when] = row
            activity_by_book.append(rows)
            for when,row in rows.items():
                if when < cutoff:
                    continue
                key = 'phase6_'+digest(config['learner_id'],cid,oid,when.isoformat())
                old = journal['activities'].get(key)
                practiced = bool(row['learning_seconds'] or row['regular_cards'] or row['test_cards'] or row['new_cards'])
                if not practiced and not old:
                    continue
                # Explicit exam/topic links survive subsequent cumulative updates;
                # a changed subject mapping invalidates an incompatible link.
                same_subject = old and old.get('subject') == (subject or 'Vokabeln')
                linked = same_subject and old.get('exam') and practiced
                updates[key] = {'source':'phase6','status':'completed' if practiced else 'reopened',
                    'exam':old.get('exam') if linked else None, 'scope':old.get('scope') if linked else None,
                    'exam_day':old.get('exam_day') if linked else None,'completed_on':when.isoformat(),
                    'completed_at':None,'phase':3,'method':'retrieval','goal':old.get('goal') if linked else None,
                    'subject':subject or 'Vokabeln','title':name,'minutes':round(row['learning_seconds']/60,2),
                    'actual_minutes':round(row['learning_seconds']/60,2),'estimated_minutes':None,
                    'actual_seconds':row['learning_seconds'],'regular_cards':row['regular_cards'],
                    'test_cards':row['test_cards'],'new_cards':row['new_cards'],
                    'phase6_collection':collection_key(cid,oid),'phase6_learner':config['learner_id'],
                    'target_cards':row['target_cards'],'credited_cards':row['credited_cards'],
                    'mapped_subject':bool(subject)}
            current = rows.get(today)
            if current is not None:
                covered_today += 1
            pace = measured_seconds(book.get('seconds_per_card'))
            collections.append({'title':name,'subject':subject,'seconds_per_card':pace,
                                'learned_today':cards_of(current) if current else 0,
                                'seconds_today':current['learning_seconds'] if current else 0,
                                'last_practiced':last_practice(rows)})
            recommendation = book.get('recommended_today')
            if current is not None and recommendation is not None:
                remaining = min(number(recommendation),current['open_cards'],max(0,current['target_cards']-current['credited_cards']))
                recommendations.append({'collection':collection_key(cid,oid),'title':name,'subject':subject,
                                        'remaining_cards':remaining,'seconds_per_card':pace or START_SECONDS,
                                        'credited_cards':current['credited_cards']})
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return None
    journal['activities'].update(updates)
    previous = current_state(profile,state,today)
    plan = previous.get('plan',[])
    # Only an initial positive recommendation or source recovery may trigger
    # a phase6-only addition after the morning plan. Repeated polls must not.
    initial_pending = (previous.get('initial_plan_pending',False) or
                       (any(r['remaining_cards'] for r in recommendations)
                        and not any(r['remaining_cards'] for r in previous.get('recommendations',[]))))
    # Reconcile the offered subset against cumulative completed reviews, not
    # just the (possibly much larger) number of cards still due in phase6.
    by_book = {r['collection']:r for r in recommendations}
    refreshed, finished = [], previous.get('finished_seconds',0)
    for row in plan:
        book = by_book.get(row['collection'])
        if book:
            credit = book['credited_cards']
            watermark = row.get('credit_watermark',credit)
            # A new pace changes the estimated time of today's plan, never its number of cards.
            cards = min(max(0,row['cards']-max(0,credit-watermark)),book['remaining_cards'])
            if cards:
                refreshed.append({'planned_cards':row['cards'],'planned_seconds':planned_pace(row),**row,'cards':cards,'estimated_seconds':estimate(cards,book['seconds_per_card']),
                                  'credit_watermark':max(credit,watermark)})
            else:
                finished += row.get('planned_cards',row['cards'])*planned_pace(row)
    plan = refreshed
    week = weekly_result(snapshot,learner,today) if books else None
    empty = bool(books) and verified_empty_week(snapshot,learner,today)
    return {'status':'available','date':today.isoformat(),'observed_at':snapshot.get('observed_at'),
            'binding':identity(config),
            'today_coverage_complete':bool(books) and covered_today == len(books),
            'recommendations_complete':bool(books) and len(recommendations) == len(books),
            'weekly':week, 'weekly_empty':empty,
            'weekly_days':verified_week_days(activity_by_book,week,empty,today),
            'recommendations':recommendations,'collections':collections,'plan':plan,'initial_plan_pending':initial_pending,
            'planned':bool(plan) or previous.get('planned',False),
            'spent_before_plan':previous.get('spent_before_plan',0),'finished_seconds':finished}


async def refresh(manager, profile, now):
    config = binding(profile)
    if not config:
        return False
    state = manager.store.child(profile)
    before_effort = {}
    reconcile_effort(before_effort,state,now.date())
    before = deepcopy(state.get('journal'))
    snapshot = await read_snapshot(manager.hass,config['entry_id'])
    result = import_snapshot(profile,state,snapshot,now.date())
    if result is None:
        result = {'status':'unavailable','binding':identity(config), 'date':now.date().isoformat(), 'weekly':None,'recommendations':[],'plan':[]}
    if result != state.get('phase6') or before != state.get('journal'):
        state['phase6'] = result
        await manager.store.save()
    after_effort = {}
    reconcile_effort(after_effort,state,now.date())
    return before_effort != after_effort


def reconcile_effort(spent_sessions, state, today):
    """Count one aggregated phase6 daily duration, not one session per book/read."""
    seconds = sum(r.get('actual_seconds',0) for r in state.get('journal',{}).get('activities',{}).values()
                  if r.get('source') == 'phase6' and r.get('status') == 'completed' and r.get('completed_on') == today.isoformat())
    spent_sessions.pop('phase6_daily',None)
    if seconds:
        spent_sessions['phase6_daily'] = ceil(seconds/60)


def cards_of(row):
    """All reviewed cards of one day."""
    return sum(row[k] for k in ('regular_cards','test_cards','new_cards'))


def last_practice(rows):
    days = [when for when,row in rows.items() if cards_of(row)]
    return max(days).isoformat() if days else None


def estimate(cards, seconds):
    return ceil(cards*seconds)


def planned_minutes(rows):
    """Round the aggregate estimate up once for shared daily budget accounting."""
    return ceil(sum(r['estimated_seconds'] for r in rows)/60)


def planned_pace(row):
    """Seconds per card with which a row of today's plan was made."""
    return row.get('planned_seconds') or row['estimated_seconds']/row['cards']


def remaining_seconds(budget_seconds,spent_minutes,info):
    """Time left for today's plan, counted with the pace with which it was made.

    Somebody who is slower than expected today keeps the cards of the plan: only the
    time that was planned for the finished ones counts, not the time they really took.
    """
    since_plan = max(0,spent_minutes-info.get('spent_before_plan',0))*60
    finished = info.get('finished_seconds',0)+sum(
        max(0,r.get('planned_cards',r['cards'])-r['cards'])*planned_pace(r) for r in info.get('plan',[]))
    return max(0,budget_seconds+since_plan-finished)


def plan_remaining(profile,state,today,minutes,slots,session_cap,allow_new,*,spent=0,commit=True):
    """Offer bounded daily reviews; a provisional reservation never changes state.

    "spent" are the minutes that today's vocabulary has already taken.
    """
    info = current_state(profile,state,today)
    if info.get('status') != 'available':
        return []
    previous = {r['collection']:r for r in info.get('plan',[])}
    budget_seconds = max(0,min(minutes,session_cap))*60 if slots else 0
    if slots and not allow_new:
        budget_seconds = remaining_seconds(budget_seconds,spent,info)
    rows = []
    for row in info.get('recommendations',[]):
        count = row['remaining_cards']
        prior = previous.get(row['collection'],{})
        if not allow_new:
            # Feedback may reduce work, but never create replacement work.
            count = min(count,prior.get('cards',0))
        # Feedback works with the pace of the plan, a new plan with the latest one.
        keeps = bool(prior) and not allow_new
        pace = planned_pace(prior) if keeps else row['seconds_per_card']
        cards = min(count,int(budget_seconds/pace+ROUNDING))
        if cards:
            budget_seconds -= cards*pace
            rows.append({'collection':row['collection'],'title':row['title'],'subject':row['subject'],
                         'cards':cards,'estimated_seconds':estimate(cards,row['seconds_per_card']),
                         'planned_cards':prior.get('planned_cards',prior['cards']) if keeps else cards,'planned_seconds':pace,
                         'credit_watermark':max(row.get('credited_cards',0),prior.get('credit_watermark',0))})
    if commit:
        info['plan'] = rows
        info['initial_plan_pending'] = False
        if allow_new:
            info.update(planned=True,spent_before_plan=spent,finished_seconds=0)
    return rows


def planned_lines(profile,state,today):
    info = current_state(profile,state,today)
    if info.get('status') != 'available':
        return []
    return [f"phase6: {r['title']} – {r['cards']} Vokabeln wiederholen" for r in info.get('plan',[]) if r['cards']]


def vocabulary(profile,state,today):
    """Vocabulary that is still open today, per collection; None without phase6.

    Open is what the plan assigns. It never exceeds the recommendation of phase6, the daily
    limit of the collection or the learning time of the day. Until there is a plan, nothing is assigned.
    """
    if not binding(profile):
        return None
    info = current_state(profile,state,today)
    if info.get('status') != 'available':
        return {'vocabulary_complete':False}
    spent = state.get('spent_sessions',{}) if state.get('spent_day') == today.isoformat() else {}
    assigned = {r['collection']:r for r in info.get('plan',[]) if r['cards']}
    rows = []
    for row in assigned.values():
        needed = ceil(row['estimated_seconds']/60)
        rows.append({'title':row['title'],'subject':row['subject'],'open':row['cards'],'open_minutes':needed,
                     'cards':row['cards'],'minutes':needed})
    minutes = planned_minutes(assigned.values())
    return {'vocabulary':rows,'vocabulary_complete':bool(info.get('recommendations_complete')),
            'vocabulary_planned':bool(info.get('planned') or assigned),
            'vocabulary_recommended':sum(r['remaining_cards'] for r in info.get('recommendations',[])),
            'vocabulary_books':deepcopy(info.get('collections',[])),
            'vocabulary_as_of':info.get('observed_at'),
            'vocabulary_open_minutes':minutes,
            'vocabulary_minutes':minutes,
            'vocabulary_completed_minutes':spent.get('phase6_daily',0)}


def link_activity(journal,activity_id,exam_id,topic):
    """Require explicit subject-compatible exam and topic confirmation by a parent."""
    row = journal['activities'][activity_id]
    if row.get('source') != 'phase6' or row.get('status') != 'completed':
        raise ValueError('Not a phase6 activity')
    if not exam_id:
        row.update(exam=None,scope=None,exam_day=None,goal=None)
        return
    exam = journal['exams'][exam_id]
    if (not row.get('mapped_subject') or subject_key(row['subject']) != subject_key(exam['subject'])
            or row['completed_on'] >= exam['exam_date'] or (topic and topic not in exam['topics'])
            or (exam['topics'] and not topic)):
        raise ValueError('Incompatible exam or topic')
    row.update(exam=exam['exam_key'],scope=exam['scope'],exam_day=exam['exam_date'],goal=topic or None)
