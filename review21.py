"""Independent first choices, evidence reveal, and adjudication of disagreements."""
import json
import os
import time
from pathlib import Path
from flask import abort,request,jsonify
from werkzeug.security import generate_password_hash,check_password_hash
import experiment21 as exp
from teaching17 import encode,digest

SCHEMA="""
CREATE TABLE IF NOT EXISTS seats21(
 batch TEXT, role TEXT, secret TEXT NOT NULL, PRIMARY KEY(batch,role));
CREATE TABLE IF NOT EXISTS votes21(
 batch TEXT, role TEXT, sample TEXT, stage TEXT, payload TEXT NOT NULL,
 stamp INTEGER, PRIMARY KEY(batch,role,sample,stage));
CREATE TABLE IF NOT EXISTS locks21(batch TEXT PRIMARY KEY, packet TEXT NOT NULL);
"""
ROLES=('A','B','C')
ISSUES=['主体','否定','时序','跨句','图文分歧','重复来源','质量','缺项','无问题','其他']
def need(ok,msg='提交内容不完整',status=400):
    if not ok:abort(status,description=msg)

def authenticate(con,key,role,data):
    need(role in ROLES)
    code=data.get('code')
    need(isinstance(code,str) and 8<=len(code.strip())<=100,'请使用 8 到 100 位专用口令')
    seats=dict(con.execute('SELECT role,secret FROM seats21 WHERE batch=?',(key,)).fetchall())
    if role=='C':
        count=con.execute("SELECT COUNT(*) FROM votes21 WHERE batch=? AND role IN ('A','B') AND stage='final'",(key,)).fetchone()[0]
        need(count==2*data['_size'],'两位评审完成后才能进入仲裁',409)
    if role in seats:
        need(check_password_hash(seats[role],code),'该席位已绑定，请核对口令',409)
    else:
        need(data.get('bind') is True,'该席位尚未绑定，请先确认认领',409)
        need(not any(check_password_hash(h,code) for h in seats.values()),'请使用独立口令')
        con.execute('INSERT INTO seats21 VALUES(?,?,?)',(key,role,generate_password_hash(code,method='pbkdf2:sha256:260000')))

def different(a,b):
    return any(a[k]!=b[k] for k in ('first','decision','issue'))

def process(con,rows,data):
    key=exp.batch(rows)
    role=data.get('role')
    op=data.get('op')
    need(data.get('cohort')==key,'材料版本已变化，请刷新',409)
    authenticate(con,key,role,dict(data,_size=len(rows)))
    def votes():
        return {(r,i,s):json.loads(p) for r,i,s,p in con.execute(
            'SELECT role,sample,stage,payload FROM votes21 WHERE batch=?',(key,))}
    def packet():
        v=votes()
        final={r:{i:p for (who,i,s),p in v.items() if who==r and s=='final'} for r in ROLES}
        full=all(len(final[r])==len(rows) for r in 'AB')
        conflicts=[i for i in final['A'] if different(final['A'][i],final['B'][i])] if full else []
        target=next((q for q in rows if q['id'] not in final[role] and
                     (role!='C' or q['id'] in conflicts)),None)
        view=dict(role=role,done=len(final[role]),size=len(rows) if role!='C' else len(conflicts),
                  waiting=role=='C' and not full,locked=False)
        lock=con.execute('SELECT packet FROM locks21 WHERE batch=?',(key,)).fetchone()
        if lock:
            view.update(locked=True,hash=digest(json.loads(lock[0])))
        elif target:
            i=target['id']
            own=v.get((role,i,'first'))
            view.update(sample=i,material=exp.visible(target),actions=exp.choices(target),issues=ISSUES)
            if own or role=='C':
                view.update(revealed=target['returns'],own=own)
            if role=='C':
                view['opinions']=[final[r][i] for r in 'AB']
        elif role=='C' and full:
            view['canLock']=True
        view['token']=digest(view)
        return view,final,conflicts
    view,final,conflicts=packet()
    if op=='open':return view
    need(data.get('token')==view['token'],'内容已更新，请重新进入',409)
    if op=='export':
        need(role=='C' and view['locked'],'仅仲裁席可导出锁定参考',409)
        obj=json.loads(con.execute('SELECT packet FROM locks21 WHERE batch=?',(key,)).fetchone()[0])
        return dict(data=obj,sha256=digest(obj))
    if op=='lock':
        need(view.get('canLock') and data.get('confirm') is True,'两组独评和仲裁须全部完成',409)
        labels={i:final['C'].get(i,a) for i,a in final['A'].items()}
        same=sum(p['first']==final['B'][i]['first'] for i,p in final['A'].items())
        overlap=sum(len(set(a['first'])&set(final['B'][i]['first']))/len(set(a['first'])|set(final['B'][i]['first']))
                    for i,a in final['A'].items())
        agree=sum((a['decision']=='refer')==(final['B'][i]['decision']=='refer') for i,a in final['A'].items())
        obj=dict(cohort=key,labels=labels,original=final,disagreements=conflicts,
                 agreement=dict(n=len(rows),first=same,mean_iou=overlap/len(rows),referral=agree),locked=int(time.time()))
        con.execute('INSERT INTO locks21 VALUES(?,?)',(key,encode(obj)))
    else:
        need(op in ('first','final') and 'sample' in view,'当前不可提交',409)
        first=data.get('first')
        if view.get('own'):first=view['own']['first']
        need(isinstance(first,list) and first and all(isinstance(k,str) and k in view['actions'] for k in first),
             '请选择可接受的首步')
        def field(name):
            t=data.get(name)
            need(type(t)==str and 1<=len(t.strip())<=400,'请填写理由、出处与前提，每项最多 400 字')
            return t.strip()
        p=dict(first=sorted(set(first)),reason=view['own']['reason'] if view.get('own') else field('reason'))
        if op=='first':
            need('revealed' not in view,'首步已经锁定',409)
        else:
            need('revealed' in view,'请先锁定首步',409)
            need(data.get('decision') in ('accept','refer','check') and data.get('issue') in ISSUES)
            p.update(decision=data['decision'],issue=data['issue'],source=field('source'),condition=field('condition'))
        con.execute('INSERT INTO votes21 VALUES(?,?,?,?,?,?)',
                    (key,role,view['sample'],op,encode(p),int(time.time())))
    return packet()[0]

def install(app,db):
    def material():
        return exp.cohort(app.config.get('BLIND21') or os.getenv('MZ_BLIND21'))
    @app.get('/api/review21')
    def info():
        rows=material()
        key=exp.batch(rows)
        seats=[r[0] for r in db().execute('SELECT role FROM seats21 WHERE batch=?',(key,))]
        locked=bool(db().execute('SELECT 1 FROM locks21 WHERE batch=?',(key,)).fetchone())
        path=app.config.get('REPORT21') or os.getenv('MZ_REPORT21')
        stats=None
        if path and Path(path).is_file():
            try:
                doc=exp.load(Path(path))
                if doc['cohort']==key:
                    stats={k:doc[k] for k in ('complete','total','processed','failed','methods','run')}
            except (KeyError,ValueError,OSError,TypeError):pass
        return jsonify(cohort=key,n=len(rows),dev=rows is exp.DEV,design=exp.DESIGN,seats=seats,locked=locked,stats=stats)
    @app.post('/api/review21')
    def post():
        data=request.get_json(silent=True)
        need(isinstance(data,dict))
        rows=material()
        with db() as con:
            con.execute('BEGIN IMMEDIATE')
            return jsonify(process(con,rows,data))
