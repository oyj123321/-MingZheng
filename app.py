import io, os, json, sqlite3, time
# Limit simultaneous BLAS initialization in the Windows desktop demo.
if os.name=='nt':
    for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
        os.environ.setdefault(key,'1')
from pathlib import Path
from flask import Flask, request, abort, jsonify, render_template, send_file, g
from PIL import Image, ImageOps, ImageDraw
import case_agent
import teaching17
import attribution18
import follow19
import desk20
import study20
import review21
import dx_report
import dual_report
import vision, spans, interview, segment, blind, research, coat_review

app = Flask(__name__)
app.config.update(MAX_CONTENT_LENGTH=9*1024*1024,
                  DB=os.environ.get('MZ_DB', str(Path(app.instance_path)/'records.sqlite')))
VERSION='EDU-02'

def db():
    if 'db' not in g:
        path=Path(app.config['DB'])
        path.parent.mkdir(exist_ok=True,parents=True)
        g.db=sqlite3.connect(path,timeout=10)
        g.db.row_factory=sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(err):
    if 'db' in g: g.db.close()

def init():
    with app.app_context(), db() as con:
        con.executescript(blind.SCHEMA)
        con.executescript(case_agent.SCHEMA)
        con.executescript(teaching17.SCHEMA)
        con.executescript(attribution18.SCHEMA)
        con.executescript(follow19.SCHEMA)
        con.executescript(desk20.SCHEMA)
        con.executescript(study20.SCHEMA)
        con.executescript(review21.SCHEMA)
        con.executescript("""
        CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, data TEXT NOT NULL, photo BLOB, rev INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, cid INTEGER, stamp INTEGER, action TEXT, snapshot TEXT);
        CREATE TABLE IF NOT EXISTS trials(id INTEGER PRIMARY KEY, cid INTEGER, teacher TEXT, mode TEXT, started REAL, ended REAL, stopped REAL, score INTEGER, missed INTEGER, checked INTEGER, rev INTEGER);
        """)
        if 'stopped' not in {r['name'] for r in con.execute('PRAGMA table_info(trials)')}:
            con.execute('ALTER TABLE trials ADD COLUMN stopped REAL')
        if not con.execute('SELECT 1 FROM cases').fetchone():
            for n,t,q,quote,label in [('一致示例','热','午后口渴，偏爱凉饮。','偏爱凉饮','热'),('缺项示例','寒','近日胃口一般。','',''),('冲突示例','热','近来怕冷，喜欢喝热水。','喜欢喝热水','寒')]:
                create(dict(name=n,obs='淡白示意' if t=='寒' else '红黄示意',t=t,q=label,text=q,quote=quote,student='请对照两路记录，核查方向是否一致。',demo=True,roi=None),None)

def compute(d):
    a,b=d['t'],d['q']
    if not a or not b:return 'R01','待补核',['寒向','热向']
    if a==b:return 'R02','同向',[a+'向']
    return 'R03','有分歧',['寒向','热向']

def event(cid,action,d,rev):
    snap=dict(data=d,rev=rev,result=compute(d),version=VERSION)
    db().execute('INSERT INTO events(cid,stamp,action,snapshot) VALUES(?,?,?,?)',
                 (cid,int(time.time()),action,json.dumps(snap,ensure_ascii=False)))

def create(d,img):
    d.update(review=None,photo=img is not None,mentions=spans.extract(d['text']),extractor=spans.VERSION)
    cid=db().execute('INSERT INTO cases(data,photo) VALUES(?,?)',(json.dumps(d),img)).lastrowid
    event(cid,'建立病例',d,1)
    return cid

def getcase(cid):
    row=db().execute('SELECT data,rev FROM cases WHERE id=?',(cid,)).fetchone()
    if not row:abort(404)
    return json.loads(row['data']),row['rev']

def field(form,k,n=80,required=True):
    s=form.get(k,'').strip()
    if len(s)>n or (required and not s):abort(400,description='请检查字段 '+k)
    return s

def labels(f,d):
    text=f.get('text','').replace('\r\n','\n')
    if not text.strip() or len(text)>4000:abort(400,description='请检查问诊内容')
    d.update(q=field(f,'q',3,False),quote=f.get('quote','').replace('\r\n','\n'),text=text)
    if len(d['quote'])>500 or (d['q'] and not d['quote'].strip()):abort(400,description='请检查引文')
    if d['q'] not in ('','寒','热') or d['t'] not in ('','寒','热'):abort(400)
    if d['quote'] not in d['text'] or (d['q'] and not d['quote']):abort(400,description='请从问诊原文中选择对应引文')
    i=f.get('offset',type=int)
    if d['quote'] and i is not None:
        if i<0 or not d['text'].startswith(d['quote'],i):
            abort(400,description='引文位置已改变，请重新选取')
    else:
        i=d['text'].find(d['quote']) if d['quote'] else None
    d.update(offset=i,mentions=spans.extract(d['text']),extractor=spans.VERSION)
    if d['q'] and any(m['flags']!=['原文提及'] and m['offset']<=i<m['offset']+len(m['clause']) for m in d['mentions']):
        if f.get('context')!='checked':
            abort(400,description='引文含否定、既往或不确定线索，核对后请勾选语境确认。')
    d['context_checked']=f.get('context')=='checked'

