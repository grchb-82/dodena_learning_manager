"""Opt-in automatic weekly application of learning fulfillment to Family Link."""
from datetime import time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from .phase6 import current_state

DAYS = ('monday','tuesday','wednesday','thursday','friday','saturday','sunday')


def valid_values(config, *, complete=True):
    """Validate editable values even when automatic transfer is disabled."""
    if not isinstance(config,dict):
        return False
    targets, bases = config.get('targets'), config.get('bases')
    if not isinstance(targets,dict) or not isinstance(bases,dict) or set(targets) != set(DAYS) or set(bases) != set(DAYS):
        return False
    if any(not isinstance(v,str) or (not v and complete)
           or (v and (len(v)>255 or not re.fullmatch(r'number\.[a-z0-9_]+',v)))
           for v in targets.values()):
        return False
    assigned = [v for v in targets.values() if v]
    if len(set(assigned)) != len(assigned):
        return False
    low, high = config.get('minimum',0), config.get('maximum',1440)
    return (type(low) is int and type(high) is int and 0 <= low <= high <= 1440
            and low % 5 == high % 5 == 0
            and all(type(v) is int and 0 <= v <= 1440 for v in bases.values()))


def confirmed_minutes(config):
    # Previous releases only persisted complete target mappings after
    # confirmation, including configurations subsequently disabled.
    return valid_values(config) and config.get('confirm_minutes',True) is True


def valid_config(config):
    return (isinstance(config,dict) and config.get('enabled') is True
            and confirmed_minutes(config))


def configured_screen(profile, data, children, states):
    """Build a detached, validated configuration without writing to Family Link."""
    if not isinstance(data,dict) or type(data.get('enabled')) is not bool:
        raise ValueError('Invalid switch')
    enabled = data['enabled']
    previous = profile.get('screen_time',{})
    if set(data)=={'enabled'} and not enabled:
        return {**previous,'enabled':False}
    required = {'enabled','targets','bases','confirm_minutes'}
    if not required<=set(data) or set(data)-required-{'minimum','maximum'}:
        raise ValueError('Incomplete Family Link settings')
    if type(data['confirm_minutes']) is not bool:
        raise ValueError('Invalid confirmation')
    config = {'minimum':0,'maximum':1440,**data,
              'targets':dict(data['targets']) if isinstance(data['targets'],dict) else data['targets'],
              'bases':dict(data['bases']) if isinstance(data['bases'],dict) else data['bases']}
    if not valid_values(config,complete=enabled):
        raise ValueError('Invalid Family Link settings')
    # Incomplete disabled drafts are saved without claiming confirmation.
    config['confirm_minutes'] = bool(data['confirm_minutes'] and valid_values(config))
    if not enabled:
        return config
    from ..fulfillment import options
    if (not valid_config(config) or (options(profile)['mode']!='combined' and not profile.get('phase6'))
            or shared_targets(children,{**profile,'screen_time':config})):
        raise ValueError('Invalid Family Link configuration')
    if any(not all(number_target(states.get(config['targets'][d]),adjusted(config['bases'][d],percent,
                   config['minimum'],config['maximum'])) for percent in (0,100)) for d in DAYS):
        raise ValueError('Invalid Family Link target')
    return config


def adjusted(base, percent, minimum=0, maximum=1440):
    if type(percent) not in (int,float) or not 0 <= percent <= 100:
        raise ValueError('Invalid weekly percentage')
    units = (Decimal(base)*Decimal(str(percent))/Decimal(500)).quantize(Decimal(1),rounding=ROUND_HALF_UP)
    return min(maximum,max(minimum,int(units)*5))


def number_target(state, value):
    """Only use a compatible minute-based entity and exact supported step."""
    if state is None or state.state in ('unknown','unavailable'):
        return False
    attrs = state.attributes
    if attrs.get('unit_of_measurement') not in (None,'min','minutes','minute','Minuten'):
        return False
    try:
        low, high, step, current = (Decimal(str(v)) for v in (attrs['min'],attrs['max'],attrs['step'],state.state))
        return (all(x.is_finite() for x in (low,high,step,current)) and step > 0
                and low <= Decimal(value) <= high and (Decimal(value)-low) % step == 0
                and low <= current <= high)
    except (KeyError,TypeError,InvalidOperation,ValueError):
        return False


def equals(state, value):
    try:
        return Decimal(state.state) == Decimal(value)
    except (AttributeError,InvalidOperation,TypeError,ValueError):
        return False


def shared_targets(children, profile):
    config = profile.get('screen_time',{})
    targets = set(config.get('targets',{}).values())
    return any(targets.intersection(p.get('screen_time',{}).get('targets',{}).values())
               for p in children if p['id'] != profile['id'] and p.get('screen_time',{}).get('enabled') is True)


def weekly_receipt(state, today):
    """Return only the receipt belonging to the previous Monday–Sunday week."""
    start = today-timedelta(days=today.weekday()+7)
    receipt = state.get('screen_time',{})
    return receipt if receipt.get('week_start') == start.isoformat() else {}


def requested_limits(config, percent):
    return {d:{'target':config['targets'][d],
               'minutes':adjusted(config['bases'][d],percent,config.get('minimum',0),config.get('maximum',1440))}
            for d in DAYS}


