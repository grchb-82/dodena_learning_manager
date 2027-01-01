"""Bounded reminders for grade obligations, parent samples and weekly summaries."""
from datetime import date, timedelta
import re
from .fulfillment import options, weekly, phase6_week
from .providers.screen_time import DAYS, valid_config, weekly_receipt, transfer_blockers
from .notifications import child_targets, parent_targets, due, settings, format_lines
from .parent_recipients import check_targets

LISTED = re.compile(r'\[[\d.-]{8,10}\]\s*')  # day on which a school has set a homework
KINDS = {'homework':'Hausaufgabe','learning':'Lernaufgabe'}
CHECK_STEPS = ('1. Ist die Aufgabe vollständig?','2. Lass dir eine Aufgabe kurz erklären oder neu lösen.','',
               'Ergebnis eintragen: MATHEMARCH → Lernkontrollen')


def due_reminder(row,today,kind,delay):
    first=date.fromisoformat(row['exam_date'])+timedelta(days=delay)
    last=row.get('last_'+kind)
    return today>=first and (not last or today>=date.fromisoformat(last)+timedelta(days=7))


def check_lines(rows,today):
    """What was done and what the parent shall do now."""
    lines=[]
    for row in rows:
        done=date.fromisoformat(row.get('completed_on') or row['due'])
        when='Heute' if done==today else f'Am {done:%d.%m.}'
        kind=KINDS.get(row.get('category'),'Aufgabe')
        title=LISTED.sub('',row['title']).removeprefix('Lernen: ').removeprefix('Hausaufgabe: ')
        lines.append(f"{when} erledigt: {kind} {title}")
    return [*lines,*CHECK_STEPS]


async def notify_obligations(manager,now):
    if not due(now,settings(manager.config)['evening_time']):
        return
    today=now.date()
    iso=today.isoformat()
    parents=parent_targets(manager)
    for profile in manager.config['children']:
        state=manager.store.data['children'].get(profile['id'],{})
        data=state.get('fulfillment',{})
        cfg=options(profile)
        targets=child_targets(manager,profile)
        grades=data.get('grades',{})
        if cfg['grade_reminders']:
            child=[r for r in grades.values() if r['status'] in ('waiting','returned') and due_reminder(r,today,'child',cfg['child_reminder_days'])]
            parent=[r for r in grades.values() if r['status'] in ('waiting','returned','reported') and due_reminder(r,today,'parent',cfg['parent_reminder_days'])]
            if child and targets:
                for target in targets:
                    await manager.send_once(iso,'grades_child:'+profile['id'],target,'MATHEMARCH – Notenrückmeldung',
                        format_lines([f"{r['subject']} ({r['exam_date']}): falls zurückgegeben, Note im Lernjournal melden." for r in child],2200),profile=profile,now=now)
                for r in child:r['last_child']=iso
                await manager.store.save()
            if parent and parents:
                for t in parents:
                    await manager.send_once(iso,'grades_parent:'+profile['id'],t,'MATHEMARCH – Notenrückmeldung',
                        profile['name']+':\n'+format_lines([f"{r['subject']} ({r['exam_date']}): Rückgabe oder gemeldete Note in MATHEMARCH prüfen." for r in parent],2200),now=now)
                for r in parent:r['last_parent']=iso
                await manager.store.save()
        checks=[(k,c) for k,c in data.get('checks',{}).items() if c['status']=='pending' and not c.get('notified')]
        rows=[data['rows'][k] for k,_ in checks if k in data['rows']]
        if rows and (recipients:=check_targets(manager)):
            for t in recipients:
                await manager.send_once(iso,'parent_sample:'+profile['id'],t,'Lernkontrolle bei '+profile['name'],
                    format_lines(check_lines(rows,today),2300,bullet=False),now=now)
            for _,c in checks:c['notified']=iso
            await manager.store.save()
        if cfg['weekly_report'] and today.weekday()==0 and parents:
            await notify_weekly_report(manager,profile,state,parents,now)


async def notify_weekly_report(manager,profile,state,parents,now):
    """Report the actual transfer separately from the calculated fulfillment."""
    today=now.date()
    iso=today.isoformat()
    result=weekly(profile,state,today)
    lines=[profile['name']+' · '+result['week_start']+' bis '+result['week_end'],
           'Erfüllungsgrad: '+(str(result['percent'])+' %' if result['complete'] else 'Nicht vollständig feststellbar')]
    labels={'learning':'Lernaufgaben','homework':'Hausaufgaben','phase6':'phase6','grades':'Notenrückmeldung'}
    lines.extend(labels[k]+': '+(str(v['percent'])+' %' if v['percent'] is not None else 'Keine Verpflichtung' if v['status']=='excluded' else 'Daten fehlen')
                 for k,v in result['components'].items())

    receipt=weekly_receipt(state,today)
    combined=options(profile)['mode']=='combined'
    if combined:
        lines.extend(result['blockers'])
    week=result if combined else phase6_week(profile,state,today)
    if week and week.get('excluded_days'):
        lines.append('Von der Bewertung ausgeschlossen: '+', '.join(week['excluded_days'])+'.')
    lines.extend(transfer_blockers(manager,profile,week,receipt))
    days=receipt.get('days',{})
    confirmed=sum(days.get(d,{}).get('status')=='confirmed' for d in DAYS)
    if days:
        lines.append('Bildschirmzeit: '+str(confirmed)+' von 7 Tagen bestätigt.')
        lines.append('Berechnungsgrundlage der Übertragung: '+str(receipt['percent'])+' %.')
        model={'combined':'Gesamterfüllung','phase6':'Nur phase6'}.get(receipt.get('mode'),'Nicht dokumentiert (ältere Übertragung)')
        lines.append('Modell der Übertragung: '+model+'.')
        if receipt.get('manual'):
            lines.append('Übertragung: manuelle Neuberechnung.')
        if receipt.get('excluded_days'):
            lines.append('Bei der Übertragung ausgeschlossen: '+', '.join(receipt['excluded_days'])+'.')
        if confirmed==len(DAYS):
            lines.append('Die Wochenlimits wurden bestätigt: '+str(sum(days[d]['minutes'] for d in DAYS))+' Minuten insgesamt.')
        else:
            lines.append('Nicht alle Wochenlimits sind bestätigt. Details in MATHEMARCH prüfen.')
    elif not valid_config(profile.get('screen_time',{})):
        lines.append('Bildschirmzeit: automatische Übertragung nicht aktiv oder nicht vollständig eingerichtet.')
    else:
        lines.append('Bildschirmzeit: keine neue Wochenübertragung bestätigt. Bestehende Limits werden bei fehlenden Daten oder ungültigen Zielen nicht verändert.')

    # At most one initial report and one later confirmation per recipient.
    # A confirmed report never needs another Monday status notification.
    initial_scope='weekly_report:'+profile['id']
    confirmed_scope='weekly_report_confirmed:'+profile['id']
    scope=confirmed_scope if confirmed==len(DAYS) else initial_scope
    for target in parents:
        if not manager.has_receipt(iso,confirmed_scope,target):
            await manager.send_once(iso,scope,target,'MATHEMARCH – Wochenbericht',
                                    format_lines(lines,2800,bullet=False),now=now)
