"""Frozen single-teacher feasibility exercise. Use separate codes for independent runs."""
from pathlib import Path
from statistics import median
import json
import time
from flask import request, jsonify, abort
import desk20
from teaching17 import digest,encode,field,require

SCHEMA="""
CREATE TABLE IF NOT EXISTS study20(
 author TEXT PRIMARY KEY, version TEXT NOT NULL, frozen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rounds20(
 author TEXT NOT NULL, idx INTEGER NOT NULL, started REAL NOT NULL,
 ended REAL, answer TEXT, draft TEXT, edits INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(author,idx));
"""
CASES=json.loads(Path(__file__).with_name('f20_cases.json').read_text(encoding='utf8'))
if digest(CASES)!='1577c6fe2a5dd331defea3f128f958d74d4b636c75b3b95acd0e25cad7410a57':
    raise ValueError('F20 manifest changed')
ISSUES=dict(subject='主体错置',negation='遗漏否定或反证',time='既往当成现在',inference='饮水偏好推为体感',
            quality='图像质量不足',repeat='重复计作独立来源',quote='原文引句不符')
CHECKS=['主体与时间','引句及否定','图像和来源适用性']
GAP=86400

def hints(case):
    facts=desk20.scan(case['text'],case['student'])
    result=[]
    for q in desk20.evaluate(facts):
        if q['risks']:
            hit=facts[q['risks'][0]][0]
            result.append(dict(owner=q['id'],quote=hit['label'],body=q['ask']))
    if '无图' not in case['obs']:
        result.append(dict(owner='A01 / A08',quote=case['obs'],body='图像质量和独立来源数能否支持这句话？'))
    return result

def freeze():
    rows=[]
    for case in CASES:
        public={k:v for k,v in case.items() if k!='issues'}
        rows.append(dict(material=public,reference=case['issues'],tips=hints(public)))
    return dict(rows=rows,issues=ISSUES,checks=CHECKS,gap=GAP,version='F20.1',engine=desk20.VERSION,
                order=list(range(12))+list(range(6,12))+list(range(6)))

def score(packet,records):
    groups=[{},{}]
    for r in records:
        if r['ended'] is None:continue
        sample=packet['rows'][packet['order'][r['idx']]]
        response=json.loads(r['answer'])
        if response.get('skip'):continue
        expected=set(sample['reference'])
        actual=set(response['issues'])
        groups[r['idx']//12][sample['material']['id']]=dict(seconds=round(r['ended']-r['started'],3),
           misses=sorted(expected-actual),extras=sorted(actual-expected),hits=len(actual&expected),
           expected=len(expected),checks=len(response['checks']),edits=r['edits'],rating=response['rating'])
    manual,assisted=groups
    ids=sorted(manual.keys()&assisted.keys())
    pairs=[dict(id=k,manual=manual[k],assisted=assisted[k],
                delta=round(assisted[k]['seconds']-manual[k]['seconds'],3)) for k in ids]
    def summarize(g):
        rows=[g[k] for k in ids]
        return dict(hits=sum(r['hits'] for r in rows),expected=sum(r['expected'] for r in rows),
                    omissions=sum(len(r['misses']) for r in rows),extra=sum(len(r['extras']) for r in rows),
                    complete=[sum(r['checks'] for r in rows),len(rows)*len(packet['checks'])],
                    edits=sum(r['edits'] for r in rows),median_rating=median(r['rating'] for r in rows) if ids else None,
                    median_seconds=median(r['seconds'] for r in rows) if ids else None)
    return dict(pairs=pairs,unpaired=[s['material']['id'] for s in packet['rows'] if s['material']['id'] not in ids],
                median_delta=median(p['delta'] for p in pairs) if pairs else None,
                manual=summarize(manual),assisted=summarize(assisted))

def read(con,who,now):
    study=con.execute('SELECT * FROM study20 WHERE author=?',(who,)).fetchone()
    if not study:return dict(phase='new',author=who),None,[]
    packet=json.loads(study['frozen'])
    require(digest(packet)==study['version'],'冻结材料校验失败')
    records=[dict(r) for r in con.execute('SELECT * FROM rounds20 WHERE author=? ORDER BY idx',(who,))]
    active=records[-1] if records and records[-1]['ended'] is None else None
    idx=len(records)-int(active is not None)
    phase='manual' if idx<12 else 'assisted' if idx<24 else 'complete'
    deadline=records[11]['ended']+packet['gap'] if idx>=12 else None
    if idx==12 and now<deadline:phase='wait'
    view=dict(author=who,phase=phase,index=idx,version=study['version'],unlock=deadline,
              token=digest([study['version'],who,idx,records[-1] if records else None]),now=now)
    if active:
        row=packet['rows'][packet['order'][idx]]
        view.update(material=row['material'],started=active['started'],edits=active['edits'],
                    draft=json.loads(active['draft'] or 'null'),checks=packet['checks'],issues=packet['issues'])
        if phase=='assisted':view['tips']=row['tips']
    if phase=='complete':view['report']=score(packet,records)
    return view,packet,records

def validate(data,packet):
    for key,values in [('issues',packet['issues']),('checks',packet['checks'])]:
        selected=data.get(key)
        if (not isinstance(selected,list) or not all(isinstance(k,str) and k in values for k in selected)
            or len(set(selected))!=len(selected)):abort(400,description='选项无效')
    if type(data.get('rating'))!=int or data['rating'] not in range(1,6):abort(400,description='请按 1 至 5 评分')
    return dict(issues=data['issues'],checks=data['checks'],rating=data['rating'],reason=field(data,'reason',800))

def install(app,db):
    @app.post('/api/study20')
    def study():
        d=request.get_json(silent=True)
        if not isinstance(d,dict):abort(400)
        who=field(d,'author',32)
        op=d.get('op')
        with db() as con:
            con.execute('BEGIN IMMEDIATE')
            now=time.time()
            view,packet,records=read(con,who,now)
            if op=='open':return jsonify(view)
            if op=='create':
                require(packet is None,'该代号已有记录，请继续原试验')
                packet=freeze()
                con.execute('INSERT INTO study20 VALUES(?,?,?)',(who,digest(packet),encode(packet)))
            else:
                require(packet and d.get('token')==view['token'],'试验已变化，请重新载入')
                if op=='export':
                    require(view['phase']=='complete','两轮结束后才可导出')
                    return jsonify(summary=view,packet=packet,records=records)
                require(view['phase'] in ('manual','assisted'),'当前不能开始或提交')
                idx=view['index']
                if op=='start':
                    require('material' not in view,'本例已开始')
                    con.execute('INSERT INTO rounds20(author,idx,started) VALUES(?,?,?)',(who,idx,now))
                elif op in ('save','finish','skip'):
                    require('material' in view and now>=view['started'],'请先开始本例')
                    answer=encode({'skip':True} if op=='skip' else validate(d,packet))
                    changed=int(op!='skip' and view['draft'] is not None and answer!=records[-1]['draft'])
                    if op=='save':
                        con.execute('UPDATE rounds20 SET draft=?,edits=edits+? WHERE author=? AND idx=?',
                                    (answer,changed,who,idx))
                    else:
                        con.execute('UPDATE rounds20 SET answer=?,ended=?,edits=edits+? WHERE author=? AND idx=?',
                                    (answer,now,changed,who,idx))
                else:abort(400)
            return jsonify(read(con,who,now)[0])
