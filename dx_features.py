"""Build a local, research-only TongueDx2 feature table."""
import csv, hashlib, io, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from dataset_check import ATTRS

ROOT='TongueDx2/release/'
DEST=Path(__file__).resolve().parent/'instance'/'dx10'

def read_lists(z):
    labels, tables = {}, {}
    for name in ['test']+[f'{part}_fold{i}' for i in range(1,6) for part in ('train','val')]:
        keys=set()
        for row in csv.DictReader(io.StringIO(z.read(ROOT+'list/'+name+'.csv').decode('utf-8-sig'))):
            key=row['image_path']
            value=tuple(int(row[k]) for k in ATTRS)
            if not set(value)<={0,1} or key in keys or labels.setdefault(key,value)!=value:
                raise ValueError('Invalid or inconsistent labels')
            keys.add(key)
        tables[name]=keys
    folds=dict.fromkeys(tables['test'],0)
    dev=set(labels)-tables['test']
    for i in range(1,6):
        tr,va=tables[f'train_fold{i}'],tables[f'val_fold{i}']
        if tr&va or tr|va!=dev or folds.keys()&va:
            raise ValueError('Invalid fold partition')
        folds.update(dict.fromkeys(va,i))
    if set(folds)!=set(labels):raise ValueError('Incomplete folds')
    return labels,folds

def features(raw):
    with Image.open(io.BytesIO(raw)) as im:
        im.draft('RGB',(96,96))
        rgb=np.asarray(im.convert('RGB').resize((96,96)),dtype=np.float32)/255
    mask=rgb.max(2)>.08
    gray=rgb.mean(2)
    dy,dx=np.gradient(gray)
    maps=np.dstack((rgb,rgb[:,:,0]-rgb[:,:,1],gray-rgb[:,:,2],np.hypot(dx,dy)))
    result=[]
    for s in (96,32):
        for i in range(0,96,s):
            for j in range(0,96,s):
                m=mask[i:i+s,j:j+s]
                pixels=maps[i:i+s,j:j+s][m]
                result.append(m.mean())
                if not len(pixels):pixels=np.zeros((1,6))
                result.extend(pixels.mean(0))
                result.extend(pixels.std(0))
                result.extend(np.percentile(pixels,[10,50,90],axis=0).ravel())
    return result

def build(path):
    DEST.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(path) as z:
        labels,folds=read_lists(z)
        keys=sorted(labels)
        arrays={}
        for folder in ('origin','seg'):
            hashes={}
            vectors={}
            prefix=ROOT+folder+'/'
            for name in z.namelist():
                if not name.startswith(prefix):continue
                key=name[len(prefix):]
                if key not in labels:continue
                if key in hashes:raise ValueError('Duplicate ZIP entry')
                raw=z.read(name)
                hashes[key]=hashlib.sha256(raw).hexdigest()
                if folder=='seg':vectors[key]=np.asarray(features(raw),dtype=np.float32)
                if len(hashes)%1000==0:print(folder,len(hashes),flush=True)
            arrays[folder]=[hashes[k] for k in keys]
        np.savez_compressed(DEST/'data.npz',**arrays,x=[vectors[k] for k in keys],
            y=[labels[k] for k in keys],fold=[folds[k] for k in keys],attrs=ATTRS)

if __name__=='__main__':
    import sys
    build(sys.argv[1])
