"""Train a coating classifier on the training partition. Selection uses valid only."""
import hashlib,io,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
import coat_gray,coat_features
from coating import DIGEST, MAP
from benchmark import sha, ROOT

def records(z,split):
    for name in sorted(n for n in z.namelist() if '/'+split+'/images/' in n and n.endswith('.jpg')):
        rows=z.read(name.replace('/images/','/labels/')[:-4]+'.txt').decode().strip().splitlines()
        if len(rows)!=1:continue
        code=rows[0].split()[0]
        if code in MAP:yield name,code

def extract(path,cache):
    import cv2
    cv2.setNumThreads(1)
    if sha(path)!=DIGEST:raise ValueError('Unexpected images.zip')
    seen=set()
    parts={}
    with zipfile.ZipFile(path) as z:
        for split in ['train','valid']:
            features,labels,keys=[],[],[]
            for name,code in records(z,split):
                raw=z.read(name)
                key=hashlib.sha256(raw).hexdigest()
                if key in seen:continue
                seen.add(key)
                im=Image.open(io.BytesIO(raw)).convert('RGB')
                im.thumbnail((448,448))
                features.append(np.hstack([coat_features.features(im),coat_gray.features(im)]))
                labels.append(['4','2','0','1'].index(code))
                keys.append(key)
                if len(keys)%500==0:print(split,len(keys),flush=True)
            parts[split]=np.stack(features)
            parts[split+'_labels']=np.array(labels)
            parts[split+'_keys']=np.array(keys)
    cache.parent.mkdir(parents=True,exist_ok=True)
    np.savez(cache,**parts)
def evaluate(p,y):
    guess=p.argmax(1)
    cells=np.bincount(y*3+guess,minlength=9).reshape(3,3)
    f=2*cells.diagonal()/(cells.sum(1)+cells.sum(0))
    return dict(accuracy=float(np.mean(guess==y)),macro=float(f.mean()),gray_f1=float(f[2]),
                precision=float(cells[2,2]/max(1,cells[:,2].sum())),recall=float(cells[2,2]/cells[2].sum()))

def fit(x,y,c,scale):
    from sklearn.linear_model import LogisticRegression
    mu=x.mean(0)
    mult=np.r_[np.ones(615),np.full(x.shape[1]-615,scale)]/np.maximum(x.std(0),1e-6)
    model=LogisticRegression(C=c,max_iter=1200).fit((x-mu)*mult,y)
    w=model.coef_*mult
    return w,model.intercept_-w@mu

def choose(cache,out,corrections=None):
    import json
    from threadpoolctl import threadpool_limits
    with np.load(cache) as d:
        x,a=d['train'].astype(float),d['valid'].astype(float)
        y,b=d['train_labels'],np.minimum(2,d['valid_labels'])
        train_keys=d['train_keys']
    corrections=corrections or {}
    if not set(corrections)<=set(train_keys):raise ValueError('Not a training sample')
    for i,key in enumerate(train_keys):
        if key in corrections:y[i]=['白','黄','灰','黑'].index(corrections[key])
    if set(y)!={0,1,2,3}:raise ValueError('Insufficient classes')
    binary=np.minimum(2,y)
    with threadpool_limits(limits=3):
        base=fit(x,binary,.1,0)
        reference=evaluate(coat_gray.probabilities(a,[base],1),b)
        print('baseline',reference,flush=True)
        best=-1
        for scale in [0,.5,1.5]:
            for c in [.003,.01,.03]:
                trio=fit(x,binary,c,scale)
                fine=fit(x,y,c,scale)
                for heads in [[trio,fine],[base,trio,fine],[base,fine]]:
                    for gain in [1,1.1,1.2,1.35,1.5,1.7,2]:
                        p=coat_gray.probabilities(a,heads,gain)
                        m=evaluate(p,b)
                        if (m['accuracy']<reference['accuracy']-.01 or m['macro']<reference['macro']
                            or m['precision']<reference['precision']-.03):continue
                        score=.4*m['gray_f1']+.3*m['accuracy']+.2*m['macro']+.1*m['recall']
                        if score>best:
                            best=score
                            winner=(heads,gain,m,c,scale,p)
        if best<0:raise ValueError('No qualifying fit')
        heads,gain,m,c,scale,p=winner
        # Supplemental review trigger only. Do not change top-1 decisions.
        threshold=max(t/100 for t in range(101) if np.mean(p[b==2,2]>=t/100)>=.85)
        print('candidate',m,c,scale,gain,len(heads),threshold,flush=True)
        data=dict(version=coat_gray.VERSION,source=DIGEST,labels=coat_features.LABELS,
                  valid=m,train=len(y),review=threshold,gain=gain,c=c,scale=scale,
                  reviewed=len(corrections),review_digest=hashlib.sha256(json.dumps(corrections,sort_keys=True).encode()).hexdigest(),
                  heads=[dict(coef=w.tolist(),bias=bias.tolist()) for w,bias in heads])
        out.parent.mkdir(exist_ok=True,parents=True)
        tmp=out.with_suffix('.part')
        tmp.write_text(json.dumps(data,allow_nan=False),encoding='utf8')
        loaded=coat_gray.load(tmp)
        if not np.allclose(p,coat_gray.probabilities(a,*loaded[:2])):raise ValueError('Export mismatch')
        tmp.replace(out)
if __name__=='__main__':
    import argparse,vision,coat_review
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--reviews',type=Path,help='Optional train-only SQLite review library')
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    cache=ROOT/'instance'/'gray08.npz'
    locked=coat_review.corrections(args.reviews) if args.reviews else {}
    if args.reviews and not locked:cli.error('No locked teacher consensus')
    dest=args.out or vision.DIR/('coat05-reviewed.json' if args.reviews else 'coat05.json')
    extract(args.archive,cache)
    choose(cache,dest,locked)
