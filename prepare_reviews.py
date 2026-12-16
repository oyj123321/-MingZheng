"""Populate a separate offline annotation queue using only the pinned training archive."""
import argparse,hashlib,io,random,zipfile
from pathlib import Path
from PIL import Image
from benchmark import ROOT,sha
from coating import DIGEST
from train_gray import records
from coat_review import connect

def select(z,count):
    groups={k:[] for k in ['0','1','2','4']}
    seen=set()
    for name,code in records(z,'train'):
        key=hashlib.sha256(z.read(name)).hexdigest()
        if key in seen:continue
        seen.add(key)
        groups[code].append((name,key,{'0':'灰','1':'黑','2':'黄','4':'白'}[code]))
    rng=random.Random(801)
    for group in groups.values():rng.shuffle(group)
    # Shuffle each balanced block so the review order does not reveal labels.
    chosen=[]
    while len(chosen)<count and any(groups.values()):
        block=[group.pop() for group in groups.values() for _ in range(min(30,len(group)))]
        rng.shuffle(block)
        chosen.extend(block)
    return chosen[:count]

def prepare(path,dest,count):
    if sha(path)!=DIGEST:raise ValueError('Unexpected images.zip')
    dest.parent.mkdir(exist_ok=True,parents=True)
    con=connect(dest)
    try:
        with zipfile.ZipFile(path) as z,con:
            batch=select(z,count)
            con.execute('BEGIN IMMEDIATE')
            for name,key,label in batch:
                if con.execute('SELECT 1 FROM coat_items WHERE digest=?',(key,)).fetchone():continue
                with Image.open(io.BytesIO(z.read(name))) as im:
                    rgb=im.convert('RGB')
                    rgb.info.clear()
                    buf=io.BytesIO()
                    rgb.save(buf,format='PNG',compress_level=1)
                con.execute("INSERT INTO coat_items(digest,original,split,photo) VALUES(?,?,'train',?)",
                            (key,label,buf.getvalue()))
            print('training images',len(batch),'added',con.total_changes)
    finally:con.close()

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--db',type=Path,default=ROOT/'instance'/'coat-review.sqlite')
    cli.add_argument('--count',type=int,default=120)
    args=cli.parse_args()
    if args.count<=0:cli.error('count must be positive')
    prepare(args.archive,args.db,args.count)
