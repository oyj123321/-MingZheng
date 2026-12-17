"""Offline blind evaluation. No medical labels are passed into infer()."""
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from audit215 import FIELD, OPTIONS
from dataset_check import digest
from dx_assets import save

PROMPT = '仅核对教学图中指定字段的颜色。没有可辨认舌图或看不清请选择无法判断。仅输出字母。'
CONTENT = json.dumps({'task':'audit','字段':FIELD},ensure_ascii=False)+'\n'+'\n'.join(
    k+'. '+v for k,v in zip('ABC',OPTIONS))


def load(root,role):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor, AutoConfig
    torch.set_num_threads(2)
    cfg = AutoConfig.from_pretrained(root,local_files_only=True)
    if cfg.model_type != {'qwen':'qwen3_vl','sz':'qwen2_5_vl'}[role]:
        raise ValueError('wrong model')
    if torch.cuda.mem_get_info()[0]<26*1024**3:
        raise RuntimeError('insufficient GPU memory')
    opts = dict(local_files_only=True,trust_remote_code=False)
    proc = AutoProcessor.from_pretrained(root,**opts)
    net = AutoModelForImageTextToText.from_pretrained(root,dtype=torch.bfloat16,
        device_map={'':0},attn_implementation='sdpa',use_safetensors=True,**opts).eval()
    ids = [proc.tokenizer.encode(k,add_special_tokens=False) for k in 'ABC']
    if any(len(t)!=1 for t in ids):
        raise ValueError('unsupported tokens')
    chat = proc.apply_chat_template([{'role':'user','content':[
        {'type':'image'},{'type':'text','text':PROMPT+CONTENT}]}],
        tokenize=False,add_generation_prompt=True)

    @torch.inference_mode()
    def infer(image):
        batch = proc(text=[chat],images=[image],return_tensors='pt').to('cuda')
        logits = net(**batch,logits_to_keep=1,use_cache=False).logits[0,-1]
        scores = logits[[t[0] for t in ids]].float()
        if not torch.isfinite(scores).all():
            raise ValueError('invalid logits')
        return int(scores.argmax())
    return infer


def run(work,root,role):
    data = work.parent/'dual214'/'validated'
    info = dict(adapter=digest(Path(__file__)),model=role,config=digest(root/'config.json'),
                prompt=hashlib.sha256((PROMPT+CONTENT).encode()).hexdigest())
    infer = load(root,role)
    for cohort,source in [('val','TMC-Tongue'),('tmc','TMC-Tongue'),('dx','TongueDx2')]:
        if role=='qwen' and cohort!='val':
            continue
        path = work/f'{role}-{cohort}.json'
        doc = json.loads(path.read_text()) if path.exists() else dict(info=info,results={})
        if doc['info']!=info:
            raise ValueError('stale cache')
        out = doc['results']
        name = 'dx' if cohort=='dx' else 'tmc'
        split = 'val' if cohort=='val' else 'test'
        keys = [(r['sha'],r['image']) for r in json.loads((data/(name+'.json')).read_text())
                if r['split']==split]
        with ZipFile(work.parents[1]/'datasets'/source/'archive.zip') as z:
            for i,(key,f) in enumerate(keys,1):
                if key in out:
                    continue
                raw = z.read(f)
                if hashlib.sha256(raw).hexdigest()!=key:
                    raise ValueError('wrong input')
                image = Image.open(io.BytesIO(raw)).convert('RGB')
                image.thumbnail((448,448))
                buf = io.BytesIO()
                image.save(buf,format='PNG')
                out[key] = dict(pixels=hashlib.sha256(buf.getvalue()).hexdigest(),vote=infer(image))
                if i==1 or i%25==0 or i==len(keys):
                    save(path,doc)
                    print(role,cohort,i,flush=True)


if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
