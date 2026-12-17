"""Teaching overlays on immutable 1.9 observations. No new medical decision rules."""
import json
import re
import time
from pathlib import Path

from flask import abort, jsonify, request
import assessment
import follow19
import planner_client
from teaching17 import digest, encode, field, require

SCHEMA="""
CREATE TABLE IF NOT EXISTS desk20(
 id INTEGER PRIMARY KEY, run INTEGER NOT NULL, snapshot TEXT NOT NULL, entry TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS desk20_run ON desk20(run,id);
CREATE TABLE IF NOT EXISTS protocol20(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, packet TEXT NOT NULL);
"""
SPEC=json.loads(Path(__file__).with_name('ontology20.json').read_text(encoding='utf8'))
TOOLS={
 '定位':['roi','image','text','student','quote','broken','repeat','sharedImage'],
 '质量':['body','coat','poor','weakBody','weakCoat'],
 '语境':['self','other','negative','uncertain','past','current','pastOnly'],
 '引证':['cross','opposite']}
LABEL=dict(zip(sum(TOOLS.values(),[]),[
 '选区','对应图像','原文','学生理由','唯一引句','引句缺失或重复','同一原句被重复引用','同图多字段不可重复计数',
 '已复核舌体色','已复核苔色','图像质量待核','舌体色低分待核','苔色低分待核',
 '本人线索','其他主体','否定词','语气不确定','既往','当前','仅见既往时间',
 '饮品偏好被推为体感','学生描述与原句可能相反']))
def compile_checks(spec):
    seen=set()
    for q in spec['checks']:
        if q['id'] in seen or not set(q.get('depends',[]))<=seen:raise ValueError('invalid order')
        if not q['all'] or not q['title'] or not q['ask']:raise ValueError('empty check')
        for op in ('all','any','optional','exclude'):
            if not set(q.get(op,[]))<=LABEL.keys():raise ValueError('unknown fact')
        seen.add(q['id'])
    return digest([spec,TOOLS,LABEL])

VERSION=compile_checks(SPEC)
def ref(kind,label,**kwargs):
    return dict(kind=kind,label=label,**kwargs)

def scan(text,student,quality=()):
    facts={}
    def put(k,v):facts.setdefault(k,[]).append(v)
    def cite(a,b):
        return ref('text',text[a:b],start=a,end=b)
    if text.strip():put('text',cite(0,len(text)))
    if student.strip():put('student',ref('student',student))
    quotes=re.findall(r'[「“"]([^」”"\n]{1,500})[」”"]',student)
    for i,s in enumerate(quotes):
        a=text.find(s)
        if a<0 or text.find(s,a+1)>=0:
            put('broken',ref('student',student))
        else:
            put('quote',cite(a,a+len(s)))
            if s in quotes[:i]:put('repeat',cite(a,a+len(s)))
    for name,pattern in [('other',follow19.RISK[0][1].replace('|他|','|(?<!其)他|')+'|同桌'),('past',follow19.RISK[1][1]),
        ('negative',follow19.RISK[2][1]),('uncertain',follow19.RISK[3][1]),
        ('current','现在|最近|今天|目前|这几天|如今|此刻|这两天|近来'),('self','我|本人')]:
        for m in re.finditer(pattern,text):
            put(name,cite(*m.span()))
    if 'past' in facts and 'current' not in facts:put('pastOnly',facts['past'][0])
    if (re.search('怕冷|怕热|畏寒|冷感|热感',student) and re.search('冰|水|喝|茶|饮',text)
        and not re.search('怕冷|怕热|畏寒|发冷|发热|身上|觉得|感觉',text)):
        put('cross',cite(0,len(text)))
    for m in re.finditer(r'(?:不再|没有|不|并不|否认)(怕冷|怕热|畏寒)',text):
        if re.search('(?<!不)(?<!再)(?<!认)(?<!有)'+m[1],student):
            put('opposite',cite(*m.span()))
    for q in quality:
        if q['field'] not in ('E05','E07'):continue
        loc=q['source']
        if not loc or not q['located']:continue
        link=ref('image','原图选区',eid=q['id'],box=loc['box'],sha256=loc['sha256'])
        if 'image' in facts and facts['image'][0]['sha256']==loc['sha256']:
            facts['sharedImage']=[facts['image'][0],link]
        if 'image' not in facts:
            put('image',link)
            put('roi',link)
        adopted=q['value'] not in (None,'排除')
        if adopted:put('body' if q['field']=='E05' else 'coat',link)
        if q['flags'] and not adopted:
            put('poor',link)
            put('weakBody' if q['field']=='E05' else 'weakCoat',link)
    return facts

