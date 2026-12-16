"""Reproducible offline runs. No photos or source utterances in results."""
import argparse
import hashlib
import io
import json
import os
import platform
import statistics
import zipfile
from collections import Counter
from datetime import datetime,timezone
from importlib.metadata import version
from pathlib import Path
from PIL import Image
import segment, models, interview, spans

ROOT=Path(__file__).resolve().parent
DIGEST='542a901876da0d553c49af960757120331b712902374417f299e5872d2fe55be'
URL='https://data.mendeley.com/public-files/datasets/ch5j8c8vg3/files/acfec74e-d4fc-44ae-b682-aec4bcb74197/file_downloaded'
REFERENCE='https://doi.org/10.17632/ch5j8c8vg3.1'
CREDIT='Zonghai Huang, Chuanbiao Wen, Haibei Song · TongueImage v1 · Mendeley Data (2023) · CC BY-NC 3.0'

def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(2**20),b''):digest.update(block)
    return digest.hexdigest()

def save(out,key,data,modules,packages):
    data.update(schema=1,created=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                python=platform.python_version(),versions={k:version(k) for k in packages},
                code={m:sha(ROOT/(m+'.py')) for m in ['benchmark',*modules]})
    out.mkdir(exist_ok=True,parents=True)
    dest=out/(key+'.json')
    tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(dest)
    print(dest,flush=True)

def overlap(gold,pred):
    g=gold.convert('L').point(lambda x:255 if x>=128 else 0)
    n=g.histogram()[255]
    if not n or n==g.width*g.height:raise ValueError('empty or full reference')
    if pred is None:return 0.,0.
    if pred.size!=gold.size:raise ValueError('size mismatch')
    from PIL import ImageChops
    p=pred.convert('L').point(lambda x:255 if x>=128 else 0)
    both=ImageChops.darker(g,p).histogram()[255]
    total=n+p.histogram()[255]
    return 2*both/total,both/(total-both)

def attempt(raw,ref,scale):
    try:mask,info=segment.propose(raw,scale)
    except ValueError as err:
        if not str(err).startswith(('前景范围','图像过小','没有找到')):raise
        return dict(dice=0.,iou=0.,error=str(err),refined=False)
    dice,iou=overlap(ref,mask)
    return dict(dice=dice,iou=iou,error='',refined=info['refined'])

def segment_metrics(rows):
    valid=[r for r in rows if not r['error']]
    return dict(n=len(rows),accepted=len(valid),detected=sum(r['iou']>=.5 for r in rows),
                dice=statistics.mean(r['dice'] for r in rows),iou=statistics.mean(r['iou'] for r in rows),
                median=statistics.median(r['dice'] for r in rows),
                accepted_dice=statistics.mean(r['dice'] for r in valid) if valid else None,
                errors=dict(Counter(r['error'] for r in rows if r['error'])))

def segmentation(path,out):
    if sha(path)!=DIGEST:raise ValueError('TongueImage v1 SHA-256 mismatch')
    rows=[]
    seen=set()
    with zipfile.ZipFile(path) as z:
        def index(folder):
            prefix='tongue data/'+folder+'/'
            return {n[len(prefix):]:n for n in z.namelist() if n.startswith(prefix) and n.endswith('.png')}
        images,labels=index('test'),index('test label')
        if images.keys()!=labels.keys() or len(images)!=117:raise ValueError('test pairing mismatch')
        for i,key in enumerate(sorted(images),1):
            raw=z.read(images[key])
            digest=hashlib.sha256(raw).digest()
            with Image.open(io.BytesIO(z.read(labels[key]))) as ref:
                if Image.open(io.BytesIO(raw)).size!=ref.size:raise ValueError('unaligned label')
                old=attempt(raw,ref,0)
                current=attempt(raw,ref,3.5)
                rows.append(dict(id=i,**current,old_iou=old['iou'],old_dice=old['dice'],
                                 old_error=old['error'],duplicate=digest in seen))
            seen.add(digest)
            if i%25==0:print(i,'/117',flush=True)
    summary=segment_metrics(rows)
    summary.update(unique=len(seen),baseline=segment_metrics([
        dict(iou=r['old_iou'],dice=r['old_dice'],error=r['old_error']) for r in rows]),
        gained=sum(r['old_iou']<.5<=r['iou'] for r in rows),
        lost=sum(r['iou']<.5<=r['old_iou'] for r in rows))
    print(summary)
    import cv2
    save(out,'segmentation',dict(source=CREDIT,reference=REFERENCE,sha256=DIGEST,
         model=segment.METHOD,weights=models.FILES['TOM_S.pth'],opencv=cv2.__version__,
         split='test',summary=summary,rows=rows),['segment','models'],['torch','timm','numpy','pillow'])

def stability(path,out):
    import color_check, vision
    if sha(path)!=DIGEST:raise ValueError('TongueImage v1 SHA-256 mismatch')
    summary,rows=color_check.compare(path)
    print(summary)
    save(out,'stability',dict(source=CREDIT,reference=REFERENCE,sha256=DIGEST,
         model=vision.active_version()+' / '+segment.METHOD,weights=[*vision.digests().values(),models.FILES['TOM_S.pth']],
         split='test',summary=summary,rows=rows),['segment','vision','color_check','coat_features'],['torch','timm','pillow'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--images',type=Path)
    cli.add_argument('--out',type=Path,default=ROOT/'instance'/'research')
    cli.add_argument('--stability',type=Path)
    args=cli.parse_args()
    if args.images:segmentation(args.images,args.out)
    if args.stability:stability(args.stability,args.out)
