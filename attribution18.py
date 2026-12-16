"""M3: source locators and paired, post-extraction ablations. No inference here."""
import io
import json
import time
from hashlib import sha256
from pathlib import Path

from PIL import Image
from flask import abort, jsonify, request
import assessment
import teaching17 as teacher
from teaching17 import digest, encode, field, require

ENGINE='evidence-removal-1.8.0'
KINDS=('转待核','候选变化','方向翻转','不变')
SCHEMA="""
CREATE TABLE IF NOT EXISTS attribution18(
 run INTEGER NOT NULL, snapshot TEXT NOT NULL, packet TEXT NOT NULL, report TEXT,
 PRIMARY KEY(run,snapshot));
CREATE TABLE IF NOT EXISTS verification18(
 id INTEGER PRIMARY KEY, run INTEGER NOT NULL, snapshot TEXT NOT NULL, target TEXT NOT NULL,
 verdict TEXT NOT NULL, author TEXT NOT NULL, reason TEXT NOT NULL, stamp INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS verification_lookup18 ON verification18(run,snapshot,id);
"""

def picture(blob):
    if not blob:return None
    with Image.open(io.BytesIO(blob)) as im:
        return dict(sha256=sha256(blob).hexdigest(),size=list(im.size))

def locate(item,origin,image,last,modality):
    if modality=='image':
        roi=item.get('roi')
        if (not image or image['sha256']!=origin.get('image') or not isinstance(roi,list)
            or len(roi)!=4 or roi!=origin.get('roi') or not all(type(x)==int and 0<=x<=1000 for x in roi)):
            return None
        box=[round(x*image['size'][i%2]/1000) for i,x in enumerate(roi)]
        if box[0]>=box[2] or box[1]>=box[3]:return None
        if item.get('input_box',box)!=box or item.get('input_hash',image['sha256'])!=image['sha256']:
            return None
        if item.get('missing') and last.get('decision')!='补录':return None
        return dict(kind='image',roi=roi,box=box,**image)
    text=origin['text']
    if item.get('missing'):
        if last.get('decision')!='补录':return None
        a,b=last.get('source_start'),last.get('source_end')
    else:
        a,b=item.get('start'),item.get('end')
    if type(a)!=int or type(b)!=int or not 0<=a<b<=len(text):return None
    quote=text[a:b]
    if not item.get('missing') and item.get('quote')!=quote:return None
    if last and (last.get('source_start'),last.get('source_end'))!=(a,b):return None
    return dict(kind='text',start=a,end=b,quote=quote,sha256=sha256(text.encode()).hexdigest())

def sources(data,blob,notes):
    origin,plan=data['origin'],data['plan']
    image=picture(blob)
    result=[]
    for pos,item in enumerate(data['items']):
        f=item.get('field')
        if not f:continue
        eid=item['id']
        history=[n for n in notes if n['eid']==eid]
        last=history[-1] if history else {}
        modality='text' if f in plan['routes'].get('interview',[]) else 'image'
        ref=locate(item,origin,image,last,modality)
        steps=[i for i,s in enumerate(data['steps']) if eid in s['evidence'] and s['action']==item['action']]
        pointer=steps[0] if len(steps)==1 else None
        result.append(dict(id=eid,field=f,kind=modality,candidate=item['value'],value=last.get('value'),
            action=item['action'],method=item.get('method'),provider=item.get('version'),weights=item.get('digest'),
            step=pointer,index=pos,locator=ref,located=bool(ref and pointer is not None),history=history,
            decision=last.get('decision')))
    return result

def targets(plan):
    text=plan['routes'].get('interview',[])
    return dict(image=[f for f in plan['fields'] if f not in text],text=text,student=[],
                **{f:[f] for f in plan['fields']})

def change(a,b):
    if not a['missing'] and b['missing']:return '转待核'
    if {a['result'],b['result']}=={'同组 · 甲','同组 · 乙'}:return '方向翻转'
    return '不变' if a==b else '候选变化'

def simulate(plan,items,values,expected):
    # Remove all mentions in the chosen source, including manually completed evidence.
    # Student rationale belongs to planning only and contributes no confirmed values.
    baseline=assessment.assess(plan,items,values)
    arms=[]
    mapping=targets(plan)
    for k in mapping:
        if k not in expected:continue
        want=expected[k]
        ids=[x['id'] for x in items if x.get('field') in mapping[k]]
        kept=[x for x in items if x['id'] not in ids]
        state=assessment.assess(plan,kept,{i:v for i,v in values.items() if i not in ids})
        actual=change(baseline,state)
        arms.append(dict(target=k,removed=ids,state=state,expected=want,actual=actual,hit=actual==want))
    return dict(baseline=baseline,arms=arms,summary=metrics(arms))

