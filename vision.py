"""Local research adapter for two external SE-ResNet state dictionaries.
Architecture reference and labels: see MODEL.md. No downloaded Python is run.
"""
import hashlib
import coat_features
import importlib.util
import io
import os
import threading
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageStat

DIR = Path(os.environ.get('MZ_WEIGHTS', Path(__file__).parent/'weights'))
RELEASE = 'V1.0_Beta'
TASKS = {
    'tongue_color': ('da6d9fc11af12a821e7efd5504a678b602d9818d547bc5d91582c30f32756c22',
                     ['淡白','淡红','红','绛','青紫']),
    'tongue_coat_color': ('73a7f76f185545211ff6ddac645e7d696d356c1d7dfc5ab4eb65053b59e17398',
                          ['白','黄','灰黑'])
}
lock = threading.Lock()

COAT='tongue_coat_color'
THICK='thickness'
THICK_SHA='95c45d2e6b8e99a3eaae224fb1272f2f01fb12765603d8292971db265d0c313b'
WEIGHTS={**TASKS,THICK:(THICK_SHA,['薄','厚'])}

def has_coat():
    return (DIR/'coat02.json').is_file()

def active_version():
    return RELEASE+(' / '+coat_features.VERSION if has_coat() else ' / 原版苔色')

def digests():
    hashes={k:v[0] for k,v in TASKS.items()}
    if has_coat():hashes[COAT]=coat_features.load(DIR/'coat02.json')[2]
    return hashes

def ready(tasks=None):
    return importlib.util.find_spec('torch') is not None and all(
        (k==COAT and has_coat()) or (DIR/(k+'.pth')).is_file() for k in (tasks or TASKS))

@lru_cache(maxsize=3)
def weights(task):
    import torch
    raw=(DIR/(task+'.pth')).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=WEIGHTS[task][0]:
        raise ValueError('权重校验未通过')
    return torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)

