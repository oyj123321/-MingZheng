"""Seed an isolated demo only. Uses no existing records or source images."""
import io
import json
import os
from pathlib import Path
import app

def main():
    if Path(app.app.config['DB']).exists():raise RuntimeError('Choose a fresh teaching database')
    app.init()
    c=app.app.test_client()
    def post(path,**data):
        r=c.post('/api/'+path,headers={'X-MZ':'local'},data=data)
        if r.status_code!=200:raise RuntimeError(r.status_code)
        return r.json
    ids=[post('sandbox')['id']]
    cid=post('case',name='合成图 · 选区疑问',student='我把图上的色块看成了舌苔，但选区可能框错。请老师核对颜色判断依据。',
             text='自述「午后口渴」，目前喜欢喝凉水。',quote='午后口渴',roi='120,30,880,975',
             photo=(io.BytesIO(app.demo_image()),'synthetic.jpg'))['id']
    ids.append(cid)
    results=[]
    for cid in ids:
        for mode in ('fixed','model'):
            rid=post('agent/'+str(cid),mode=mode,rev=1,confirm='yes')['id']
            run=c.get('/api/trace/'+str(rid)).json
            summary=dict(mode=mode,steps=[(s['action'],s['method'],s['ms'],s['meta'].get('model')) for s in run['steps']],
                         features=[e['kind'] for e in run['items'] if 'score' in e])
            print(json.dumps(summary,ensure_ascii=False),flush=True)
            assert len(summary['features'])==2
            if mode=='model':
                assert any(s['method']=='model' for s in run['steps'])
                assert not any(s['method']=='fallback' for s in run['steps'])
            results.append(run)
    if os.getenv('MZ_AUDIT_FILE'):
        Path(os.environ['MZ_AUDIT_FILE']).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':main()
