"""Prepare a question-only packet or run/reuse isolated legacy engineering suites."""
import argparse
from pathlib import Path
import subprocess
import sys
from hashlib import sha256

import experiment21 as e

JOBS={'T24':'testset17.py','G24':'geometry19.py','D40':'benchmark18.py','N60':'benchmark19.py'}

def prepare(folder,rows):
    folder.mkdir(parents=True,exist_ok=False)
    e.save(folder/'questions.json',dict(cohort=e.batch(rows),items=[
        dict(sample=r['id'],material=e.visible(r),actions=e.choices(r)) for r in rows]))
    e.save(folder/'slots.json',dict(design=e.DESIGN,slots=[
        dict(stratum=k,index=i+1) for k,n in e.DESIGN['strata'].items() for i in range(n)]))

def regression(folder,jobs,resume=False):
    folder.mkdir(parents=True,exist_ok=resume)
    manifest=folder/'index.json'
    files=[f for f in e.ROOT.iterdir() if f.suffix in ('.py','.json') and f.is_file()
           and not f.name.startswith(('dx_','test_'))]
    record=dict(code={f.name:sha256(f.read_bytes()).hexdigest() for f in files},
                engine=e.fingerprint(e.DEV,['fixed','model']),jobs=jobs)
    if resume:
        if e.load(manifest)!=record:raise ValueError('changed suite')
    else:e.save(manifest,record)
    status={}
    for job in jobs:
        done=folder/(job+'-complete.json')
        if done.exists():
            info=e.load(done)
            if info['hash']!=e.digest(e.read(folder/info['name'])):raise ValueError('result changed')
            status[job]='cached'
            continue
        attempt=1
        while (folder/f'{job}-{attempt}.json').exists():attempt+=1
        out=folder/f'{job}-{attempt}.json'
        p=subprocess.run([sys.executable,'-B',str(e.ROOT/JOBS[job]),str(out)])
        if p.returncode:
            status[job]='failed'
        else:
            e.save(done,dict(name=out.name,hash=e.digest(e.read(out))))
            status[job]='complete'
        e.save(folder/'progress.json',status)
    return status

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','regress'])
    p.add_argument('folder',type=Path)
    p.add_argument('--blind')
    p.add_argument('--jobs',choices=list(JOBS),nargs='+',default=list(JOBS))
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.action=='prepare':prepare(args.folder,e.cohort(args.blind))
    else:
        status=regression(args.folder,args.jobs,args.resume)
        print(status)
        if 'failed' in status.values():sys.exit(1)
