"""Case-bound teaching evidence. The planner ranks allowed checks, never clinical labels."""
import hashlib
import json
import time
from flask import abort, jsonify, request
import assessment
import teaching17
import planner_client
import spans
import vision
import follow19

VERSION='MZ-1.6.0'
TOOLS={
    'image':'核对选区并运行舌体色和苔色模型',
    'text':'提取问诊原句及时间、否定线索',
    'context':'复查否定、既往及主体，隔离待核线索',
    'quote':'核对学生引用在问诊中的位置及重复情况',
    'quality':'复查选区质量和模型低分项',
    'trace':'检查两路是否齐备及人工方向冲突',
    'ask_text':'优先回读原句，向教师核实时间、主体或引文',
    'ask_image':'优先请教师复看或补充选区，确认图像候选',
    'ask_compare':'优先请教师对照两路依据，确认方向及分歧'
}
SCHEMA="""
CREATE TABLE IF NOT EXISTS evidence_runs(
 id INTEGER PRIMARY KEY, cid INTEGER NOT NULL, rev INTEGER NOT NULL,
 stamp INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS evidence_notes(
 id INTEGER PRIMARY KEY, run INTEGER NOT NULL, eid TEXT NOT NULL,
 who TEXT NOT NULL, decision TEXT NOT NULL, note TEXT NOT NULL, stamp INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS evidence_changes(
 id INTEGER PRIMARY KEY, run INTEGER NOT NULL, eid TEXT NOT NULL, who TEXT NOT NULL,
 decision TEXT NOT NULL, value TEXT, note TEXT NOT NULL, stamp INTEGER NOT NULL,
 before_state TEXT NOT NULL, after_state TEXT NOT NULL, source_start INTEGER, source_end INTEGER);
CREATE INDEX IF NOT EXISTS ev_review ON evidence_changes(run,id);
CREATE INDEX IF NOT EXISTS ev_case ON evidence_runs(cid,id);
"""