def parse_roi(f):
    try:roi=list(map(int,f.get('roi','').split(',')))
    except ValueError:roi=[]
    if len(roi)!=4 or min(roi)<0 or max(roi)>1000 or roi[0]>=roi[2] or roi[1]>=roi[3]:
        abort(400,description='请在图片上框选证据区域')
    return roi

def image_bytes(file):
    if not file:return None
    try:
        with Image.open(file.stream,formats=['JPEG','PNG','WEBP']) as im:
            if im.width*im.height>16000000:abort(400,description='图片超过 1600 万像素')
            im=ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((1800,1800))
            buf=io.BytesIO()
            im.save(buf,format='JPEG',quality=92)
            file.stream.seek(0)
            return buf.getvalue()
    except (OSError,ValueError,Image.DecompressionBombError):
        abort(400,description='请上传可读取的 JPG、PNG 或 WebP 图片')

@app.before_request
def local():
    if request.host.split(':')[0] not in ('127.0.0.1','localhost'):abort(403)
    if request.headers.get('Sec-Fetch-Site') == 'cross-site':abort(403)
    if request.method=='POST' and request.headers.get('X-MZ')!='local':abort(403)

@app.after_request
def headers(r):
    r.headers['Cache-Control']='no-store'
    r.headers['X-Frame-Options']='DENY'
    return r

@app.errorhandler(400)
@app.errorhandler(409)
@app.errorhandler(413)
def fail(e):return jsonify(error='上传内容超过 9 MB' if e.code==413 else e.description),e.code

@app.get('/')
def home():return render_template('index.html')

@app.get('/api/data')
def data():
    rows=[]
    for r in db().execute('SELECT id,data,rev FROM cases ORDER BY id DESC'):
        d=json.loads(r['data'])
        d.setdefault('mentions',spans.extract(d['text']))
        d.setdefault('extractor',spans.VERSION)
        rows.append(dict(d,id=r['id'],rev=r['rev'],result=compute(d),
                         without={k:compute(dict(d,**{k:''})) for k in ('t','q')}))
    events=[dict(r,snapshot=json.loads(r['snapshot'])) for r in db().execute('SELECT * FROM events ORDER BY id DESC')]
    trials=[dict(r) for r in db().execute('SELECT * FROM trials ORDER BY id DESC')]
    return jsonify(cases=rows,events=events,trials=trials,version=VERSION,vision=vision.ready(),color_version=vision.active_version())

@app.get('/api/photo/<int:cid>')
def photo(cid):
    r=db().execute('SELECT photo FROM cases WHERE id=?',(cid,)).fetchone()
    if not r or not r[0]:abort(404)
    return send_file(io.BytesIO(r[0]),mimetype='image/jpeg')

@app.post('/api/extract')
def extract():
    text=request.form.get('text','').replace('\r\n','\n')
    if not text.strip() or len(text)>4000:abort(400,description='请先输入问诊原文')
    if request.form.get('mode')=='llm':
        try:
            return jsonify(mentions=interview.extract(text),version=interview.VERSION)
        except ValueError as err:
            abort(400,description=str(err) if str(err).startswith(('请分段','缺少本机')) else '模型配置或输出异常，请使用词表。')
        except (OSError,ImportError,RuntimeError,KeyError,MemoryError,EOFError):
            abort(400,description='本机语言模型不可用，请检查配置或使用词表。')
    return jsonify(mentions=spans.extract(text),version=spans.VERSION)

def proposal(blob):
    try:
        return segment.propose(blob)
    except ValueError as err:
        abort(400,description=str(err) if str(err).startswith(('图像','没有','前景')) else '分割配置异常，请使用手动框选。')
    except (OSError,ImportError,RuntimeError,KeyError):
        abort(400,description='未能加载分割模型，请检查 MODEL.md 或使用手动框选。')

