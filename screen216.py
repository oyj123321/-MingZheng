"""Select on validation only, report matched test errors separately."""
import json
from pathlib import Path
from dataset_check import digest
from dx_assets import save

MODELS = ('qwen','sz')


def measure(ref, votes):
    if len(ref)!=len(votes) or not ref:
        raise ValueError('missing pairs')
    m = [[0]*3 for _ in range(2)]
    for y,v in zip(ref,votes):
        if type(y)!=int or y not in (0,1) or type(v)!=int or v not in (0,1,2):
            raise ValueError('invalid vote')
        m[y][v]+=1
    tn,fp,a0 = m[0]
    fn,tp,a1 = m[1]
    if not sum(m[0]) or not sum(m[1]):
        raise ValueError('missing class')
    return dict(tp=tp,tn=tn,fp=fp,fn=fn,a0=a0,a1=a1,
                coverage=1-(a0+a1)/len(ref),
                balanced=(tp/sum(m[1])+tn/sum(m[0]))/2)


def select(val):
    # Abstentions count as misses in the selection score.
    good = [k for k in MODELS if val[k]['coverage']>=.90 and val[k]['balanced']>=.70]
    if not good:
        return 'none'
    return max(good,key=lambda k:val[k]['balanced'])


def evaluate(rows,models,small=None):
    keys = {r['sha'] for r in rows}
    if len(keys)!=len(rows) or any(models[k].keys()!=keys for k in MODELS):
        raise ValueError('unpaired images')
    ref, votes, trace = [],{k:[] for k in MODELS},{}
    counts = dict(both_right=0,both_wrong=0,qwen_only=0,sz_only=0,abstain=0)
    replay = {k:dict(fixed=0,broken=0,used=0,changed=0) for k in MODELS}
    for r in rows:
        h = r['sha']
        a,b = [models[k][h] for k in MODELS]
        if a['pixels']!=b['pixels'] or len(bytes.fromhex(a['pixels']))!=32:
            raise ValueError('different pixels')
        y = r['ref']['FurYellow']
        if y is None:
            continue
        ref.append(y)
        x,z = a['vote'],b['vote']
        category = ('abstain' if 2 in (x,z) else 'both_right' if x==z==y else
                    'both_wrong' if x==z else 'qwen_only' if x==y else 'sz_only')
        counts[category]+=1
        t = trace[h] = dict(category=category,reference=y)
        for k,v in zip(MODELS,[x,z]):
            votes[k].append(v)
            if small is None:
                continue
            s = small[h]['scores']
            if s is None or v==2:
                t[k]='review'
                continue
            base = int(s['coat02']>=.5)
            final = base if base==v else int(s['resnet']>=.5)
            action = 'unchanged' if base==final else 'fixed' if final==y else 'broken'
            t[k]=action
            replay[k]['used']+=1
            if action!='unchanged':
                replay[k]['changed']+=1
                replay[k][action]+=1
    return dict(n=len(ref),total=len(rows),pairs=counts,
                metrics={k:measure(ref,votes[k]) for k in MODELS},
                replay=replay if small is not None else None),trace


def run(work):
    base = work.parent/'dual214'/'validated'
    report = {}
    seen = set()
    for name,size in [('val',482),('tmc',551),('dx',891)]:
        if name!='val' and not (work/('sz-'+name+'.json')).exists():
            raise FileNotFoundError('remaining inference required')
        paths = dict(rows=base/('dx.json' if name=='dx' else 'tmc.json'),
                     qwen=work/'qwen-val.json' if name=='val' else base/(name+'-blind.json'),
                     sz=work/('sz-'+name+'.json'))
        if name!='val':
            paths['small']=base/(name+'-pred.json')
        docs = {k:json.loads(v.read_text()) for k,v in paths.items()}
        rows = [r for r in docs['rows'] if r['split']==('val' if name=='val' else 'test')]
        if len(rows)!=size or seen.intersection(r['sha'] for r in rows):
            raise ValueError('split contamination')
        seen.update(r['sha'] for r in rows)
        if docs['sz']['info']['model']!='sz':
            raise ValueError('teacher mismatch')
        if name=='val':
            if (docs['qwen']['info']['model']!='qwen' or
                    docs['qwen']['info']['prompt']!=docs['sz']['info']['prompt']):
                raise ValueError('prompt mismatch')
        elif docs['qwen']['info']['model']!='Qwen3-VL-8B-Instruct':
            raise ValueError('missing baseline')
        report[name],trace = evaluate(rows,{k:docs[k]['results'] for k in MODELS},
                                      docs.get('small',{}).get('results'))
        save(work/(name+'-trace.json'),dict(sources={k:digest(p) for k,p in paths.items()},items=trace))
        if name=='val':
            report['selected']=select(report[name]['metrics'])
            lock = work/'selection.json'
            if lock.exists() and json.loads(lock.read_text())!=report:
                raise ValueError('validation decision changed')
            save(lock,report)
    save(work/'teachers.json',report)


if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]))
