"""Grade obligations derived from actual, exam-linked preparation evidence."""
from datetime import timedelta
from .fulfillment import data_for, options
from .grades.book import new_book, put_grade, numeric, subject_key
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


def act(profile,state,key,action,grade,today,is_admin):
    row=data_for(state,today)['grades'][key]
    if action!='report_grade' and not is_admin:
        raise PermissionError('Parent only')
    if row['status'] in ('confirmed','excluded'):
        raise ValueError('Final grade obligation')
    if action=='grade_waiting':
        row['status']='waiting'
        row.pop('due',None)
        row.pop('grade',None)
    elif action=='grade_excluded':
        row['status']='excluded'
        row.pop('due',None)
        row.pop('grade',None)
    elif action=='grade_returned':
        row.setdefault('due',(today+timedelta(days=options(profile)['grade_grace_days'])).isoformat())
        row['status']='reported' if row.get('grade') is not None else 'returned'
    elif action=='report_grade':
        if row['status'] not in ('waiting','returned','reported'):
            raise ValueError('Invalid grade status')
        row['grade']=numeric(grade,1,6)
        # Only a parent establishes return and the grace deadline.
        row['status']='reported'
    elif action=='confirm_grade':
        value=numeric(row.get('grade') if grade is None else grade,1,6)
        book=state.setdefault('grade_book',new_book())
        # Reuse an unambiguous, already entered identical exam grade. Never
        # silently overwrite a manual entry or create an ambiguous duplicate.
        matches=[(k,g) for k,g in book['grades'].items() if g['subject']==subject_key(row['subject'])
                 and g['date']==row['exam_date'] and g['kind']=='exam']
        if matches:
            if len(matches)!=1 or matches[0][1]['grade']!=value:
                raise ValueError('Existing exam grade needs parent reconciliation')
            grade_id=matches[0][0]
        else:
            grade_id=put_grade(book,{'subject':row['subject'],'date':row['exam_date'],'kind':'exam',
                                     'grade':value,'exam':row['exam_key']},today)
        row.setdefault('due',(today+timedelta(days=options(profile)['grade_grace_days'])).isoformat())
        row.update(status='confirmed',grade=value,confirmed=today.isoformat(),grade_id=grade_id)
        exam=next((x for x in state.get('journal',{}).get('exams',{}).values()
                   if x.get('exam_key')==row['exam_key'] and x.get('scope')==row['scope']),None)
        if exam is not None:
            exam['grade_id']=grade_id
    else:
        raise ValueError('Invalid grade action')
