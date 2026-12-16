"""Colour and texture summaries for white, yellow, and grey/black coating."""
import io
from PIL import Image

LABELS=['白','黄','灰黑']
VERSION='Coat-02'
REVIEW_THRESHOLD=.80

def features(im):
    import cv2
    import numpy as np
    rgb=np.asarray(im.convert('RGB').resize((96,96),Image.Resampling.BILINEAR))
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB)
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    l=lab[:,:,0].astype('float32')
    diff=np.abs(l-cv2.GaussianBlur(l,(7,7),1.5))
    r,g,b=rgb.astype('float32').transpose(2,0,1)
    chroma=(r+g-2*b)/(r+g+b+1)
    red=(r-g)/(r+g+b+1)
    channels=np.dstack((rgb,lab,hsv[:,:,1:],chroma,red,diff))
    gy,gx=np.mgrid[:96,:96]
    ellipse=((gx-47.5)/40)**2+((gy-47.5)/41)**2
    valid=rgb.max(axis=2)>12
    result=[]
    for area in (ellipse<1,ellipse<.4,(ellipse<1)&(gy<46),(ellipse<1)&(gy>=46),ellipse<3):
        mask=valid&area
        if mask.sum()<20:mask=area
        pixels=channels[mask]
        result.extend(np.percentile(pixels,[5,25,50,75,95],axis=0).ravel())
        result.extend(pixels.mean(0))
        result.extend(pixels.std(0))
        result.extend(np.histogram(hsv[:,:,0][mask],bins=18,range=(0,180))[0]/len(pixels))
        for a in (lab[:,:,1],lab[:,:,2]):
            result.extend(np.histogram(a[mask],bins=14,range=(80,178))[0]/len(pixels))
    return np.array(result,dtype='float32')

def from_bytes(raw):
    im=Image.open(io.BytesIO(raw)).convert('RGB')
    im.thumbnail((448,448))
    return features(im)
def load(path):
    import hashlib,json,numpy as np
    raw=path.read_bytes()
    params=json.loads(raw)
    w=np.array(params['coef'],dtype='float64')
    b=np.array(params['intercept'],dtype='float64')
    if (params['version']!=VERSION or params['labels']!=LABELS or w.shape!=(3,615)
            or b.shape!=(3,) or not np.isfinite(w).all() or not np.isfinite(b).all()):
        raise ValueError('Coat-02 参数异常')
    return w,b,hashlib.sha256(raw).hexdigest()

def predict(im,params):
    import numpy as np
    w,b,_=params
    scores=w@features(im)+b
    if not np.isfinite(scores).all():raise ValueError('苔色输出异常')
    exp=np.exp(scores-scores.max())
    p=exp/exp.sum()
    return [{'label':LABELS[i],'score':round(float(p[i]),6)} for i in p.argsort()[::-1]]
