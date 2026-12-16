"""Offline intake checks. Never extract an archive or import external cases into the training queue."""
import argparse,csv,hashlib,io,json,zipfile
from collections import Counter,defaultdict
from pathlib import Path,PurePosixPath
from PIL import Image

TMC_SIZE=2343406842
TMC_SHA='473dfcd8cf85423db61d140a1b0cfd5e4e697b6a8329510542898ca5125e7593'
ATTRS=('TonguePale','TipSideRed','Spot','Ecchymosis','Crack','Toothmark','FurThick','FurYellow')
IMAGE=('.jpg','.jpeg','.png','.bmp','.webp')

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def images(z):
    found={}
    hashes=Counter()
    for v in z.infolist():
        key=v.filename.replace('\\','/')
        if not key.lower().endswith(IMAGE) or '__MACOSX/' in key:continue
        if v.file_size>64*1024**2 or key in found:raise ValueError('Duplicate path or oversized image')
        raw=z.read(v)
        with Image.open(io.BytesIO(raw)) as im:
            if im.width*im.height>32000000:raise ValueError('Oversized image')
            im.load()
        code=hashlib.sha256(raw).hexdigest()
        found[key]=code
        hashes[code]+=1
    if not found:raise ValueError('No supported images')
    return found,len(found)-len(hashes)

def tmc(z,found):
    splits=Counter()
    by_hash=defaultdict(set)
    for path,code in found.items():
        parts=PurePosixPath(path.lower()).parts
        part=next((x for x in parts if x in ('train','val','valid','validation','test')),'unknown')
        if part in ('val','validation'):part='valid'
        splits[part]+=1
        by_hash[code].add(part)
    classes=Counter()
    dictionaries=[]
    annotated=set()
    for item in z.infolist():
        p=PurePosixPath(item.filename.replace('\\','/').lower())
        if p.suffix!='.txt' or item.file_size>2**20:continue
        if p.name=='classes.txt':
            dictionaries.append(z.read(item).decode('utf-8-sig',errors='replace').splitlines()[:50])
        elif any(v in p.parts for v in ('labels','label','txt')):
            codes=set()
            for line in z.read(item).decode('utf-8-sig').splitlines():
                if not line.strip():continue
                fields=line.split()
                if len(fields)<5 or not fields[0].isdigit():raise ValueError('Unexpected YOLO format')
                codes.add(int(fields[0]))
            classes.update(codes)
            annotated.add(str(p))
    return dict(splits=splits,cross_split_hashes=sum(len(v)>1 for v in by_hash.values()),
                label_files=len(annotated),files_by_class_id=classes,dictionaries=dictionaries,
                expected_counts=dict(train=5594,valid=572,test=553))

def dx(z,found,labels):
    if labels:
        raw=labels.read_bytes()
    else:
        candidates=[f for f in z.infolist() if f.filename.lower().endswith('.csv') and f.file_size<32*1024**2]
        if len(candidates)!=1:raise ValueError('Provide --labels with one authorized CSV, including image_path')
        raw=z.read(candidates[0])
    rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    if not set((*ATTRS,'image_path','id'))<=set(rows.fieldnames or []):
        raise ValueError('Confirm TongueDx label columns against the author dictionary')
    suffixes=defaultdict(list)
    for full in found:
        parts=full.split('/')
        for i in range(len(parts)):suffixes['/'.join(parts[i:])].append(full)
    used=set()
    positives=Counter()
    for row in rows:
        key=row['image_path'].replace('\\','/').removeprefix('./')
        paths=[key] if key in found else suffixes[key]
        if len(paths)!=1 or paths[0] in used:raise ValueError('Unmatched, ambiguous or duplicate image_path')
        used.add(paths[0])
        for k in ATTRS:
            if row[k] not in ('0','1'):raise ValueError('Verify binary coding for '+k)
            positives[k]+=int(row[k])
    if len(used)!=len(found):raise ValueError('Not all images have labels')
    return dict(matched=len(used),positive_counts=positives,labels_sha256=hashlib.sha256(raw).hexdigest(),
                subject_split='unverified: id identifies images, not necessarily subjects')

def inspect(path,kind,labels=None):
    if kind=='tmc' and path.stat().st_size!=TMC_SIZE:raise ValueError('Not the published Dryad archive size')
    code=digest(path)
    if kind=='tmc' and code!=TMC_SHA:raise ValueError('Unexpected Dryad SHA-256')
    with zipfile.ZipFile(path) as z:
        found,repeated=images(z)
        extra=tmc(z,found) if kind=='tmc' else dx(z,found,labels)
    return dict(dataset=kind,sha256=code,images=len(found),exact_duplicates=repeated,**extra)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dataset',choices=['tmc','dx'])
    cli.add_argument('archive',type=Path)
    cli.add_argument('--labels',type=Path)
    args=cli.parse_args()
    result=inspect(args.archive,args.dataset,args.labels)
    dest=Path(__file__).resolve().parent/'instance'/'intake'
    dest.mkdir(parents=True,exist_ok=True)
    path=dest/(args.dataset+'-'+result['sha256'][:12]+'.json')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(result)
    print(path)
