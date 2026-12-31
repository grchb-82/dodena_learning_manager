"""Authenticated Home Assistant sidebar API and registration for MATHEMARCH."""
from copy import deepcopy
from datetime import date, timedelta
import re
from pathlib import Path
import logging
import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.util import dt as dt_util
from .const import DOMAIN, VERSION
from .access import learner_profiles, can_manage
from .journal.actions import execute, query, SCHEMAS
from .journal.core import totals, snapshot
from .providers.subjects import subjects_text
from .providers.phase6 import link_activity, binding as phase6_binding, current_state as phase6_state, planned_minutes as phase6_minutes
from .providers.screen_time import (DAYS, valid_config, adjusted, confirmed_minutes,
                                     weekly_receipt, transfer_blockers)
from .fulfillment import options, weekly, source_key, phase6_week, previous_days, review_for, required_days, completed_checks
from .planning.pedagogy import SCHOOL_TIME_POLICY
from .panel_actions import ACTIONS, LEARNER_ACTIONS, ADMIN_ACTIONS, execute as workflow_action
from .grades.actions import SCHEMAS as GRADE_SCHEMAS, execute as book_action
from .grades.book import new_book, summary as grade_summary, period
from .grades.scales import school_policy, effective_rule
from .notifications import settings as notification_settings
from .providers.signal import child_settings, parent_settings

_LOGGER = logging.getLogger(__name__)
KEY = DOMAIN+'_panel'
PATH = 'dodena_mathemarch'
ASSET = '/dodena_mathemarch_panel.js'


def authorized_profiles(manager,user):
    if not user or not getattr(user,'is_active',False):
        return []
    if can_manage(manager,user):
        return manager.config['children']
    return learner_profiles(manager,user.id)


def selected_profile(manager,user,child_id):
    profiles = authorized_profiles(manager,user)
    return next((p for p in profiles if p['id']==child_id),None)


def daily_series(journal,today):
    days = {(today-timedelta(days=i)).isoformat():0 for i in range(27,-1,-1)}
    for row in journal.get('activities',{}).values():
        if row.get('status')=='completed' and row.get('completed_on') in days:
            days[row['completed_on']] += row.get('minutes',0)
    return [{'date':d,'minutes':round(m,2)} for d,m in days.items()]


def grade_view(state,today,msg):
    book={**new_book(),**state.get('grade_book',{})}
    current=period(today)[0]
    years=sorted({current}|{period(date.fromisoformat(r['date']))[0] for r in book['grades'].values()},reverse=True)
    year=msg.get('school_year') or current
    if not isinstance(year,str) or not re.fullmatch(r'\d{4}/\d{4}',year) or int(year[:4])+1!=int(year[5:]):
        raise ValueError('Invalid school year')
    rows=[{'id':k,**r} for k,r in book['grades'].items() if period(date.fromisoformat(r['date']))[0]==year]
    rows.sort(key=lambda r:(r['date'],r['id']),reverse=True)
    offset=msg.get('grade_offset',0)
    return {**grade_summary(book,today,year),'years':years,'entries':rows[offset:offset+100],
            'offset':offset,'count':len(rows),'weights':book['weights']}


