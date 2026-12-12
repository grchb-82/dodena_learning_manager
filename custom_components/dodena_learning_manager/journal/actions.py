"""Administrator-only journal operations. No unrestricted school-data entities."""
from copy import deepcopy
from datetime import date, timedelta
from uuid import uuid4
import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.util import dt as dt_util
from ..const import DOMAIN
from ..grades.book import subject_key, match_subject
from ..diagnostics import run_plan
from ..providers.companion import response_user
from .core import data_for, sync_records, snapshot, totals, RETENTION_DAYS
from .statistics import grade_for, comparisons

METHODS = ('orientation','guided_study','retrieval','application','review','mixed_practice','error_correction','self_explanation','reading')
BASE = {vol.Required('child'): str}
ACTIVITY = {vol.Required('subject'):str, vol.Required('date'):str, vol.Required('minutes'):lambda v: integer(v,1,360),
            vol.Required('method'):vol.In(METHODS), vol.Optional('exam_id',default=''):str,
            vol.Optional('topic',default=''):str, vol.Optional('note',default=''):str,
            vol.Optional('answer',default='unknown'):vol.In(['unknown','secure','practice','help']),
            vol.Optional('evidence_type',default='confidence'):vol.In(['confidence','self_check','external_check']),
            vol.Optional('correct'):lambda v:integer(v,0,100),
            vol.Optional('questions'):lambda v:integer(v,1,100)}
SCHEMAS = {
    'log_study': {**BASE,**ACTIVITY,vol.Optional('activity_id'):str},
    'update_study': {**BASE,**ACTIVITY,vol.Required('activity_id'):str},
    'delete_study': {**BASE,vol.Required('activity_id'):str},
    'get_journal': {**BASE,vol.Optional('exam_id'):str,vol.Optional('offset',default=0):lambda v: integer(v,0,1000000),vol.Optional('limit',default=50):lambda v: integer(v,1,100)},
    'set_journal_topics': {**BASE,vol.Required('exam_id'):str,vol.Required('topics'):str},
    'set_goal_exemption': {**BASE,vol.Required('exam_id'):str,vol.Required('topic'):str,vol.Required('reason'):str},
    'set_journal_retention': {**BASE,vol.Required('days'):lambda v: integer(v,30,1095)},
    'link_journal_grade': {**BASE,vol.Required('exam_id'):str,vol.Required('grade_id'):str},
}


def clean(value, max_length, required=False):
    if not isinstance(value,str) or len(value)>max_length:
        raise ValueError('Invalid text')
    value = ' '.join(value.split())
    if required and not value:
        raise ValueError('Missing text')
    return value


def integer(value, low, high):
    if type(value) not in (int,float) or not low <= value <= high or int(value)!=value:
        raise ValueError('Invalid integer')
    return int(value)


def query(state, journal, data, today):
    offset=integer(data.get('offset',0),0,1000000); limit=integer(data.get('limit',50),1,100)
    key=data.get('exam_id')
    if key is not None and key not in journal['exams']:
        raise ValueError('Unknown exam')
    exams=journal['exams']
    rows=[(k,r) for k,r in journal['activities'].items() if key is None or
          (r.get('exam')==exams[key]['exam_key'] and r.get('scope')==exams[key]['scope'])]
    rows.sort(key=lambda pair:(pair[1]['completed_on'],pair[0]),reverse=True)
    exam_rows=sorted(exams.items(),key=lambda pair:(pair[1]['exam_date'],pair[0]),reverse=True)
    if key is not None:
        exam_rows=[(key,exams[key])]
    else:
        exam_rows=exam_rows[offset:offset+limit]
    return {'activities':[{'activity_id':k,**deepcopy(r)} for k,r in rows[offset:offset+limit]],
            'activity_count':len(rows),'exam_count':len(exams),'offset':offset,'limit':limit,
            'exams':[{'exam_id':k,**deepcopy({a:b for a,b in r.items() if a!='history'}),
                      'history':deepcopy(r['history']) if key else {},
                      'grade':grade_for(state,r),'archived':r['exam_date']<=today.isoformat()} for k,r in exam_rows],
            'workload':deepcopy(journal.get('load',{})) if key is not None else {}, 'totals':totals(state,today),
            'retention_days':journal.get('retention_days',RETENTION_DAYS),
            'method_comparisons':comparisons(state,today)}