def execute(d,blob,policy,chooser=None):
    chooser=chooser or planner_client.choose
    items,steps,alerts=[],[],[]
    text=d['text']
    info={}
    done=set()
    def add(kind,value,source,**extra):
        items.append(dict(id=f'E{len(items)+1:03}',kind=kind,value=value,
                          source=source,action=action,**extra))
    def allowed():
        if 'trace' in done:
            tasks=[]
            if any(e.get('flags') and e['flags']!=['原文提及'] or
                   e['kind']=='引文待核' or e['source']=='问诊' and e['kind']=='缺项' for e in items):
                tasks.append('ask_text')
            if not d['t'] or not info or info.get('warning') or any(e.get('score',1)<.80 for e in items):
                tasks.append('ask_image')
            if not d['q'] or d['q']!=d['t']:tasks.append('ask_compare')
            return tasks
        todo=[k for k in ('text','image') if k not in done]
        if 'text' in done:
            if any(e.get('flags') and e['flags']!=['原文提及'] for e in items):
                todo.append('context')
            if d.get('quote') or any(s in d['student'] for s in '「“'):todo.append('quote')
        if 'image' in done and info:todo.append('quality')
        todo=[k for k in todo if k not in done]
        return todo or ['trace']

    for _ in range(len(TOOLS)):
        choices=allowed()
        start=time.monotonic()
        action=choices[0]
        meta={}
        method='forced' if len(choices)==1 else 'fixed'
        if policy=='model' and len(choices)>1:
            state={'学生理由':d['student'][:240],'问诊节选':text[:360],
                   '有图区':bool(blob and d.get('roi')),'已做':[s['action'] for s in steps],
                   '线索':[e['kind']+' '+e['value'][:40] for e in items[:10]],
                   '缺项':alerts[:5]}
            try:
                idx,meta=chooser(state,[TOOLS[k] for k in choices])
                if type(idx)!=int or not 0<=idx<len(choices):raise ValueError()
                action=choices[idx]
                method='model'
            except (OSError,RuntimeError,ValueError,KeyError,TypeError,IndexError,EOFError):
                method='fallback'
                meta={'reason':'规划器不可用或输出越界，改用固定顺序'}
                policy='fallback'
        elif policy=='fallback' and len(choices)>1:
            method='fallback'
        before=len(items)
        if action=='text':
            for hit in spans.extract(text):
                a,b=hit['start'],hit['end']
                if text[a:b]!=hit['hit']:raise ValueError('invalid span')
                add(hit['category'],hit['hit'],'问诊',start=a,end=b,flags=hit['flags'],version=spans.VERSION)
            if not items[before:]:
                alerts.append('问诊没有命中可定位词条，请回读原文。')
                add('缺项','未命中词条','问诊')
        elif action=='image':
            if not blob or not d.get('roi'):
                alerts.append('缺少舌图或选区，请补图并确认图区。')
                add('缺项','没有可用的舌图选区','舌图')
            else:
                try:
                    info=vision.analyze(blob,d['roi'])
                except (OSError,ValueError,ImportError,RuntimeError,MemoryError):
                    info={'warning':'图像工具异常，请人工复核。'}
                if info.get('warning'):
                    alerts.append(info['warning'])
                    add('暂停',info['warning'],'舌图',roi=d['roi'])
                else:
                    for task,title in [('tongue_color','舌体色'),(vision.COAT,'苔色')]:
                        pred=info['models'][task][0]
                        add(title,pred['label'],'舌图',roi=d['roi'],score=pred['score'],
                            version=info['version'],digest=info['digests'][task])
        elif action=='context':
            flagged=[e['id'] for e in items if e.get('flags') and e['flags']!=['原文提及']]
            add('语境待核','、'.join(flagged)+' 不自动采信','复查',refs=flagged)
            alerts.append('逐条确认否定、既往或非本人描述。')
        elif action=='quote':
            import re
            quotes=list(dict.fromkeys(([d['quote']] if d.get('quote') else [])+
                    re.findall('[「“]([^」”]{1,160})[」”]',d['student'])))
            if not quotes:
                add('引文待核','引号不完整或过长','学生理由')
                alerts.append('核对学生引号及长度。')
            for q in quotes:
                a=text.find(q)
                if a<0 or text.find(q,a+1)>=0:
                    alerts.append('引文缺失或位置不唯一，请核对。')
                    add('引文待核',q,'学生理由')
                else:add('引文定位',q,'问诊',start=a,end=a+len(q))
        elif action=='quality':
            weak=[e['id'] for e in items if e.get('score',1)<.80]
            if weak:alerts.append('图像候选分数低于演示阈值 0.80，请复看选区。')
            add('选区复看','暂停分类' if info.get('warning') else
                ('低分项 '+'、'.join(weak) if weak else '未触发低分提示，仍需核对'),'复查',refs=weak)
        elif action.startswith('ask_'):
            target={'ask_text':'问诊','ask_image':'舌图','ask_compare':'人工'}[action]
            refs=[e['id'] for e in items if e['source']==target]
            add('首项补核',TOOLS[action],'复查',refs=refs)
        else:
            if not d['t'] or not d['q']:
                alerts.append('缺人工方向，不能自动归并。')
            elif d['t']!=d['q']:
                alerts.append('两路人工方向冲突，请交教师复核。')
            add('人工方向核查','舌象 '+(d['t'] or '未填')+' · 问诊 '+(d['q'] or '未填'),'人工')
        done.add(action)
        steps.append(dict(action=action,title=TOOLS[action],options=choices,method=method,meta=meta,
            evidence=[e['id'] for e in items[before:]],ms=round(1000*(time.monotonic()-start))))
        if action.startswith('ask_') or (action=='trace' and not allowed()):break
    if 'trace' not in done:raise RuntimeError('budget exhausted')
    return dict(version=VERSION,tools=TOOLS,steps=steps,items=items,alerts=list(dict.fromkeys(alerts)),
        origin=dict(text=text,student=d['student'],name=d['name'],demo=d.get('demo',False),
                    image=hashlib.sha256(blob).hexdigest() if blob else None,roi=d.get('roi')),
        result='待教师补核' if alerts else '记录同向 · 待教师确认')