def build_snapshot(manager,user,msg,today):
    profiles = authorized_profiles(manager,user)
    manages=can_manage(manager,user)
    admin=bool(user and getattr(user,'is_admin',False) and getattr(user,'is_active',False))
    if not profiles:
        raise PermissionError('No assigned profile')
    requested = msg.get('child_id')
    profile = selected_profile(manager,user,requested) if requested else profiles[0]
    if profile is None:
        raise PermissionError('No assigned profile')
    state = manager.store.data['children'].get(profile['id'],{})
    journal = state.get('journal',{'activities':{},'exams':{}})
    details = {'limit':50,'offset':msg.get('offset',0)}
    if msg.get('exam_id'):
        details['exam_id'] = msg['exam_id']
    subject = msg.get('subject','')
    if not isinstance(subject,str) or len(subject)>80:
        raise ValueError('Invalid subject')
    subjects = sorted({r['subject'] for r in journal['activities'].values() if r.get('subject')})
    filtered = {**journal,'activities':{k:r for k,r in journal['activities'].items() if r.get('subject')==subject}} if subject else journal
    result = query(state,filtered,details,today)
    result['subjects'] = subjects
    result['daily'] = daily_series(journal,today)
    result['exam_index'] = [{'id':k,'subject':r['subject'],'date':r['exam_date'],'title':r.get('title',r['subject'])}
                            for k,r in sorted(journal['exams'].items(),key=lambda x:x[1]['exam_date'],reverse=True)[:200]]
    diagnostic = state.get('diagnostics',{})
    iso = today.isoformat()
    plan = diagnostic.get('result',{}) if diagnostic.get('started','')[:10] == iso else {}
    tasks = [{'record':k,'title':r['title'],'due':r['due'],'minutes':r['minutes'],'subject':r.get('subject')}
             for k,r in state.get('records',{}).items() if r.get('target')==profile['todo'] and r.get('uid')
             and not r.get('completed_on') and not r.get('dismissed') and not r.get('pending_update')
             and r.get('exam_day','')>iso and r.get('due','')<=iso]
    phase6 = phase6_state(profile,state,today)
    cached_preview = state.get('preview',{})
    preview = deepcopy(cached_preview) if (cached_preview.get('date')==iso and
                                           cached_preview.get('school_time_policy')==SCHOOL_TIME_POLICY) else {}
    if preview.get('days') and preview['days'][0].get('date')==iso:
        row=preview['days'][0]
        if phase6.get('status')=='available':
            reviews=phase6.get('plan',[])
            row.update(phase6_cards=sum(r['cards'] for r in reviews),phase6_minutes=phase6_minutes(reviews))
        else:
            row.pop('phase6_cards',None)
            row.pop('phase6_minutes',None)
    screen = profile.get('screen_time',{})
    composite=weekly(profile,state,today)
    cfg=options(profile)
    combined=cfg['mode']=='combined'
    weekly_data=composite if combined else phase6_week(profile,state,today)
    receipt = weekly_receipt(state,today)
    safe_receipt = {}
    if receipt:
        safe_receipt = {'week_start':receipt['week_start'],'percent':receipt.get('percent'),
                        'mode':receipt.get('mode'),'recorded_at':receipt.get('recorded_at'),
                        'manual':bool(receipt.get('manual')), 'excluded_days':receipt.get('excluded_days',[]),
                        'days':{d:{'minutes':r['minutes'],'status':r['status']} for d,r in receipt.get('days',{}).items()}}
    screen_info = {'enabled':valid_config(screen),'weekly':weekly_data,'receipt':safe_receipt,'mode':cfg['mode'],
                   'blockers':(composite['blockers'] if combined else [])+
                              transfer_blockers(manager,profile,weekly_data,receipt)}
    review=review_for(state,today)
    days=previous_days(today)
    if manages:
        screen_info['review']={'week_start':days[0], 'days':days,
                               'excluded_days':review.get('excluded_days',[]),
                               'manual':bool(review)}
    screen_info['excluded_days']=[d for d in days if d not in required_days(profile,state,today)] if combined or review else []
    if review and not combined and weekly_data is None:
        screen_info['blockers'].append('phase6: Tageswerte fehlen oder stimmen nicht mit der Wochenquote überein.')
    if review and not receipt.get('days'):
        screen_info['blockers'].append('Manuelle Vorwochenauswahl gespeichert. Für eine Übertragung erneut den Button verwenden.')
    if (valid_config(screen) and not review and today.weekday()!=0 and not receipt.get('days')
            and weekly_data and weekly_data.get('percent') is not None):
        screen_info['blockers'].append('Montagsfenster für diese Vorwoche bereits beendet. Keine nachträgliche automatische Übertragung.')
    if valid_config(screen) and weekly_data and weekly_data.get('percent') is not None:
        screen_info['days'] = [{'day':d,'base':screen['bases'][d],
                                'minutes':adjusted(screen['bases'][d],weekly_data['percent'],screen.get('minimum',0),screen.get('maximum',1440))} for d in DAYS]
    # Only the selected profile's data; internal markers, source IDs, target
    # entity IDs and other children never enter a learner response.
    data=state.get('fulfillment',{})
    rows=[{'id':k,**{f:r.get(f) for f in ('category','title','due','status','minutes','review','undated','exclusion','completed_on')},
           'can_complete':r['category']=='homework' and not r.get('completed_on') and r['status'] in ('open','late','unknown')}
          for k,r in data.get('rows',{}).items() if r['source']==source_key(profile)]
    rows.sort(key=lambda r:r['due'],reverse=True)
    policy=school_policy(manager.config,profile)
    grades=[{'id':k,**{f:r.get(f) for f in ('subject','exam_date','status','due','grade','assessment')},
             'scale':effective_rule(policy,profile,r['subject'])['scale']}
            for k,r in data.get('grades',{}).items()]
    grades.sort(key=lambda r:r['exam_date'],reverse=True)
    checks=[{'id':k,**c,'title':data['rows'][k]['title']}
            for k,c in data.get('checks',{}).items() if k in data.get('rows',{}) and c['status']=='pending'] if manages else []
    history=[{k:v for k,v in item.items() if k!='reviewer_id'}
             for item in completed_checks(data)] if manages else []
    check_offset=msg.get('check_offset',0)
    school_names={key:key for key in manager.config.get('grading_schools',{})}
    for child in profiles:
        name=child.get('grading_school','')
        if name:
            school_names[name.casefold()]=name
    admin_settings={'advanced':cfg,'notifications':notification_settings(manager.config),
                    'profile':{k:profile.get(k) for k in ('school_type','education_level','grade_year','budget_override','rest_day','budget_strategy','subject_levels_text','grade_planning')}|{'untaken_subjects':subjects_text(profile.get('untaken_subjects'))},
                    'grading_school':profile.get('grading_school',''),
                    'grading_schools':sorted(school_names.values(),key=str.casefold),
                    'grading_policy':policy}
    if admin:
        admin_settings.update(screen={**screen,'confirm_minutes':confirmed_minutes(screen)},
                    signal=child_settings(profile),signal_parents=parent_settings(manager.config),
                    signal_available=bool(manager.hass.services.has_service('notify','signal')))
    return {'date':iso,'admin':admin,'can_manage':manages,'child_id':profile['id'],
            'grading':{'school':profile.get('grading_school',''),'policy':policy},
            'grade_book':grade_view(state,today,msg),
            'children':[{'id':p['id'],'name':p['name'],'today':totals(manager.store.data['children'].get(p['id'],{}),today)['today']} for p in profiles],
            'name':profile['name'],'journal':result,'tasks':tasks,'plan':deepcopy(plan),
            'planning_status':diagnostic.get('status') if plan else None,'phase6':{k:deepcopy(v) for k,v in phase6.items() if k != 'binding'},
            'phase6_connected':bool(phase6_binding(profile)), 'screen_time':screen_info,
            'fulfillment':{'weekly':composite,'rows':rows[:200],'grades':grades[:100],'checks':checks,'check_history':history[check_offset:check_offset+100],
                           'check_count':len(history),'check_offset':check_offset},
            'study_timer':{k:state['study_timer'].get(k) for k in ('record','seconds','running_since')} if state.get('study_timer') else None,
            'preview':preview,
            'settings':deepcopy(admin_settings) if manages else {}}


