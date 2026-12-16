"""Constrained offline topic suggestion; literal source spans only."""
import re
import os
from functools import lru_cache
import models, spans, vision

VERSION='Qwen2.5-0.5B · 01'
TOPICS=[*spans.GROUPS,'其他或不明']
KEYS='饮水 口渴 寒热 出汗 睡眠 食欲 精神 其他'.split()
EXAMPLES='喜欢喝凉茶 口干舌燥 畏寒怕热 满头大汗 失眠多梦 胃口不好 全身乏力 昨天周五'.split()
PREFIX=''.join(f'描述：{a}\n类别：{b}\n' for a,b in zip(EXAMPLES,KEYS))

@lru_cache(maxsize=1)
def load():
    import torch
    torch.set_num_threads(4)
    # Keep weight conversion synchronous on memory-constrained Windows hosts.
    os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD","1")
    from transformers import AutoTokenizer, AutoModelForCausalLM
    for key in models.FILES:
        if key.startswith('qwen/'):
            models.verify(key)
    folder=vision.DIR/'qwen'
    tok=AutoTokenizer.from_pretrained(folder,local_files_only=True,trust_remote_code=False,padding_side='left')
    net=AutoModelForCausalLM.from_pretrained(folder,local_files_only=True,trust_remote_code=False,
            dtype=torch.float32,disable_mmap=(os.name=='nt'),use_safetensors=True,attn_implementation='eager').eval()
    return tok,net

def classify(lines):
    import torch
    tok,net=load()
    tokens=[tok.encode(k,add_special_tokens=False)[0] for k in KEYS]
    prompts=[PREFIX+f'描述：{s}\n类别：' for s in lines]
    answers=[]
    with torch.inference_mode():
        for i in range(0,len(prompts),4):
            batch=tok(prompts[i:i+4],return_tensors='pt',padding=True,add_special_tokens=False)
            logits=net(**batch,logits_to_keep=1,use_cache=False).logits[:,-1,tokens]
            if not torch.isfinite(logits).all():
                raise ValueError('invalid output')
            answers.extend(TOPICS[k] for k in logits.argmax(-1).tolist())
    return answers

def extract(text):
    clauses=[m for m in re.finditer(r'[^，,。；;！!？?\n]+',text) if m.group().strip()]
    if len(clauses)>24 or any(len(m.group())>180 for m in clauses) or not clauses:
        raise ValueError('请分段输入，最多 24 个分句，每句 180 字。')
    if not all((vision.DIR/k).is_file() for k in models.FILES if k.startswith('qwen/')):
        raise ValueError('缺少本机中文模型，请按 MODEL.md 配置或使用词表。')
    with vision.lock:
        topics=classify([m.group() for m in clauses])
    hints=spans.extract(text)
    out=[]
    for m,topic in zip(clauses,topics):
        matches=[h for h in hints if h['offset']==m.start()]
        flags=list(dict.fromkeys(f for h in matches for f in h['flags'] if f!='原文提及'))
        flags.append('语境待核')
        out.append(dict(hit=m.group(),clause=m.group(),start=m.start(),end=m.end(),offset=m.start(),
                        flags=flags,category=topic,lexicon=list(dict.fromkeys(h['category'] for h in matches))))
    return out
