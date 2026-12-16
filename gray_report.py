"""Fixed 352-image comparison. No learning, calibration or label editing here."""
import argparse,hashlib,io,zipfile
from pathlib import Path
from PIL import Image
from benchmark import ROOT,sha,save
import coat_fusion,coat_features,coat_gray,research,vision
from coating import DIGEST, MAP

def metrics(rows,threshold):
    labels=coat_features.LABELS
    def matrix(key):
        return research.matrix(labels,[(r['gold'],r[key]) for r in rows])
    s=matrix('pred')
    s.update(baseline=matrix('old'),versions=['Coat-02','Coat-06'],
             gained=sum(r['pred']==r['gold']!=r['old'] for r in rows),
             lost=sum(r['old']==r['gold']!=r['pred'] for r in rows),
             gray_review=dict(threshold=threshold,count=sum(r['review'] for r in rows),
                    hits=sum(r['review'] and r['gold']=='灰黑' for r in rows)))
    s['fine']={k:dict(n=sum(r['source']==k for r in rows),
                      hits=sum(r['source']==k and r['pred']=='灰黑' for r in rows)) for k in ['灰','黑']}
    return s

def run(path,out,weights,first):
    import torch
    torch.set_num_threads(4)
    if sha(path)!=DIGEST:raise ValueError('Unexpected images.zip')
    params=coat_fusion.load(weights)
    other=coat_gray.load(first)
    old=coat_features.load(vision.DIR/'coat02.json')
    rows=[]
    skipped=dict(multiple=0,unmapped=0)
    seen=set()
    with zipfile.ZipFile(path) as z:
        development={hashlib.sha256(z.read(n)).digest() for n in z.namelist()
                     if ('/train/images/' in n or '/valid/images/' in n) and n.endswith('.jpg')}
        names=sorted(n for n in z.namelist() if '/test/images/' in n and n.endswith('.jpg'))
        for i,n in enumerate(names,1):
            lines=z.read(n.replace('/images/','/labels/')[:-4]+'.txt').decode().strip().splitlines()
            if len(lines)!=1:
                skipped['multiple']+=1
                continue
            code=lines[0].split()[0]
            if code not in MAP:
                skipped['unmapped']+=1
                continue
            raw=z.read(n)
            digest=hashlib.sha256(raw).digest()
            if digest in development:raise ValueError('Partition overlap')
            seen.add(digest)
            im=Image.open(io.BytesIO(raw)).convert('RGB')
            im.thumbnail((448,448))
            before=coat_features.predict(im,old)[0]['label']
            result=coat_fusion.predict(im,params)
            candidate=coat_gray.predict(im,other)[0]['label']
            gray=next(r['score'] for r in result if r['label']=='灰黑')
            rows.append(dict(id=i,gold=MAP[code],source={'0':'灰','1':'黑'}.get(code,MAP[code]),
                        old=before,coat05=candidate,pred=result[0]['label'],gray=gray,review=gray>=params[2]))
    if len(rows)!=352 or len(names)!=578:raise ValueError('Unexpected test split')
    s=metrics(rows,params[2])
    s['coat05']=research.matrix(s['labels'],[(r['gold'],r['coat05']) for r in rows])
    s.update(skipped=skipped,total=len(names),unique=len(seen),rejected=0)
    print(s['cells'],s['accuracy'],s['macro'],s['metrics'][2],s['gray_review'],s['fine'],s['gained'],s['lost'])
    save(out,'coating',dict(summary=s,rows=rows,source='jack chen · tongue · Zenodo 20970467 · CC BY 4.0',
        reference='https://doi.org/10.5281/zenodo.20970467',model='Coat-06',sha256=DIGEST,
        coat05_weights=other[3],weights=params[3],baseline_weights=old[2],mapping=MAP,split='test'),
        ['coat_features','coat_gray','coat_fusion','coat_local','coat_transfer','train_gray','research','gray_report','coating'],['pillow','numpy','opencv-python-headless','scikit-learn'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--out',type=Path,default=ROOT/'instance'/'research')
    cli.add_argument('--weights',type=Path,default=vision.DIR/'coat06.json')
    cli.add_argument('--first',type=Path,default=vision.DIR/'coat05.json')
    args=cli.parse_args()
    run(args.archive,args.out,args.weights,args.first)
