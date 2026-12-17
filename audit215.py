"""Independent, blind image review. Never put paths, labels or predictions in prompts."""
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
import planner_client
from dataset_check import digest
from dx_assets import save

OPTIONS = ['可辨认，未见黄色舌苔','可辨认，见黄色舌苔','无法判断或看不清']
FIELD = '苔色 · 是否可见黄色舌苔（忽略嘴唇、背景和舌质）'
MODEL = 'Qwen3-VL-8B-Instruct'


def blind(raw, choose):
    im = Image.open(io.BytesIO(raw)).convert('RGB')
    im.thumbnail((448,448))
    buf = io.BytesIO()
    im.save(buf,format='PNG')
    encoded = base64.b64encode(buf.getvalue()).decode('ascii')
    choice, info = choose({'task':'audit','字段':FIELD,'crop':encoded},OPTIONS,audit=True)
    if info.get('model')!=MODEL or type(choice)!=int or choice not in (0,1,2):
        raise ValueError('unverified teacher response')
    return dict(vote=choice, pixels=hashlib.sha256(buf.getvalue()).hexdigest(),tokens=info['tokens'])


def identity():
    return dict(model=MODEL,field=FIELD,options=OPTIONS,worker=digest(Path(__file__).with_name('planner_worker.py')),
                adapter=digest(Path(__file__)),resize=448)


def run(tmc,dx,out):
    for name,archive in [('tmc',tmc),('dx',dx)]:
        path = out/(name+'-blind.json')
        rows = json.loads((out/(name+'.json')).read_text('utf8'))
        keys = [(r['sha'],r['image']) for r in rows if r['split']=='test']
        doc = json.loads(path.read_text('utf8')) if path.exists() else dict(info=identity(),results={})
        if doc['info']!=identity():
            raise ValueError('changed model adapter')
        results = doc['results']
        with ZipFile(archive) as z:
            for i,(key,image) in enumerate(keys,1):
                if key in results:
                    continue
                raw = z.read(image)
                if hashlib.sha256(raw).hexdigest()!=key:
                    raise ValueError('image mismatch')
                results[key] = blind(raw,planner_client.choose)
                if i%10==0 or i==len(keys) or i==1:
                    save(path,doc)
                    print(name,i,len(keys),flush=True)


if __name__=='__main__':
    import sys
    run(*map(Path,sys.argv[1:]))
