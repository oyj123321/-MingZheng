"""Versioned teacher decisions and a single blind engineering cohort per local workspace."""
import hashlib
import json
import time
from pathlib import Path

from flask import abort, jsonify, request
import assessment
import testset17

SCHEMA="""
CREATE TABLE IF NOT EXISTS teaching_rules(
 id INTEGER PRIMARY KEY, goal TEXT NOT NULL, snapshot TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS tr_goal ON teaching_rules(goal,id);
CREATE TABLE IF NOT EXISTS blind_labels17(
 id INTEGER PRIMARY KEY, batch TEXT NOT NULL, rule INTEGER NOT NULL, sample TEXT NOT NULL,
 author TEXT NOT NULL, conflict INTEGER NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL, stamp INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS blind_freeze17(
 batch TEXT PRIMARY KEY, packet TEXT NOT NULL, report TEXT);
"""
DIGEST='d007cb7313e720937081e28dc5fde5d7f6a7488850a25ca0681920e1d6dbcdb2'
ACTIONS=('采纳','补核','转交')
CHECKS=('依据与适用范围','必需字段和来源','分组与排除条件','缺项与冲突处理')
ENGINE='teaching-route-1.7.0'

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def digest(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()

def cohort():
    data=Path(__file__).with_name('b17_inputs.json').read_text(encoding='utf8')
    if hashlib.sha256(data.encode()).hexdigest()!=DIGEST:
        abort(409,description='评测材料与冻结摘要不符')
    return json.loads(data)

def field(data,key,limit=500):
    v=data.get(key)
    if not isinstance(v,str) or not 1<=len(v.strip())<=limit:
        abort(400,description='请填写完整的署名、依据及必要字段')
    return v.strip()

def require(condition,message):
    if not condition:abort(409,description=message)

def rules(db,goal):
    if goal not in assessment.SPEC['active']:abort(400,description='未开放的规则')
    plan=assessment.compile_goal(assessment.SPEC,goal)
    history=[dict(json.loads(r['snapshot']),id=r['id']) for r in db.execute(
        'SELECT * FROM teaching_rules WHERE goal=? ORDER BY id DESC',(goal,))]
    latest=history[0] if history else None
    status=latest['status'] if latest else '待审核'
    signature=digest([ENGINE,plan])
    if latest and (latest['signature']!=signature or latest['plan']!=plan or
                   latest['hash']!=digest({k:v for k,v in latest.items() if k not in ('hash','id')})):
        status='需重审'
    return dict(goal=goal,plan=plan,signature=signature,history=history,status=status,
                revision=latest['id'] if latest else 0)

def published(db,goal,rev):
    r=rules(db,goal)
    require(r['status']=='通过' and r['revision']==rev,'未通过审核或规则版本已变，请刷新核对')
    return r['history'][0]

def review(db,data):
    goal=data.get('goal')
    r=rules(db,goal)
    require(data.get('revision')==r['revision'] and data.get('signature')==r['signature'],'规则已变，请刷新')
    status=data.get('status')
    if status not in ('通过','退修','撤回'):abort(400,description='请选择审核结果')
    actor=field(data,'author',32)
    reason=field(data,'reason')
    if status=='撤回':
        require(r['status']=='通过','仅能撤回当前已通过版本')
    rec=dict(status=status,author=actor,reason=reason,signature=r['signature'],stamp=int(time.time()),
             plan=r['plan'],previous=r['revision'],engine=ENGINE)
    if status!='撤回':
        votes=data.get('votes')
        if not isinstance(votes,list) or len(votes)!=len(CHECKS) or any(v not in ('通过','退修') for v in votes):
            abort(400,description='请逐项审核')
        if (status=='通过')!=all(v=='通过' for v in votes):abort(400,description='分项与审核结果不一致')
        priority=data.get('priority')
        if priority not in ('补核','转交'):abort(400,description='请选择冲突兼缺项时的处理')
        rec.update(votes=dict(zip(CHECKS,votes)),priority=priority)
        for k in ('source','location','excerpt'):
            rec[k]=field(data,k) if status=='通过' else str(data.get(k,''))[:500]
    rec['hash']=digest(rec)
    db.execute('INSERT INTO teaching_rules(goal,snapshot) VALUES(?,?)',(goal,encode(rec)))

def labels(db,rev):
    rows=db.execute('SELECT * FROM blind_labels17 WHERE batch=? AND rule=? ORDER BY id',(DIGEST,rev))
    return {r['sample']:dict(dict(r),conflict=bool(r['conflict'])) for r in rows}

def frozen(db):
    return db.execute('SELECT * FROM blind_freeze17 WHERE batch=?',(DIGEST,)).fetchone()

def save_label(db,data):
    require(not frozen(db),'已锁定，不允许改写参考答案')
    rev=published(db,'A06',data.get('revision'))['id']
    key=data.get('sample')
    if key not in [x['id'] for x in cohort()] or data.get('action') not in ACTIONS or type(data.get('conflict'))!=bool:
        abort(400,description='需选择样本、是否冲突和参考动作')
    prior=labels(db,rev).get(key,{})
    require(data.get('previous')==prior.get('id',0),'本题已有更新，请刷新')
    db.execute('''INSERT INTO blind_labels17(batch,rule,sample,author,conflict,action,reason,stamp)
        VALUES(?,?,?,?,?,?,?,?)''',(DIGEST,rev,key,field(data,'author',32),data['conflict'],
        data['action'],field(data,'reason'),int(time.time())))

def freeze(db,data):
    require(not frozen(db),'已锁定')
    rows=cohort()
    rule=published(db,'A06',data.get('revision'))
    keys=labels(db,rule['id'])
    require(len(keys)==len(rows) and digest(keys)==data.get('labels_hash'),'请先完成所有题目并确认当前答案版本')
    packet=dict(batch=DIGEST,rule=rule,answers=keys,owner=field(data,'author',32),stamp=int(time.time()),
                metrics='B17-1',count=len(rows))
    packet['hash']=digest(packet)
    db.execute('INSERT INTO blind_freeze17(batch,packet) VALUES(?,?)',(DIGEST,encode(packet)))

def predict(plan,rows):
    # Post-extraction evaluation only. No reference labels or title-based hints.
    predictions={}
    for sample in rows:
        items=[dict(id=f,field=f) for f in plan['fields']]
        state=assessment.assess(plan,items,sample['values'])
        predictions[sample['id']]=dict(action=state['disposition'],conflict=state['conflict'],
                                        missing=state['missing'],result=state['result'])
    return predictions

def measure(predictions,answers):
    if set(predictions)!=set(answers):raise ValueError('Unpaired predictions')
    rows=[]
    for key,p in predictions.items():
        ref=answers[key]
        rows.append(dict(id=key,predicted=p,expected=ref['action'],conflict=ref['conflict'],
            correct=p['action']==ref['action'],detected=p['conflict']==ref['conflict'],
            unsafe=p['action']=='采纳' and ref['action']=='转交'))
    def count(test):return sum(bool(test(r)) for r in rows)
    pos=count(lambda r:r['conflict'])
    hit=count(lambda r:r['conflict'] and r['detected'])
    return dict(n=len(rows),conflicts=pos,hits=hit,misses=pos-hit,controls=len(rows)-pos,
        false_positives=count(lambda r:not r['conflict'] and not r['detected']),
        action_hits=count(lambda r:r['correct']),conflict_actions=count(lambda r:r['conflict'] and r['correct']),
        transfers=count(lambda r:r['expected']=='转交'),unsafe=count(lambda r:r['unsafe']),rows=rows)

def score(db,data):
    row=frozen(db)
    require(row and not row['report'],'尚未锁定或已经计分')
    packet=json.loads(row['packet'])
    require(packet['hash']==data.get('lock')==digest({k:v for k,v in packet.items() if k!='hash'}),'锁定摘要不符')
    rule=published(db,'A06',packet['rule']['id'])
    require(rule==packet['rule'],'当前版本与锁定时不一致')
    predictions=predict(dict(rule['plan'],review=rule),cohort())
    report=measure(predictions,packet['answers'])
    report.update(operator=field(data,'author',32),lock=packet['hash'],stamp=int(time.time()),rule_hash=rule['hash'],engine=ENGINE)
    report['hash']=digest(report)
    db.execute('UPDATE blind_freeze17 SET report=? WHERE batch=?',(encode(report),DIGEST))

def text_test():
    report=json.loads(Path(__file__).with_name('t17_results.json').read_text(encoding='utf8'))
    rows=testset17.load('t17_inputs.json',report['inputs'])
    keys=testset17.load('t17_keys.json',report['keys'])
    actual=report['rows']['model']
    errors=[dict(**r,expected=keys[r['id']],actual=actual[r['id']]['actual']) for r in rows
            if keys[r['id']]!=actual[r['id']]['actual']]
    return dict(model=report['model'],totals=report['totals'],warm_ms=report['warm_ms'],errors=errors)

def overview(db):
    refs={g:rules(db,g) for g in assessment.SPEC['active']}
    lock=frozen(db)
    packet=json.loads(lock['packet']) if lock else None
    answers=packet['answers'] if lock else labels(db,refs['A06']['revision'])
    return dict(text_test=text_test(),checks=CHECKS,rules=refs,cohort=cohort(),batch=DIGEST,answers=answers,
                labels_hash=digest(answers),packet=packet,
                report=json.loads(lock['report']) if lock and lock['report'] else None)

def install(app,db):
    @app.get('/api/teaching17')
    def teaching_overview():
        with db() as con:
            con.execute('BEGIN')
            return jsonify(overview(con))

    @app.get('/api/teaching17/export')
    def teaching_export():
        with db() as con:
            con.execute('BEGIN')
            out=overview(con)
            out['label_history']=[dict(r) for r in con.execute(
                'SELECT * FROM blind_labels17 WHERE batch=? ORDER BY id',(DIGEST,))]
            return jsonify(out)

    @app.post('/api/teaching17/<operation>')
    def teaching_update(operation):
        data=request.get_json(silent=True)
        methods=dict(review=review,label=save_label,freeze=freeze,score=score)
        if operation not in methods or not isinstance(data,dict):abort(400,description='请求格式错误')
        with db() as con:
            con.execute('BEGIN IMMEDIATE')
            require(data.get('batch')==DIGEST,'材料已更新，请刷新')
            methods[operation](con,data)
            return jsonify(overview(con))
