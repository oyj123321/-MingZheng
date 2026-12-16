"""Sensitivity to the mask, without using either prediction as ground truth."""
import io, zipfile
from PIL import Image
import segment,vision

def compare(path):
    rows=[]
    with zipfile.ZipFile(path) as z:
        files=sorted(n for n in z.namelist() if '/test/' in n and n.endswith('.png'))
        for i,name in enumerate(files,1):
            raw=z.read(name)
            ref=Image.open(io.BytesIO(z.read(name.replace('/test/','/test label/')))).convert('L').point(lambda x:255 if x>=128 else 0)
            try:mask,info=segment.propose(raw)
            except ValueError as err:
                if not str(err).startswith(('前景范围','图像过小','没有找到')):raise
                continue
            roi=[round(v*1000/ref.size[j%2]) for j,v in enumerate(ref.getbbox())]
            a=vision.analyze(raw,roi,ref)
            b=vision.analyze(raw,info['roi'],mask)
            if 'warning' in a or 'warning' in b:
                error=a.get('warning') or b.get('warning')
                if not error.startswith(('框选区','区域过暗','缺少足够')):raise RuntimeError(error)
                rows.append(dict(id=i,error=error))
                continue
            rows.append(dict(id=i,**{k:[p['models'][k][0]['label'] for p in (a,b)] for k in vision.TASKS}))
            if len(rows)%10==0:print('pairs',len(rows),flush=True)
    valid=[r for r in rows if 'error' not in r]
    return dict(n=len(files),accepted=len(rows),paired=len(valid),tasks={
        k:sum(r[k][0]==r[k][1] for r in valid) for k in vision.TASKS}),rows
