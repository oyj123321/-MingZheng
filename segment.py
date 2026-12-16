"""Experimental coarse foreground proposal. Never validates anatomy."""
import io, hashlib, base64
from functools import lru_cache
from PIL import Image
import models, vision

@lru_cache(maxsize=1)
def load():
    import timm, torch
    w=torch.load(models.verify('TOM_S.pth'),map_location='cpu',weights_only=True)
    net=timm.create_model('tiny_vit_5m_224',num_classes=21841,pretrained=False)
    net.load_state_dict({k[9:]:v for k,v in w.items() if k.startswith('backbone.')})
    return net.eval(),w['decoder.weight'],w['decoder.bias']

METHOD='TOM-S · ROI-02'

def foreground(im):
    import torch,cv2
    import numpy as np
    from torch.nn import functional as F
    net,w,b=load()
    x=torch.tensor(np.array(im.resize((224,224)))).float()/255
    x=(x-torch.tensor([.485,.456,.406]))/torch.tensor([.229,.224,.225])
    logits=F.conv2d(net.forward_features(x.permute(2,0,1)[None]),w,b)
    dense=F.interpolate(logits,size=(im.height,im.width),mode='bilinear',align_corners=False)
    n,labels,stats,_=cv2.connectedComponentsWithStats((dense[0,0]>0).byte().numpy())
    if n<2:return None
    best=1+stats[1:,4].argmax()
    return Image.fromarray((labels==best).astype('uint8')*255)

def refine(im,coarse,scale):
    from PIL import ImageChops
    x,y,right,bottom=coarse.getbbox()
    side=round(max(right-x,bottom-y)*scale)
    left=max(0,min(im.width-side,(x+right-side)//2))
    top=max(0,min(im.height-side,(y+bottom-side)//2))
    box=(left,top,min(im.width,left+side),min(im.height,top+side))
    new=foreground(im.crop(box))
    if new is None:return None
    candidate=Image.new('L',im.size)
    candidate.paste(new,box)
    a=coarse.histogram()[255]
    b=candidate.histogram()[255]
    common=ImageChops.darker(coarse,candidate).histogram()[255]
    if not .25*a<=b<=4*a or 2*common/(a+b)<.35:return None
    return candidate

def detect(im,scale):
    mask=foreground(im)
    if mask is None:raise ValueError('没有找到可用前景，请保留手动框选。')
    area=im.width*im.height
    initial=mask.histogram()[255]/area
    if initial<.002 or initial>.95:raise ValueError('前景范围异常')
    x,y,r,b=mask.getbbox()
    legacy=initial>=.03 and min(r-x,b-y)>=64
    zoom=False
    if scale and initial<.08:
        candidate=refine(im,mask,scale)
        if candidate is not None:
            mask=candidate
            zoom=True
    if not legacy and not zoom:raise ValueError('前景范围未通过局部复核')
    x,y,r,b=mask.getbbox()
    fraction=mask.histogram()[255]/area
    if not .003<=fraction<=.95 or min(r-x,b-y)<32:
        raise ValueError('前景范围过小或异常')
    return mask,zoom,initial,fraction

def propose(blob,scale=3.5):
    import torch
    import numpy as np
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    if min(im.size)<64 or np.asarray(im.convert('L')).std()<6:
        raise ValueError('图像过小或对比度不足，无法分割。')
    with vision.lock,torch.inference_mode():
        torch.set_num_threads(4)
        mask,zoom,initial,fraction=detect(im,scale)
    box=mask.getbbox()
    roi=[round(v*1000/im.size[i%2]) for i,v in enumerate(box)]
    digest=hashlib.sha256(blob+mask.tobytes()).hexdigest()
    return mask,dict(method=METHOD if scale else 'TOM-S · ROI-01',roi=roi,
                     fraction=round(fraction,5),digest=digest,refined=zoom,
                     initial=round(initial,5),short=min(box[2]-box[0],box[3]-box[1]))

def preview(blob,mask):
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    dim=Image.blend(im,Image.new('RGB',im.size,'#092522'),.8)
    overlay=Image.composite(im,dim,mask)
    overlay.thumbnail((720,540))
    buf=io.BytesIO()
    overlay.save(buf,format='JPEG',quality=92)
    return base64.b64encode(buf.getvalue()).decode('ascii')
