"""Train using train/valid only. Feature caches go to instance/."""
import argparse,hashlib,io,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from benchmark import ROOT,sha
from coating import DIGEST,MAP
from coat_features import LABELS
from coat_transfer import embed,ENCODERS

def extract(path,name):
    import torch
    torch.set_num_threads(5)
    if sha(path)!=DIGEST:raise ValueError('Unexpected data')
    seen=set()
    cache={}
    with zipfile.ZipFile(path) as z:
        for split,key,target in [('train','x','y'),('valid','a','b')]:
            files=[]
            labels=[]
            for n in sorted(v for v in z.namelist() if '/'+split+'/images/' in v and v.endswith('.jpg')):
                rows=z.read(n.replace('/images/','/labels/')[:-4]+'.txt').decode().strip().splitlines()
                if len(rows)!=1 or rows[0].split()[0] not in MAP:continue
                digest=hashlib.sha256(z.read(n)).digest()
                if digest in seen:continue
                seen.add(digest)
                files.append(n)
                labels.append(LABELS.index(MAP[rows[0].split()[0]]))
            blocks=[]
            for i in range(0,len(files),16):
                ims=[]
                for n in files[i:i+16]:
                    im=Image.open(io.BytesIO(z.read(n))).convert('RGB')
                    im.thumbnail((448,448))
                    ims.append(im)
                blocks.append(embed(ims,name))
                if i%320==0:print(name,split,i,len(files),flush=True)
            cache[key]=np.concatenate(blocks)
            cache[target]=np.array(labels)
    (ROOT/'instance').mkdir(exist_ok=True)
    np.savez(ROOT/'instance'/(name+'07.npz'),**cache)
def choose(cache,out,encoders):
    """Compare regularized linear heads. The test split is never used here."""
    import json
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score
    from threadpoolctl import threadpool_limits
    local=encoders==["local"]
    base=np.load(cache/'train06.npz')
    sets={'color':base}
    for name in encoders:
        data=np.load(cache/(name+'07.npz'))
        for key in ('y','b'):
            if not np.array_equal(data[key],base[key]):raise ValueError('Split order mismatch')
        sets[name]=data
    y,b=base['y'],base['b']
    best=-1
    winner=None
    choices=[{'color':1,'dino':.2},{'color':1,'dino':.4},{'color':1,'mobile':.2},
             {'color':1,'dino':.25,'mobile':.15},{'color':1,'dino':.5,'mobile':.25}]
    if local:
        choices=[{"local":1}]+[{"color":1,"local":s} for s in [.1,.3,1]]
    with threadpool_limits(limits=3):
        for scales in choices:
            names=list(scales)
            if not all(k in sets for k in names):continue
            x=np.hstack([sets[k]['x'] for k in names]).astype('float64')
            a=np.hstack([sets[k]['a'] for k in names]).astype('float64')
            mu=x.mean(0)
            scale=np.hstack([np.full(sets[k]['x'].shape[1],s) for k,s in scales.items()])
            sigma=np.maximum(x.std(0),1e-6)/scale
            tx=(x-mu)/sigma
            va=(a-mu)/sigma
            for c in [.003,.01,.03,.1]:
                model=LogisticRegression(C=c,max_iter=1000).fit(tx,y)
                raw=model.decision_function(va)
                for delta in [0,.1,.2]:
                    offsets=np.array([0,delta,2*delta])
                    pred=(raw+offsets).argmax(1)
                    acc=float(np.mean(pred==b))
                    f1=float(f1_score(b,pred,average='macro'))
                    score=(acc+f1)/2
                    if score<=best:continue
                    best=score
                    w=model.coef_/sigma
                    bias=model.intercept_-w@mu+offsets
                    if not np.array_equal(pred,(a@w.T+bias).argmax(1)):raise ValueError('Export mismatch')
                    winner=dict(version='Coat-04' if local else 'Coat-03',names=names,labels=LABELS,source=DIGEST,
                         train=len(y),scales=scales,offsets=offsets.tolist(),
                         valid=dict(n=len(b),correct=int((pred==b).sum()),macro=f1),
                         c=c,coef=w.tolist(),intercept=bias.tolist())
    print('winner',winner['names'],winner['c'],winner['valid'])
    if best<=(519/755+.6515611424140966)/2:raise ValueError('No validation gain over Coat-02')
    out.parent.mkdir(exist_ok=True,parents=True)
    tmp=out.with_suffix('.part')
    tmp.write_text(json.dumps(winner,ensure_ascii=False,allow_nan=False),encoding='utf8')
    tmp.replace(out)

if __name__=='__main__':
    import vision
    from train_coat import dataset
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--encoders',nargs='+',choices=ENCODERS,default=list(ENCODERS))
    cli.add_argument('--local',action='store_true',help='Train Coat-04 using regional statistics only')
    args=cli.parse_args()
    cache=ROOT/'instance'
    cache.mkdir(exist_ok=True)
    (x,y),(a,b)=dataset(args.archive)
    np.savez(cache/'train06.npz',x=x,y=y,a=a,b=b)
    if args.local:
        import coat_local
        (x,y),(a,b)=dataset(args.archive,coat_local.from_bytes)
        np.savez(cache/'local07.npz',x=x,y=y,a=a,b=b)
        choose(cache,vision.DIR/'coat04.json',['local'])
    else:
        for name in args.encoders:extract(args.archive,name)
        choose(cache,vision.DIR/'coat03.json',args.encoders)
