"""Explainable outline and dark-line measurements, not diagnostic labels."""
import hashlib
import json
from PIL import Image

VERSION='Contour-01'
CRACK='DSCT-01'

def outline(mask):
    """Coordinates are expressed in a 0..1000 view box of the selected crop."""
    import cv2
    import numpy as np
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not contours:return None
    contour=max(contours,key=cv2.contourArea)
    x,y,w,h=cv2.boundingRect(contour)
    if min(w,h)<32 or cv2.contourArea(contour)<.12*w*h:return None
    a=cv2.approxPolyDP(contour,max(1,min(w,h)*.006),True)
    height,width=mask.shape
    def xy(pt):return [round(int(pt[0])*1000/width),round(int(pt[1])*1000/height)]
    points=[]
    hull=cv2.convexHull(a,returnPoints=False)
    if len(hull)>=3 and len(a)>=4:
        try:
            defects=cv2.convexityDefects(a,hull)
        except cv2.error:
            # Degenerate or self-intersecting contours cannot support notch counts.
            return None
        for _,_,idx,depth in (() if defects is None else defects[:,0,:]):
            px,py=a[idx,0]
            if (.12<(py-y)/h<.88 and abs((px-x)/w-.5)>.26
                    and .018<=depth/256/w<=.12):
                points.append(xy((px,py)))
    ratio=w/h
    return dict(ratio=round(ratio,3),shape='横向较宽' if ratio>1.12 else '纵向较长' if ratio<.88 else '宽高接近',
                border=[xy(p[0]) for p in a],notches=points)

def lines(im):
    """Return dark-ridge descriptors and paths in the crop's normalized space."""
    import cv2
    import numpy as np
    rgb=np.asarray(im.convert('RGB').resize((300,300),Image.Resampling.BILINEAR))
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    inner=cv2.erode((rgb.max(2)>24).astype('uint8'),np.ones((17,17),np.uint8))
    inner[:8]=inner[-8:]=0
    inner[:,:8]=inner[:,-8:]=0
    if inner.sum()<1000:return None,[]
    gray=cv2.GaussianBlur(gray,(3,3),.7)
    feats=[]
    paths=[]
    for size in [7,15,27]:
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(size,size))
        contrast=cv2.morphologyEx(gray,cv2.MORPH_BLACKHAT,kernel)
        contrast[inner==0]=0
        valid=contrast[inner>0]
        feats.extend(np.percentile(valid,[80,95,99,99.8]))
        for threshold in [12,22,35]:
            bw=((contrast>=threshold)&(inner>0)).astype('uint8')
            n,labels,stats,_=cv2.connectedComponentsWithStats(bw)
            sizes=stats[1:,4]
            spans=np.max(stats[1:,2:4],axis=1)
            keep=(sizes>=12)&(spans>=9)
            feats.extend([bw.sum()/inner.sum(),keep.sum(),sizes[keep].sum()/inner.sum(),
                          spans[keep].sum(),spans.max(initial=0)])
            if size==15 and threshold==22:
                for idx in sorted(np.where(keep)[0],key=lambda i:-spans[i])[:16]:
                    if spans[idx]<14:continue
                    contours,_=cv2.findContours((labels==idx+1).astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                    c=cv2.approxPolyDP(max(contours,key=cv2.contourArea),1.5,True)
                    paths.append(np.rint(c[:,0,:]*1000/300).astype(int).tolist())
    return np.asarray(feats,dtype='float64'),paths

def measure(crop,region,folder):
    import numpy as np
    import cv2
    try:
        feats,paths=lines(crop)
        border=outline(np.asarray(region)) if region is not None else None
    except cv2.error as err:
        raise ValueError('Invalid geometry') from err
    result=dict(version=VERSION,paths=paths,outline=border)
    path=folder/'dsct01.json'
    if feats is not None and path.is_file() and region is not None and paths:
        raw=path.read_bytes()
        data=json.loads(raw)
        w=np.array(data['coef'])
        if data['version']!=CRACK or w.shape!=feats.shape:raise ValueError('DSCT parameter mismatch')
        score=float(w@feats+data['bias'])
        if not np.isfinite(score):raise ValueError('invalid DSCT score')
        result.update(crack='较重组' if score>=0 else '较轻组',crack_version=CRACK,
                      crack_digest=hashlib.sha256(raw).hexdigest())
    return result