def receipt_conflict(receipt, mode, percent, requested):
    """Once a day was attempted, do not mix calculation models or settings."""
    return bool(receipt.get('days') and (
        receipt.get('mode')!=mode or receipt.get('percent')!=percent
        or receipt.get('requested')!=requested))


def unavailable_days(states, requested, receipt):
    return [d for d in DAYS if d not in receipt.get('days',{})
            and not number_target(states.get(requested[d]['target']),requested[d]['minutes'])]


def transfer_blockers(manager, profile, week, receipt):
    """Explain current eligibility without writing or exposing target names."""
    config=profile.get('screen_time',{})
    if not config.get('enabled'):
        return []
    if not valid_config(config):
        return ['Family Link: Zielkonfiguration oder Minutenbestätigung fehlt.']
    if shared_targets(manager.config['children'],profile):
        return ['Family Link: Zielentitäten werden von mehreren Kindern verwendet.']
    if not week or week.get('percent') is None:
        return []
    from ..fulfillment import options
    mode=options(profile)['mode']
    try:
        requested=requested_limits(config,week['percent'])
    except (ValueError,TypeError,InvalidOperation):
        return ['Family Link: ungültiger Wochenwert.']
    if receipt_conflict(receipt,mode,week['percent'],requested):
        # Even a legacy receipt must remain final; its model was not recorded.
        return ['Für diese Woche existiert bereits eine Übertragung mit anderer oder nicht dokumentierter Berechnungsgrundlage. Keine erneute Änderung.']
    missing=unavailable_days(manager.hass.states,requested,receipt)
    if missing:
        labels=dict(zip(DAYS,('Montag','Dienstag','Mittwoch','Donnerstag','Freitag','Samstag','Sonntag')))
        return ['Family Link: Ziel nicht verfügbar oder unvereinbares Minutenlimit für '+', '.join(labels[d] for d in missing)+'.']
    return []


async def apply_week(manager, profile, now, *, allow_write=True):
    """Write at most once per target/week; verify a complete, fresh source first.

    If the service accepts a write but HA has not yet confirmed it, retain the
    attempt and observe on later ticks. Never overwrite an unknown/manual value.
    """
    config = profile.get('screen_time',{})
    if not valid_config(config):
        return
    from ..fulfillment import options, weekly
    mode=options(profile)["mode"]
    combined=mode=="combined"
    if (not combined and not profile.get("phase6")) or shared_targets(manager.config["children"],profile):
        return
    state = manager.store.child(profile)
    # After Monday, only observe an outstanding week's confirmed remote values.
    # No new remote write is ever initiated outside the Monday window.
    previous_start = now.date()-timedelta(days=now.weekday()+7)
    saved = state.get('screen_time',{})
    if saved.get('week_start') == previous_start.isoformat():
        changed = False
        for d,row in saved.get('days',{}).items():
            if (row.get('status') != 'confirmed' and config['targets'].get(d) == row.get('target')
                    and equals(manager.hass.states.get(row['target']),row['minutes'])):
                row['status'] = 'confirmed'
                changed = True
        if changed:
            await manager.store.save()
    if not allow_write or now.weekday() != 0 or now.time() < time(5):
        return
    phase6 = current_state(profile,state,now.date())
    week = phase6.get('weekly')
    start = now.date()-timedelta(days=7)
    end = now.date()-timedelta(days=1)
    if combined:
        week=weekly(profile,state,now.date())
        if not week['complete']:
            return
    elif phase6.get('status')!='available' or phase6.get('date')!=now.date().isoformat():
        return
    if not week or week.get('week_start')!=start.isoformat() or week.get('week_end')!=end.isoformat():
        return
    try:
        requested = requested_limits(config,week['percent'])
    except (ValueError,TypeError,InvalidOperation):
        return
    receipt = state.get('screen_time',{})
    if receipt.get('week_start') != start.isoformat() or not receipt.get('days'):
        receipt = {'week_start':start.isoformat(),'week_end':end.isoformat(),'percent':week['percent'],
                   'mode':mode,'recorded_at':now.isoformat(),'requested':requested,'days':{}}
    # Freeze the original week's settings and model after the first attempt.
    # An unlabelled legacy receipt may be observed, but never extended blindly.
    if receipt_conflict(receipt,mode,week['percent'],requested):
        return
    if unavailable_days(manager.hass.states,requested,receipt):
        return
    for d in DAYS:
        target, value = requested[d]['target'],requested[d]['minutes']
        if d in receipt['days']:
            row = receipt['days'][d]
            if row['status'] != 'confirmed' and equals(manager.hass.states.get(target),value):
                row['status'] = 'confirmed'
                await manager.store.save()
            continue
        # All seven targets were validated before the first write. Revalidate
        # the individual target immediately before writing.
        actual = manager.hass.states.get(target)
        if not number_target(actual,value):
            break
        row = {'target':target,'minutes':value,'status':'confirmed' if equals(actual,value) else 'attempted'}
        receipt['days'][d] = row
        state['screen_time'] = receipt
        try:
            await manager.store.save()
        except Exception:
            receipt['days'].pop(d,None)
            raise
        if row['status'] == 'confirmed':
            continue
        try:
            await manager.api.call('number','set_value',{'value':value},target)
        except Exception:
            row['status'] = 'unconfirmed'
        else:
            row['status'] = 'confirmed' if equals(manager.hass.states.get(target),value) else 'unconfirmed'
        await manager.store.save()
