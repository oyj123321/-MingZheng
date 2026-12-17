"""Fixed protocol: reference split and exclusion of all repeated byte hashes."""
import json
import numpy as np
from sklearn.metrics import roc_auc_score,average_precision_score
from dx_features import DEST,ATTRS

def unique_mask(*columns):
    keep=np.ones(len(columns[0]),bool)
    for col in columns:
        _,idx,count=np.unique(col,return_inverse=True,return_counts=True)
        keep &= count[idx]==1
    return keep

def fit(x,y):
    # Center targets so zero means the training prevalence, not a probability.
    mean=x.mean(0)
    scale=np.maximum(x.std(0),1e-6)
    z=(x-mean)/scale
    coef=np.linalg.solve(z.T@z+len(x)*.05*np.eye(z.shape[1]),z.T@(y-y.mean(0)))
    return dict(mean=mean,scale=scale,coef=coef)

def predict(x,model):
    return ((x-model['mean'])/model['scale'])@model['coef']

def metrics(y,s):
    rows={}
    for name,t,v in zip(ATTRS,y.T,s.T):
        pos=t==1
        if pos.all() or not pos.any():raise ValueError('Both classes required for '+name)
        sens=float((v[pos]>=0).mean())
        spec=float((v[~pos]<0).mean())
        rows[name]=dict(n=len(t),positive=int(t.sum()),auc=float(roc_auc_score(t,v)),
            ap=float(average_precision_score(t,v)),sensitivity=sens,specificity=spec,ba=(sens+spec)/2)
    rows['macro']={k:float(np.mean([r[k] for r in rows.values()])) for k in ('auc','ap','ba')}
    return rows

def evaluate(x,y,f,save=False):
    scores=np.zeros(y.shape)
    report={}
    for i in range(1,6):
        tr=(f!=0)&(f!=i)
        va=f==i
        scores[va]=predict(x[va],fit(x[tr],y[tr]))
        report[str(i)]=metrics(y[va],scores[va])
    dev=f!=0
    report['oof']=metrics(y[dev],scores[dev])
    model=fit(x[dev],y[dev])
    report['test']=metrics(y[~dev],predict(x[~dev],model))
    if save:np.savez(DEST/'ridge.npz',**model,attrs=ATTRS)
    return report

def main():
    with np.load(DEST/'data.npz') as d:
        if tuple(d['attrs'])!=ATTRS:raise ValueError('Label order mismatch')
        keep=unique_mask(d['origin'],d['seg'])
        x,y,f=d['x'].astype(float),d['y'],d['fold']
    result={}
    for name,mask in [('official',np.ones(len(f),bool)),('strict',keep)]:
        r=evaluate(x[mask],y[mask],f[mask],name=='strict')
        result[name]=r
        print(name,mask.sum(),r['oof']['macro'],r['test']['macro'])
    (DEST/'results.json').write_text(json.dumps(result,indent=2),encoding='utf8')

if __name__=='__main__':main()
