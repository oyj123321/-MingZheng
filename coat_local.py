"""Local color contrast between interior and peripheral reference regions."""
import io
from PIL import Image

def features(im):
    import cv2,numpy as np
    rgb=np.asarray(im.resize((112,112),Image.Resampling.BILINEAR))
    L,A,B=cv2.split(cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32'))
    R,G,C=cv2.split(rgb.astype('float32'))
    sat=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)[:,:,1]
    v=np.dstack((L,A,B,R,G,C,sat,(R-C)/(R+C+1),(G-C)/(G+C+1),(R-G)/(R+G+1),
                 (R+G-2*C)/(R+G+C+1),B-A,np.hypot(A-128,B-128),np.abs(L-cv2.GaussianBlur(L,(7,7),1))))
    y,x=np.mgrid[:112,:112]
    ellipse=((x-55.5)/49)**2+((y-55.5)/51)**2
    valid=(R>30)&(G>12)&(C>8)&(L<246)&(ellipse<1)
    if valid.sum()<300:valid=ellipse<1
    ref=v[valid&(ellipse>.59)]
    if len(ref)<100:ref=v[valid]
    median=np.median(ref,axis=0)
    spread=np.maximum(np.std(ref,axis=0),.01)
    out=[]
    for region in [(ellipse<.38),(ellipse<.8)&(y<55),(ellipse<.8)&(y>=55),ellipse<1]:
        pix=v[valid&region]
        if len(pix)<100:pix=v[valid]
        q=np.percentile(pix,[10,35,65,90],axis=0)
        out.extend((q-median).ravel())
        out.extend(((q-median)/spread).ravel())
        out.extend(np.corrcoef(pix.T+np.linspace(0,1e-6,len(pix)))[np.triu_indices(pix.shape[1],1)])
        for channel in [0,1,2,6]:
            idx=np.argsort(pix[:,channel])
            m=len(idx)//5
            out.extend(np.mean(pix[idx[:m]],axis=0))
            out.extend(np.mean(pix[idx[-m:]],axis=0))
    return np.nan_to_num(np.asarray(out,dtype='float32'))

def from_bytes(raw):
    im=Image.open(io.BytesIO(raw)).convert('RGB')
    im.thumbnail((448,448))
    return features(im)
