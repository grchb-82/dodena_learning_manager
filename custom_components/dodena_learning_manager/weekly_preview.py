"""Read-only, seven-day planning outlook without reservations or remote writes."""
from datetime import timedelta
from copy import deepcopy
from .planning.pedagogy import day_plan, home_fraction, level_for
from .planning.daily import active_exams
from .planning.preparation import context_for
from .journal.core import records_for
from .journal.planning import assess
from .providers.homework import HomeworkPolicy
from .providers.phase6 import current_state
from .fulfillment import source_key


def build_preview(profile,state,today,tz,lessons,exams):
    rows=[]
    scope=source_key(profile)
    obligations=state.get('fulfillment',{}).get('rows',{}).values()
    evidence=deepcopy(state)
    policy=HomeworkPolicy.from_profile(profile)
    for i in range(7):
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
        if not plan.rest:
            for exam,_ in active:
                if len(preparation)>=plan.task_cap or room<5:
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
             'homework':homework,'preparation':preparation,'rest':plan.rest}
        if i==0:
            info=current_state(profile,state,today)
            if info.get('status')=='available':
                row['phase6_cards']=sum(r['cards'] for r in info.get('plan',[]))
        rows.append(row)
    return {'date':today.isoformat(),'status':'available','days':rows}