def manager_for(hass):
    manager = hass.data.get(KEY,{}).get('manager')
    if not manager or manager.stopping:
        return None
    return manager


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/panel',vol.Optional('child_id'):str,
                                  vol.Optional('exam_id'):str,vol.Optional('subject'):str,
                                  vol.Optional('school_year'):str,
                                  **{vol.Optional(k,default=0):vol.All(int,vol.Range(min=0,max=1000000)) for k in ('offset','check_offset','grade_offset')}})
@websocket_api.async_response
async def ws_panel(hass,connection,msg):
    manager = manager_for(hass)
    if manager is None:
        connection.send_error(msg['id'],'not_found','MATHEMARCH unavailable')
        return
    try:
        async with manager.lock:
            if manager.stopping:
                connection.send_error(msg['id'],'not_found','MATHEMARCH unavailable')
                return
            result = build_snapshot(manager,connection.user,msg,dt_util.now().date())
    except PermissionError:
        connection.send_error(msg['id'],'unauthorized','No access to this learning profile')
        return
    except (ValueError,TypeError,KeyError):
        connection.send_error(msg['id'],'invalid_format','Invalid MATHEMARCH request')
        return
    connection.send_result(msg['id'],result)


_ALLOWED = ('log_study','update_study','delete_study','set_journal_topics','set_goal_exemption','link_phase6') + ACTIONS + tuple(GRADE_SCHEMAS)


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/panel_action',vol.Required('child_id'):str,
                                  vol.Required('action'):vol.In(_ALLOWED),vol.Required('data'):dict})
