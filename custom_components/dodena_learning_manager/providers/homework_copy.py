"""Safely propagate inferred deadlines to existing, uniquely matched homework copies."""
from datetime import date, datetime, timedelta
from ..models import day, digest, DataError


def marker_lines(item):
    return {line for line in (item.get('description') or '').splitlines()
            if line.startswith(('[Untis:', 'Untis-ID: ', '[Schulmanager:'))}


def unique_copy(items, markers):
    matches = [item for item in items if marker_lines(item) & markers]
    if len(matches) != 1:
        return None
    item = matches[0]
    if (item['status'] != 'needs_action' or not marker_lines(item) <= markers
            or any(other['uid'] != item['uid'] and other['summary'] == item['uid'] for other in items)):
        return None
    return item


def signature(item):
    return digest(item['uid'], item['summary'], item.get('description') or '')


def current_due(item, tz):
    if not item.get('due'):
        return None
    value = item['due']
    if not ((isinstance(value,str) and len(value)==10) or (isinstance(value,date) and not isinstance(value,datetime))):
        raise DataError('Explicit timed deadline is not managed')
    return day(value, tz).isoformat()


async def sync_copy_deadlines(api, store, profile, source, inferred, today, tz):
    """Set only missing dates or dates this function previously wrote and confirmed.

    Never create/delete copies, mutate school sources or overwrite a user's date.
    Persist a proposal before a write; an ambiguous success is read back next run.
    """
    if not inferred or profile['todo'] == profile.get('homework'):
        return 0
    state = store.child(profile)
    ledger = state.setdefault('homework_copy_dates', {})
    iso = today.isoformat()
    cutoff = (today - timedelta(days=90)).isoformat()
    for key, row in list(ledger.items()):
        if row.get('seen', '') < cutoff:
            del ledger[key]
    provider = profile['provider']
    id_key, due_key = ('homework_id', 'due_date') if provider == 'untis' else ('uid', 'due')
    confirmed = 0
    for uid, due in inferred.items():
        rows = [r for r in source if r.get(id_key) == uid]
        if len(rows) != 1 or rows[0].get(due_key) or rows[0].get('completed') or rows[0].get('status') == 'completed':
            continue
        markers = {f'[Untis:{uid}]', f'Untis-ID: {uid}'} if provider == 'untis' else {f'[Schulmanager:{uid}]'}
        try:
            items = await api.todos(profile['todo'], True)
            item = unique_copy(items, markers)
            if not item or any(r.get('target') == profile['todo'] and r.get('uid') == item['uid'] for r in state.get('records', {}).values()):
                continue
            key = digest(provider, profile.get('homework'), profile['todo'], uid)
            old = ledger.get(key)
            current = current_due(item, tz)
            wanted = due.isoformat()
            sig = signature(item)
            if old:
                old['seen'] = iso
                if old.get('signature') != sig or old.get('blocked'):
                    continue
                if old.get('pending') is not None and old['pending'] == current:
                    old.update(applied=current, pending=None)
                    await store.save()
                if current != old.get('applied'):
                    old['blocked'] = True
                    await store.save()
                    continue
                # If an earlier remote write remains ambiguous, do not change
                # its intended value. A later source refresh will reconcile it.
                if old.get('pending'):
                    continue
            elif current is not None:
                continue
            if current == wanted:
                continue
            if old is None:
                old = ledger[key] = {'signature':sig, 'applied':None, 'seen':iso}
            old.update(pending=wanted, seen=iso)
            await store.save()
            await api.change(profile['todo'], item['uid'], {'due_date':wanted})
            after = unique_copy(await api.todos(profile['todo'], True), markers)
            if after and signature(after) == sig and current_due(after, tz) == wanted:
                old.update(applied=wanted, pending=None)
                await store.save()
                confirmed += 1
        except (DataError, ValueError, TypeError, KeyError):
            continue
        except Exception:
            # No blind write to another item on failure; optional sync must
            # never prevent the school planner from finishing.
            continue
    return confirmed