def metrics(arms):
    def group(rows):
        return dict(hits=sum(x['hit'] for x in rows),n=len(rows),
                    counts={k:sum(x['actual']==k for x in rows) for k in KINDS})
    return dict(all=group(arms),key=group([r for r in arms if r['removed']]),
                absent=group([r for r in arms if not r['removed'] and r['target']!='student']),
                control=group([r for r in arms if r['target']=='student']))

def review_ok(con,plan):
    rule=plan.get('review')
    if not rule:return None
    row=con.execute('SELECT snapshot FROM teaching_rules WHERE id=? AND goal=?',
                    (rule['id'],plan['goal'])).fetchone()
    return bool(row and dict(json.loads(row[0]),id=rule['id'])==rule and
                rule['status']=='通过' and all(rule.get(k) for k in ('source','location','excerpt')) and
                {k:v for k,v in plan.items() if k not in ('review','incomplete')}==rule['plan'] and
                rule['hash']==digest({k:v for k,v in rule.items() if k not in ('hash','id')}))

def context(con,rid):
    row=con.execute('''SELECT r.*, c.rev AS current_rev,c.photo,c.data AS current_data
        FROM evidence_runs r JOIN cases c ON r.cid=c.id WHERE r.id=?''',(rid,)).fetchone()
    if not row:abort(404)
    data=json.loads(row['payload'])
    plan=data.get('plan')
    if not plan:abort(400,description='旧版运行没有字段依赖，请选择 A06、A09 或 A10 的记录')
    notes=[]
    for entry in con.execute('SELECT * FROM evidence_changes WHERE run=? ORDER BY id',(rid,)):
        note=dict(entry)
        for key in ('before_state','after_state'):note[key]=json.loads(note[key])
        notes.append(note)
    values={n['eid']:n['value'] for n in notes}
    source=sources(data,row['photo'],notes)
    state=assessment.assess(plan,data['items'],values)
    origin=data['origin']
    current=json.loads(row['current_data'])
    snap=digest([ENGINE,rid,row['cid'],row['rev'],data,notes])
    flags=[]
    if row['current_rev']!=row['rev'] or current['text']!=origin['text'] or current.get('roi')!=origin.get('roi'):
        flags.append('病例已改版')
    if state!=(notes[-1]['after_state'] if notes else data['initial']):flags.append('重算与存档不符')
    if plan.get('incomplete'):flags.append('材料超限')
    if not any(v and v!='排除' for v in values.values()):flags.append('请先在执行图至少确认一条证据')
    if any(not e['located'] and e['value'] not in (None,'排除') for e in source):
        flags.append('采用值缺少有效定位')
    rule=plan.get('review')
    valid=review_ok(con,plan)
    latest=teacher.rules(con,plan['goal'])
    if rule and (not valid or latest['status']!='通过' or latest['revision']!=rule['id']):
        flags.append('审定版本失效或出处不符')
    if plan['fingerprint']!=latest['plan']['fingerprint']:flags.append('依赖版本已变')
    return dict(run=rid,case=row['cid'],rev=row['rev'],name=origin['name'],text=origin['text'],
        student=origin['student'],steps=data['steps'],source=source,plan=plan,valid_rule=valid,
        baseline=state,snapshot=snap,flags=flags,targets=targets(plan),kinds=KINDS,engine=ENGINE,
        locations=dict(n=len(source),hits=sum(s['located'] for s in source))),data['items'],values

def evidence_checks(con,ctx):
    rows=con.execute('SELECT * FROM verification18 WHERE run=? AND snapshot=? ORDER BY id',
                     (ctx['run'],ctx['snapshot']))
    return [dict(r) for r in rows]

def view(con,ctx):
    experiments=[]
    for r in con.execute('SELECT * FROM attribution18 WHERE run=? ORDER BY rowid DESC',(ctx['run'],)):
        experiments.append(dict(packet=json.loads(r['packet']),report=json.loads(r['report']) if r['report'] else None))
    return jsonify(**ctx,checks=evidence_checks(con,ctx),experiments=experiments)

def audit(con,ctx,data):
    key=data.get('target')
    refs={s['id']:s['located'] for s in ctx['source']}
    if ctx['plan'].get('review'):refs['rule']=ctx['valid_rule']
    if not isinstance(key,str) or key not in refs or data.get('verdict') not in ('吻合','不符'):
        abort(400,description='需选择具体证据或引文及核验结论')
    require(refs[key] or data['verdict']=='不符','定位缺失不能标为吻合')
    require(data.get('sequence')==len(evidence_checks(con,ctx)),'核验记录已变化，请刷新')
    con.execute('''INSERT INTO verification18(run,snapshot,target,verdict,author,reason,stamp)
        VALUES(?,?,?,?,?,?,?)''',(ctx['run'],ctx['snapshot'],key,data['verdict'],
        field(data,'author',32),field(data,'reason'),int(time.time())))

