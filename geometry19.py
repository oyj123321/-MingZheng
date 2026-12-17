"""Twenty-four routing fixtures. Teacher values are scripted inputs to the evaluator only."""
import json
from pathlib import Path
import sys
import app
import assessment as a
import attribution18 as attr
import follow19 as loop

def run():
    rows=[]
    blob=app.demo_image()
    for group in ('充分','缺项','冲突','失效'):
        for i in range(6):
            goal='A06' if i%2==0 else 'A09'
            text=['我最近怕冷，平时喜欢喝温水。','最近畏寒，我喜欢喝热茶。','现在怕冷，喜欢喝温水。'][i//2]
            roi=[90+i*8,40+i*10,900-i*9,950-i*6]
            name=group+str(i)
            d=dict(name=name,text=text,student='复核图文证据',roi=roi,demo=True)
            raw=a.execute(d,blob,'fixed',goal)
            src=attr.sources(raw,blob if group!='失效' else None,[])
            assert all(s['located']==(group!='失效' or s['kind']=='text') for s in src)
            values={'E05':'淡白','E07':'白','E15':'冷感','E16':'偏温'}
            if group=='冲突':values['E05']='红'
            accepted={s['id']:values[s['field']] for s in src if s['located'] and
                      not (group=='缺项' and s['field']==raw['plan']['fields'][-1])}
            state=a.assess(raw['plan'],raw['items'],accepted)
            ctx=dict(source=src,plan=raw['plan'],baseline=state,text=text,student=d['student'])
            checks=loop.checks(ctx,raw['items'])
            allowed,status=loop.options(ctx,checks,[])
            if group=='充分':assert state['result']=='同组 · 甲'
            if group=='冲突':assert not allowed and '转教师' in status
            if group=='失效':assert not allowed and state['missing'] and '转教师' in status
            if group=='缺项':
                step=loop.step(ctx,allowed,'fixed')
                assert step['resume']==goal and step['selection']['field']==state['missing'][0]
                accepted.update({s['id']:values[s['field']] for s in src})
                assert a.assess(raw['plan'],raw['items'],accepted)['result']=='同组 · 甲'
            rows.append(dict(case=name,goal=goal,roi=roi,text=text,expected=group,
                             baseline=state['result'],status=status,actions=[o['key'] for o in allowed],
                             models=[s['weights'] for s in src if s['kind']=='image']))
    return rows

if __name__=='__main__':
    result=run()
    with Path(sys.argv[1]).open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=1)
    print('G24',len(result))