@app.post('/api/segment/<int:cid>')
def preview(cid):
    d,rev=getcase(cid)
    if not d['photo'] or request.form.get('rev',type=int)!=rev:
        abort(409,description='请刷新病例')
    blob=db().execute('SELECT photo FROM cases WHERE id=?',(cid,)).fetchone()[0]
    mask,info=proposal(blob)
    return jsonify(**info,preview=segment.preview(blob,mask))


@app.post('/api/vision/<int:cid>')
def infer(cid):
    d,rev=getcase(cid)
    if not d['photo'] or request.form.get('confirmed')!='yes':
        abort(400,description='请先确认框选内容')
    if request.form.get('rev',type=int)!=rev:
        abort(409,description='请刷新病例')
    blob=db().execute('SELECT photo FROM cases WHERE id=?',(cid,)).fetchone()[0]
    if 'digest' in request.form:
        mask,info=proposal(blob)
        if info['digest']!=request.form['digest']:
            abort(409,description='分割区域已变化，请重新预览。')
        output=vision.analyze(blob,info['roi'],mask,details=True)
        output['segment']=info
    else:
        if 'roi' in request.form:
            d.update(roi=parse_roi(request.form),review=None)
        output=vision.analyze(blob,d['roi'],details=True)
    d.update(vision=output,vision_review=None,feature_review=None)
    with db() as con:
        if not con.execute('UPDATE cases SET data=?,rev=rev+1 WHERE id=? AND rev=?',
                           (json.dumps(d),cid,rev)).rowcount:
            abort(409,description='病例已更新，请刷新')
        event(cid,'图像分析 · '+('暂停' if 'warning' in output else '待核对'),d,rev+1)
    return jsonify(id=cid)

def demo_image():
    # A geometry fixture, not an image of a person or an accuracy test.
    im=Image.new('RGB',(400,280),'#492d2a')
    pen=ImageDraw.Draw(im)
    pen.ellipse((54,12,346,267),fill='#d97d76')
    pen.ellipse((94,37,306,208),fill='#de9f89')
    pen.line((200,80,200,226),fill='#b06560',width=4)
    buf=io.BytesIO()
    im.save(buf,format='JPEG',quality=92)
    return buf.getvalue()

blind.install(app,db,image_bytes,demo_image)
research.install(app,db)
coat_review.install(app,db)
case_agent.install(app,db,getcase)
teaching17.install(app,db)
attribution18.install(app,db)
follow19.install(app,db)
desk20.install(app,db)
study20.install(app,db)
review21.install(app,db)
dx_report.install(app)
dual_report.install(app)

@app.get('/api/lab19')
def lab19():
    import benchmark19 as bench
    root=Path(__file__).parent
    report=json.loads((root/'n19_results.json').read_text(encoding='utf8'))
    inputs=bench.load('inputs',bench.INPUT)
    keys=dict(bench.load('keys',bench.KEY))
    if report['manifest']!=[bench.INPUT,bench.KEY] or bench.grade(report['rows'],keys)!=report['totals']:
        abort(409,description='冻结材料不一致')
    return jsonify(report=report,inputs=inputs,keys=keys,
                   geometry=json.loads((root/'g19_results.json').read_text(encoding='utf8')))

@app.post('/api/follow19/<int:rid>/answer')
def answer19(rid):
    f=request.form
    reply=field(f,'reply',240)
    with db() as con:
        con.execute('BEGIN IMMEDIATE')
        view,ctx,raw=follow19.session(con,rid)
        if view['readonly'] or view['token']!=f.get('token'):abort(409,description='已改版，请刷新')
        asks=[e for e in view['events'] if e['op']=='next' and e['snapshot']==view['snapshot']
              and e['output'].get('question') and e['selection']['field'] in ctx['baseline']['missing']]
        if not asks:abort(409,description='没有待回答的问题')
        cid=ctx['case']
        data,rev=getcase(cid)
        text=data['text']+'\n'+reply
        if len(text)>4000:abort(400,description='问诊内容过长')
        data.update(text=text,review=None,q='',quote='',offset=None,context_checked=False,
                    mentions=spans.extract(text),extractor=spans.VERSION)
        con.execute('UPDATE cases SET data=?,rev=rev+1 WHERE id=?',(json.dumps(data),cid))
        event(cid,'补答 #'+str(rid)+' · '+asks[-1]['output']['question'],data,rev+1)
    return jsonify(cid=cid,rev=rev+1,mode=raw['requested'],goal=ctx['plan']['goal'],
                   rule=(ctx['plan'].get('review') or {}).get('id'))

