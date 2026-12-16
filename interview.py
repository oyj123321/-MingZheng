"""Constrained offline topic suggestion; literal source spans only."""
import re
import os,sys,subprocess,json,atexit
from functools import lru_cache
import models, spans, vision

VERSION='Qwen2.5-0.5B · 01'+(' · BF16' if os.name=='nt' else ' · FP32')
TOPICS=[*spans.GROUPS,'其他或不明']
KEYS='饮水 口渴 寒热 出汗 睡眠 食欲 精神 其他'.split()
EXAMPLES='喜欢喝凉茶 口干舌燥 畏寒怕热 满头大汗 失眠多梦 胃口不好 全身乏力 昨天周五'.split()
PREFIX=''.join(f'描述：{a}\n类别：{b}\n' for a,b in zip(EXAMPLES,KEYS))

def _readonly_weights(path):
    # Only used for the SHA-256 pinned BF16 checkpoint verified in load().
    # The normal Windows copy-on-write mapping can reserve a full extra GB
    # of page file. This mapping must never be used for training or mutation.
    import mmap,torch,warnings,math
    with path.open('rb') as f:
        data=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
    start=8+int.from_bytes(data[:8],'little')
    header=json.loads(data[8:start])
    tensors={}
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='The given buffer is not writable.*')
        for key,item in header.items():
            if key=='__metadata__':continue
            lo,hi=item['data_offsets']
            count=math.prod(item['shape'])
            if item['dtype']!='BF16' or hi-lo!=2*count or lo<0 or hi+start>len(data):
                raise ValueError('Unexpected model format')
            tensors[key]=torch.frombuffer(data,dtype=torch.bfloat16,count=count,
                                          offset=start+lo).reshape(item['shape'])
    return tensors

@lru_cache(maxsize=1)
def load():
    import torch
    torch.set_num_threads(1)
    # Keep weight conversion synchronous on memory-constrained Windows hosts.
    os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD","1")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS","1")
    from transformers import AutoTokenizer, AutoModelForCausalLM
    for key in models.FILES:
        if key.startswith('qwen/'):
            models.verify(key)
    folder=vision.DIR/'qwen'
    tok=AutoTokenizer.from_pretrained(folder,local_files_only=True,trust_remote_code=False,padding_side='left')
    kwargs=dict(local_files_only=True,trust_remote_code=False,attn_implementation='eager')
    if os.name=='nt':
        from transformers import AutoConfig,Qwen2ForCausalLM
        config=AutoConfig.from_pretrained(folder,local_files_only=True,trust_remote_code=False)
        net=Qwen2ForCausalLM.from_pretrained(None,config=config,dtype=torch.bfloat16,
            state_dict=_readonly_weights(folder/'model.safetensors'),**kwargs)
    else:
        net=AutoModelForCausalLM.from_pretrained(folder,dtype=torch.float32,use_safetensors=True,**kwargs)
    net.eval().requires_grad_(False)
    torch.set_num_threads(4)
    return tok,net

def _predict(lines):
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

# Windows may start a worker when the CPU runtime is not yet loaded.
_worker=None

def close_worker():
    global _worker
    if _worker is None:return
    p,_worker=_worker,None
    try:p.stdin.close()
    except BrokenPipeError:pass
    try:p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p.terminate()
        p.wait()
    p.stdout.close()

atexit.register(close_worker)

def classify(lines):
    if os.name!='nt':return _predict(lines)
    # A local read-only inference can be retried once after a worker exit.
    try:
        return _classify_worker(lines)
    except (BrokenPipeError,EOFError):
        return _classify_worker(lines)

def _classify_worker(lines):
    global _worker
    if _worker is None or _worker.poll() is not None:
        close_worker()
        # Loading both model families at once can exhaust the Windows commit limit.
        # Caller holds vision.lock. Rebuild these caches on the next image request.
        import gc,segment
        vision.weights.cache_clear()
        segment.load.cache_clear()
        if 'coat_transfer' in sys.modules:
            sys.modules['coat_transfer'].backbone.cache_clear()
        gc.collect()
        # Reuse the already loaded CPU runtime after image inference. Starting
        # a second copy of torch here can exceed the Windows commit limit.
        if 'torch' in sys.modules:
            return _predict(lines)
        _worker=subprocess.Popen([sys.executable,'-u',__file__],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW,
                env=dict(os.environ,OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1'))
    try:
        _worker.stdin.write((json.dumps(lines)+'\n').encode('ascii'))
        _worker.stdin.flush()
        raw=_worker.stdout.readline()
        if not raw:raise EOFError('Local worker stopped')
        reply=json.loads(raw)
        if not isinstance(reply,list) or len(reply)!=len(lines) or any(x not in TOPICS for x in reply):
            raise RuntimeError('Local model unavailable')
        return reply
    except (ValueError,OSError,RuntimeError,EOFError):
        close_worker()
        raise

if __name__=='__main__':
    for line in sys.stdin.buffer:
        try:result=_predict(json.loads(line))
        except Exception as e:
            print(type(e).__name__,getattr(e,'winerror',None),file=sys.stderr)
            result=None
        print(json.dumps(result),flush=True)
