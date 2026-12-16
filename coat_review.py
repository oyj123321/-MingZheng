"""Separate, local train-only review library. Never expose votes before closure."""
import csv,io,sqlite3,time
from collections import Counter
from pathlib import Path
from flask import abort,g,jsonify,request,send_file,Response
import blind,research

TASKS={
    'coat':('苔色',('白','黄','灰','黑','混合')),
    'body':('舌质色',('淡白','淡红','红','绛','青紫')),
    'shape':('舌形',('胖大','适中','瘦薄')),
    'thickness':('苔厚薄',('薄','厚','无苔')),
    'tooth':('齿痕',('有','无')),
    'crack':('裂纹',('有','无')),
}
LABELS=TASKS['coat'][1]+('?',)

QUALITY=('清晰','偏色','阴影','反光','模糊','其他')
SCHEMA="""
CREATE TABLE IF NOT EXISTS coat_items(
 id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, original TEXT NOT NULL,
 split TEXT NOT NULL CHECK(split='train'), photo BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS attribute_votes(
 sid INTEGER NOT NULL REFERENCES coat_items(id), teacher TEXT NOT NULL, label TEXT NOT NULL,
 quality TEXT NOT NULL, reason TEXT NOT NULL, x INTEGER, y INTEGER, stamp INTEGER NOT NULL,
 task TEXT NOT NULL, PRIMARY KEY(sid,teacher,task));
CREATE TABLE IF NOT EXISTS coat_votes(
 sid INTEGER NOT NULL REFERENCES coat_items(id), teacher TEXT NOT NULL, label TEXT NOT NULL,
 quality TEXT NOT NULL, reason TEXT NOT NULL, x INTEGER, y INTEGER, stamp INTEGER NOT NULL,
 PRIMARY KEY(sid,teacher));
"""
def connect(path):
    con=sqlite3.connect(path,timeout=10)
    con.row_factory=sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.executescript(SCHEMA)
    return con

def decision(labels,task='coat'):
    for label in TASKS[task][1]:
        if labels.count(label)>=2:return 'locked',label
    return ['new','second','third','excluded'][len(labels)],None

def votes(con,task,sid=None):
    table='coat_votes' if task=='coat' else 'attribute_votes'
    args=[] if task=='coat' else [task]
    where=['1'] if task=='coat' else ['task=?']
    if sid is not None:
        where.append('sid=?')
        args.append(sid)
    return con.execute('SELECT sid,teacher,label,quality,reason,x,y,stamp FROM '+table+
                       ' WHERE '+' AND '.join(where)+' ORDER BY rowid',args)

def items(con,task='coat'):
    groups={}
    for v in votes(con,task):
        groups.setdefault(v['sid'],[]).append(v['label'])
    result=[]
    for row in con.execute("SELECT id,digest,original FROM coat_items WHERE split='train' ORDER BY id"):
        labels=groups.get(row['id'],[])
        state,gold=decision(labels,task)
        result.append(dict(id=row['id'],digest=row['digest'],original=row['original'] if task=='coat' else None,
                           state=state,count=len(labels),gold=gold))
    return result

def agreement(con,rows,task):
    closed={r['id'] for r in rows if r['state'] in ('locked','excluded')}
    first={}
    for v in votes(con,task):
        if v['sid'] in closed:first.setdefault(v['sid'],[]).append((v['teacher'],v['label']))
    by_pair={}
    for vs in first.values():
        (a,x),(b,y)=sorted(vs[:2])
        by_pair.setdefault((a,b),[]).append((x,y))
    results=[]
    for pair,pairs in sorted(by_pair.items()):
        usable=[p for p in pairs if '?' not in p]
        results.append(dict(total=len(pairs),**research.agreement(usable)))
    return results

def corrections(path):
    if not path.is_file():raise ValueError('Missing local review library')
    con=sqlite3.connect(path)
    con.row_factory=sqlite3.Row
    try:
        return {r['digest']:r['gold'] for r in items(con) if r['gold'] in ('白','黄','灰','黑')}
    finally:con.close()

def spreadsheet(value):
    s=str(value if value is not None else '')
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s

