"""Role-checked sidebar operations for the v0.2 workflow."""
from copy import deepcopy

from .fulfillment import (validated_options, data_for, finish_homework, parent_review, check_result,
                          source_key, validated_review, options, required_days)
from .grade_reporting import act as grade_action, synchronize
from .access import can_manage, learner_profiles
from .grades.scales import normalized_school, validated_policy
from .study_timer import act as timer_action
from .providers.homework_copy import marker_lines
from .providers.screen_time import configured_screen, apply_week, transfer_result, weekly_receipt
from .providers.phase6 import binding, refresh as refresh_phase6
from .providers.subjects import parse_subjects
from .planning.pedagogy import SCHOOL_TYPES, LEVELS, REST_DAYS, STRATEGIES, parse_levels
from .notifications import validated as validated_notifications
from .providers.signal import (validated_child, validated_parents, validate_unique,
                               child_signal_target, parent_signal_targets)

LEARNER_ACTIONS=('complete_task','timer_start','timer_pause','timer_resume','timer_finish','timer_discard',
                 'complete_homework','report_grade')
PARENT_ACTIONS=('grade_waiting','grade_returned','grade_excluded','confirm_grade','parent_review','check_result',
                'save_settings','save_screen','save_notifications',
                'save_signal','save_signal_parents','test_signal','recalculate_week',
                'assign_grading_school','save_grading_policy')
# Entity destinations and notification routing remain system configuration.
ADMIN_ACTIONS=('save_screen','save_signal','save_signal_parents','test_signal')
ACTIONS=LEARNER_ACTIONS+PARENT_ACTIONS


def require_fields(data, allowed, required=()):
    if not isinstance(data,dict) or set(data)-set(allowed) or not set(required)<=set(data):
        raise ValueError('Invalid request')


def identifier(value):
    if not isinstance(value,str) or not 1<=len(value)<=180:
        raise ValueError('Invalid id')
    return value


async def complete_homework(manager,profile,state,key,today):
    """Check off the uniquely verified personal copy, or only here if there is none; never modify a school source."""
    row=state['fulfillment']['rows'][key]
    if row['category']!='homework' or row['source']!=source_key(profile):
        raise ValueError('No homework of this profile')
    if not row.get('copy_uid') or profile['todo']==profile.get('homework'):
        row['marked_done']=today.isoformat()
        finish_homework(row,today,row['marked_done'])
        await manager.store.save()
        return
    markers=set(row['markers'])
    items=await manager.api.todos(profile['todo'],True)
    matches=[i for i in items if marker_lines(i)&markers]
    if (len(matches)!=1 or matches[0]['uid']!=row['copy_uid'] or not marker_lines(matches[0])<=markers
            or any(i['summary']==row['copy_uid'] and i['uid']!=row['copy_uid'] for i in items)):
        raise ValueError('Ambiguous personal copy')
    if matches[0]['status']=='completed':
        row['marked_done']=row.get('marked_done') or today.isoformat()
        finish_homework(row,today)
        await manager.store.save()
        return
    # Persist a one-shot intent; repeated requests will only read back.
    attempts=state.setdefault('homework_complete_attempts',{})
    if key in attempts:
        raise ValueError('Prior write unconfirmed')
    attempts[key]=True
    try:
        await manager.store.save()
    except Exception:
        attempts.pop(key,None)
        raise
    await manager.api.change(profile['todo'],row['copy_uid'],{'status':'completed'})
    fresh=await manager.api.todos(profile['todo'],True)
    matched=[i for i in fresh if marker_lines(i)&markers]
    if (len(matched)!=1 or matched[0]['uid']!=row['copy_uid'] or not marker_lines(matched[0])<=markers
            or matched[0]['status']!='completed'):
        raise ValueError('Unconfirmed completion')
    attempts.pop(key,None)
    row['marked_done']=today.isoformat()
    finish_homework(row,today,row['marked_done'])
    # Force next source read; no credit until observed against source ledger.
    state['fulfillment'].pop('last_poll',None)
    await manager.store.save()


