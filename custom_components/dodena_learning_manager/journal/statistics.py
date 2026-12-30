"""Conservative descriptive comparison of archived exam preparation.

These observational summaries are not estimates of a method's causal effect.
"""
from collections import defaultdict
from ..grades.book import match_subject, subject_key


def grade_for(state, exam):
    grades = state.get('grade_book',{}).get('grades',{})
    key = exam.get('grade_id')
    if not key:
        candidates = [k for k,r in grades.items() if r['date']==exam['exam_date']
                      and r['kind'] in ('exam','test') and match_subject(exam['subject'],[r['subject']]) == r['subject']]
        # Do not choose between distinct examinations or content revisions.
        exams = [r for r in state.get('journal',{}).get('exams',{}).values()
                 if r['exam_date']==exam['exam_date'] and
                 match_subject(r['subject'],[subject_key(exam['subject'])]) is not None]
        key = candidates[0] if len(candidates)==1 and len(exams)==1 else None
    row = grades.get(key)
    if not row or row['kind'] not in ('exam','test') or row['date'] != exam['exam_date'] or match_subject(exam['subject'],[row['subject']]) != row['subject']:
        return None
    return {'grade_id':key,'grade':row['grade'],'kind':row['kind'],
            **({'assessment':row['assessment']} if row.get('assessment') else {}),
            'target':state.get('grade_book',{}).get('targets',{}).get(row['subject'])}


def comparisons(state, today, context=None):
    """One observation per exam and method. Exclude ambiguous grade links."""
    journal=state.get('journal',{})
    groups=defaultdict(list)
    used=set()
    for exam in sorted(journal.get('exams',{}).values(),key=lambda r:r['exam_date'],reverse=True):
        if exam['exam_date'] >= today.isoformat():
            continue
        subject=subject_key(exam['subject'])
        if context and (subject!=subject_key(context['subject']) or
                        exam['assessment']!=context['assessment'] or exam['level']!=context['level']):
            continue
        grade=grade_for(state,exam)
        if grade is None or grade['grade_id'] in used:
            continue
        used.add(grade['grade_id'])
        rows=[r for r in journal.get('activities',{}).values() if r['status']=='completed' and
              r.get('exam')==exam['exam_key'] and r.get('scope')==exam['scope'] and r['completed_on']<exam['exam_date']]
        methods={r['method'] for r in rows if r.get('method')}
        for method in methods:
            groups[(subject,exam['assessment'],exam['level'],method)].append(grade['grade'])
    return [{'subject':k[0],'assessment':k[1],'level':k[2],'method':k[3], 'exam_count':len(values),
             'average_grade':round(sum(values)/len(values),2)} for k,values in sorted(groups.items())]


def preferred_method(state, today, context):
    """Optional method tie-breaker, not a time multiplier or causal claim.

    Compare two suitable active-practice methods only after at least three
    separately graded comparable exams for each and a material difference.
    """
    options=[r for r in comparisons(state,today,context) if r['method'] in ('retrieval','application','error_correction') and r['exam_count']>=3]
    options.sort(key=lambda r:(r['average_grade'],r['method']))
    if len(options)>=2 and options[1]['average_grade']-options[0]['average_grade']>=0.5:
        return options[0]['method']
    return None