def put_activity(journal,data,now,update):
    key=data.get('activity_id') or 'manual_'+uuid4().hex
    if not isinstance(key,str) or not key.startswith('manual_') or not 8 <= len(key)<=80 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in key):
        raise ValueError('Invalid activity ID')
    old=journal['activities'].get(key)
    if update and (not old or old['source']!='manual'):
        raise ValueError('Unknown manual activity')
    when=date.fromisoformat(data['date'])
    if not now.date()-timedelta(days=journal.get('retention_days',RETENTION_DAYS)) <= when <= now.date():
        raise ValueError('Date outside journal range')
    minutes=integer(data['minutes'],1,360)
    subject=clean(data['subject'],80,True)
    topic=clean(data.get('topic',''),160)
    note=clean(data.get('note',''),500)
    method=data['method']
    if method not in METHODS:
        raise ValueError('Unknown method')
    phase=1 if method=='orientation' else 2 if method in ('guided_study','reading','self_explanation') else 5 if method=='review' else 3
    exam=journal['exams'].get(data.get('exam_id'))
    if data.get('exam_id') and (exam is None or when.isoformat() >= exam['exam_date'] or
                                match_subject(exam['subject'],[subject_key(subject)]) is None):
        raise ValueError('Invalid exam assignment')
    if exam and topic and topic not in exam['topics']:
        raise ValueError('Unknown exam topic')
    answer=data.get('answer','unknown'); kind=data.get('evidence_type','confidence')
    if answer not in ('unknown','secure','practice','help') or kind not in ('confidence','self_check','external_check'):
        raise ValueError('Invalid evidence')
    score = {}
    if 'correct' in data or 'questions' in data:
        questions=integer(data['questions'],1,100); correct=integer(data['correct'],0,questions)
        if kind=='confidence':
            raise ValueError('A score requires a reported check')
        score={'correct':correct,'questions':questions}
        if answer!='help':
            answer='secure' if correct==questions else 'practice'
    row={'source':'manual','status':'completed','exam':exam['exam_key'] if exam else None,
         'scope':exam['scope'] if exam else None,'exam_day':exam['exam_date'] if exam else None,
         'completed_on':when.isoformat(),'completed_at':None,'phase':phase,'minutes':minutes,
         'estimated_minutes':None,'actual_minutes':minutes,'title':note or topic or subject,
         'method':method,'goal':topic or None,'subject':subject}
    if answer!='unknown':
        # Retrospective observations use the learning date for spacing. The
        # capture timestamp is separate and not a fabricated completion time.
        row['feedback']={'answer':answer,'evidence_type':kind,'day':when.isoformat(),
                         'at':now.timestamp(),'origin':'manual',**score}
    if old and not update:
        # Explicit idempotency key protects repeated service submissions.
        stable=lambda r: {**r,'feedback':{k:v for k,v in r.get('feedback',{}).items() if k!='at'}}
        if stable(old)!=stable(row):
            raise ValueError('Activity ID already exists')
        return key
    journal['activities'][key]=row
    return key


