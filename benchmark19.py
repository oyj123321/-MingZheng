"""Paired A10 engineering benchmark. Run all arms before opening developer keys."""
import json
import sys
import time
from pathlib import Path
from hashlib import sha256
import assessment as a
import audit19
import planner_client

INPUT='37408ef00061b7d63de51772855e3954c4406ffde6a6590b08cb9a249c464413'
KEY='f7346e8ca1dc899142047a58463706b2772b065459cc9ff1373adfb0c3347568'
FIELDS=['E15','E16']
def load(name,digest):
    raw=Path(__file__).with_name('n19_'+name+'.json').read_text(encoding='utf8')
    if sha256(raw.encode()).hexdigest()!=digest:raise ValueError('manifest changed')
    return json.loads(raw)

def predict(row,model):
    start=time.monotonic()
    text=row['text']
    items,log,cut=a.interview(text,FIELDS,planner_client.choose if model else None)
    if cut or any(e['method']!=('model' if model else 'lexical') for e in log):
        raise RuntimeError('incomplete main model '+row['id'])
    actual={f:sorted({e['value'] for e in items if e['field']==f}) for f in FIELDS}
    return dict(values=actual,ms=round(1000*(time.monotonic()-start),2),calls=len(log) if model else 0,
                source=items)

def rank(row,main):
    started=time.monotonic()
    pick,meta=a.rank(planner_client.choose,{'目标':'核查最可能出现误报或漏报的字段',
            '原文':row['text'],'已提取':{a.TEXT[f][0]:v for f,v in main['values'].items()}},
            ['回读原文核对'+a.TEXT[f][0] for f in FIELDS])
    return dict(field=FIELDS[pick],meta=meta,ms=round(1000*(time.monotonic()-started),2))

def grade(rows,keys):
    if set(keys)!={r['id'] for r in rows} or len(keys)!=len(rows):raise ValueError('unpaired')
    out={}
    for arm in 'ABCD':
        miss=extra=wrong=hits=first=fp=good=bad=calls=fail=0
        ms=0
        for r in rows:
            ref=set(keys[r['id']].items())
            pred=r['fixed' if arm=='A' else 'main']
            actual={(k,v) for k,vals in pred['values'].items() for v in vals}
            errors={f for f,v in ref^actual}
            miss+=len(ref-actual)
            extra+=len(actual-ref)
            wrong+=bool(errors)
            bad+=len(errors)
            good+=len(FIELDS)-len(errors)
            first+=(r['rank']['field'] if arm in 'CD' else FIELDS[0]) in errors
            ms+=pred['ms']
            calls+=pred['calls']
            if arm in 'CD':
                ms+=r['rank']['ms']
                calls+=1
            if arm=='D':
                audit=r['audit']
                ms+=audit['ms']
                calls+=audit['calls']
                fail+=audit['status']!='已完成'
                issues={e['field'] for e in audit['rows'] if e['issue']} if audit['status']=='已完成' else set()
                hits+=len(issues & errors)
                fp+=len(issues-errors)
        out[arm]=dict(n=len(rows),miss=miss,extra=extra,wrong_cases=wrong,first_hit=[first,wrong],
                      ms=round(ms),calls=calls,failures=fail,
                      detected=[hits,bad] if arm=='D' else None,false_alarms=[fp,good] if arm=='D' else None)
    return out

def run():
    inputs=load('inputs',INPUT)
    rows=[]
    for r in inputs:
        fixed=predict(r,False)
        main=predict(r,True)
        rows.append(dict(id=r['id'],fixed=fixed,main=main,rank=rank(r,main)))
    print('main complete',len(rows),flush=True)
    for r,q in zip(rows,inputs):
        r['audit']=audit19.inspect(q['text'],FIELDS,r['main']['source'])
        if r['audit']['status']!='已完成':raise RuntimeError(r['audit']['status'])
    keys=dict(load('keys',KEY))
    return dict(manifest=[INPUT,KEY],ontology=a.compile_goal(a.SPEC,'A10')['fingerprint'],
                benchmark='N60 synthetic / developer keys',totals=grade(rows,keys),rows=rows)

if __name__=='__main__':
    with Path(sys.argv[1]).open('x',encoding='utf8') as out:
        report=run()
        print(report['totals'],flush=True)
        json.dump(report,out,ensure_ascii=False,indent=1)
        out.write('\n')
