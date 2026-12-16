"""Optional v0.7 weights only, fixed SHA-256. No files uploaded."""
import hashlib
from urllib.request import urlopen
import vision
from coat_transfer import ENCODERS

def assets():
    for model,rev,digest,_ in ENCODERS.values():
        yield model+'.safetensors',f'https://huggingface.co/timm/{model}/resolve/{rev}/model.safetensors',digest
    yield ('thickness.pth','https://github.com/TonguePicture-SKaRD/TongueDiagnosis/releases/download/'
           +vision.RELEASE+'/thickness.pth',vision.THICK_SHA)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--thickness-only',action='store_true')
    args=parser.parse_args()
    vision.DIR.mkdir(exist_ok=True,parents=True)
    for name,url,expected in assets():
        if args.thickness_only and name!='thickness.pth':continue
        path=vision.DIR/name
        if not path.exists():
            with urlopen(url,timeout=150) as src:
                raw=src.read(120000000)
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Download failed for '+name)
            path.write_bytes(raw)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError('Checksum failed for '+name)
        print(name,'verified')