async def execute(manager, action, data, *, learner_user=None):
    async with manager.lock:
        if manager.stopping:
            raise ServiceValidationError('Learning Manager is reloading')
        matches=[p for p in manager.config['children'] if data['child'] in (p['id'],p['name'])]
        if len(matches)!=1:
            raise ServiceValidationError('Unknown or ambiguous child')
        profile=matches[0]
        if learner_user is not None:
            if action!='log_study' or data.get('evidence_type')=='external_check':
                raise ServiceValidationError('Learner operation not permitted')
            own_profile(manager,data['child'],learner_user)
        state=manager.store.child(profile); now=dt_util.now()
        original=deepcopy(state.get('journal'))
        journal=data_for(state); result={}
        try:
            sync_records(state,now.date())
            if action=='get_journal':
                result=query(state,journal,data,now.date())
            elif action in ('log_study','update_study'):
                result['activity_id']=put_activity(journal,data,now,action=='update_study')
            elif action=='delete_study':
                key=data['activity_id']
                if journal['activities'][key]['source']!='manual':
                    raise ValueError('Only manual activities can be deleted here')
                del journal['activities'][key]
            elif action=='set_journal_retention':
                journal['retention_days']=integer(data['days'],30,1095)
                sync_records(state,now.date())
            elif action in ('set_journal_topics','set_goal_exemption','link_journal_grade'):
                exam=journal['exams'][data['exam_id']]
                if action=='set_journal_topics':
                    raw=data['topics']
                    if len(raw)>3300:
                        raise ValueError('Too many topics')
                    topics=list(dict.fromkeys(clean(x,160,True) for x in raw.replace('\n',';').split(';') if x.strip()))
                    if len(topics)>20:
                        raise ValueError('Too many topics')
                    exam['topics']=topics
                    exam['exemptions']={k:v for k,v in exam.get('exemptions',{}).items() if k in topics}
                elif action=='set_goal_exemption':
                    if data['topic'] not in exam['topics']:
                        raise ValueError('Unknown topic')
                    exemptions=exam.setdefault('exemptions',{})
                    reason=clean(data['reason'],240)
                    if reason:
                        exemptions[data['topic']]=reason
                    else:
                        exemptions.pop(data['topic'],None)
                else:
                    grade_id=data['grade_id']
                    if grade_id:
                        exam['grade_id']=grade_id
                        if grade_for(state,exam) is None:
                            raise ValueError('Grade does not match exam')
                    else:
                        exam.pop('grade_id',None)
            else:
                raise ValueError('Unknown journal action')
            if action!='get_journal':
                for exam in journal['exams'].values():
                    if exam['exam_date']>now.date().isoformat():
                        snapshot(state,exam,now.date())
            if original!=journal:
                await manager.store.save()
        except (ValueError,TypeError,KeyError,OverflowError) as exc:
            if original is None: state.pop('journal',None)
            else: state['journal']=original
            raise ServiceValidationError('Invalid journal data or identifier') from None
        except Exception:
            if original is None: state.pop('journal',None)
            else: state['journal']=original
            raise ServiceValidationError('Could not save learning journal') from None
        if action in ('log_study','update_study','delete_study','set_journal_topics','set_goal_exemption'):
            # Reconsider existing assignments, never fill freed minutes with new tasks.
            if ((action in ('log_study','update_study') and data.get('date')==now.date().isoformat())
                    or (action=='set_goal_exemption' and data.get('reason','').strip())):
                state['relief_day']=now.date().isoformat()
            try:
                await run_plan(manager,profile,now,'feedback',allow_new=False)
                result['replanned']=True
            except Exception:
                state.pop('morning',None); state.pop('afternoon',None)
                await manager.store.save()
                result['replanned']=False
        return result


def own_profile(manager, child, user_id):
    if not user_id:
        raise ServiceValidationError('Authenticated learner required')
    bindings=[]
    for profile in manager.config['children']:
        route=manager.feedback.route(profile)
        # The real registered user must agree with any explicit override.
        if route and route.user and response_user(profile,route)==route.user==user_id:
            bindings.append(profile)
    if len(bindings)!=1 or child not in (bindings[0]['id'],bindings[0]['name']):
        raise ServiceValidationError('No unique learner authorization')
    return bindings[0]


def register(hass,manager):
    def handler_for(action):
        async def handler(call):
            result=await execute(manager,action,call.data)
            return result if call.return_response else None
        return handler
    for action,schema in SCHEMAS.items():
        async_register_admin_service(hass,DOMAIN,action,handler_for(action),vol.Schema(schema),
                                     SupportsResponse.ONLY if action=='get_journal' else SupportsResponse.OPTIONAL)

    async def own_handler(call):
        # Authorization is checked again inside the manager lock before writing.
        user_id=getattr(call.context,'user_id',None)
        if call.data.get('evidence_type')=='external_check':
            raise ServiceValidationError('External checks require an administrator')
        result=await execute(manager,'log_study',call.data,learner_user=user_id or '')
        return result if call.return_response else None
    hass.services.async_register(DOMAIN,'log_own_study',own_handler,
                                 schema=vol.Schema(SCHEMAS['log_study']),supports_response=SupportsResponse.OPTIONAL)


def unregister(hass):
    for action in (*SCHEMAS,'log_own_study'):
        hass.services.async_remove(DOMAIN,action)
