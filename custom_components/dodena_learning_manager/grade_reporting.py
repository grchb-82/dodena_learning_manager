"""Grade obligations derived from actual, exam-linked preparation evidence."""
from datetime import timedelta
from .fulfillment import data_for, options
from .grades.book import new_book, put_grade, subject_key
from .grades.scales import for_subject, same_input, number
from .models import digest


def synchronize(profile,state,today):
    journal=state.get('journal',{})
    grades=data_for(state,today)['grades']
    changed=False
    for exam in journal.get('exams',{}).values():
        if exam['exam_date']>today.isoformat():
            continue
        if not any(r.get('exam')==exam['exam_key'] and r.get('scope')==exam['scope']
                   and r.get('status')=='completed' for r in journal.get('activities',{}).values()):
            continue
        key=digest(exam['exam_key'],exam['scope'])
        if key not in grades:
            grades[key]={'exam_key':exam['exam_key'],'scope':exam['scope'],'subject':exam['subject'],
                         'exam_date':exam['exam_date'],'status':'waiting'}
            changed=True
    return changed


def act(profile,state,key,action,grade,today,is_admin,*,config=None,scale="grade"):
    row=data_for(state,today)['grades'][key]
    if action!='report_grade' and not is_admin:
        raise PermissionError('Parent only')
    if row['status'] in ('confirmed','excluded'):
        raise ValueError('Final grade obligation')
    if action=='grade_waiting':
        row['status']='waiting'
        row.pop('due',None)
        row.pop('grade',None)
        row.pop('assessment',None)
    elif action=='grade_excluded':
        row['status']='excluded'
        row.pop('due',None)
        row.pop('grade',None)
        row.pop('assessment',None)
    elif action=='grade_returned':
        row.setdefault('due',(today+timedelta(days=options(profile)['grade_grace_days'])).isoformat())
        row['status']='reported' if row.get('grade') is not None else 'returned'
    elif action=='report_grade':
        if row['status'] not in ('waiting','returned','reported'):
            raise ValueError('Invalid grade status')
        existing=row.get('assessment')
        evaluated=(existing if same_input(existing,grade,scale) else
                   for_subject(config or {},profile,row['subject'],grade,scale))
        row.update(grade=evaluated['grade'],assessment=evaluated)
        # Only a parent establishes return and the grace deadline.
        row['status']='reported'
    elif action=='confirm_grade':
        existing=row.get('assessment')
        if existing and (grade is None or same_input(existing,grade,scale)):
            evaluated=existing
        else:
            evaluated=for_subject(config or {},profile,row['subject'],row.get('grade') if grade is None else grade,
                                  'grade' if grade is None else scale)
        value=evaluated['grade']
        book=state.setdefault('grade_book',new_book())
        # Reuse an unambiguous, already entered identical exam grade. Never
        # silently overwrite a manual entry or create an ambiguous duplicate.
        matches=[(k,g) for k,g in book['grades'].items() if g['subject']==subject_key(row['subject'])
                 and g['date']==row['exam_date'] and g['kind']=='exam']
        if matches:
            if len(matches)!=1 or matches[0][1]['grade']!=value:
                raise ValueError('Existing exam grade needs parent reconciliation')
            previous=matches[0][1].get('assessment',{})
            if previous.get('scale','grade')!=evaluated['scale']:
                raise ValueError('Existing exam assessment scale needs parent reconciliation')
            if (previous.get('scale')=='points' and evaluated['scale']=='points'
                    and number(previous['original'],0,100)!=number(evaluated['original'],0,100)):
                raise ValueError('Existing exam points need parent reconciliation')
            grade_id=matches[0][0]
        else:
            grade_id=put_grade(book,{'subject':row['subject'],'date':row['exam_date'],'kind':'exam',
                                     'grade':evaluated['original'],'scale':evaluated['scale'],'exam':row['exam_key']},
                               today,evaluated=evaluated)
        row.setdefault('due',(today+timedelta(days=options(profile)['grade_grace_days'])).isoformat())
        row.update(status='confirmed',grade=value,assessment=evaluated,confirmed=today.isoformat(),grade_id=grade_id)
        exam=next((x for x in state.get('journal',{}).get('exams',{}).values()
                   if x.get('exam_key')==row['exam_key'] and x.get('scope')==row['scope']),None)
        if exam is not None:
            exam['grade_id']=grade_id
    else:
        raise ValueError('Invalid grade action')
