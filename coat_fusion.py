"""Coat-06. Combine a local-colour classifier with a frozen DINOv2 head."""
import json,hashlib
from pathlib import Path
import coat_gray,coat_features,coat_transfer,coat_local

VERSION='Coat-06'

def load(path):
    import numpy as np
    raw=path.read_bytes()
    d=json.loads(raw)
    if (d['version']!=VERSION or d['labels']!=coat_features.LABELS or
        d['encoder']!=coat_transfer.ENCODERS['dino'][2] or not 0<d['gain']<=3 or
        not 0<=d['review']<=1 or len(d['heads'])!=2):
        raise ValueError('Invalid Coat-06 metadata')
    heads=[]
    for head,width in zip(d['heads'],(1260,768)):
        w,b=np.asarray(head['coef'],float),np.asarray(head['bias'],float)
        if (w.shape!=(4,width) or b.shape!=(4,) or not np.isfinite(w).all() or not np.isfinite(b).all()):
            raise ValueError('Invalid Coat-06 coefficients')
        heads.append((w,b))
    return heads,d['gain'],d['review'],hashlib.sha256(raw).hexdigest()

def probabilities(local,dino,heads,gain):
    p=coat_gray.probabilities(local,heads[:1],1)+coat_gray.probabilities(dino,heads[1:],1)
    p[...,2]*=gain
    return p/p.sum(axis=-1,keepdims=True)

def predict(crop,params):
    import numpy as np
    p=probabilities(coat_local.features(crop),coat_transfer.embed([crop],'dino')[0],*params[:2])
    if not np.isfinite(p).all():raise ValueError('Invalid Coat-06 output')
    return [dict(label=coat_features.LABELS[i],score=round(float(p[i]),6)) for i in p.argsort()[::-1]]

def fit(cache,dest,corrections=None):
    import numpy as np
    from train_gray import evaluate
    from coating import DIGEST
    from sklearn.linear_model import LogisticRegression
    from threadpoolctl import threadpool_limits
    with np.load(cache/'gray08.npz') as data:
        y,b=data['train_labels'],data['valid_labels']
        keys=data['train_keys']
    corrections=corrections or {}
    if not set(corrections)<=set(keys):raise ValueError('Not a training sample')
    target=np.array([['白','黄','灰','黑'].index(corrections[k]) if k in corrections else v for k,v in zip(keys,y)])
    if set(target)!={0,1,2,3}:raise ValueError('Insufficient classes')
    heads=[]
    valid=[]
    with threadpool_limits(limits=3):
        for name in ['local07','dino07']:
            with np.load(cache/(name+'.npz')) as d:
                if not np.array_equal(d['y'],np.minimum(y,2)) or not np.array_equal(d['b'],np.minimum(b,2)):
                    raise ValueError('Split order mismatch')
                x=d['x'].astype(float)
                valid.append(d['a'].astype(float))
            mu=x.mean(0)
            std=np.maximum(x.std(0),1e-6)
            model=LogisticRegression(C=.001,max_iter=1000).fit((x-mu)/std,target)
            w=model.coef_/std
            heads.append((w,model.intercept_-w@mu))
    gain=1.55
    p=probabilities(*valid,heads,gain)
    metrics=evaluate(p,np.minimum(b,2))
    threshold=max(t/100 for t in range(101) if np.mean(p[b>=2,2]>=t/100)>=.85)
    data=dict(version=VERSION,source=DIGEST,labels=coat_features.LABELS,encoder=coat_transfer.ENCODERS['dino'][2],
              valid=metrics,train=len(y),review=threshold,gain=gain,c=.001,reviewed=len(corrections),
              review_digest=hashlib.sha256(json.dumps(corrections,sort_keys=True).encode()).hexdigest(),
              heads=[dict(coef=w.tolist(),bias=bias.tolist()) for w,bias in heads])
    tmp=dest.with_suffix('.part')
    tmp.write_text(json.dumps(data,allow_nan=False),encoding='utf8')
    if not np.allclose(p,probabilities(*valid,*load(tmp)[:2])):raise ValueError('Export mismatch')
    tmp.replace(dest)
    print(VERSION,metrics,threshold,flush=True)

if __name__=='__main__':
    import argparse,numpy as np,vision,train_gray,train_transfer,train_coat,coat_review
    from benchmark import ROOT
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--reviews',type=Path)
    args=cli.parse_args()
    locked=coat_review.corrections(args.reviews) if args.reviews else {}
    if args.reviews and not locked:cli.error('No locked teacher consensus')
    cache=ROOT/'instance'
    train_gray.extract(args.archive,cache/'gray08.npz')
    (x,y),(a,b)=train_coat.dataset(args.archive,coat_local.from_bytes)
    np.savez(cache/'local07.npz',x=x,y=y,a=a,b=b)
    train_transfer.extract(args.archive,'dino')
    fit(cache,vision.DIR/('coat06-reviewed.json' if args.reviews else 'coat06.json'),locked)
