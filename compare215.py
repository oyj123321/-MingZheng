"""Join by image SHA only after freezing both branches. Private traces + public counts."""
import json
from pathlib import Path

import numpy as np
from scipy.stats import rankdata
from audit215 import identity
from dataset_check import digest, TMC_SHA
from models import FILES
from vision import COAT, WEIGHTS
from dx_assets import save, ARCHIVE, LOCK

TOOLS = ('dx10','coat02','resnet')
BINARY = ('dx10','Crack','Toothmark')


def decision(k,v):
    return int(v >= (0 if k in BINARY else .5))


def route(scores,vote):
    # Frozen tool replay. Only inspect a second colour tool on teacher/student conflicts.
    if scores is None or vote==2:
        return None,'missing' if scores is None else 'abstain'
    if vote not in (0,1):
        raise ValueError('invalid teacher vote')
    student = decision('coat02',scores['coat02'])
    if vote==student:
        return vote,'agree'
    second = decision('resnet',scores['resnet'])
    return second,'verify'


def metric(pairs,tool):
    if not pairs:
        return dict(n=0,positive=0,auc=None,ba=None,correct=0)
    y,v = map(np.asarray,zip(*pairs))
    if not np.isfinite(v).all() or not set(y)<={0,1}:
        raise ValueError('invalid input')
    y = y.astype(bool)
    pos = int(y.sum())
    neg = len(y)-pos
    yes = v >= (0 if tool in BINARY else .5)
    auc = ba = None
    if pos and neg:
        if tool not in ('guided','majority','teacher'):
            auc = float((rankdata(v)[y].sum()-pos*(pos+1)/2)/(pos*neg))
        ba = float((yes[y].mean()+(~yes[~y]).mean())/2)
    return dict(n=len(y),positive=pos,auc=auc,ba=ba,correct=int((yes==y).sum()))


def paired_delta(pairs):
    # Paired image-level bootstrap, exploratory only. No participant IDs available in TMC.
    if not pairs:
        return None
    arr = np.array(pairs)
    delta = (arr[:,1]==arr[:,0]).astype(float)-(arr[:,2]==arr[:,0])
    rng = np.random.default_rng(215)
    means = rng.choice(delta,size=(2000,len(delta))).mean(1)
    lo,hi = np.quantile(means,[.025,.975])
    return dict(change=float(delta.mean()),low=float(lo),high=float(hi),
                improved=int((delta>0).sum()),worse=int((delta<0).sum()))


def summarize(rows,results,blind):
    keys = {r['sha'] for r in rows}
    if len(rows)!=len(keys) or keys!=results.keys() or keys!=blind.keys():
        raise ValueError('unpaired evidence')
    traces = {}
    names = (*TOOLS,'Crack','Toothmark','raw_dx10','raw_coat02','guided','majority','teacher','paired_coat02')
    pairs = {k:[] for k in names}
    count = dict(total=len(rows),roi=0,eligible=0,agree=0,verify=0,abstain=0,missing=0)
    delta = []
    for r in rows:
        key = r['sha']
        ref = r['ref']
        y = ref['FurYellow']
        p = results[key]
        s = p['scores']
        vote = blind[key]['vote']
        if type(vote)!=int or vote not in (0,1,2):
            raise ValueError('invalid vote')
        if s is not None:
            if not p['box'] or not p['mask']:
                raise ValueError('no ROI evidence')
            count['roi'] += 1
            for k in ('Crack','Toothmark'):
                pairs[k].append((ref[k],s[k]))
        if y is None:
            continue
        count['eligible'] += 1
        pred,action = route(s,vote)
        count[action] += 1
        traces[key] = dict(action=action,guided=pred,reference=y,
                           tools=['tom','coat02','resnet'] if action=='verify' else
                                 ['tom','coat02'] if action=='agree' else ['tom'])
        if s is None:
            continue
        for k in TOOLS:
            pairs[k].append((y,s[k]))
        for k in TOOLS[:2]:
            pairs['raw_'+k].append((y,p['raw'][k]))
        if pred is not None:
            majority = int(sum(decision(k,s[k]) for k in TOOLS)>=2)
            pairs['guided'].append((y,pred))
            pairs['teacher'].append((y,vote))
            pairs['majority'].append((y,majority))
            pairs['paired_coat02'].append((y,s['coat02']))
            delta.append((y,pred,majority))
    return dict(count=count,delta=paired_delta(delta),
                scores={k:metric(v,k.removeprefix('raw_')) for k,v in pairs.items()}),traces


# Byte hashes from the actual blind run, before final whitespace cleanup.
# This identifies an archived run, without rewriting its worker or result metadata.
FROZEN_BLIND = dict(identity(),
    worker='8dc0fe852046d93d8a43492f13f72ff9606a6fc518b0f414f232e3fd92dd3a56',
    adapter='2f8f7b701822cc64483d951c82e9a70bf926f6e7bba21a5f09d3c9a791a67c02')


def compare(out):
    def read(name):
        return json.loads((out/(name+'.json')).read_text('utf8'))
    report = dict(version='2.1.5',clean=read('counts'))
    for name,sha in [('tmc',TMC_SHA),('dx',ARCHIVE)]:
        rows = [r for r in read(name) if r['split']=='test']
        pred,blind = read(name+'-pred'),read(name+'-blind')
        tools = dict(tom=FILES['TOM_S.pth'],dx10=LOCK['ridge.npz'],
                     coat02='204b3bd462a7b092abc96d1283b8a643167703955a6668874f8924e3dd9df233',
                     resnet=WEIGHTS[COAT][0])
        if (pred['info']['manifest']!=digest(out/(name+'.json')) or pred['info']['archive']!=sha
                or pred['info']['tools']!=tools or pred['info']['protocol']!='215.1' or blind['info'] not in (identity(),FROZEN_BLIND)):
            raise ValueError('stale evidence')
        for row in rows:
            key = row['sha']
            evidence = blind['results'][key]
            if (len(bytes.fromhex(evidence['pixels']))!=32 or evidence['tokens']<=0
                    or row.get('reasons') or row['split']!='test'):
                raise ValueError('invalid evidence')
        summary,traces = summarize(rows,pred['results'],blind['results'])
        report[name] = summary
        sources = {k:digest(out/(name+k+'.json')) for k in ('','-pred','-blind')}
        save(out/(name+'-trace.json'),dict(sources=sources,trace=traces))
    save(out/'dual-summary.json',report)


if __name__=='__main__':
    import sys
    compare(Path(sys.argv[1]))