def evaluate(facts,spec=SPEC):
    results={}
    for q in spec['checks']:
        deps=[a for a in q.get('depends',[]) if results[a]['state']!='可回查']
        missing=[LABEL[k] for k in q['all'] if not facts.get(k)]
        anyof=q.get('any',[])
        if anyof and not any(facts.get(k) for k in anyof):
            missing.append('或'.join(LABEL[k] for k in anyof))
        risks=[k for k in q['exclude'] if facts.get(k)]
        found=[k for k in q['all']+anyof+q.get('optional',[]) if facts.get(k)]
        state='有疑点' if risks else '待补核' if missing or deps else '可回查'
        results[q['id']]=dict(**q,state=state,missing=missing,blocked=deps,
            risks=risks,found=found,providers=[name for name,ks in TOOLS.items()
            if set(ks)&set(q['all']+anyof+q.get('optional',[])+q['exclude'])])
    return list(results.values())

def lines(ctx,quality,facts,checks):
    rows=[]
    def add(owner,body,links):
        if links:rows.append(dict(id='F%02d'%(len(rows)+1),owner=owner,body=body,refs=links))
    for q in checks:
        for k in q['risks']:
            add(q['id'],'请核对“'+LABEL[k]+'”这一提示。'+q['ask'],facts[k][:2]+facts.get('student',[])[:1])
    for s in quality:
        if s['value'] in (None,'排除') or not s['located']:continue
        loc=s['source']
        link=ref(loc['kind'],loc.get('quote','原图选区'),eid=s['id'],**{k:v for k,v in loc.items() if k in ('start','end','box','sha256')})
        add(ctx['plan']['goal'],'复核采用的'+ctx['plan']['labels'][s['field']]+'为“'+s['value']+'”。',[link])
    if ctx['baseline']['conflict']:
        add(ctx['plan']['goal'],'已复核字段存在分歧，请保留不同意见并交教师核对。',
            [r['refs'][0] for r in rows if r['owner']==ctx['plan']['goal']])
    for k in ctx['baseline']['missing']:
        if k in follow19.ASK:
            add(ctx['plan']['goal'],ctx['plan']['labels'][k]+'尚未满足前提。建议追问“'+follow19.ASK[k]+'”',facts.get('text',[]))
    if facts.get('quote'):
        add('A07','引句可以回到问诊原文。请核对它能否支持学生的推断。',facts['quote'][:2])
    if not rows and facts.get('student'):
        add('A07','请为学生理由补充原始依据，暂不判断。',facts['student'])
    return rows

def draft(rows,student,mode,choose=None):
    if mode not in ('fixed','model'):abort(400)
    selected=rows[:8]
    if not selected:abort(409,description='没有可回查资料')
    pick=0
    meta={}
    method='fixed' if mode=='fixed' else 'forced'
    if mode=='model' and len(selected)>1:
        try:
            pick,meta=assessment.rank(choose or planner_client.choose,
               {'task':'feedback','学生理由':student[:240],'来源':[
                   [s['id'],s['refs'][0]['label'][:64]] for s in selected]},
               [s['id']+' '+s['body'] for s in selected])
            method='model'
        except assessment.FAILURES:
            method='fallback'
    lead=selected[pick]
    rest=[s for s in selected if s!=lead]
    return dict(method=method,meta=meta,options=[r['id'] for r in selected],
                lines=[lead]+rest[:2],chosen=lead['id'])

