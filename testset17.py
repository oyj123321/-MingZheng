"""T24 is a synthetic one-shot extractor check. Score after both arms have finished."""
from hashlib import sha256
from pathlib import Path
import json
import sys
import time
import assessment

ROOT=Path(__file__).parent
INPUTS='aa8b570688314364f49a512330c0ff33d291d607a8032a28eff32303e64f517c'
KEYS='178432bd3c3175135fda289a3d47182a5e2f185dd7d942d4a201e07d6ec8c34b'

def load(name,expected):
    data=(ROOT/name).read_text(encoding='utf8')
    if sha256(data.encode()).hexdigest()!=expected:
        raise ValueError('Frozen set changed')
    return json.loads(data)

def predict(rows,choose):
    arm={}
    for row in rows:
        tic=time.monotonic()
        items,trace,cut=assessment.interview(row['text'],['E15','E16'],choose)
        if cut or len(trace)!=2 or any(t['method']!=('model' if choose else 'lexical') for t in trace):
            raise RuntimeError('Incomplete or degraded run')
        arm[row['id']]=dict(actual={i['field']:i['value'] for i in items},
                            ms=round((time.monotonic()-tic)*1000,3))
    return arm

def grade(arm,keys):
    if set(arm)!=set(keys):raise ValueError('Unpaired')
    miss=extra=wrong=0
    for k,row in arm.items():
        a=set(row['actual'].items())
        b=set(keys[k].items())
        miss+=len(b-a)
        extra+=len(a-b)
        wrong+=a!=b
    return dict(miss=miss,extra=extra,wrong=wrong,n=len(keys),
                ms=round(sum(row['ms'] for row in arm.values()),3))

if __name__=='__main__':
    import planner_client
    rows=load('t17_inputs.json',INPUTS)
    baseline=predict(rows,None)
    start=time.monotonic()
    _,log,_=assessment.interview('今天出门带了书',['E15'],planner_client.choose)
    if log[0]['method']!='model':raise RuntimeError('No model')
    warm=round(1000*(time.monotonic()-start))
    model=predict(rows,planner_client.choose)
    keys=load('t17_keys.json',KEYS)
    totals=dict(fixed=grade(baseline,keys),model=grade(model,keys))
    print(totals)
    report=dict(inputs=INPUTS,keys=KEYS,warm_ms=warm,model=log[0]['meta']['model'],
                totals=totals,rows=dict(fixed=baseline,model=model))
    with Path(sys.argv[1]).open('x',encoding='utf8') as out:
        json.dump(report,out,ensure_ascii=False,indent=2)
        out.write('\n')
