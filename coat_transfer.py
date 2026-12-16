"""Frozen image encoders. No untrusted model code is imported."""
import hashlib
from functools import lru_cache
from PIL import Image
import vision

ENCODERS={
    'dino':('vit_small_patch14_dinov2.lvd142m','4610ca143709d58a633b6397a74412c2c3842454',
            '04d27f3400d059fc0cfd7d17dd1909a75bf3ea8fb3eeb48b97cb99e57ee20081',168),
    'mobile':('mobilenetv3_large_100.ra_in1k','96f46a1c52932f27492dff66c72378eb99b443a7',
              'f425af34cc1cead2b5d6211f789a1f30b94835dc32f9c0fcc5a916e4fd2dde85',192)
}

@lru_cache(maxsize=2)
def backbone(name):
    import timm,torch
    from safetensors.torch import load
    model_id,_,digest,size=ENCODERS[name]
    raw=(vision.DIR/(model_id+'.safetensors')).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Encoder mismatch')
    kwargs={'dynamic_img_size':True} if name=='dino' else {}
    model=timm.create_model(model_id,pretrained=False,**kwargs)
    model.load_state_dict(load(raw))
    return model.eval()

def embed(images,name):
    import numpy as np,torch
    size=ENCODERS[name][3]
    inputs=np.stack([np.asarray(im.resize((size,size),Image.Resampling.BICUBIC)) for im in images])
    net=backbone(name)
    with torch.inference_mode():
        x=torch.from_numpy(inputs).float()/255
        x=(x-torch.tensor([.485,.456,.406]))/torch.tensor([.229,.224,.225])
        z=net.forward_features(x.permute(0,3,1,2).contiguous())
        if name=='dino':return torch.cat([z[:,0],z[:,1:].mean(1)],1).numpy()
        return z.mean((2,3)).numpy()
def load_head(folder,version="03"):
    import json,numpy as np
    raw=(folder/f'coat{version}.json').read_bytes()
    d=json.loads(raw)
    names=d['names']
    widths=dict(dino=768,mobile=960,color=615) if version=='03' else dict(local=1260,color=615)
    if (not names or len(names)>3 or len(set(names))!=len(names)
            or any(n not in widths for n in names) or d['labels']!=['白','黄','灰黑']
            or d['version']!='Coat-'+version):
        raise ValueError('Coat structure')
    w,b=np.asarray(d['coef'],float),np.asarray(d['intercept'],float)
    if (w.shape!=(3,sum(widths[n] for n in names)) or b.shape!=(3,)
            or not np.isfinite(w).all() or not np.isfinite(b).all()):
        raise ValueError('Coat parameters')
    return names,w,b,hashlib.sha256(raw).hexdigest()

def predict(crop,head):
    import numpy as np,coat_features
    names,w,b,_=head
    import coat_local
    def block(k):
        if k=='color':return coat_features.features(crop)
        if k=='local':return coat_local.features(crop)
        return embed([crop],k)[0]
    vec=np.concatenate([block(k) for k in names])
    logits=w@vec+b
    if not np.isfinite(logits).all():raise ValueError('Coat output')
    p=np.exp(logits-logits.max())
    p/=p.sum()
    return [dict(label=coat_features.LABELS[i],score=round(float(p[i]),6)) for i in p.argsort()[::-1]]