def protocols(con):
    out={}
    for row in con.execute('SELECT * FROM protocol20 ORDER BY id'):
        entry=json.loads(row['packet'])
        out[row['name']]=dict(entry,seq=row['id'],status=entry['status'] if entry['version']==VERSION else '需重审')
    return out

def state(con,rid):
    view,ctx,raw=follow19.session(con,rid)
    facts=scan(ctx['text'],ctx['student'],view['quality'])
    checks=evaluate(facts)
    reviews=protocols(con)
    history=[dict(json.loads(r['entry']),id=r['id'],snapshot=r['snapshot'])
             for r in con.execute('SELECT * FROM desk20 WHERE run=? ORDER BY id',(rid,))]
    snap=digest([VERSION,ctx['snapshot'],facts,reviews])
    return dict(snapshot=snap,token=digest([snap,len(history)]),version=VERSION,
        readonly=view['readonly'],checks=checks,facts=facts,labels=LABEL,history=history,reviews=reviews,
        suggestions=lines(ctx,view['quality'],facts,checks),student=ctx['student'],run=rid,
        rev=ctx['rev'],goal=ctx['plan']['goal'],case=ctx['case'],baseline=ctx['baseline'])

def install(app,db):
    @app.route('/api/desk20/<int:rid>',methods=['GET','POST'])
    def desk(rid):
        con=db()
        with con:
            con.execute('BEGIN')
            v=state(con,rid)
        if request.method=='GET':return jsonify(v)
        data=request.get_json(silent=True)
        if not isinstance(data,dict):abort(400)
        op=data.get('op')
        require(not v['readonly'] and v['token']==data.get('token'),'记录已更新或只读，请重新加载')
        if op=='draft':
            packet=draft(v['suggestions'],v['student'],data.get('mode'))
            packet.update(review=v['reviews'],version=VERSION)
        elif op=='sign':
            last=v['history'][-1] if v['history'] else None
            require(last and last['op']=='draft' and last['id']==data.get('parent')
                    and last['snapshot']==v['snapshot'],'请先为当前版本生成新草稿')
            edits=data.get('edits')
            if not isinstance(edits,dict) or set(edits)!={r['id'] for r in last['lines']}:abort(400)
            packet=dict(author=field(data,'author',32),parent=last['id'],lines=[
                dict(r,body=field(edits,r['id'],500)) for r in last['lines']])
        else:abort(400)
        packet.update(op=op,stamp=int(time.time()))
        with con:
            con.execute('BEGIN IMMEDIATE')
            current=state(con,rid)
            require(not current['readonly'] and current['token']==v['token'],'依据已更新，请刷新')
            con.execute('INSERT INTO desk20(run,snapshot,entry) VALUES(?,?,?)',(rid,v['snapshot'],encode(packet)))
            return jsonify(state(con,rid))

    @app.route('/api/protocol20',methods=['GET','POST'])
    def protocol():
        with db() as con:
            if request.method=='POST':
                con.execute('BEGIN IMMEDIATE')
                d=request.get_json(silent=True)
                if not isinstance(d,dict):abort(400)
                name=d.get('name')
                q=next((i for i in SPEC['checks'] if i['id']==name),None)
                if not q or d.get('status') not in ('通过','退修','撤回'):abort(400)
                last=protocols(con).get(name,{})
                require(d.get('version')==VERSION and d.get('seq')==last.get('seq',0),'版本改变，请刷新')
                if d['status']=='撤回':require(last.get('status')=='通过','没有可撤回的审核')
                packet=dict(name=name,version=VERSION,rule=q,status=d['status'],stamp=int(time.time()),
                            author=field(d,'author',32),reason=field(d,'reason'))
                if packet['status']=='通过':
                    for k in ('source','location','excerpt'):packet[k]=field(d,k)
                con.execute('INSERT INTO protocol20(name,packet) VALUES(?,?)',(name,encode(packet)))
            return jsonify(version=VERSION,checks=SPEC['checks'],labels=LABEL,reviews=protocols(con),
                history=[dict(json.loads(r['packet']),seq=r['id']) for r in con.execute('SELECT * FROM protocol20 ORDER BY id')])