def update_config(manager,profile,changes=None,notifications=None,signal_parents=None,grading_schools=None):
    updated=deepcopy(manager.config)
    if changes is not None:
        match=next(p for p in updated['children'] if p['id']==profile['id'])
        match.update(changes)
    if notifications is not None:
        updated['notifications']=notifications
    if signal_parents is not None:
        updated['signal_parents']=signal_parents
    if grading_schools is not None:
        updated['grading_schools']=grading_schools
    if (changes is not None and 'signal' in changes) or signal_parents is not None:
        validate_unique(updated)
    manager.hass.config_entries.async_update_entry(manager.entry,options=updated)
    manager.config=updated


def save_settings(manager,profile,data):
    require_fields(data,('advanced','school_type','education_level','grade_year','budget_override','rest_day','budget_strategy','subject_levels_text','untaken_subjects','grade_planning'),('advanced',))
    result={'advanced':validated_options(data['advanced'])}
    if 'grade_planning' in data:
        if type(data['grade_planning']) is not bool:
            raise ValueError('Invalid grade planning setting')
        result['grade_planning']=data['grade_planning']
    choices={'school_type':SCHOOL_TYPES,'education_level':LEVELS,'rest_day':REST_DAYS,'budget_strategy':STRATEGIES}
    for key,allowed in choices.items():
        if key in data:
            if data[key] not in allowed:
                raise ValueError('Invalid school settings')
            result[key]=data[key]
    for key,high in [('grade_year',13),('budget_override',180)]:
        if key in data:
            if type(data[key]) is not int or not 0<=data[key]<=high:
                raise ValueError('Invalid budget setting')
            result[key]=data[key]
    if 'subject_levels_text' in data:
        raw=data['subject_levels_text']
        if not isinstance(raw,str) or len(raw)>2000:
            raise ValueError('Invalid subject levels')
        result.update(subject_levels=parse_levels(raw),subject_levels_text=raw)
    if 'untaken_subjects' in data:
        result['untaken_subjects']=parse_subjects(data['untaken_subjects'])
    update_config(manager,profile,result)


def save_screen(manager,profile,data):
    require_fields(data,('enabled','targets','bases','minimum','maximum','confirm_minutes'),('enabled',))
    config = configured_screen(profile,data,manager.config['children'],manager.hass.states)
    update_config(manager,profile,{'screen_time':config})



async def test_signal(manager,profile,data,now):
    require_fields(data,('recipient',),('recipient',))
    if data['recipient']=='child':
        targets=[t] if (t:=child_signal_target(manager.config,profile)) else []
    elif data['recipient']=='parents':
        targets=parent_signal_targets(manager.config)
    else:
        raise ValueError('Invalid test recipient')
    if not targets:
        raise ValueError('Save and enable explicit Signal recipients first')
    # One explicit administrative test per recipient per minute, no school data.
    accepted=0
    scope='signal_test:'+now.strftime('%H:%M')
    for target in targets:
        accepted+=bool(await manager.send_once(now.date().isoformat(),scope,target,
                       'DODENA MATHEMARCH','Dies ist eine Signal-Testnachricht.',now=now))
    if accepted!=len(targets):
        raise ValueError('Signal service did not confirm every test message')
    return {'accepted':accepted}

async def recalculate_week(manager,profile,data,now):
    """Save this week's explicit exclusions and refresh the calculation sources."""
    require_fields(data,('week_start','excluded_days'),('week_start','excluded_days'))
    review=validated_review(data['week_start'],data['excluded_days'],now.date())
    review['updated_at']=now.isoformat()
    state=manager.store.child(profile)
    previous=state.get('weekly_review')
    state['weekly_review']=review
    try:
        await manager.store.save()
    except Exception:
        if previous is None:
            state.pop('weekly_review',None)
        else:
            state['weekly_review']=previous
        raise
    cfg=options(profile)
    try:
        if cfg['mode']=='combined':
            await manager.refresh_obligations(profile,now,force=True)
        if binding(profile) and required_days(profile,state,now.date()) and (
                cfg['mode']=='phase6' or cfg['weights']['phase6']):
            await refresh_phase6(manager,profile,now)
    except Exception:
        return transfer_result('blocked',weekly_receipt(state,now.date()),
                               ['Aktuelle Quelldaten konnten nicht vollständig gelesen werden.'])
    return await apply_week(manager,profile,now,manual=True)