@app.post('/api/sandbox')
def sandbox():
    d=dict(name='双路试跑 · 合成示意',obs='几何色块，非真实舌图',t='',q='',
           text='以前偶有失眠。今天否认口渴，怕冷，喜欢喝热水。',
           quote='',student='请核对否定词和既往描述，比较原始材料与提取结果。',
           demo=True,roi=[120,30,880,975])
    if request.form.get('exercise')=='context20':
        d.update(name='语境练习 · 谁在怕冷',text='室友最近怕冷。我现在喜欢喝温水，其他情况没说。',
                 student='我引用“怕冷”说明本人现在怕冷，饮水偏温也证明了这一点。')
    with db():cid=create(d,demo_image())
    return jsonify(id=cid)

@app.post('/api/case')
def add():
    f=request.form
    d=dict(name=field(f,'name',48),student=field(f,'student',1500),t=field(f,'t',3,False),
           obs=field(f,'obs',300,False),demo=False,roi=None)
    labels(f,d)
    img=image_bytes(request.files.get('photo'))
    if d['t'] and not d['obs']:abort(400,description='请填写舌象标注依据')
    if img:
        if db().execute('SELECT 1 FROM samples WHERE photo IN (?,?)',(img,request.files['photo'].stream.read())).fetchone():
            abort(409,description='请勿使用盲评库图片。')
        d['roi']=parse_roi(f)
    with db():cid=create(d,img)
    return jsonify(id=cid)

@app.post('/api/case/<int:cid>/<action>')
def update(cid,action):
    f=request.form
    with db() as con:
        con.execute('BEGIN IMMEDIATE')
        d,rev=getcase(cid)
        if str(rev)!=f.get('rev'):abort(409,description='病例已更新，请刷新后再操作')
        if action=='review':
            if compute(d)[0]=='R01':abort(400,description='先补全证据')
            d['review']=dict(who=field(f,'who',24),decision=field(f,'decision'),reason=field(f,'reason',1200))
            title='教师复核'
        elif action=='check':
            choice=field(f,'choice')
            if choice not in ('一致','有异议','无法判断') or not d.get('vision',{}).get('models'):
                abort(400)
            d['vision_review']=dict(who=field(f,'who',24),choice=choice,reason=field(f,'reason',500))
            title='图像人工核对'
        elif action=='features':
            if not d.get('vision',{}).get('models'):abort(400)
            choices=dict(shape=('偏宽','适中','偏长'),notch=('有','无'),crack=('有','无'),thickness=('薄','厚'))
            values={k:field(f,k,12) for k in choices}
            if any(v not in (*choices[k],'无法判断') for k,v in values.items()):abort(400)
            d['feature_review']=dict(who=field(f,'who',24),values=values,reason=field(f,'reason',500))
            title='形态与苔厚薄人工核对'
        elif action=='edit':
            if d['obs']!=f.get('obs','').strip():
                d['vision_review']=None
                d['feature_review']=None
            d.update(t=field(f,'t',3,False),obs=field(f,'obs',300,False),review=None)
            if d['t'] and not d['obs']:abort(400,description='请填写舌象标注依据')
            labels(f,d)
            title='补核重算'
        else:abort(404)
        con.execute('UPDATE cases SET data=?,rev=rev+1 WHERE id=?',(json.dumps(d),cid))
        event(cid,title,d,rev+1)
    return jsonify(id=cid)

@app.post('/api/trial/<int:cid>')
def trial(cid):
    f=request.form
    with db() as con:
        con.execute('BEGIN IMMEDIATE')
        d,rev=getcase(cid)
        if f.get('mode') in ('人工','辅助'):
            tid=con.execute('INSERT INTO trials(cid,teacher,mode,started,rev) VALUES(?,?,?,?,?)',
                (cid,field(f,'teacher',24),f['mode'],time.time(),rev)).lastrowid
        else:
            tid=f.get('tid',type=int)
            vals=[f.get(k,type=int) for k in ['score','missed','checked']]
            if any(v is None for v in vals) or not(1<=vals[0]<=5 and 0<=vals[1]<=999 and 0<=vals[2]<=100):abort(400)
            if not con.execute('UPDATE trials SET ended=stopped,score=?,missed=?,checked=? WHERE id=? AND cid=? AND ended IS NULL AND stopped IS NOT NULL AND rev=?',
                    (*vals,tid,cid,rev)).rowcount:abort(409,description='记录已结束或病例版本已改变，请重新开始')
    return jsonify(tid=tid)

@app.post('/api/stop/<int:cid>')
def stop(cid):
    with db() as con:
        if not con.execute('UPDATE trials SET stopped=COALESCE(stopped,?) WHERE id=? AND cid=? AND ended IS NULL',
                           (time.time(),request.form.get('tid',type=int),cid)).rowcount:abort(409)
    return jsonify(ok=True)

if __name__=='__main__':
    init()
    app.run(host='127.0.0.1',port=5186,debug=False)