@websocket_api.async_response
async def ws_action(hass,connection,msg):
    manager = manager_for(hass)
    user = connection.user
    profile = selected_profile(manager,user,msg['child_id']) if manager else None
    action = msg['action']
    manages=bool(manager and can_manage(manager,user))
    if (not profile or (not manages and action not in ('log_study',)+LEARNER_ACTIONS)
            or (action in ADMIN_ACTIONS and not getattr(user,'is_admin',False))):
        connection.send_error(msg['id'],'unauthorized','No permission for this operation')
        return
    try:
        # The selected server-authorized child takes precedence over any
        # caller-supplied data.child. Unknown fields fail the existing schema.
        data = {**msg['data'],'child':profile['id']}
        if action in GRADE_SCHEMAS:
            validated=vol.Schema(GRADE_SCHEMAS[action])(data)
            result=await book_action(manager,action,validated,panel_user=user)
        elif action in ACTIONS:
            async with manager.lock:
                profile = selected_profile(manager,user,profile['id'])
                if manager.stopping or not profile:
                    raise PermissionError('Unavailable')
                result=await workflow_action(manager,profile,user,action,msg['data'],dt_util.now())
        elif action == 'link_phase6':
            if not manages:
                raise PermissionError('Guardian required')
            if set(data) - {'child','activity_id','exam_id','topic'} or not all(isinstance(data.get(k,''),str) and len(data.get(k,''))<=180 for k in ('activity_id','exam_id','topic')):
                raise ValueError('Invalid link')
            async with manager.lock:
                if manager.stopping or not can_manage(manager,user) or not selected_profile(manager,user,profile['id']):
                    raise PermissionError('Unavailable')
                state = manager.store.child(profile)
                journal = state['journal']
                before = deepcopy(journal)
                try:
                    link_activity(journal,data['activity_id'],data.get('exam_id',''),data.get('topic',''))
                    for exam in journal['exams'].values():
                        if exam['exam_date'] > dt_util.now().date().isoformat():
                            snapshot(state,exam,dt_util.now().date())
                    await manager.store.save()
                except Exception:
                    state['journal'] = before
                    raise
                result = {}
        else:
            validated = vol.Schema(SCHEMAS[action])(data)
            result = await execute(manager,action,validated,learner_user=None if manages else user.id,
                                   panel_user=user if manages else None)
    except PermissionError:
        connection.send_error(msg['id'],'unauthorized','No permission for this operation')
        return
    except Exception:
        connection.send_error(msg['id'],'invalid_format','Could not apply MATHEMARCH change')
        return
    connection.send_result(msg['id'],result)


async def register(hass,manager):
    """Register static code and commands once per HA process; panel per entry."""
    data = hass.data.setdefault(KEY,{})
    if not data.get('static'):
        await hass.http.async_register_static_paths([StaticPathConfig(ASSET,str(Path(__file__).parent/'frontend'/'panel.js'),False)])
        data['static'] = True
    if not data.get('commands'):
        websocket_api.async_register_command(hass,ws_panel)
        websocket_api.async_register_command(hass,ws_action)
        data['commands'] = True
    if not data.get('panel'):
        await panel_custom.async_register_panel(hass,webcomponent_name='dodena-mathemarch-panel',frontend_url_path=PATH,
            module_url=ASSET+'?v='+VERSION,sidebar_title='MATHEMARCH',sidebar_icon='mdi:school-outline',require_admin=False,config={})
        data['panel'] = True
    data['manager'] = manager


def remove_orphaned_panel(hass):
    data = hass.data.get(KEY,{})
    if not data.get('manager') and data.pop('panel',False):
        frontend.async_remove_panel(hass,PATH)


def unregister(hass,manager):
    data = hass.data.get(KEY,{})
    if data.get('manager') is manager:
        data.pop('manager',None)
        if not getattr(manager,'reloading',False):
            remove_orphaned_panel(hass)
