"""Separate, local train-only review library. Never expose votes before closure."""
import csv,io,sqlite3,time
from collections import Counter
from pathlib import Path
from flask import abort,g,jsonify,request,send_file,Response
import blind

LABELS=('白','黄','灰','黑','?')
QUALITY=('清晰','偏色','阴影','反光','模糊','其他')
SCHEMA="""
CREATE TABLE IF NOT EXISTS coat_items(
 id INTEGER PRIMARY KEY, digest TEXT NOT NULL UNIQUE, original TEXT NOT NULL,
 split TEXT NOT NULL CHECK(split='train'), photo BLOB NOT NULL);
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

def decision(labels):
    for label in LABELS[:-1]:
        if labels.count(label)>=2:return 'locked',label
    return ['new','second','third','excluded'][len(labels)],None

def items(con):
    result=[]
    for row in con.execute("""SELECT i.id,i.digest,i.original,group_concat(v.label,'|') AS labels
                  FROM coat_items i LEFT JOIN coat_votes v ON v.sid=i.id
                  WHERE i.split='train' GROUP BY i.id ORDER BY i.id"""):
        votes=row['labels'].split('|') if row['labels'] else []
        state,gold=decision(votes)
        result.append(dict(id=row['id'],digest=row['digest'],original=row['original'],
                           state=state,count=len(votes),gold=gold))
    return result

def corrections(path):
    if not path.is_file():raise ValueError('Missing local review library')
    con=sqlite3.connect(path)
    con.row_factory=sqlite3.Row
    try:
        return {r['digest']:r['gold'] for r in items(con) if r['state']=='locked'}
    finally:con.close()

def spreadsheet(value):
    s=str(value if value is not None else '')
    return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s

def install(app,db):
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
        rows=items(library())
        counts=Counter(r['state'] for r in rows)
        locked=[r for r in rows if r['state']=='locked']
        return jsonify(queue=[{k:r[k] for k in ('id','state','count')} for r in rows],
                       counts=counts,labels=LABELS,quality=QUALITY,
                       changed=sum(r['original']!=r['gold'] for r in locked),
                       gray=sum(r['gold'] in ('灰','黑') for r in locked))

    @app.get('/api/coat-review/<int:sid>/photo')
    def coat_photo(sid):
        find(sid)
        blob=library().execute('SELECT photo FROM coat_items WHERE id=?',(sid,)).fetchone()[0]
        return send_file(io.BytesIO(blob),mimetype='image/png')

    @app.post('/api/coat-review/<int:sid>/vote')
    def coat_vote(sid):
        who=blind.authenticate(db())
        form=request.form
        label,quality,reason=form.get('label'),form.get('quality'),form.get('reason','').strip()
        if label not in LABELS or quality not in QUALITY or not 1<=len(reason)<=400:
            abort(400,description='请选择苔色和画面质量，填写 1 至 400 字依据。')
        point=[form.get(k,type=int) for k in ('x','y')]
        if label!='?' or any(form.get(k) for k in ('x','y')):
            if any(n is None or not 0<=n<=1000 for n in point):
                abort(400,description='请点击图中用于判断苔色的位置。')
        with library() as con:
            con.execute('BEGIN IMMEDIATE')
            find(sid)
            v=con.execute('SELECT teacher,label FROM coat_votes WHERE sid=?',(sid,)).fetchall()
            if len(v)!=form.get('count',type=int) or decision([r['label'] for r in v])[0] in ('locked','excluded'):
                abort(409,description='这张图的进度已更新，请刷新队列。')
            if any(r['teacher']==who for r in v):
                abort(409,description='此账号已提交过，请换另一位教师独立标注。')
            con.execute('INSERT INTO coat_votes VALUES(?,?,?,?,?,?,?,?)',
                        (sid,who,label,quality,reason,*point,int(time.time())))
        return jsonify(ok=True)

    @app.get('/api/coat-review/<int:sid>/result')
    def coat_result(sid):
        original=find(sid)['original']
        votes=[dict(r) for r in library().execute('SELECT teacher,label,quality,reason,x,y,stamp FROM coat_votes WHERE sid=? ORDER BY rowid',(sid,))]
        state,gold=decision([v['label'] for v in votes])
        if state not in ('locked','excluded'):abort(409,description='完成独立复核后才可查看。')
        return jsonify(original=original,gold=gold,votes=votes)

    @app.get('/api/coat-review/closed.csv')
    def coat_export():
        stream=io.StringIO()
        writer=csv.writer(stream)
        writer.writerow(['id','split','sha256','state','original','consensus','teacher','label','quality','reason','x','y','utc_seconds'])
        con=library()
        for row in items(con):
            if row['state'] not in ('locked','excluded'):continue
            for v in con.execute('SELECT teacher,label,quality,reason,x,y,stamp FROM coat_votes WHERE sid=? ORDER BY rowid',(row['id'],)):
                writer.writerow(map(spreadsheet,[row['id'],'train',row['digest'],row['state'],row['original'],row['gold'],*v]))
        return Response('\ufeff'+stream.getvalue(),mimetype='text/csv',
                        headers={'Content-Disposition':'attachment; filename=coat-closed.csv'})