def declare(con,ctx,data):
    exp=data.get('expected')
    if (not isinstance(exp,dict) or not {'image','text','student'}<=exp.keys()
        or not exp.keys()<=ctx['targets'].keys() or any(v not in KINDS for v in exp.values())):
        abort(400,description='请预先选择全部三项对照的变化类型')
    packet=dict(run=ctx['run'],snapshot=ctx['snapshot'],engine=ENGINE,expected=exp,
        baseline=ctx['baseline'],plan=ctx['plan'],source=ctx['source'],rev=ctx['rev'],
        author=field(data,'author',32),reason=field(data,'reason'),stamp=int(time.time()))
    packet['hash']=digest(packet)
    saved=con.execute('INSERT OR IGNORE INTO attribution18(run,snapshot,packet) VALUES(?,?,?)',
                      (ctx['run'],ctx['snapshot'],encode(packet)))
    require(saved.rowcount==1,'该快照已经锁定，不能重填')

def score(con,ctx,items,values,data):
    r=con.execute('SELECT * FROM attribution18 WHERE run=? AND snapshot=?',
                  (ctx['run'],ctx['snapshot'])).fetchone()
    require(r and not r['report'],'请先锁定本轮预期，已有报告不能覆盖')
    p=json.loads(r['packet'])
    require(p['hash']==data.get('lock')==digest({k:v for k,v in p.items() if k!='hash'})
            and p['snapshot']==ctx['snapshot'] and p['run']==ctx['run'],'锁定版本不一致')
    report=simulate(ctx['plan'],items,values,p['expected'])
    require(report['baseline']==p['baseline'],'基线不一致')
    report.update(lock=p['hash'],stamp=int(time.time()))
    report['hash']=digest(report)
    con.execute('UPDATE attribution18 SET report=? WHERE run=? AND snapshot=?',
                (encode(report),ctx['run'],ctx['snapshot']))

def index(con):
    runs=[]
    for r in con.execute('SELECT id,cid,rev,payload FROM evidence_runs ORDER BY id DESC'):
        d=json.loads(r['payload'])
        if 'plan' in d:
            runs.append(dict(id=r['id'],case=r['cid'],rev=r['rev'],goal=d['plan']['goal'],
                             name=d['origin']['name'],reviewed=bool(d['plan'].get('review'))))
    return runs

def audit_summary(con,runs):
    # Score every reviewed decision. Unverified or unlocatable entries stay in the denominator.
    references=[]
    locations=[]
    groups={'演示':[],'已审':[]}
    for r in runs:
        c,_,_=context(con,r['id'])
        last={x['target']:x['verdict'] for x in evidence_checks(con,c)}
        for s in c['source']:
            locations.append(dict(run=c['run'],id=s['id'],located=s['located'],
                verdict=last.get(s['id']),hit=s['located'] and last.get(s['id'])=='吻合'))
        if r['reviewed']:
            references.append(dict(run=c['run'],valid=c['valid_rule'],verdict=last.get('rule'),
                              hit=c['valid_rule'] and last.get('rule')=='吻合'))
        row=con.execute('SELECT report FROM attribution18 WHERE run=? AND snapshot=?',
                        (c['run'],c['snapshot'])).fetchone()
        if row and row[0] and not c['flags']:
            groups['已审' if r['reviewed'] else '演示'].extend(json.loads(row[0])['arms'])
    def count(rows):
        return dict(hits=sum(x['hit'] for x in rows),n=len(rows),
                    pending=sum(not x['verdict'] for x in rows),rows=rows)
    sample=locations[:100]
    bench=json.loads(Path(__file__).with_name('engineering18.json').read_text(encoding='utf8'))
    return dict(benchmark={k:bench[k] for k in ('manifest','locations','summary')},
                locations=count(sample),gap=100-len(sample),total=len(locations),
                references=count(references),groups={k:metrics(v) for k,v in groups.items()})

def install(app,db):
    @app.get('/api/attribution')
    def attribution_index():
        with db() as con:
            con.execute('BEGIN')
            return jsonify(runs=index(con))

    @app.get('/api/attribution/summary')
    def attribution_summary():
        with db() as con:
            con.execute('BEGIN')
            return jsonify(audit_summary(con,index(con)))

    @app.route('/api/attribution/<int:rid>',methods=['GET','POST'])
    def attribution_detail(rid):
        with db() as con:
            con.execute('BEGIN IMMEDIATE' if request.method=='POST' else 'BEGIN')
            ctx,items,values=context(con,rid)
            if request.method=='POST':
                data=request.get_json(silent=True)
                if not isinstance(data,dict):abort(400,description='请求格式无效')
                require(data.get('snapshot')==ctx['snapshot'],'证据已变，请刷新并重新核对')
                op=data.get('op')
                if op=='audit':audit(con,ctx,data)
                elif op in ('declare','score'):
                    require(not ctx['flags'],'、'.join(ctx['flags']))
                    if op=='declare':declare(con,ctx,data)
                    else:score(con,ctx,items,values,data)
                else:abort(400,description='未知操作')
            return view(con,ctx)
