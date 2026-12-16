"""Exploratory whole-image classification on a mapped detection subset."""
from pathlib import Path
import argparse,hashlib,zipfile
import vision,research
from benchmark import save,sha,ROOT

DIGEST='acfead7112b7cb6e506028f74dead326b1c0ce31f598c67b5675ccfb09cf56d7'
MAP={'0':'灰黑','1':'灰黑','2':'黄','4':'白'}

def run(path,out):
    if sha(path)!=DIGEST:raise ValueError('Zenodo 20970467 images.zip SHA-256 mismatch')
    if not vision.has_coat():raise ValueError('Run python train_coat.py first')
    rows=[]
    skipped={'multiple':0,'unmapped':0}
    seen=set()
    with zipfile.ZipFile(path) as z:
        development={hashlib.sha256(z.read(n)).digest() for n in z.namelist()
                     if ('/train/images/' in n or '/valid/images/' in n) and n.endswith('.jpg')}
        names=sorted(n for n in z.namelist() if '/test/images/' in n and n.endswith('.jpg'))
        if len(names)!=578:raise ValueError('test size')
        for i,name in enumerate(names,1):
            lab=name.replace('/images/','/labels/').removesuffix('.jpg')+'.txt'
            lines=z.read(lab).decode().strip().splitlines()
            if len(lines)!=1:
                skipped['multiple']+=1
                continue
            code=lines[0].split()[0]
            if code not in MAP:
                skipped['unmapped']+=1
                continue
            raw=z.read(name)
            digest=hashlib.sha256(raw).digest()
            if digest in development:raise ValueError('Identical test and development files')
            seen.add(digest)
            result=vision.analyze(raw,[0,0,1000,1000],compare_coat=True)
            warning=result.get('warning','')
            if warning and not warning.startswith(('框选区','区域过暗','缺少足够')):raise RuntimeError(warning)
            pred='未定' if warning else result['models']['tongue_coat_color'][0]['label']
            old='未定' if warning else result['baseline']['tongue_coat_color'][0]['label']
            rows.append(dict(id=i,gold=MAP[code],pred=pred,old=old,error=warning))
            if len(rows)%50==0:print(len(rows),flush=True)
    summary=research.matrix(vision.TASKS['tongue_coat_color'][1],[(r['gold'],r['pred']) for r in rows])
    summary['baseline']=research.matrix(vision.TASKS[vision.COAT][1],[(r['gold'],r['old']) for r in rows])
    summary['gained']=sum(r['pred']==r['gold']!=r['old'] for r in rows)
    summary['lost']=sum(r['old']==r['gold']!=r['pred'] for r in rows)
    summary.update(skipped=skipped,total=len(names),unique=len(seen),rejected=sum(bool(x['error']) for x in rows))
    print(summary,flush=True)
    save(out,'coating',dict(summary=summary,rows=rows,source='jack chen · tongue · Zenodo 20970467 · CC BY 4.0',
        reference='https://doi.org/10.5281/zenodo.20970467',model=vision.active_version(),sha256=DIGEST,
        weights=vision.digests()[vision.COAT],baseline_weights=vision.TASKS[vision.COAT][0],mapping=MAP,split='test'),
        ['vision','research','coating','coat_features','train_coat'],['torch','pillow','numpy'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--out',type=Path,default=ROOT/'instance'/'research')
    args=cli.parse_args()
    run(args.archive,args.out)
