"""DSCT severity only. Fixed model, stratified out-of-fold predictions."""
import argparse,hashlib,io,json,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from benchmark import sha,save,ROOT
import morphology,research,vision

DIGEST='7a82927b5a37fb40c4db46474d98c2da6fadd8bb8caef1dbc838f0a93ccefdfd'
URL='https://zenodo.org/records/5724045/files/data.zip?download=1'

def fit(x,y):
    sc=StandardScaler().fit(x)
    model=LogisticRegression(C=.1,class_weight='balanced',max_iter=1000).fit(sc.transform(x),y)
    w=model.coef_[0]/sc.scale_
    return w,float(model.intercept_[0]-w@sc.mean_)

def run(path,out):
    if sha(path)!=DIGEST:raise ValueError('Unexpected DSCT archive')
    features=[]
    labels=[]
    seen={}
    with zipfile.ZipFile(path) as z:
        names=sorted(n for n in z.namelist() if n.startswith('data/expert data/') and n.endswith('.jpeg'))
        for n in names:
            img=Image.open(io.BytesIO(z.read(n))).convert('RGB')
            label=int(n.split('/')[-2])
            key=hashlib.sha256(img.tobytes()).hexdigest()
            if key in seen:
                if seen[key]!=label:raise ValueError('Conflicting identical samples')
                continue
            seen[key]=label
            features.append(morphology.lines(img)[0])
            labels.append(label)
    x,y=np.stack(features),np.array(labels)
    if len(y)!=92:raise ValueError('Unexpected DSCT sample count')
    rows=[]
    classes=['较轻组','较重组']
    for fold,(train,test) in enumerate(StratifiedKFold(5,shuffle=True,random_state=701).split(x,y),1):
        w,b=fit(x[train],y[train])
        for i in test:
            rows.append(dict(id=int(i)+1,fold=fold,gold=classes[y[i]],pred=classes[int(x[i]@w+b>=0)]))
    summary=research.matrix(classes,[(r['gold'],r['pred']) for r in rows])
    summary.update(total=len(names),duplicate=len(names)-len(y))
    w,b=fit(x,y)
    dest=vision.DIR/'dsct01.json'
    dest.parent.mkdir(exist_ok=True,parents=True)
    tmp=dest.with_suffix('.part')
    tmp.write_text(json.dumps(dict(version=morphology.CRACK,coef=w.tolist(),bias=b,source=DIGEST),allow_nan=False),encoding='utf8')
    tmp.replace(dest)
    print(summary)
    save(out,'crack',dict(source='Yushuang Li & Ying Zhao · DSCT · Zenodo 5724045 · CC BY 4.0',sha256=DIGEST,
        reference='https://doi.org/10.5281/zenodo.5724045',model=morphology.CRACK,
        weights=sha(dest),split='5-fold OOF',summary=summary,rows=rows),
        ['morphology','train_crack','research'],['scikit-learn','numpy','pillow'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--out',type=Path,default=ROOT/'instance'/'research')
    args=cli.parse_args()
    run(args.archive,args.out)
