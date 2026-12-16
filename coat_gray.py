"""Spatial colour and texture descriptors for the gray/black coating study."""
from PIL import Image

def features(im):
    import cv2
    import numpy as np
    rgb=np.asarray(im.convert('RGB').resize((128,128),Image.Resampling.BILINEAR))
    L,A,B=cv2.split(cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32'))
    r,g,b=cv2.split(rgb.astype('float32'))
    sat=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)[:,:,1].astype('float32')
    C=np.hypot(A-128,B-128)
    diff=L-cv2.GaussianBlur(L,(15,15),3)
    dark=cv2.morphologyEx(L,cv2.MORPH_BLACKHAT,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(11,11)))
    y,x=np.mgrid[:128,:128]
    radius=((x-63.5)/57)**2+((y-63.5)/60)**2
    fg=(radius<1)&(r>25)&(g>9)&(b>8)&(L<250)
    if fg.sum()<200:fg=radius<1
    gray=255-L-.85*sat
    signals=np.dstack([L,A,B,C,sat,r,g,b,gray,L+.6*sat,r-g,g-b,r-b,
                       (r-b)/(r+b+1),diff,np.abs(diff),dark])
    out=[]
    for area in [radius<1,radius<.35,(radius<.68)&(y<60),(radius<.68)&(y>=60),radius>.62]:
        mask=area&fg
        if mask.sum()<50:mask=fg
        pix=signals[mask]
        out.extend(np.percentile(pix,[5,25,50,75,95],axis=0).ravel())
        out.extend(pix.std(0))
        for index in [0,3,4,8]:
            order=np.argsort(pix[:,index],kind='stable')
            n=len(order)//5
            out.extend(pix[order[:n]].mean(0))
            out.extend(pix[order[-n:]].mean(0))
        for limit in (45,75,105):
            for level in (100,135,170,205):
                s=(sat<limit)&(L<level)&mask
                smooth=cv2.morphologyEx(s.astype('uint8'),cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
                out.extend([s.sum()/len(pix),smooth.sum()/len(pix)])
    return np.array(out,dtype='float32')
VERSION='Coat-05'

def probabilities(x,heads,gain):
    """Arithmetic mixture. Merge gray and black only after softmax."""
    import numpy as np
    out=0
    for w,b in heads:
        z=x@w.T+b
        p=np.exp(z-z.max(axis=-1,keepdims=True))
        p/=p.sum(axis=-1,keepdims=True)
        out=out+np.stack([p[...,0],p[...,1],p[...,2:].sum(axis=-1)],axis=-1)
    out[...,2]*=gain
    return out/out.sum(axis=-1,keepdims=True)

def load(path):
    import json,hashlib,numpy as np
    raw=path.read_bytes()
    d=json.loads(raw)
    if d['version']!=VERSION or d['labels']!=['白','黄','灰黑'] or not 1<=len(d['heads'])<=6:
        raise ValueError('Invalid Coat-05 metadata')
    gain=float(d['gain'])
    threshold=float(d['review'])
    if not 0<gain<=3 or not 0<=threshold<=1:raise ValueError('Invalid threshold')
    heads=[]
    for head in d['heads']:
        w,b=np.asarray(head['coef'],float),np.asarray(head['bias'],float)
        if (w.ndim!=2 or w.shape[1]!=1925 or len(w) not in (3,4) or b.shape!=(len(w),)
                or not np.isfinite(w).all() or not np.isfinite(b).all()):
            raise ValueError('Invalid Coat-05 coefficients')
        heads.append((w,b))
    return heads,gain,threshold,hashlib.sha256(raw).hexdigest()

def predict(crop,params):
    import numpy as np,coat_features
    x=np.hstack([coat_features.features(crop),features(crop)])
    p=probabilities(x,*params[:2])
    if not np.isfinite(p).all():raise ValueError('Invalid Coat-05 output')
    return [dict(label=coat_features.LABELS[i],score=round(float(p[i]),6)) for i in p.argsort()[::-1]]