def review_assessment(row,data,con,stale):
    plan=data['plan']
    history=[]
    values={}
    for rec in con.execute('SELECT * FROM evidence_changes WHERE run=? ORDER BY id',(row['id'],)):
        rec=dict(rec)
        for k in ('before_state','after_state'):rec[k]=json.loads(rec[k])
        values[rec['eid']]=rec['value']
        history.append(rec)
    state=history[-1]['after_state'] if history else data['initial']
    if request.method=='POST':
        if stale:abort(409,description='旧版证据只读，需重新运行')
        f=request.form
        if f.get('sequence',type=int)!=len(history):abort(409,description='复核历史已更新，请刷新后重试')
        item=next((i for i in data['items'] if i['id']==f.get('eid') and i.get('field')),None)
        if not item:abort(400,description='只能复核已登记的字段')
        who,note,decision=[f.get(k,'').strip() for k in ('who','note','decision')]
        if not 1<=len(who)<=32 or len(note)>500 or (decision!='确认' and not note):
            abort(400,description='请填写复核代号和必要依据')
        field=item['field']
        allowed={v for group in plan['groups'][field].values() for v in group}
        a,b=item.get('start'),item.get('end')
        if decision=='确认' and not item.get('missing'):value=item['value']
        elif decision=='存疑':value=None
        elif decision=='排除' and not item.get('missing'):value='排除'
        elif decision in ('纠正','补录') and (decision=='补录')==bool(item.get('missing')):
            value=f.get('value')
            if value not in allowed:abort(400,description='超出词表')
            if item.get('missing'):
                if item['source']=='问诊':
                    text=data['origin']['text']
                    quote=f.get('quote','').strip()
                    if not quote or len(quote)>240 or text.find(quote)<0 or text.find(quote,text.find(quote)+1)>=0:
                        abort(400,description='请粘贴原文中唯一出现的完整引文。原文无依据时请改版重跑。')
                    a=text.index(quote)
                    b=a+len(quote)
                elif not (item.get('roi') and data['origin']['image']):
                    abort(400,description='没有选区，不能补造图像证据')
        else:abort(400,description='该操作不适用')
        if value not in allowed and value not in (None,'排除'):abort(400,description='字段不在审核词表')
        follow19.validate_review(con,row,data,item,value,note,a,b)
        values[item['id']]=value
        after=assessment.assess(plan,data['items'],values)
        rec=dict(run=row['id'],eid=item['id'],who=who,note=note,decision=decision,value=value,
                 stamp=int(time.time()),before_state=state,after_state=after,source_start=a,source_end=b)
        rec['id']=con.execute('''INSERT INTO evidence_changes
            (run,eid,who,decision,value,note,stamp,before_state,after_state,source_start,source_end)
            VALUES (:run,:eid,:who,:decision,:value,:note,:stamp,:before_state,:after_state,:source_start,:source_end)''',
            dict(rec,before_state=json.dumps(state),after_state=json.dumps(after))).lastrowid
        history.append(rec)
        state=after
    data.update(state=state,notes=history,result=state['result'],effective=values)
    return jsonify(**data,id=row['id'],cid=row['cid'],rev=row['rev'],stamp=row['stamp'],stale=stale)


