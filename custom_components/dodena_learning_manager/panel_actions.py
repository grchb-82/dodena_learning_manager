"""Role-checked sidebar operations for the v0.2 workflow."""
from copy import deepcopy
from math import isfinite

from .fulfillment import (options, validated_options, data_for, parent_review, check_result, weekly,
                          source_key)
from .grade_reporting import act as grade_action, synchronize
from .study_timer import act as timer_action
from .providers.homework_copy import marker_lines
from .providers.screen_time import DAYS, valid_config, shared_targets, number_target, adjusted
from .planning.pedagogy import SCHOOL_TYPES, LEVELS, REST_DAYS, STRATEGIES, parse_levels
from .notifications import validated as validated_notifications
from .providers.signal import (validated_child, validated_parents, validate_unique,
                               child_signal_target, parent_signal_targets)

LEARNER_ACTIONS=('complete_task','timer_start','timer_pause','timer_resume','timer_finish','timer_discard',
                 'complete_homework','report_grade')
PARENT_ACTIONS=('grade_waiting','grade_returned','grade_excluded','confirm_grade','parent_review','check_result',
                'approve_week','save_settings','save_screen','save_notifications',
                'save_signal','save_signal_parents','test_signal')
ACTIONS=LEARNER_ACTIONS+PARENT_ACTIONS


def require_fields(data, allowed, required=()):
    if not isinstance(data,dict) or set(data)-set(allowed) or not set(required)<=set(data):
        raise ValueError('Invalid request')


def identifier(value):
    if not isinstance(value,str) or not 1<=len(value)<=180:
        raise ValueError('Invalid id')
    return value


async def complete_homework(manager,profile,state,key,today):
    """Mark the uniquely verified personal copy only; never modify a school source."""
    row=state['fulfillment']['rows'][key]
    if row['category']!='homework' or row['source']!=source_key(profile) or not row.get('copy_uid') or profile['todo']==profile.get('homework'):
        raise ValueError('No verified personal copy')
    markers=set(row['markers'])
    items=await manager.api.todos(profile['todo'],True)
    matches=[i for i in items if marker_lines(i)&markers]
    if (len(matches)!=1 or matches[0]['uid']!=row['copy_uid'] or not marker_lines(matches[0])<=markers
            or any(i['summary']==row['copy_uid'] and i['uid']!=row['copy_uid'] for i in items)):
        raise ValueError('Ambiguous personal copy')
    if matches[0]['status']=='completed':
        from .fulfillment import _observe
        _observe(row,today,True)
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
    from .fulfillment import _observe
    _observe(row,today,True)
    # Force next source read; no credit until observed against source ledger.
    state['fulfillment'].pop('last_poll',None)
    await manager.store.save()


def update_config(manager,profile,changes=None,notifications=None,signal_parents=None):
    updated=deepcopy(manager.config)
    if changes is not None:
        match=next(p for p in updated['children'] if p['id']==profile['id'])
        match.update(changes)
    if notifications is not None:
        updated['notifications']=notifications
    if signal_parents is not None:
        updated['signal_parents']=signal_parents
    if (changes is not None and 'signal' in changes) or signal_parents is not None:
        validate_unique(updated)
    manager.hass.config_entries.async_update_entry(manager.entry,options=updated)
    manager.config=updated


def save_settings(manager,profile,data):
    require_fields(data,('advanced','school_type','education_level','grade_year','budget_override','rest_day','budget_strategy','subject_levels_text'),('advanced',))
    result={'advanced':validated_options(data['advanced'])}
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
    update_config(manager,profile,result)


def save_screen(manager,profile,data):
    require_fields(data,('enabled','targets','bases','minimum','maximum','confirm_minutes'),('enabled',))
    if type(data['enabled']) is not bool:
        raise ValueError('Invalid switch')
    if not data['enabled']:
        update_config(manager,profile,{'screen_time':{**profile.get('screen_time',{}),'enabled':False}})
        return
    config={k:v for k,v in data.items() if k!='confirm_minutes'}
    candidate={**profile,'screen_time':config}
    if (data.get('confirm_minutes') is not True or not valid_config(config)
            or (options(profile)['mode']!='combined' and not profile.get('phase6'))
            or shared_targets(manager.config['children'],candidate)):
        raise ValueError('Invalid Family Link configuration')
    if any(not all(number_target(manager.hass.states.get(config['targets'][d]),adjusted(config['bases'][d],percent,config.get('minimum',0),config.get('maximum',1440)))
                   for percent in (0,100)) for d in DAYS):
        raise ValueError('Invalid Family Link target')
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

async def execute(manager,profile,user,action,data,now):
    if action not in ACTIONS or (not user.is_admin and action not in LEARNER_ACTIONS):
        raise PermissionError('Parent only')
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
        require_fields(data,('mode','phones'),('mode','phones'))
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
            require_fields(data,('id','grade'),('id',))
            synchronize(profile,state,now.date())
            grade_action(profile,state,identifier(data['id']),action,data.get('grade'),now.date(),user.is_admin)
        elif action=='parent_review':
            require_fields(data,('id','result','reason'),('id','result','reason'))
            parent_review(data_for(state,now.date()),identifier(data['id']),data['result'],data['reason'],now.date())
        elif action=='check_result':
            require_fields(data,('id','result','mastery','reason'),('id','result','mastery','reason'))
            check_result(state,identifier(data['id']),data['result'],data['mastery'],data['reason'],now.date())
        elif action=='approve_week':
            require_fields(data,('token','percent','reason'),('token',))
            result=weekly(profile,state,now.date())
            if (options(profile)['mode']!='combined' or not valid_config(profile.get('screen_time',{}))
                    or not result['complete'] or result['token']!=data['token'] or now.weekday()!=0):
                raise ValueError('Weekly report is not ready or changed')
            receipt=state.get('screen_time',{})
            if receipt.get('week_start')==result['week_start'] and receipt.get('days'):
                raise ValueError('Week already applied')
            percent=data.get('percent',result['percent'])
            if type(percent) not in (int,float) or not isfinite(percent) or not 0<=percent<=100:
                raise ValueError('Invalid percent')
            reason=data.get('reason','')
            if not isinstance(reason,str) or len(reason)>240 or (percent!=result['percent'] and not reason.strip()):
                raise ValueError('Override requires reason')
            data_for(state,now.date())['approval']={'token':result['token'],'percent':percent,
                                                    'reason':reason.strip(),'date':now.date().isoformat()}
        else:
            raise ValueError('Invalid action')
        await manager.store.save()
    except Exception:
        state.clear()
        state.update(original)
        raise
    return {}
