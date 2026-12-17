"""Private cleaned manifests. Reject conflicts instead of voting across conversion formats."""
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import math
import xml.etree.ElementTree as ET

import numpy as np
from dataset_check import digest, TMC_SHA, TMC_SIZE, ATTRS
from dx_assets import collect, save
from dx_features import ROOT, read_lists

SPLITS = ('train', 'val', 'test')
TARGET = {7, 8, 9, 10, 11}
FIELDS = ('Crack', 'Toothmark', 'FurYellow')


def parse(text):
    boxes = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        key, *values = line.split()
        x, y, w, h = map(float, values)
        if (int(key) not in range(20) or not all(map(math.isfinite, (x, y, w, h)))
                or min(w, h) <= 0 or min(x-w/2, y-h/2) < -1e-5
                or max(x+w/2, y+h/2) > 1.00001):
            raise ValueError('invalid box')
        boxes.add((int(key), x, y, w, h))
    if not boxes:
        raise ValueError('empty annotation')
    return sorted(boxes)


def project(tags):
    # Missing boxes are only a proxy for absence. Colour requires explicit contrast.
    colours = tags & {9, 10, 11}
    yellow = None if not colours or (10 in colours and len(colours)>1) else int(10 in colours)
    return dict(Crack=int(7 in tags), Toothmark=int(8 in tags), FurYellow=yellow)


def inventory(z):
    xml, coco, images, labels = {}, {}, {}, {}
    unknown = Counter()
    for f in z.namelist():
        p = Path(f)
        if f.endswith('.xml'):
            xml[p.parent.name,p.stem] = {int(a.text) for a in ET.fromstring(z.read(f)).findall('.//object/name')}
        elif f.endswith('.json'):
            doc = json.loads(z.read(f))
            split = p.parents[1].name
            valid = {a['id'] for a in doc['categories']}
            names = {a['id']:Path(a['file_name']).stem for a in doc['images']}
            for a in doc['annotations']:
                key = split,names[a['image_id']]
                if a['category_id'] not in valid:
                    unknown[key] += 1
                coco.setdefault(key,set()).add(a['category_id'])
        elif '/shezhenv3-txt/' in f and p.parent.name in ('images','labels') and not f.endswith('/'):
            key = p.parents[1].name,p.stem
            dest = images if p.parent.name=='images' else labels
            if key in dest or key[0] not in SPLITS:
                raise ValueError('ambiguous path')
            dest[key] = f
    if images.keys()!=labels.keys() or len(images)!=6719:
        raise ValueError('unpaired labels')
    for k,f in images.items():
        row = dict(split=k[0], image=f, label=labels[k], sha=hashlib.sha256(z.read(f)).hexdigest(),
                   unknown=unknown[k], reasons=[])
        try:
            boxes = parse(z.read(labels[k]).decode('utf8'))
        except ValueError:
            row['reasons'].append('invalid')
            boxes = []
        tags = {b[0] for b in boxes}
        for other,name in ((xml,'xml'),(coco,'coco')):
            if k not in other or other[k]&TARGET != tags&TARGET:
                row['reasons'].append(name)
        if unknown[k]:
            row['reasons'].append('unknown')
        row.update(boxes=boxes, ref=project(tags))
        yield row


def partition(rows, dx_hashes):
    groups = defaultdict(list)
    for r in rows:
        r = dict(r, reasons=list(r['reasons']))
        groups[r['sha']].append(r)
    clean, review = [], []
    stats = Counter()
    for h,g in groups.items():
        if len(g)>1:
            stats['duplicate_groups'] += 1
            stats['cross_split'] += len({r['split'] for r in g})>1
            stats['conflicting_groups'] += len({frozenset(b[0] for b in r['boxes']) for r in g})>1
        stats['cross_db'] += h in dx_hashes
        for row in g:
            if len(g)>1:
                row['reasons'].append('duplicate')
            if h in dx_hashes:
                row['reasons'].append('overlap')
            (review if row['reasons'] else clean).append(row)
    stats.update(raw=len(rows), unique=len(groups), excluded=len(review),
                 unknown_boxes=sum(r['unknown'] for r in rows))
    for s in SPLITS:
        stats[s] = sum(r['split']==s for r in clean)
    return clean,review,dict(stats)


def prepare(tmc, dx, original, out):
    out.mkdir(parents=True,exist_ok=True)
    if tmc.stat().st_size!=TMC_SIZE or digest(tmc)!=TMC_SHA:
        raise ValueError('TMC archive mismatch')
    collect(original, dx)
    with ZipFile(tmc) as z:
        rows = list(inventory(z))
    with np.load(original/'data.npz') as d, ZipFile(dx) as z:
        origin, seg, folds, y = (d[k] for k in ('origin','seg','fold','y'))
        hashes = set(origin) | set(seg)
        clean, review, stats = partition(rows, hashes)
        tmc_hashes = {r['sha'] for r in rows}
        keys = sorted(read_lists(z)[0])
        counts = [Counter(d[k]) for k in ('origin','seg')]
        dx_test = []
        for i,key in enumerate(keys):
            a,b = origin[i],seg[i]
            if folds[i] or counts[0][a]>1 or counts[1][b]>1 or {a,b}&tmc_hashes:
                continue
            ref = {k:int(y[i,ATTRS.index(k)]) for k in FIELDS}
            dx_test.append(dict(image=ROOT+'origin/'+key,sha=str(a),ref=ref,split='test'))
    stats['dx_test'] = len(dx_test)
    for name,data in [('tmc',clean),('excluded',review),('dx',dx_test),('counts',stats)]:
        save(out/(name+'.json'),data)
    print(stats,flush=True)


if __name__=='__main__':
    import sys
    prepare(*map(Path,sys.argv[1:]))
