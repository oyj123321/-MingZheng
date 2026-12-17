"""Paired frozen baselines on original images, with a common TOM-S crop."""
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from dataset_check import ATTRS, digest, TMC_SHA
from dx_assets import ARCHIVE, LOCK, collect, save
from dx_features import features
from dx_train import predict
import coat_features
import models
import segment
import vision

COAT = '204b3bd462a7b092abc96d1283b8a643167703955a6668874f8924e3dd9df233'
TOOLS = ('dx10', 'coat02', 'resnet')


def yellow(predictions):
    return next(r['score'] for r in predictions if r['label']=='黄')


def score(image, model, coat):
    # Match the frozen DX10 feature reader, without recompressing the crop as JPEG.
    buf = io.BytesIO()
    image.save(buf,format='PNG')
    x = np.asarray(features(buf.getvalue()),dtype=np.float32).astype(float)
    z = predict(x,model)
    return dict(dx10=float(z[ATTRS.index('FurYellow')]),
                coat02=yellow(coat_features.predict(image,coat)),
                Crack=float(z[ATTRS.index('Crack')]),Toothmark=float(z[ATTRS.index('Toothmark')]))


def roi(im,mask,box):
    return Image.composite(im, Image.new('RGB',im.size),mask).crop(box)


def evaluate(raw, model, coat):
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    raw_score = score(im,model,coat)
    try:
        mask,_,_,_ = segment.detect(im,3.5)
    except ValueError:
        return dict(raw=raw_score, box=None, scores=None)
    box = mask.getbbox()
    image = roi(im,mask,box)
    scores = score(image,model,coat)
    scores['resnet'] = yellow(vision.classify(image.resize((224,224)),[vision.COAT],legacy=True)[vision.COAT])
    return dict(raw=raw_score,box=box,mask=hashlib.sha256(mask.tobytes()).hexdigest(),scores=scores)


def run(tmc,dx,original,out):
    import torch
    import cv2
    cv2.setNumThreads(1)
    torch.set_num_threads(4)
    collect(original)
    coat = coat_features.load(vision.DIR/'coat02.json')
    if coat[2]!=COAT:
        raise ValueError('Coat-02 mismatch')
    tools = dict(tom=models.FILES['TOM_S.pth'],dx10=LOCK['ridge.npz'],coat02=COAT,
                 resnet=vision.WEIGHTS[vision.COAT][0])
    with np.load(original/'ridge.npz') as m, torch.inference_mode():
        model = dict(m)
        for name,archive,sha in [('tmc',tmc,TMC_SHA),('dx',dx,ARCHIVE)]:
            if digest(archive)!=sha:
                raise ValueError('image archive mismatch')
            manifest = out/(name+'.json')
            rows = [r for r in json.loads(manifest.read_text('utf8')) if r['split']=='test']
            path = out/(name+'-pred.json')
            info = dict(tools=tools,archive=sha,manifest=digest(manifest),protocol='215.1')
            data = json.loads(path.read_text('utf8')) if path.exists() else dict(info=info,results={})
            if data['info']!=info:
                raise ValueError('incompatible cache')
            with ZipFile(archive) as z:
                for i,r in enumerate(rows,1):
                    if r['sha'] in data['results']:
                        continue
                    raw = z.read(r['image'])
                    if hashlib.sha256(raw).hexdigest()!=r['sha']:
                        raise ValueError('image mismatch')
                    data['results'][r['sha']] = evaluate(raw,model,coat)
                    if i%25==0 or i==len(rows) or i==1:
                        save(path,data)
                        print(name,i,len(rows),flush=True)


if __name__=='__main__':
    import sys
    run(*map(Path,sys.argv[1:]))
