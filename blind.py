"""Local independent teaching set. Raters see the image only."""
import csv
import hashlib
import io
import json
import re
import sqlite3
import time
from flask import request, abort, jsonify, send_file, Response
import vision
from werkzeug.security import generate_password_hash,check_password_hash
from calibrate import evaluate

SCHEMA="""
CREATE TABLE IF NOT EXISTS raters(teacher TEXT PRIMARY KEY, verifier TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS samples(
 id INTEGER PRIMARY KEY, group_id TEXT NOT NULL UNIQUE, split TEXT NOT NULL,
 digest TEXT NOT NULL UNIQUE, photo BLOB NOT NULL, prediction TEXT);
CREATE TABLE IF NOT EXISTS previous_scores(
 sid INTEGER NOT NULL, stamp INTEGER NOT NULL, prediction TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS votes(
 sid INTEGER NOT NULL, teacher TEXT NOT NULL, color TEXT NOT NULL, coat TEXT NOT NULL,
 stamp INTEGER NOT NULL, PRIMARY KEY(sid,teacher));
"""
TASKS=list(vision.TASKS)

def code(key):
    s=request.form.get(key,'').strip().upper()
    if not re.fullmatch('[A-Z][A-Z0-9_-]{0,23}',s):
        abort(400,description='代号以英文字母开头，仅使用字母、数字、短横线或下划线，最多 24 位。')
    return s

def gold(votes):
    if len(votes)<2:return None
    for pair in votes:
        if votes.count(pair)>=2 and '?' not in pair:return dict(zip(TASKS,pair))
    return None

def current_prediction(raw,active):
    if not raw:return {}
    pred=json.loads(raw)
    return pred if pred.get('digests')==active else {}

def password():
    value=request.form.get('password','')
    if not 8<=len(value)<=128:
        abort(400,description='请填写 8 至 128 位本机评审密码。')
    return value

def authenticate(con):
    who=code('who')
    saved=con.execute('SELECT verifier FROM raters WHERE teacher=?',(who,)).fetchone()
    if not saved or not check_password_hash(saved[0],password()):
        abort(400,description='请先注册评审账号或检查代号和密码。')
    return who

def install(app,db,image_bytes,demo_image):
    def sample(sid):
        row=db().execute('SELECT * FROM samples WHERE id=?',(sid,)).fetchone()
        if not row:abort(404)
        return row

    def votes(sid):
        return [tuple(r) for r in db().execute('SELECT color,coat FROM votes WHERE sid=?',(sid,))]

    def results():
        rows={k:[] for k in TASKS}
        queue=[]
        active=vision.digests()
        for s in db().execute('SELECT id,group_id,split,prediction FROM samples ORDER BY id'):
            sid=s['id']
            v=votes(sid)
            ref=gold(v)
            pred=current_prediction(s['prediction'],active)
            state=('done' if pred else 'ready') if ref else ['new','one','dispute','excluded'][len(v)]
            queue.append(dict(id=sid,state=state,count=len(v),split=s['split'],prior=bool(s['prediction'] and not pred)))
            if state=='done':
                for k in TASKS:
                    rows[k].append(dict(group_id=s['group_id'],split=s['split'],gold=ref[k],
                                        **{x['label']:x['score'] for x in pred['models'][k]}))
        return queue,rows

    @app.get('/api/blind')
    def overview():
        queue,rows=results()
        reports={}
        for task,records in rows.items():
            if len({r['split'] for r in records})==2:
                reports[task]=evaluate(records,task)
        return jsonify(queue=queue,reports=reports,labels=[vision.TASKS[k][1] for k in TASKS])

    @app.post('/api/blind')
    def enroll():
        group=code('group')
        split=request.form.get('split')
        if split not in ('cal','test') or request.form.get('independent')!='yes':
            abort(400,description='请先确认虚构素材来源及分组。')
        file=request.files.get('photo')
        blob=image_bytes(file)
        raw=file.stream.read() if file else None
        if not blob or demo_image() in (raw,blob) or db().execute(
                'SELECT 1 FROM cases WHERE photo IN (?,?)',(blob,raw)).fetchone():
            abort(400,description='请使用未进入病例工作台的独立教学图。')
        try:
            with db() as con:
                con.execute('BEGIN IMMEDIATE')
                if con.execute('SELECT 1 FROM samples WHERE photo=?',(raw,)).fetchone():
                    abort(409,description='相同图片已入库。')
                con.execute('INSERT INTO samples(group_id,split,digest,photo) VALUES(?,?,?,?)',
                            (group,split,hashlib.sha256(blob).hexdigest(),blob))
        except sqlite3.IntegrityError:
            abort(409,description='该组或相同图片已入库，不能重复分配。')
        return jsonify(ok=True)

    @app.get('/api/blind/<int:sid>/photo')
    def photo_blind(sid):
        return send_file(io.BytesIO(sample(sid)['photo']),mimetype='image/jpeg')

    @app.post('/api/blind/register')
    def register():
        who=code('who')
        value=password()
        if value!=request.form.get('repeat'):
            abort(400,description='两次密码不一致。')
        try:
            with db() as con:
                con.execute('INSERT INTO raters VALUES(?,?)',(who,generate_password_hash(value)))
        except sqlite3.IntegrityError:
            abort(409,description='该教师代号已注册。')
        return jsonify(ok=True)

    @app.post('/api/blind/<int:sid>/vote')
    def vote(sid):
        who=authenticate(db())
        pair=[request.form.get(k) for k in TASKS]
        if any(x not in vision.TASKS[k][1]+['?'] for k,x in zip(TASKS,pair)):
            abort(400,description='请分别选择两项颜色。')
        with db() as con:
            con.execute('BEGIN IMMEDIATE')
            sample(sid)
            v=votes(sid)
            if gold(v) or len(v)>=3 or len(v)!=request.form.get('count',type=int):
                abort(409,description='进度已更新，请刷新。')
            if con.execute('SELECT 1 FROM votes WHERE sid=? AND teacher=?',(sid,who)).fetchone():
                abort(409,description='该教师已标注，请换另一位教师。')
            con.execute('INSERT INTO votes VALUES(?,?,?,?,?)',(sid,who,*pair,int(time.time())))
        return jsonify(ok=True)

    @app.post('/api/blind/<int:sid>/score')
    def score_blind(sid):
        s=sample(sid)
        if current_prediction(s['prediction'],vision.digests()) or not gold(votes(sid)):
            abort(409,description='仅限已达成一致、尚未运行模型的教学图。')
        result=vision.analyze(s['photo'],[0,0,1000,1000])
        if 'warning' in result:abort(400,description=result['warning'])
        with db() as con:
            if not con.execute('UPDATE samples SET prediction=? WHERE id=? AND prediction IS ?',
                               (json.dumps(result),sid,s['prediction'])).rowcount:abort(409)
            if s['prediction']:
                con.execute('INSERT INTO previous_scores VALUES(?,?,?)',(sid,int(time.time()),s['prediction']))
        return jsonify(ok=True)

    @app.get('/api/blind/<task>.csv')
    def export_blind(task):
        if task not in TASKS:abort(404)
        rows=results()[1][task]
        buf=io.StringIO()
        writer=csv.DictWriter(buf,['group_id','split','gold',*vision.TASKS[task][1]])
        writer.writeheader()
        writer.writerows(rows)
        return Response('\ufeff'+buf.getvalue(),mimetype='text/csv',
                        headers={'Content-Disposition':'attachment; filename='+task+'.csv'})