def assign_grading_school(manager,profile,data):
    require_fields(data,('school',),('school',))
    name=normalized_school(data['school'])
    schools=deepcopy(manager.config.get('grading_schools',{}))
    if name:
        key=name.casefold()
        if key not in schools:
            if len(schools)>=100:
                raise ValueError('Too many schools')
            schools[key]=validated_policy({'scale':'points' if profile.get('school_type')=='community' else 'grade'})
        name=next((p['grading_school'] for p in manager.config['children']
                   if p.get('grading_school','').casefold()==key),name)
    update_config(manager,profile,{'grading_school':name},grading_schools=schools)


def save_grading_policy(manager,profile,data):
    require_fields(data,('school','policy'),('school','policy'))
    name=normalized_school(data['school'])
    if not name or name.casefold()!=profile.get('grading_school','').casefold():
        raise ValueError('Assign the school first')
    schools=deepcopy(manager.config.get('grading_schools',{}))
    if name.casefold() not in schools:
        raise ValueError('Unknown school')
    schools[name.casefold()]=validated_policy(data['policy'])
    update_config(manager,profile,grading_schools=schools)


async def execute(manager,profile,user,action,data,now):
    manages=can_manage(manager,user)
    if (action not in ACTIONS or (action in ADMIN_ACTIONS and not getattr(user,'is_admin',False))
            or (not manages and (action not in LEARNER_ACTIONS or not getattr(user,'is_active',False)
                                or not any(p['id']==profile['id'] for p in learner_profiles(manager,user.id))))):
        raise PermissionError('Parent only')
    if action=='assign_grading_school':
        assign_grading_school(manager,profile,data)
        return {}
    if action=='save_grading_policy':
        save_grading_policy(manager,profile,data)
        return {}
    if action=='recalculate_week':
        return await recalculate_week(manager,profile,data,now)
    if action=='save_settings':
        save_settings(manager,profile,data)
        return {}
    if action=='save_screen':
        save_screen(manager,profile,data)
        return {}
    if action=='save_notifications':
        require_fields(data,('notifications',),('notifications',))
        update_config(manager,profile,notifications=validated_notifications(data['notifications']))
        return {}
    if action=='save_signal':
        require_fields(data,('mode','phone'),('mode','phone'))
        config=validated_child(data)
        if config['mode']=='both' and (not profile.get('notify') or profile['notify']=='notify.signal'):
            raise ValueError('Configure the app recipient first')
        update_config(manager,profile,{'signal':config})
        return {}
    if action=='save_signal_parents':
        require_fields(data,('mode','phones','people','leading'),('mode','phones'))
        config=validated_parents(data)
        if config['mode']=='both' and not any(target and target != 'notify.signal'
                                              for target in manager.config.get('parents', [])):
            raise ValueError('Configure app parent recipients first')
        update_config(manager,profile,signal_parents=config)
        return {}
    if action=='test_signal':
        return await test_signal(manager,profile,data,now)
    state=manager.store.child(profile)
    if action in ('complete_task','timer_start','timer_pause','timer_resume','timer_finish','timer_discard'):
        require_fields(data,('record',),() if action=='timer_discard' else ('record',))
        await timer_action(manager,profile,action,identifier(data.get('record','discard')),now)
        return {}
    if action=='complete_homework':
        require_fields(data,('id',),('id',))
        await complete_homework(manager,profile,state,identifier(data['id']),now.date())
        return {}
    # Local decisions are transactional; no network writes occur in this branch.
    original=deepcopy(state)
    try:
        if action in ('report_grade','grade_waiting','grade_returned','grade_excluded','confirm_grade'):
            require_fields(data,('id','grade','scale'),('id',))
            synchronize(profile,state,now.date())
            grade_action(profile,state,identifier(data['id']),action,data.get('grade'),now.date(),manages,
                         config=manager.config,scale=data.get('scale','grade'))
        elif action=='parent_review':
            require_fields(data,('id','result','reason'),('id','result','reason'))
            parent_review(data_for(state,now.date()),identifier(data['id']),data['result'],data['reason'],now.date())
        elif action=='check_result':
            require_fields(data,('id','result','mastery','reason'),('id','result','mastery','reason'))
            check_result(state,identifier(data['id']),data['result'],data['mastery'],data['reason'],now.date(),
                         reviewer={'id':user.id,'name':str(getattr(user,'name','') or user.id)[:100]},
                         resolved_at=now.isoformat())
        else:
            raise ValueError('Invalid action')
        await manager.store.save()
    except Exception:
        state.clear()
        state.update(original)
        raise
    return {}
