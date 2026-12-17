"""Offline split conformal, one predeclared case per subject. No labels inferred by this tool."""
import json
import math
from pathlib import Path
import random
import sys

def evaluate(rows,labels,*,seed=1901):
    if len(set(labels))!=len(labels) or len(labels)<2:raise ValueError('distinct labels required')
    seen=set()
    cal=[]
    test=[]
    version=None
    for r in rows:
        subject=r['group_id'].strip()
        if not subject or subject in seen:raise ValueError('one case per subject across all splits')
        seen.add(subject)
        if r['split']=='dev':continue
        if r['split'] not in ('cal','test'):raise ValueError('unknown split')
        if not r['score_version'] or (version and r['score_version']!=version):
            raise ValueError('score version mismatch')
        version=r['score_version']
        p=r['scores']
        if (set(p)!=set(labels) or r['gold'] not in p or
                any(type(v) not in (float,int) or not 0<=v<=1 for v in p.values())
                or abs(sum(p.values())-1)>1e-6):raise ValueError('invalid score vector')
        if r['split']=='cal':cal.append(1-p[r['gold']])
        else:test.append(r)
    if len(cal)<9 or not test:raise ValueError('insufficient independent splits')
    rank=math.ceil((len(cal)+1)*.9)
    threshold=sorted(cal)[rank-1]
    results=[]
    for r in test:
        keep=[k for k in labels if 1-r['scores'][k]<=threshold]
        if type(r['eligible']) is not bool:raise ValueError('missing prerequisite check')
        results.append(dict(hit=r['gold'] in keep,size=len(keep),handoff=len(keep)!=1 or not r['eligible']))
    n=len(results)
    rng=random.Random(seed)
    hits=[int(r['hit']) for r in results]
    boot=sorted(sum(rng.choices(hits,k=n))/n for _ in range(2000))
    decided=[r for r in results if not r['handoff']]
    return dict(score_version=version,target=.9,rank=rank,threshold=threshold,cal_n=len(cal),n=n,
                coverage=sum(hits)/n,hits=sum(hits),ci95=[boot[49],boot[1949]],seed=seed,
                mean_size=sum(r['size'] for r in results)/n,handoff_rate=1-len(decided)/n,
                wrong_decisions=sum(not r['hit'] for r in decided),decided=len(decided),
                wrong_rate=sum(not r['hit'] for r in decided)/len(decided) if decided else None)

def paired(rows):
    """Score pre-frozen outputs on the same genuinely paired held-out records, including abstentions."""
    arms=('text','vocab','combined','reviewed')
    if not rows or len({r['group_id'].strip() for r in rows})!=len(rows):raise ValueError('check groups')
    out={}
    for name in arms:
        correct=abstain=wrong_accept=need=unneeded=0
        for r in rows:
            if (not r['group_id'].strip() or r['split']!='test' or not r['gold'] or not r['image_sha256']
                or not r['text_sha256'] or set(r['predictions'])!=set(arms) or type(r['must_refer']) is not bool):
                raise ValueError('missing paired reference or output')
            choice=r['predictions'][name]
            if choice is not None and (not isinstance(choice,str) or not choice.strip()):raise ValueError('invalid choice')
            abstain+=choice is None
            correct+=choice==r['gold']
            need+=r['must_refer']
            wrong_accept+=r['must_refer'] and choice is not None
            unneeded+=not r['must_refer'] and choice is None
        out[name]=dict(n=len(rows),first_correct=correct,abstain=abstain,wrong_accept=[wrong_accept,need],
                       unnecessary=[unneeded,len(rows)-need])
    return out

if __name__=='__main__':
    packet=json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))
    result=evaluate(packet['rows'],packet['labels'])
    if 'paired' in packet:
        if {r['group_id'].strip() for r in packet['rows'] if r['split']=='test'}!={r['group_id'].strip() for r in packet['paired']}:
            raise ValueError('mismatched test cohort')
        result['A']=paired(packet['paired'])
    print(json.dumps(result,ensure_ascii=False,indent=2))
