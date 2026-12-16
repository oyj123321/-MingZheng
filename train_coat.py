"""Train on the public train split and choose on valid only."""
import argparse,hashlib,zipfile,json
from pathlib import Path
import numpy as np
from benchmark import sha
from coating import DIGEST,MAP
from coat_features import LABELS,from_bytes,VERSION
from vision import DIR

def dataset(path,extractor=from_bytes):
    if sha(path)!=DIGEST:raise ValueError('Unexpected images.zip')
    import cv2
    cv2.setNumThreads(1)
    seen=set()
    with zipfile.ZipFile(path) as z:
        for split in ('train','valid'):
            features=[]
            targets=[]
            duplicate=0
            for n in sorted(k for k in z.namelist() if '/'+split+'/images/' in k and k.endswith('.jpg')):
                lab=n.replace('/images/','/labels/')[:-4]+'.txt'
                rows=z.read(lab).decode().strip().splitlines()
                if len(rows)!=1 or rows[0].split()[0] not in MAP:continue
                raw=z.read(n)
                digest=hashlib.sha256(raw).digest()
                if digest in seen:
                    duplicate+=1
                    continue
                seen.add(digest)
                features.append(extractor(raw))
                targets.append(LABELS.index(MAP[rows[0].split()[0]]))
                if len(targets)%500==0:print(split,len(targets),flush=True)
            print(split,len(targets),'duplicates removed',duplicate,flush=True)
            yield np.stack(features),np.array(targets)


def candidates(x,y,a,b):
    from sklearn.preprocessing import StandardScaler
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score
    from threadpoolctl import threadpool_limits
    bank={}
    scaler=StandardScaler()
    xx=scaler.fit_transform(x)
    aa=scaler.transform(a)
    with threadpool_limits(limits=3):
        for c in [.01,.1,1]:
            model=LogisticRegression(C=c,max_iter=1600).fit(xx,y)
            bank['linear'+str(c)]=(model.predict_proba(aa),model)
        for leaf in [1,4]:
            model=ExtraTreesClassifier(n_estimators=220,min_samples_leaf=leaf,n_jobs=1,
                max_features='sqrt',random_state=601).fit(x,y)
            bank['trees'+str(leaf)]=(model.predict_proba(a),model)
        from sklearn.svm import SVC
        for gamma in [.15,.5,1]:
            for c in [1,8]:
                model=SVC(C=c,gamma=gamma/x.shape[1]).fit(xx,y)
                bank[f'svm{gamma}_{c}']=(np.eye(3)[model.predict(aa)],model)
        for c in [.01,.1,1]:
            for leaf in [1,4]:
                prob=(bank['trees'+str(leaf)][0]+bank['linear'+str(c)][0])/2
                bank[f'mix{c}_{leaf}']=(prob,None)
    scores={}
    for k,(prob,_) in bank.items():
        pred=prob.argmax(1)
        acc=float(np.mean(b==pred))
        f1=float(f1_score(b,pred,average='macro'))
        print(k,round(acc,5),round(f1,5),flush=True)
        scores[k]=(acc+f1)/2
    selected=max(scores,key=scores.get)
    print('winner',selected,flush=True)
    return selected,bank,scaler
def train(path,out,compare=False):
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score
    from threadpoolctl import threadpool_limits
    (x,y),(a,b)=dataset(path)
    if compare:candidates(x,y,a,b)
    with threadpool_limits(limits=3):
        scaler=StandardScaler().fit(x)
        net=LogisticRegression(C=.1,max_iter=1600).fit(scaler.transform(x),y)
        pred=net.predict(scaler.transform(a))
    if list(net.classes_)!=[0,1,2]:raise ValueError('Unexpected class order')
    coef=net.coef_/scaler.scale_
    intercept=net.intercept_-coef@scaler.mean_
    if not np.array_equal(pred,np.argmax(a@coef.T+intercept,axis=1)):
        raise ValueError('Export mismatch')
    metrics=dict(n=len(a),correct=int((b==pred).sum()),macro=float(f1_score(b,pred,average='macro')))
    params=dict(version=VERSION,labels=LABELS,source=DIGEST,train=len(x),valid=metrics,
                coef=coef.tolist(),intercept=intercept.tolist())
    out.parent.mkdir(exist_ok=True,parents=True)
    tmp=out.with_suffix('.part')
    tmp.write_text(json.dumps(params,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    tmp.replace(out)
    print('validation',metrics,'exported',sha(out))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--out',type=Path,default=DIR/'coat02.json')
    cli.add_argument('--compare',action='store_true')
    args=cli.parse_args()
    train(args.archive,args.out,args.compare)
