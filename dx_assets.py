"""Private TongueDx2 inventory and DX10 artifact import. No training or inference."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from dataset_check import ATTRS,digest
from dx_features import ROOT,read_lists

ARCHIVE='c73d3776f35837e2febbbf98c2555b018e1082b04833e7e43b109243b2e8f303'
LOCK={
 'data.npz':'867918c67dc12feee77bff93b5461ee098ee953e047d95cf55f39f166a6a3203',
 'ridge.npz':'fa72150bd13e0379ecb1bb98df0b19806877be38574a5b6a4fc2ce5ffa96acb9',
 'results.json':'fac1571591a754a7d70c2f33a61e0983ebb0a6293a1a5dc5ca68beabfde5cc20'}
WARNING='仅限非商业学术研究。实验结果可能有误，须人工复核，不能用于临床诊断。'

def check_archive(path,table):
    if path.stat().st_size!=6238064090 or digest(path)!=ARCHIVE:
        raise ValueError('Archive mismatch')
    with ZipFile(path) as z:
        if len(set(z.namelist()))!=len(z.namelist()):raise ValueError('Duplicate ZIP entry')
        labels,folds=read_lists(z)
        keys=sorted(labels)
        if (not np.array_equal(table['y'],[labels[k] for k in keys]) or
            not np.array_equal(table['fold'],[folds[k] for k in keys])):
            raise ValueError('Source mismatch')
        for folder in ('origin','seg'):
            prefix=ROOT+folder+'/'
            paths={k[len(prefix):] for k in z.namelist() if k.startswith(prefix) and k.endswith('.jpg')}
            if len(paths)!=6344 or not paths.issuperset(keys):raise ValueError('Missing image')
        groups={}
        by_path={}
        for f in z.namelist():
            if not f.startswith(ROOT+'list/') or not f.endswith('.csv'):continue
            ids=set()
            for row in csv.DictReader(io.StringIO(z.read(f).decode('utf-8-sig'))):
                person=row['id']
                if not person or by_path.setdefault(row['image_path'],person)!=person:
                    raise ValueError('Inconsistent id')
                ids.add(person)
            groups[Path(f).stem]=ids
        if len(set(by_path.values()))!=4650:raise ValueError('Group count changed')
        for i in range(1,6):
            tr,va=groups[f'train_fold{i}'],groups[f'val_fold{i}']
            if tr&va or (tr|va)&groups['test']:raise ValueError('ID overlap')

def collect(folder,archive=None):
    for name,expected in LOCK.items():
        if digest(folder/name)!=expected:raise ValueError('DX10 hash mismatch '+name)
    scores=json.loads((folder/'results.json').read_text(encoding='utf8'))
    with np.load(folder/'data.npz',allow_pickle=False) as a,np.load(folder/'ridge.npz',allow_pickle=False) as model:
        if tuple(a['attrs'])!=ATTRS or tuple(model['attrs'])!=ATTRS:raise ValueError('attribute order')
        if a['x'].shape!=(5109,310) or model['coef'].shape!=(310,8):raise ValueError('weights')
        if not all(np.isfinite(arr).all() for arr in (a['x'],model['mean'],model['scale'],model['coef'])):
            raise ValueError('invalid input')
        keep=np.ones(5109,dtype=bool)
        for name in ('origin','seg'):
            _,idx,n=np.unique(a[name],return_inverse=True,return_counts=True)
            keep &= n[idx]==1
        for split,mask in [('official',np.ones_like(keep)),('strict',keep)]:
            for part in ('test','oof','1','2','3','4','5'):
                sub=a['fold']!=0 if part=='oof' else a['fold']==(0 if part=='test' else int(part))
                y=a['y'][mask&sub]
                for name,count in zip(ATTRS,y.sum(0)):
                    q=scores[split][part][name]
                    if q['n']!=len(y) or q['positive']!=count:raise ValueError('support mismatch')
        if archive:check_archive(archive,a)
    return dict(version='2.1.3.2',source='DX10',verified=True,archive_verified=archive is not None,
                warning=WARNING,scores={s:{k:v[k] for k in ('oof','test')} for s,v in scores.items()})

def save(path,doc):
    tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(doc,ensure_ascii=False,allow_nan=False),encoding='utf8')
    tmp.replace(path)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    result=collect(args.folder,args.archive)
    save(args.output,result)
    print(WARNING,result['archive_verified'],result['scores']['strict']['test']['macro'])

if __name__=='__main__':main()