def install(app,db):
    def task_key():
        key=request.args.get('task','coat')
        if key not in TASKS:abort(400,description='未知标注任务')
        return key

    def library():
        if 'coat_db' not in g:
            folder=Path(app.config['DB']).parent
            g.coat_db=connect(folder/'coat-review.sqlite')
        return g.coat_db

    @app.teardown_appcontext
    def close_review(err):
        if 'coat_db' in g:g.coat_db.close()

    def find(sid):
        row=library().execute("SELECT id,original FROM coat_items WHERE id=? AND split='train'",(sid,)).fetchone()
        if not row:abort(404)
        return row

    @app.get('/api/coat-review')
    def coat_queue():
        task=task_key()
        rows=items(library(),task)
        counts=Counter(r['state'] for r in rows)
        locked=[r for r in rows if r['state']=='locked']
        return jsonify(queue=[{k:r[k] for k in ('id','state','count')} for r in rows],
                       counts=counts,labels=TASKS[task][1]+('?',),quality=QUALITY,
                       task=task,tasks={k:v[0] for k,v in TASKS.items()},
                       pairs=agreement(library(),rows,task),
                       distribution=Counter(r['gold'] for r in locked),
                       usable=sum(r['gold'] in LABELS[:4] for r in locked) if task=='coat' else None,
                       changed=sum(r['original']!=r['gold'] for r in locked) if task=='coat' else None,
                       gray=sum(r['gold'] in ('灰','黑') for r in locked))

    @app.get('/api/coat-review/<int:sid>/photo')
    def coat_photo(sid):
        find(sid)
        blob=library().execute('SELECT photo FROM coat_items WHERE id=?',(sid,)).fetchone()[0]
        return send_file(io.BytesIO(blob),mimetype='image/png')

    @app.post('/api/coat-review/<int:sid>/vote')
    def coat_vote(sid):
        who=blind.authenticate(db())
        task=task_key()
        form=request.form
        label,quality,reason=form.get('label'),form.get('quality'),form.get('reason','').strip()
        if label not in TASKS[task][1]+("?",) or quality not in QUALITY or not 1<=len(reason)<=400:
            abort(400,description='请选择标签和画面质量，填写 1 至 400 字依据。')
        point=[form.get(k,type=int) for k in ('x','y')]
        if label not in ('?','无','无苔') or any(form.get(k) for k in ('x','y')):
            if any(n is None or not 0<=n<=1000 for n in point):
                abort(400,description='请点击图中用于判断的位置。')
        with library() as con:
            con.execute('BEGIN IMMEDIATE')
            find(sid)
            v=list(votes(con,task,sid))
            if len(v)!=form.get('count',type=int) or decision([r['label'] for r in v],task)[0] in ('locked','excluded'):
                abort(409,description='这张图的进度已更新，请刷新队列。')
            if any(r['teacher']==who for r in v):
                abort(409,description='此账号已提交过，请换另一位教师独立标注。')
            values=(sid,who,label,quality,reason,*point,int(time.time()))
            if task=='coat':
                con.execute('INSERT INTO coat_votes VALUES(?,?,?,?,?,?,?,?)',values)
            else:
                con.execute('INSERT INTO attribute_votes VALUES(?,?,?,?,?,?,?,?,?)',(*values,task))
        return jsonify(ok=True)

    @app.get('/api/coat-review/<int:sid>/result')
    def coat_result(sid):
        task=task_key()
        row=find(sid)
        original=row['original'] if task=='coat' else None
        entries=[dict(r) for r in votes(library(),task,sid)]
        state,gold=decision([v['label'] for v in entries],task)
        if state not in ('locked','excluded'):abort(409,description='完成独立复核后才可查看。')
        return jsonify(original=original,gold=gold,votes=entries)

    @app.get('/api/coat-review/closed.csv')
    def coat_export():
        task=task_key()
        stream=io.StringIO()
        writer=csv.writer(stream)
        writer.writerow(['id','split','sha256','state','original','consensus','teacher','label','quality','reason','x','y','utc_seconds','task'])
        con=library()
        for row in items(con,task):
            if row['state'] not in ('locked','excluded'):continue
            for v in votes(con,task,row['id']):
                writer.writerow(map(spreadsheet,[row['id'],'train',row['digest'],row['state'],row['original'],row['gold'],*tuple(v)[1:],task]))
        return Response('\ufeff'+stream.getvalue(),mimetype='text/csv',
                        headers={'Content-Disposition':'attachment; filename='+task+'-closed.csv'})
