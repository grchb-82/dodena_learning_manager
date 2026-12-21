"""Persistent learner timer and one-shot confirmation of owned preparation tasks."""
from .task_sync import TaskSync

MAX_SECONDS=12*60*60


def elapsed(timer,now):
    total=timer.get('seconds',0)
    if timer.get('running_since') is not None:
        total+=max(0,int(now.timestamp()-timer['running_since']))
    if not 0<=total<=MAX_SECONDS:
        raise ValueError('Timer outside supported duration')
    return total


async def act(manager,profile,action,key,now):
    sync=TaskSync(manager.api,manager.store,manager.entry.entry_id,profile)
    state=sync.state
    timer=state.get('study_timer')
    if action=='timer_discard':
        state.pop('study_timer',None)
        await manager.store.save()
        return
    record=sync.scoped_records().get(key)
    if (not record or not record.get('uid') or record.get('completed_on') or record.get('dismissed')
            or record.get('pending_update') or record['due']>now.date().isoformat()
            or record['exam_day']<=now.date().isoformat()):
        raise ValueError('Task is not available')
    item=sync.find(await manager.api.todos(sync.target,True),key)
    if not item or item['status']!='needs_action':
        raise ValueError('Task is not confirmed open')
    if action=='timer_start':
        if timer:
            raise ValueError('A timer already exists')
        state['study_timer']={'record':key,'seconds':0,'running_since':now.timestamp(),
                              'target':sync.target,'uid':item['uid']}
        await manager.store.save()
        return
    if action!='complete_task':
        if (not timer or timer['record']!=key or timer.get('target')!=sync.target or timer.get('uid')!=item['uid']):
            raise ValueError('Timer does not match task')
        seconds=elapsed(timer,now)
    else:
        if timer:
            raise ValueError('Finish or discard the active timer first')
        seconds=None
    if action=='timer_pause':
        if timer['running_since'] is None:
            raise ValueError('Timer already paused')
        timer.update(seconds=seconds,running_since=None)
        await manager.store.save()
        return
    if action=='timer_resume':
        if timer['running_since'] is not None:
            raise ValueError('Timer already running')
        timer['running_since']=now.timestamp()
        await manager.store.save()
        return
    if action not in ('timer_finish','complete_task'):
        raise ValueError('Invalid timer action')
    # Claim the remote operation durably. A failed/ambiguous write is not retried.
    attempts=state.setdefault('task_completion_attempts',{})
    if key in attempts:
        raise ValueError('Prior completion is unconfirmed')
    attempts[key]={'uid':item['uid'],'seconds':seconds,'day':now.date().isoformat()}
    try:
        await manager.store.save()
    except Exception:
        attempts.pop(key,None)
        raise
    await manager.api.change(sync.target,item['uid'],{'status':'completed'})
    fresh=await manager.api.todos(sync.target,True)
    after=sync.find(fresh,key)
    if not after or after['status']!='completed':
        raise ValueError('Completion not confirmed')
    # The observation reconciles the durable completion claim, including the
    # measured duration, only after the actual item confirms completion.
    await sync.observe(fresh,now.date())
    attempts.pop(key,None)
    state.pop('study_timer',None)
    await manager.store.save()
