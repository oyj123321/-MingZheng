"""Coat-02 paired label study. No deployment or training on evaluation labels."""
import argparse,hashlib,json,zipfile
from pathlib import Path
import numpy as np
import coat_features,coat_review,research
from benchmark import ROOT,sha
from train_gray import records,MAP,DIGEST

def partitions(path):
    if sha(path)!=DIGEST:raise ValueError('Unexpected images.zip')
    seen=set()
    with zipfile.ZipFile(path) as z:
        for split,n in [('train',2705),('valid',755),('test',352)]:
            part={}
            for name,code in records(z,split):
                key=hashlib.sha256(z.read(name)).hexdigest()
                if key in seen:raise ValueError('Repeated image in benchmark')
                seen.add(key)
                part[key]=(name,MAP[code])
            if len(part)!=n:raise ValueError('Unexpected split size')
            yield part

def check(train,locked):
    if set(locked)-set(train):raise ValueError('Review contains non-training images')
    original=[row[1] for row in train.values()]
    mapped=[{'灰':'灰黑','黑':'灰黑'}.get(locked.get(k),locked.get(k,row[1])) for k,row in train.items()]
    if set(mapped)!=set(coat_features.LABELS):raise ValueError('Invalid or missing category')
    return original,mapped

def fit(x,values):
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=3):
        sc=StandardScaler().fit(x)
        m=LogisticRegression(C=.1,max_iter=1600).fit(sc.transform(x),[coat_features.LABELS.index(v) for v in values])
        w=m.coef_/sc.scale_
        return w,m.intercept_-w@sc.mean_

def compare(y,old,new):
    def matrix(pred):return research.matrix(coat_features.LABELS,zip(y,pred))
    def values(pred):
        p=np.array(pred)[idx]
        g=np.array(y)[idx]
        tp=((p=='灰黑')&(g=='灰黑')).sum(1)
        return np.array([(g==p).mean(1),tp/(g=='灰黑').sum(1),tp/(p=='灰黑').sum(1)])
    rng=np.random.default_rng(901)
    idx=rng.integers(0,len(y),size=(2000,len(y)))
    with np.errstate(invalid='ignore'):
        delta=values(new)-values(old)
    intervals={}
    for key,draw in zip(('accuracy','gray_recall','gray_precision'),delta):
        valid=draw[np.isfinite(draw)]
        intervals[key]=dict(n=len(valid),ci95=np.percentile(valid,[2.5,97.5]).tolist() if len(valid) else None)
    return dict(baseline=matrix(old),reviewed=matrix(new),paired_delta=intervals,
                gained=sum(a!=g==b for g,a,b in zip(y,old,new)),
                lost=sum(a==g!=b for g,a,b in zip(y,old,new)))

def run(path,db,out,check_only=False):
    train,valid,test=partitions(path)
    locked=coat_review.corrections(db)
    old,new=check(train,locked)
    changed=sum(x!=y for x,y in zip(old,new))
    meta=dict(source=DIGEST,train=len(train),valid=len(valid),test=len(test),locked=len(locked),
              changed=changed,review_digest=hashlib.sha256(json.dumps(locked,sort_keys=True).encode()).hexdigest())
    print(meta,flush=True)
    if check_only:return meta
    if not changed:raise ValueError('No changed three-class consensus labels. No training performed.')
    with zipfile.ZipFile(path) as z:
        def features(part):return np.stack([coat_features.from_bytes(z.read(n)) for n,_ in part.values()])
        x=features(train)
        models=[fit(x,labels) for labels in (old,new)]
        for name,part in [('validation','valid'),('regression','test')]:
            data=valid if part=='valid' else test
            a=features(data)
            predictions=[[coat_features.LABELS[i] for i in (a@w.T+b).argmax(1)] for w,b in models]
            meta[name]=compare([g for _,g in data.values()],*predictions)
    dest=out/meta['review_digest']
    dest.mkdir(exist_ok=False,parents=True)
    for file,(w,b) in zip(['baseline','reviewed'],models):
        params=dict(version=coat_features.VERSION,labels=coat_features.LABELS,coef=w.tolist(),intercept=b.tolist())
        (dest/(file+'.json')).write_text(json.dumps(params,allow_nan=False),encoding='utf8')
    (dest/'summary.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    print(dest)
    return meta

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('--db',type=Path,default=ROOT/'instance'/'coat-review.sqlite')
    parser.add_argument('--out',type=Path,default=ROOT/'instance'/'paired')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    run(args.archive,args.db,args.out,args.check)
