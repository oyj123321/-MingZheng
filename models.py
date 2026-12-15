"""Pinned optional downloads. Inference only reads local files."""
import hashlib
from pathlib import Path
from urllib.request import urlopen
from vision import DIR

TOM='orangeshushu/TOM/resolve/9d6d43fa5c65a138bd0e2d2aa41b411be0d3a3ee/'
QWEN='Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/'
FILES={
    'TOM_S.pth':'9c794ae236b422e4bc31cacfe900cd76f85ed665e127d2e048ac7a5a22f47d5d',
    'qwen/config.json':'18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45',
    'qwen/generation_config.json':'e558847a8b4402616f1273797b015104dc266fe4b520056fca88823ba8f8ebe6',
    'qwen/tokenizer.json':'c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539',
    'qwen/tokenizer_config.json':'5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583',
    'qwen/merges.txt':'599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3',
    'qwen/vocab.json':'ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910',
    'qwen/model.safetensors':'fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe',
}

def verify(key,path=None):
    sha=hashlib.sha256()
    with (path or DIR/key).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            sha.update(block)
    if sha.hexdigest()!=FILES[key]:
        raise ValueError('校验失败 '+key)
    return DIR/key

if __name__=='__main__':
    for key in FILES:
        dst=DIR/key
        if not dst.exists():
            dst.parent.mkdir(parents=True,exist_ok=True)
            url='https://huggingface.co/'+(QWEN if '/' in key else TOM)+Path(key).name
            tmp=dst.with_suffix('.part')
            with urlopen(url,timeout=120) as src,tmp.open('wb') as out:
                for chunk in iter(lambda:src.read(1024*1024),b''):
                    out.write(chunk)
            verify(key,tmp)
            tmp.replace(dst)
        print(verify(key).name,'verified')
