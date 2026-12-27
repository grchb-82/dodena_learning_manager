"""Read-only, seven-day planning outlook without reservations or remote writes."""
from datetime import timedelta
from copy import deepcopy
from .planning.pedagogy import day_plan, home_fraction, level_for, SCHOOL_TIME_POLICY
from .planning.daily import active_exams
from .planning.preparation import context_for
from .journal.core import records_for
from .journal.planning import assess
from .providers.homework import HomeworkPolicy
from .providers.phase6 import current_state, planned_minutes
from .fulfillment import source_key


def build_preview(profile,state,today,tz,lessons,exams,*,days=7):
    rows=[]
    scope=source_key(profile)
    obligations=state.get('fulfillment',{}).get('rows',{}).values()
    evidence=deepcopy(state)
    policy=HomeworkPolicy.from_profile(profile)
    for i in range(days):
        when=today+timedelta(days=i)
        iso=when.isoformat()
        active=active_exams(exams,when)
        plan=day_plan(profile,when,lessons,tz,active,state)
        homework=[{'title':r['title'],'minutes':r['minutes']} for r in obligations
                  if r['source']==scope and r['category']=='homework' and r['due']==iso
                  and r['status'] in ('open','late')]
        charged=(sum(r['minutes'] for r in homework)*home_fraction(profile)+99)//100 if policy.deduct else 0
        room=max(0,plan.guide-charged)
        preparation=[]
        info=current_state(profile,state,today) if i==0 else {}
        reviews=info.get('plan',[]) if info.get('status')=='available' and not plan.rest else []
        room=max(0,room-planned_minutes(reviews))
        exam_slots=max(0,plan.task_cap-int(bool(reviews)))
        if not plan.rest:
            for exam,_ in active:
                if len(preparation)>=exam_slots or room<5:
                    break
                context=context_for(exam,level_for(profile,exam))
                assigned=[r for r in records_for(state,context) if r.get('due')==iso and not r.get('completed_on') and not r.get('dismissed')]
                if assigned:
                    minutes=min(room,sum(r['minutes'] for r in assigned))
                else:
                    _,_,decision,_=assess(profile,evidence,context,when,plan.band,plan.session_cap)
                    minutes=min(room,decision.minutes)
                if minutes>=5:
                    preparation.append({'subject':exam.study_subject,'minutes':minutes})
                    room-=minutes
        row={'date':iso,'budget':plan.guide,'school_minutes':plan.school_minutes,
             'homework':homework,'preparation':preparation,'rest':plan.rest,
             'timetable_fallback':plan.timetable_fallback}
        if info.get('status')=='available':
            row['phase6_cards']=sum(r['cards'] for r in reviews)
            row['phase6_minutes']=planned_minutes(reviews)
        rows.append(row)
    return {'date':today.isoformat(),'status':'available','days':rows,'school_time_policy':SCHOOL_TIME_POLICY}