def install(app,db,getcase):
    @app.get('/api/ontology.js')
    def ontology():
        return app.response_class('window.MZ_ONTOLOGY='+json.dumps(assessment.SPEC)+';',mimetype='text/javascript')

    @app.get('/api/agent/<int:cid>')
    def history(cid):
        _,rev=getcase(cid)
        rows=db().execute('SELECT id,stamp,rev FROM evidence_runs WHERE cid=? ORDER BY id DESC',(cid,))
        current={g:teaching17.rules(db(),g) for g in assessment.SPEC['active']}
        return jsonify(rev=rev,runs=[dict(r) for r in rows],configured=planner_client.configured(),
                       reviews={g:r['revision'] for g,r in current.items() if r['status']=='通过'})

    @app.post('/api/agent/<int:cid>')
    def run(cid):
        row=db().execute('SELECT rev,data,photo FROM cases WHERE id=?',(cid,)).fetchone()
        if not row:abort(404)
        rev=row['rev']
        if request.form.get('rev',type=int)!=rev:abort(409,description='病例已变化，请刷新')
        mode=request.form.get('mode')
        if mode not in ('model','fixed') or request.form.get('confirm')!='yes':abort(400,description='请核对资料和选区')
        goal=request.form.get('goal')
        rule=None
        if 'review' in request.form:
            rule=teaching17.published(db(),goal,request.form.get('review',type=int))
        if goal is None or goal=='legacy':
            data=execute(json.loads(row['data']),row['photo'],mode)
        elif goal in assessment.SPEC['active']:
            data=assessment.execute(json.loads(row['data']),row['photo'],mode,goal)
            data['edition']='1.9'
        else:abort(400,description='审核项未开放')
        if rule:
            data['plan']['review']=rule
            data['initial']=assessment.assess(data['plan'],data['items'],{})
            data.update(result=data['initial']['result'],version='MZ-1.7')
        data.update(requested=mode)
        with db() as con:
            con.execute('BEGIN IMMEDIATE')
            if rule:teaching17.published(con,goal,rule['id'])
            if getcase(cid)[1]!=rev:abort(409,description='运行期间病例已变化，结果未写入')
            rid=con.execute('INSERT INTO evidence_runs(cid,rev,stamp,payload) VALUES(?,?,?,?)',
                (cid,rev,int(time.time()),json.dumps(data,ensure_ascii=False))).lastrowid
        return jsonify(id=rid)

    @app.route('/api/trace/<int:rid>',methods=['GET','POST'])
    def trace(rid):
        with db() as con:
            if request.method=='POST':con.execute('BEGIN IMMEDIATE')
            row=con.execute('SELECT * FROM evidence_runs WHERE id=?',(rid,)).fetchone()
            if not row:abort(404)
            data=json.loads(row['payload'])
            stale=row['rev']!=getcase(row['cid'])[1]
            rule=data.get('plan',{}).get('review')
            if rule:
                latest=teaching17.rules(con,rule['plan']['goal'])
                data['retired']=latest['revision']!=rule['id'] or latest['status']!='通过'
                stale=stale or data['retired']
            if 'plan' in data:return review_assessment(row,data,con,stale)
            if request.method=='POST':
                if stale:abort(409,description='历史版本只读，请重新运行')
                f=request.form
                eid=f.get('eid')
                if eid not in {i['id'] for i in data['items']}:abort(400)
                who,decision,note=[f.get(k,'').strip() for k in ('who','decision','note')]
                if not 1<=len(who)<=32 or decision not in ('确认','纠正','存疑') or len(note)>500 or (decision!='确认' and not note):
                    abort(400,description='请填写代号和必要的复核依据')
                con.execute('INSERT INTO evidence_notes(run,eid,who,decision,note,stamp) VALUES(?,?,?,?,?,?)',
                    (rid,eid,who,decision,note,int(time.time())))
            notes=con.execute('SELECT * FROM evidence_notes WHERE run=? ORDER BY id',(rid,))
            return jsonify(**data,id=rid,cid=row['cid'],rev=row['rev'],stamp=row['stamp'],
                           stale=stale,notes=[dict(n) for n in notes])
