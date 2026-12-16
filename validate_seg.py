"""Choose a second-pass zoom on a deterministic development sample."""
import argparse,hashlib,io,zipfile,statistics
from PIL import Image
from pathlib import Path
from benchmark import sha,DIGEST,overlap
import segment

def validate(path,limit):
    if sha(path)!=DIGEST:raise ValueError('Unexpected archive')
    with zipfile.ZipFile(path) as z:
        names=sorted([n for n in z.namelist() if '/image/' in n and n.endswith('.png')],
                     key=lambda n:hashlib.sha256(n.encode()).digest())[:limit]
        for scale in (0,2.5,1.8,3.5):
            rows=[]
            for name in names:
                raw=z.read(name)
                ref=Image.open(io.BytesIO(z.read(name.replace('/image/','/label/'))))
                try:mask,_=segment.propose(raw,scale)
                except ValueError as e:
                    if not str(e).startswith(('前景范围','图像过小','没有找到')):raise
                    mask=None
                rows.append((*overlap(ref,mask),mask is not None))
            print(scale,len(rows),sum(r[2] for r in rows),sum(r[1]>=.5 for r in rows),
                  round(statistics.mean(r[0] for r in rows),5),flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('archive',type=Path)
    cli.add_argument('--limit',type=int,default=120)
    args=cli.parse_args()
    validate(args.archive,args.limit)
