"""Optional dataset fetcher. Run only after reviewing RESEARCH.md."""
import argparse
from pathlib import Path
from urllib.request import urlopen
import benchmark,coating,topics

FILES={
    'crack':('dsct.zip','https://zenodo.org/records/5724045/files/data.zip?download=1','7a82927b5a37fb40c4db46474d98c2da6fadd8bb8caef1dbc838f0a93ccefdfd'),
    'segmentation':('tongue-study.zip',benchmark.URL,benchmark.DIGEST),
    'coating':('images.zip','https://zenodo.org/records/20970467/files/images.zip?download=1',coating.DIGEST),
    'text':('4.TCMeEE.jsonl','https://zenodo.org/records/20465629/files/4.TCMeEE.jsonl?download=1',topics.DIGEST)
}

def fetch(name,folder):
    filename,url,digest=FILES[name]
    path=folder/filename
    if not path.exists():
        folder.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix('.part')
        with urlopen(url,timeout=150) as src,tmp.open('wb') as out:
            for block in iter(lambda:src.read(1024*1024),b''):out.write(block)
        if benchmark.sha(tmp)!=digest:raise ValueError('Unexpected download: '+filename)
        tmp.replace(path)
    if benchmark.sha(path)!=digest:raise ValueError('Local file mismatch: '+filename)
    print(filename,'verified')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dataset',choices=[*FILES,'all'])
    cli.add_argument('--dir',type=Path,default=benchmark.ROOT/'instance'/'datasets')
    args=cli.parse_args()
    for key in FILES if args.dataset=='all' else [args.dataset]:fetch(key,args.dir)
