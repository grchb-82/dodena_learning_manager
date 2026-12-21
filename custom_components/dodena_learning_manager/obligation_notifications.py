"""Bounded reminders for grade obligations, parent samples and weekly summaries."""
from datetime import date, timedelta
from .fulfillment import options, weekly
from .notifications import child_targets, parent_targets, due, settings, format_lines


def due_reminder(row,today,kind,delay):
    first=date.fromisoformat(row['exam_date'])+timedelta(days=delay)
    last=row.get('last_'+kind)
    return today>=first and (not last or today>=date.fromisoformat(last)+timedelta(days=7))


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
        if checks and parents:
            for t in parents:
                await manager.send_once(iso,'parent_sample:'+profile['id'],t,'MATHEMARCH – Lernkontrolle',
                    profile['name']+':\n'+format_lines([data['rows'][k]['title']+' – Bearbeitung prüfen, ggf. kurze selbstständige Aufgabe stellen.' for k,c in checks if k in data['rows']],2300),now=now)
            for _,c in checks:c['notified']=iso
            await manager.store.save()
        if cfg['weekly_report'] and today.weekday()==0 and parents:
            result=weekly(profile,state,today)
            lines=[profile['name']+' · '+result['week_start']+' bis '+result['week_end'],
                   'Erfüllungsgrad: '+(str(result['percent'])+' %' if result['complete'] else 'Nicht vollständig feststellbar')]
            labels={'learning':'Lernaufgaben','homework':'Hausaufgaben','phase6':'phase6','grades':'Notenrückmeldung'}
            lines.extend(labels[k]+': '+(str(v['percent'])+' %' if v['percent'] is not None else 'Keine Verpflichtung' if v['status']=='excluded' else 'Daten fehlen')
                         for k,v in result['components'].items())
            lines.append('Lernjournal und ggf. Bildschirmzeitfreigabe in MATHEMARCH prüfen.')
            for t in parents:
                await manager.send_once(iso,'weekly_report:'+profile['id'],t,'MATHEMARCH – Wochenbericht',format_lines(lines,2800,bullet=False),now=now)
