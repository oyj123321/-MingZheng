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

def propose(blob):
    import torch, cv2
    import numpy as np
    from torch.nn import functional as F
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    if min(im.size)<64 or np.asarray(im.convert('L')).std()<6:
        raise ValueError('图像过小或对比度不足，无法分割。')
    with vision.lock,torch.inference_mode():
        torch.set_num_threads(4)
        net,w,b=load()
        x=torch.tensor(np.array(im.resize((224,224)))).float()/255
        x=(x-torch.tensor([.485,.456,.406]))/torch.tensor([.229,.224,.225])
        logits=F.conv2d(net.forward_features(x.permute(2,0,1)[None]),w,b)
        dense=F.interpolate(logits,size=(im.height,im.width),mode='bilinear',align_corners=False)
        fg=(dense[0,0]>0).byte().numpy()
    n,labels,stats,_=cv2.connectedComponentsWithStats(fg)
    if n<2:
        raise ValueError('没有找到可用前景，请保留手动框选。')
    best=1+stats[1:,4].argmax()
    x,y,w,h,area=map(int,stats[best])
    ratio=area/(im.width*im.height)
    if ratio<.03:
        raise ValueError('前景范围不足 3%')
    if ratio>.95:
        raise ValueError('前景范围超过 95%')
    if min(w,h)<64:
        raise ValueError('前景范围短边不足 64 像素')
    mask=Image.fromarray((labels==best).astype('uint8')*255)
    roi=[round(v*1000/im.size[i%2]) for i,v in enumerate((x,y,x+w,y+h))]
    digest=hashlib.sha256(blob+mask.tobytes()).hexdigest()
    return mask,dict(method='TOM-S · ROI-01',roi=roi,fraction=round(ratio,4),digest=digest)

def preview(blob,mask):
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    dim=Image.blend(im,Image.new('RGB',im.size,'#092522'),.8)
    overlay=Image.composite(im,dim,mask)
    overlay.thumbnail((720,540))
    buf=io.BytesIO()
    overlay.save(buf,format='JPEG',quality=92)
    return base64.b64encode(buf.getvalue()).decode('ascii')
