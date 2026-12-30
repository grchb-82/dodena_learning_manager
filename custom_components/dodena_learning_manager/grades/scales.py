"""School-specific grading rules; original assessments and normalized grades.

The IHK integer-point table follows IHK Heilbronn-Franken, "Notenschlüssel
Prüfungen", 20 January 2026. A decimal point value is interpolated between
adjacent integer results; a custom threshold table uses the matching band.
"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

# Minimum points for each tenth-grade from 1.0 through 6.0 (inclusive).
IHK_MINIMUMS = (
    100,98,96,94,92,91,90,89,88,87,85,84,83,82,81,79,78,77,75,74,
    72,71,70,68,67,65,63,62,60,58,56,55,53,51,50,48,46,44,42,40,
    38,36,34,32,30,25,20,15,10,5,0,
)
SCALES = ('grade', 'points')
DEFAULT = {'scale':'grade', 'trend_step':0.3, 'point_bands':[], 'overrides':[]}


def number(value, low, high):
    if type(value) not in (int,float,str):
        raise ValueError('Invalid assessment number')
    raw=str(value).strip().replace(',','.')
    if len(raw)>32 or not re.fullmatch(r'\d+(?:\.\d+)?',raw):
        raise ValueError('Invalid assessment number')
    try:
        result=Decimal(raw)
    except InvalidOperation:
        raise ValueError('Invalid assessment number') from None
    if not result.is_finite() or not Decimal(str(low))<=result<=Decimal(str(high)):
        raise ValueError('Assessment out of range')
    return result


def normalized_school(name):
    if not isinstance(name,str) or len(name)>100 or any(ord(c)<32 for c in name):
        raise ValueError('Invalid school name')
    return ' '.join(name.split())


def _bands(raw):
    if not isinstance(raw,list) or len(raw)>101:
        raise ValueError('Invalid point bands')
    result=[]
    for row in raw:
        if not isinstance(row,(list,tuple)) or len(row)!=2:
            raise ValueError('Invalid point band')
        p,g=number(row[0],0,100),number(row[1],1,6)
        result.append([float(p),float(g)])
    result.sort(key=lambda r:r[0],reverse=True)
    if result and (result[-1][0]!=0 or any(a[0]<=b[0] or a[1]>b[1]
                         for a,b in zip(result,result[1:]))):
        raise ValueError('Point bands must cover zero and be monotonic')
    return result


def _rule(raw, defaults):
    if not isinstance(raw,dict) or set(raw)-{'scale','trend_step','point_bands'}:
        raise ValueError('Invalid grading rule')
    result={**defaults,**raw}
    if result['scale'] not in SCALES:
        raise ValueError('Invalid assessment scale')
    result['trend_step']=float(number(result['trend_step'],0,0.5))
    result['point_bands']=_bands(result['point_bands'])
    return result


def validated_policy(raw):
    from .book import subject_key
    if not isinstance(raw,dict) or set(raw)-set(DEFAULT):
        raise ValueError('Invalid school assessment settings')
    base=_rule({k:v for k,v in raw.items() if k!='overrides'},
               {k:v for k,v in DEFAULT.items() if k!='overrides'})
    overrides=raw.get('overrides',[])
    if not isinstance(overrides,list) or len(overrides)>100:
        raise ValueError('Invalid grading overrides')
    out=[]; seen=set()
    for entry in overrides:
        if not isinstance(entry,dict) or set(entry)-{'subject','level','scale','trend_step','point_bands'}:
            raise ValueError('Invalid grading override')
        if 'subject' in entry and not isinstance(entry['subject'],str):
            raise ValueError('Invalid subject override')
        subject=subject_key(entry['subject']) if entry.get('subject') else ''
        level=entry.get('level','')
        if level not in ('','G','M','E') or not (subject or level) or (subject,level) in seen:
            raise ValueError('Invalid or duplicate grading override')
        seen.add((subject,level))
        changes={k:v for k,v in entry.items() if k not in ('subject','level')}
        # Keep only explicit overrides, so editing the school default still applies.
        checked=_rule(changes,base)
        out.append({'subject':subject,'level':level,**{k:checked[k] for k in changes}})
    return {**base,'overrides':out}


def school_policy(config, profile):
    name=normalized_school(profile.get('grading_school',''))
    stored=config.get('grading_schools',{}).get(name.casefold(),{}) if name else {}
    return validated_policy(stored)


def subject_level(profile, subject):
    from .book import subject_key
    key=subject_key(subject)
    levels=profile.get('subject_levels',{})
    return next((v for k,v in levels.items() if subject_key(k)==key),
                profile.get('education_level','auto'))


def effective_rule(policy, profile, subject):
    from .book import subject_key
    level=subject_level(profile,subject)
    key=subject_key(subject)
    result={k:v for k,v in policy.items() if k!='overrides'}
    # General level, subject, and finally subject+level. Independent of input order.
    overrides=policy.get('overrides',[])
    for wanted in (('',level),(key,''),(key,level)):
        for override in overrides:
            if (override['subject'],override['level'])==wanted:
                result.update({k:v for k,v in override.items() if k not in ('subject','level')})
    return result


def _ihk_integer(points):
    return next(Decimal(10+i)/10 for i,minimum in enumerate(IHK_MINIMUMS) if points>=minimum)


def points_grade(points, bands):
    if bands:
        return next(Decimal(str(grade)) for minimum,grade in bands if points>=Decimal(str(minimum)))
    lower=int(points)
    first=_ihk_integer(lower)
    if points==lower:
        return first
    return first+(_ihk_integer(lower+1)-first)*(points-lower)


def assessment(value, scale='grade', rule=None, *, school='', level='auto'):
    """An explicit scale avoids interpreting a legacy grade of 2 as two points."""
    rule=rule or DEFAULT
    if scale not in SCALES or type(value) not in (str,int,float):
        raise ValueError('Invalid assessment')
    original=str(value).strip()
    if not original or len(original)>32:
        raise ValueError('Invalid assessment')
    if scale=='points':
        decimal=number(original,0,100)
        grade=points_grade(decimal,rule['point_bands'])
    else:
        raw=original.replace('−','-')
        match=re.fullmatch(r'([1-6])\s*([+-])',raw)
        if match:
            delta=Decimal(str(rule['trend_step']))
            grade=Decimal(match[1])+(-delta if match[2]=='+' else delta)
            # Endpoints remain within the 1–6 grade scale.
            grade=max(Decimal(1),min(Decimal(6),grade))
        else:
            grade=number(raw,1,6)
    return {'scale':scale,'original':original,'grade':float(grade),
            'school':school,'level':level,
            'rule':{'trend_step':rule['trend_step'],'point_bands':deepcopy(rule['point_bands'])}}


def for_subject(config,profile,subject,value,scale='grade'):
    rule=effective_rule(school_policy(config,profile),profile,subject)
    return assessment(value,scale,rule,school=profile.get('grading_school',''),
                      level=subject_level(profile,subject))


def same_input(stored,value,scale):
    return bool(stored and stored.get('scale')==scale and stored.get('original')==str(value).strip())