def classify(crop,tasks=None,legacy=False):
    import torch
    from torch.nn import functional as F
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    tensor=torch.frombuffer(bytearray(crop.tobytes()),dtype=torch.uint8)
    tensor=tensor.view(crop.height,crop.width,3).permute(2,0,1).float()[None]/255
    tensor=(tensor-torch.tensor([.29,.22,.23])[None,:,None,None])/torch.tensor([.34,.27,.28])[None,:,None,None]
    def predict(task):
        if task==COAT and not legacy and has_coat():
            return coat_features.predict(crop,coat_features.load(DIR/'coat02.json'))
        params=weights(task)
        def norm(x,conv,bn,stride=1):
            w=params[conv+'.weight']
            out=F.conv2d(x,w,stride=stride,padding=w.shape[-1]//2)
            return F.batch_norm(out,*(params[bn+'.'+s] for s in ('running_mean','running_var','weight','bias')))
        z=F.max_pool2d(norm(tensor,'conv1','bn1',2).relu(),3,2,1)
        for level in range(1,5):
            i=0
            while f'layer{level}.{i}.conv1.weight' in params:
                prefix=f'layer{level}.{i}.'
                stride=2 if level>1 and not i else 1
                branch=z
                for j in (1,2,3):
                    branch=norm(branch,prefix+f'conv{j}',prefix+f'bn{j}',stride if j==2 else 1).relu()
                gate=branch.mean((2,3))
                for j in (1,2):
                    k=prefix+f'seNet.fc{j}'
                    gate=F.linear(gate,params[k+'.weight'],params[k+'.bias'])
                    gate=gate.relu() if j==1 else gate.sigmoid()
                if i==0:
                    z=norm(z,prefix+'downsample.0',prefix+'downsample.1',stride)
                z=(z+branch*gate[:,:,None,None]).relu()
                i+=1
        p=F.linear(z.mean((2,3)),params['fc.weight'],params['fc.bias']).softmax(1)[0]
        if len(p)!=len(WEIGHTS[task][1]) or not torch.isfinite(p).all():
            raise ValueError('模型输出异常')
        return [{'label':WEIGHTS[task][1][i],'score':round(float(p[i]),6)}
                for i in p.argsort(descending=True).tolist()]
    with torch.inference_mode():
        return {k:predict(k) for k in (tasks or TASKS)}

def analyze(blob,roi,mask=None,*,compare_coat=False,details=False,only=None):
    im=Image.open(io.BytesIO(blob)).convert('RGB')
    box=[round(n*im.size[i%2]/1000) for i,n in enumerate(roi)]
    result=dict(version=active_version(),roi=roi,box=box,source=hashlib.sha256(blob).hexdigest())
    if min(box[2]-box[0],box[3]-box[1])<64:
        return dict(result,warning='框选区短边不足 64 像素，请换用更清晰的教学图。')
    crop=im.crop(box)
    region=mask.crop(box) if mask is not None else None
    stat=ImageStat.Stat(crop.convert('L'),region)
    result.update(brightness=round(stat.mean[0]),contrast=round(stat.stddev[0],1))
    if not 28<=stat.mean[0]<=236 or stat.stddev[0]<6:
        return dict(result,warning='区域过暗、过亮或对比度过低，暂停分类。')
    if ImageStat.Stat(crop.convert('HSV'),region).mean[1]<12:
        return dict(result,warning='缺少足够的颜色信息，无法比较颜色。')
    if region is not None:
        crop=Image.composite(crop,Image.new('RGB',crop.size),region)
    crop.thumbnail((448,448))
    if not (ready([only]) if only else ready()):
        return dict(result,warning='未配置本地 PyTorch 或权重，请参考 MODEL.md。')
    with lock:
        try:
            if only:
                digest=coat_features.load(DIR/'coat02.json')[2] if only==COAT and has_coat() else TASKS[only][0]
                return dict(result,models=classify(crop,[only]),digests={only:digest})
            if compare_coat:
                if not has_coat():raise ValueError('请训练 Coat-02')
                return dict(result,models=classify(crop,[COAT]),baseline=classify(crop,[COAT],legacy=True))
            result.update(models=classify(crop),digests=digests())
            if details:
                if has_coat():
                    result['priority_review']=result['models'][COAT][0]['score']<coat_features.REVIEW_THRESHOLD
                if (DIR/'coat06.json').is_file():
                    try:
                        import coat_fusion
                        params=coat_fusion.load(DIR/'coat06.json')
                        rows=coat_fusion.predict(crop,params)
                        gray=next(row['score'] for row in rows if row['label']=='灰黑')
                        result['gray_review']=dict(version=coat_fusion.VERSION,digest=params[3],
                            threshold=params[2],score=gray,flag=gray>=params[2])
                    except (ValueError,OSError,ImportError,RuntimeError,KeyError,TypeError,IndexError):
                        result['gray_error']='灰黑复核提示不可用，请检查可选权重。'
                import morphology
                try:
                    result['morphology']=morphology.measure(crop,region,DIR)
                except (ValueError,OSError,ImportError,KeyError,RuntimeError,TypeError):
                    result['morph_error']='形态分析不可用，请检查 OpenCV 与本地模型。'
                if (DIR/'thickness.pth').is_file():
                    try:
                        result['thickness']=classify(crop,[THICK])[THICK]
                        result['thickness_digest']=THICK_SHA
                    except (ValueError,OSError,ImportError,KeyError,RuntimeError):
                        result['thickness_error']='厚薄权重不可用'
            return result
        except (ValueError,OSError,ImportError,RuntimeError,KeyError) as err:
            return dict(result,warning='模型未能运行，请检查依赖和文件校验。'+type(err).__name__)

if __name__=='__main__':
    from urllib.request import urlopen
    DIR.mkdir(exist_ok=True,parents=True)
    for task,(digest,_) in TASKS.items():
        name=task+'.pth'
        dest=DIR/name
        if not dest.exists():
            with urlopen('https://github.com/TonguePicture-SKaRD/TongueDiagnosis/releases/download/'+RELEASE+'/'+name, timeout=120) as resp:
                raw=resp.read(120000000)
            if hashlib.sha256(raw).hexdigest()!=digest:
                raise SystemExit('Unexpected SHA-256: '+name)
            dest.write_bytes(raw)
        weights(task)
        print(name,'verified')
