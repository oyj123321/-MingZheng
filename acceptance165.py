"""Reproducible synthetic acceptance. No patient data or accuracy claims."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import time

import app
import assessment as a
import vision

# One independent clause per fixture. Expected current personal attributes fixed before inference.
SAMPLES=[
    ('我最近怕冷',{'E15':'冷感'}),
    ('我总是怕热',{'E15':'热感'}),
    ('我喜欢喝热水',{'E16':'偏温'}),
    ('我喜欢喝凉水',{'E16':'偏凉'}),
    ('我只想喝冰镇的饮料',{'E16':'偏凉'}),
    ('我喝水一定要温的才行',{'E16':'偏温'}),
    ('我特别畏惧寒冷',{'E15':'冷感'}),
    ('别人都觉得温度正好我却总觉得很热',{'E15':'热感'}),
    ('去年怕冷',{}),
    ('现在没有怕热',{}),
    ('我母亲喜欢喝热水',{}),
    ('我室友怕冷',{}),
    ('我从来都谈不上怕热',{}),
    ('你喜欢喝凉水吗？',{}),
    ('睡眠一直不错',{}),
    ('我怕冷也喜欢喝热水',{'E15':'冷感','E16':'偏温'})
]

def sample(text):
    return dict(name='合成核对',student='仅复核引用与来源',text=text,roi=[120,30,880,975],demo=True)

def compare(run):
    rows=[]
    for text,expected in SAMPLES:
        d=sample(text)
        started=time.monotonic()
        r=run(d)
        ms=round((time.monotonic()-started)*1000,3)
        assert not any(s["method"]=="fallback" for s in r["steps"])
        actual={(x['field'],x['value']) for x in r['items'] if x.get('field') and not x.get('missing')}
        ref=set(expected.items())
        plans=[s for s in r['steps'] if s['method']=='model']
        calls=[t for s in r['steps'] for t in s['meta'].get('extractions',[]) if t['method']=='model']
        rows.append(dict(text=text,expected=expected,actual=dict(actual),miss=len(ref-actual),
            extra=len(actual-ref),repair=int(actual!=ref),slots=sum(dict(actual).get(k)!=expected.get(k)
                for k in ('E15','E16')),ms=ms,calls=len(calls),planning=len(plans),
            tokens=sum(t['meta'].get('tokens',0) for t in calls+plans)))
    return dict(totals={k:sum(x[k] for x in rows) for k in ('miss','extra','repair','slots','ms','calls','planning','tokens')},rows=rows)

def main():
    doc={'fixtures_sha256':hashlib.sha256(json.dumps(SAMPLES).encode()).hexdigest()}
    blob=app.demo_image()
    d=sample('我怕冷，喜欢喝热水。')
    def path(r):return [s['action'] for s in r['steps'] if not s['action'].startswith('review_')]
    base=a.execute(d,blob,'fixed')
    changed=deepcopy(a.SPEC)
    changed['checks'][5][1].append(6)
    plus=a.execute(d,blob,'fixed',spec=changed)
    assert path(base)==['body','interview'] and path(plus)==['body','interview','coat']
    assert sum('score' in e for e in plus['items'])==2
    doc['T1']=dict(before=path(base),after=path(plus),fields=plus['plan']['fields'])
    # Real absence via a temporary weights directory. Only coat remains.
    import tempfile,shutil
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as root:
        shutil.copyfile(vision.DIR/'coat02.json',Path(root)/'coat02.json')
        with patch.object(vision,'DIR',Path(root)):
            removed=a.execute(d,blob,'fixed',spec=changed)
    assert 'body' not in path(removed) and 'handoff' in path(removed)
    assert any(e.get('field')=='E07' and 'score' in e for e in removed['items'])
    assert all('body' not in s['options'] for s in removed['steps'])
    doc['T2']=dict(actions=path(removed),alerts=removed['alerts'])
    # Hold interview evidence and image fixed. Change only the reviewed body color.
    def result(label):
        decisions={i['id']:label if i['field']=='E05' else i['value'] for i in base['items'] if i.get('field')}
        return a.assess(base['plan'],base['items'],decisions)['result']
    assert result('淡白')=='同组 · 甲' and result('红')=='分组冲突 · 转教师'
    doc['T3']=dict(before=result('淡白'),after=result('红'),raw=base['initial']['result'])
    print(json.dumps(doc,ensure_ascii=False),flush=True)
    # Warm the model on a different fixture. Report separately from paired extraction.
    tic=time.monotonic()
    warm=a.execute(sample('昨天未见出汗。'),blob,'model')
    doc['warm_ms']=round((time.monotonic()-tic)*1000)
    assert any(s['method']=='model' for s in warm['steps'])
    assert not any(s['method']=='fallback' for s in warm['steps'])
    doc['model']=next(s['meta']['model'] for s in warm['steps'] if s['method']=='model')
    doc['T4']={}
    for mode in ['fixed','model']:
        result4=compare(lambda row:a.execute(row,None,mode,goal='A10'))
        doc['T4'][mode]=result4
        print(mode,result4['totals'],flush=True)
        assert result4['totals']['calls']==(32 if mode=='model' else 0)
    # Freeze the extractor. Compare the first available acquisition, not assessment accuracy.
    doc['order_only']=[]
    for reason,target in [('学生认为图像选区不准，请核查颜色','body'),
                          ('学生记不清饮水描述，请查问诊','interview'),
                          ('学生引用的怕冷原句是否正确','interview'),
                          ('学生怀疑舌体色受灯光影响','body'),
                          # Additional cases frozen before testing the source-aware prompt.
                          ('这句话说的是本人还是家属？','interview'),
                          ('镜头白平衡可能失真。','body'),
                          ('把上周的情况当成了今天的感受。','interview'),
                          ('框里可能混进了嘴唇。','body'),
                          ('照片曝光太高，看不出原来的颜色。','body'),
                          ('不清楚他到底爱不爱喝温水。','interview')]:
        row=dict(d,student=reason)
        first=[]
        for mode in ('fixed','planning_only'):
            trace=a.execute(row,blob,mode)
            assert not any(s['method']=='fallback' for s in trace['steps'])
            assert sorted(path(trace))==['body','interview']
            first.append(trace['steps'][0]['action'])
        doc['order_only'].append(dict(split='initial' if len(doc['order_only'])<4 else 'additional',reason=reason,target=target,fixed=first[0],planner=first[1]))
    print('first-tool hits',[(k,sum(x[k]==x['target'] for x in doc['order_only'])) for k in ('fixed','planner')])
    output=Path(os.environ['MZ_ACCEPTANCE'])
    output.write_text(json.dumps(doc,indent=2,ensure_ascii=False),encoding='utf8')
    print('PASS T1 T2 T3 T4 (comparison completed; improvement is not assumed)')

if __name__=='__main__':main()
