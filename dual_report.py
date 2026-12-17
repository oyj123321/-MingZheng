"""Only validated aggregate statistics leave the research workspace."""
import json
from pathlib import Path
from flask import jsonify

BASE = ('dx10','coat02','resnet','raw_dx10','raw_coat02')
PAIRED = ('teacher','majority','guided','paired_coat02')
CLEAN = dict(raw=6719,unique=6575,duplicate_groups=134,cross_split=80,conflicting_groups=99,
             cross_db=0,unknown_boxes=7,excluded=462,train=5224,val=482,test=551,dx_test=891)


def number(x,limit,low=0,kind=int):
    if type(x) not in ((int,float) if kind==float else (int,)) or not low<=x<=limit:
        raise ValueError('invalid value')
    return x


def cohort(doc,total):
    c = {k:number(doc['count'][k],total) for k in ('total','roi','eligible','verify','agree','missing','abstain')}
    n = c['verify']+c['agree']
    valid = n+c['abstain']
    if c['total']!=total or valid+c['missing']!=c['eligible'] or not 0<n<=valid<=c['roi']:
        raise ValueError('invalid cohort')
    scores = {}
    for name in (*BASE,*PAIRED,'Crack','Toothmark'):
        expected = n if name in PAIRED else valid if name in BASE else c['roi']
        s = doc['scores'][name]
        x = number(s['n'],expected,expected)
        p = number(s['positive'],x)
        row = dict(n=x,positive=p,correct=number(s['correct'],x))
        for m in ('auc','ba'):
            if p in (0,x) or (m=='auc' and name in ('teacher','majority','guided')):
                if s[m] is not None:
                    raise ValueError('undefined metric')
                row[m] = None
            else:
                row[m] = number(s[m],1,kind=float)
        scores[name] = row
    for group in (BASE,PAIRED):
        if len({scores[k]['positive'] for k in group})!=1:
            raise ValueError('unpaired support')
    d = doc['delta']
    delta = {k:number(d[k],1,-1,float) for k in ('low','high','change')}
    delta.update({k:number(d[k],n) for k in ('improved','worse')})
    diff = scores['guided']['correct']-scores['majority']['correct']
    if (delta['improved']+delta['worse']>n or delta['improved']-delta['worse']!=diff
            or abs(delta['change']-diff/n)>1e-9 or delta['low']>delta['high']):
        raise ValueError('invalid paired difference')
    return dict(scores=scores,count=c,delta=delta)


def summary(doc):
    if doc['version']!='2.1.5':
        raise ValueError('invalid release')
    clean = {k:number(doc['clean'][k],v,v) for k,v in CLEAN.items()}
    return dict(ready=True,version='2.1.5',clean=clean,
                tmc=cohort(doc['tmc'],clean['test']),dx=cohort(doc['dx'],clean['dx_test']))


def install(app):
    @app.get('/api/dual215')
    def dual215():
        try:
            path = Path(__file__).with_name('dual215.results.json')
            return jsonify(summary(json.loads(path.read_text(encoding='utf8'))))
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            return jsonify(ready=False),503
