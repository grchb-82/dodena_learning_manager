"""Authenticated Home Assistant sidebar API and registration for MATHEMARCH."""
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
import logging
import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.util import dt as dt_util
from .const import DOMAIN, VERSION
from .access import learner_profiles
from .journal.actions import execute, query, SCHEMAS
from .journal.core import totals, snapshot
from .providers.phase6 import link_activity, binding as phase6_binding, current_state as phase6_state
from .providers.screen_time import DAYS, valid_config, adjusted

_LOGGER = logging.getLogger(__name__)
KEY = DOMAIN+'_panel'
PATH = 'dodena_mathemarch'
ASSET = '/dodena_mathemarch_panel.js'


def authorized_profiles(manager,user):
    if not user or not getattr(user,'is_active',False):
        return []
    if user.is_admin:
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


def build_snapshot(manager,user,msg,today):
    profiles = authorized_profiles(manager,user)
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
    tasks = [{'title':r['title'],'due':r['due'],'minutes':r['minutes'],'subject':r.get('subject')}
             for r in state.get('records',{}).values() if r.get('target')==profile['todo'] and r.get('uid')
             and not r.get('completed_on') and not r.get('dismissed') and not r.get('pending_update')
             and r.get('exam_day','')>iso and r.get('due','')<=iso]
    phase6 = phase6_state(profile,state,today)
    screen = profile.get('screen_time',{})
    weekly = phase6.get('weekly')
    receipt = state.get('screen_time',{})
    safe_receipt = {}
    if weekly and receipt.get('week_start') == weekly['week_start']:
        safe_receipt = {'week_start':receipt['week_start'],'percent':receipt.get('percent'),
                        'days':{d:{'minutes':r['minutes'],'status':r['status']} for d,r in receipt.get('days',{}).items()}}
    screen_info = {'enabled':valid_config(screen),'weekly':weekly,'receipt':safe_receipt}
    if valid_config(screen) and weekly:
        screen_info['days'] = [{'day':d,'base':screen['bases'][d],
                                'minutes':adjusted(screen['bases'][d],weekly['percent'],screen.get('minimum',0),screen.get('maximum',1440))} for d in DAYS]
    return {'date':iso,'admin':bool(user.is_admin),'child_id':profile['id'],
            'children':[{'id':p['id'],'name':p['name'],'today':totals(manager.store.data['children'].get(p['id'],{}),today)['today']} for p in profiles],
            'name':profile['name'],'journal':result,'tasks':tasks,'plan':deepcopy(plan),
            'planning_status':diagnostic.get('status') if plan else None,'phase6':{k:deepcopy(v) for k,v in phase6.items() if k != 'binding'},
            'phase6_connected':bool(phase6_binding(profile)), 'screen_time':screen_info}


def manager_for(hass):
    manager = hass.data.get(KEY,{}).get('manager')
    if not manager or manager.stopping:
        return None
    return manager


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/panel',vol.Optional('child_id'):str,
                                  vol.Optional('exam_id'):str,vol.Optional('subject'):str,vol.Optional('offset',default=0):vol.All(int,vol.Range(min=0,max=1000000))})
@websocket_api.async_response
async def ws_panel(hass,connection,msg):
    manager = manager_for(hass)
    if manager is None:
        connection.send_error(msg['id'],'not_found','MATHEMARCH unavailable')
        return
    try:
        async with manager.lock:
            if manager.stopping:
                raise PermissionError('Unloaded')
            result = build_snapshot(manager,connection.user,msg,dt_util.now().date())
    except PermissionError:
        connection.send_error(msg['id'],'unauthorized','No access to this learning profile')
        return
    except (ValueError,TypeError,KeyError):
        connection.send_error(msg['id'],'invalid_format','Invalid MATHEMARCH request')
        return
    connection.send_result(msg['id'],result)


_ALLOWED = ('log_study','update_study','delete_study','set_journal_topics','set_goal_exemption','link_phase6')


@websocket_api.websocket_command({vol.Required('type'):DOMAIN+'/panel_action',vol.Required('child_id'):str,
                                  vol.Required('action'):vol.In(_ALLOWED),vol.Required('data'):dict})
@websocket_api.async_response
async def ws_action(hass,connection,msg):
    manager = manager_for(hass)
    user = connection.user
    profile = selected_profile(manager,user,msg['child_id']) if manager else None
    action = msg['action']
    if not profile or (not user.is_admin and action!='log_study'):
        connection.send_error(msg['id'],'unauthorized','No permission for this operation')
        return
    try:
        # The selected server-authorized child takes precedence over any
        # caller-supplied data.child. Unknown fields fail the existing schema.
        data = {**msg['data'],'child':profile['id']}
        if action == 'link_phase6':
            if not user.is_admin:
                raise PermissionError('Administrator required')
            if set(data) - {'child','activity_id','exam_id','topic'} or not all(isinstance(data.get(k,''),str) and len(data.get(k,''))<=180 for k in ('activity_id','exam_id','topic')):
                raise ValueError('Invalid link')
            async with manager.lock:
                if manager.stopping or not selected_profile(manager,user,profile['id']):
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
            result = await execute(manager,action,validated,learner_user=None if user.is_admin else user.id)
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


def unregister(hass,manager):
    data = hass.data.get(KEY,{})
    if data.get('manager') is manager:
        data.pop('manager',None)
        if data.pop('panel',False):
            frontend.async_remove_panel(hass,PATH)
