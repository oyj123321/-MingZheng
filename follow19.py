"""A bounded, append-only teaching loop on a frozen assessment. No model can change a value."""
import json
import os
import re
import time
from flask import abort,jsonify,request
import assessment
import attribution18 as provenance
import audit19
import planner_client
from teaching17 import digest,encode

LIMIT=2
SCHEMA="""
CREATE TABLE IF NOT EXISTS follow19(
 run INTEGER NOT NULL, seq INTEGER NOT NULL, snapshot TEXT NOT NULL,
 packet TEXT NOT NULL, PRIMARY KEY(run,seq));
"""
ASK={'E15':'你本人最近对冷、热有什么感受？','E16':'你平时喝水对温度有什么偏好？'}
RISK=[('主体待核','室友|朋友|同学|同桌|家人|妈妈|爸爸|母亲|父亲|弟弟|哥哥|姐姐|他|她'),
      ('时间待核','小时候|以前|过去|去年|曾经|之前|上学期|上个月|既往|那时'),
      ('否定范围待核','否认|没有|没|并非|不再|不怕|不喜|不爱|不畏|未见|从不'),
      ('语气待核','假如|可能|有时|是否|吗|[？?]')]

def warnings(field,quote,prefix=''):
    flags=[msg for msg,pat in RISK if re.search(pat,quote)]
    previous=re.split('[，,。；;！!？?\\n]',prefix.rstrip('，,。；;！!？?\n'))[-1]
    if previous and not re.search('我|本人',quote) and re.search(RISK[0][1],previous):
        flags.append('上句主体可能是他人')
    if field=='E15' and re.search('饮|水|冰|茶|喝|奶|咖啡',quote) and not re.search(
            '怕|畏|感觉|觉得|身上|手脚|发热|发冷|恶寒',quote):
        flags.append('饮品温度不能单独支持本人寒热感受')
    if field=='E16' and not re.search('喝|饮|水|冰|茶|奶|咖啡',quote):
        flags.append('未定位到明确的饮水描述')
    return flags

def validate_review(con,row,data,item,value,note,a,b):
    if data.get('edition')!='1.9' or value in (None,'排除'):return
    if item['field'] in ASK:
        text=data['origin']['text']
        if a is None or b is None or not 0<=a<b<=len(text) or item.get('quote',text[a:b])!=text[a:b]:
            abort(409,description='原句定位已失效')
        flags=warnings(item['field'],text[a:b],text[:a])
        if any('不能单独' in f for f in flags):abort(400,description='该原句只有饮品偏好，请排除此条或追问后另建修订')
        if flags and not note:abort(400,description='请记录核对主体、时间与语境的依据')
    else:
        blob=con.execute('SELECT photo FROM cases WHERE id=?',(row['cid'],)).fetchone()[0]
        if not provenance.locate(item,data['origin'],provenance.picture(blob),{'decision':'补录'},'image'):
            abort(409,description='请重新核对原图与选区')
        if item.get('score',1)<.8 and not note:abort(400,description='低分候选需注明复看依据')

def checks(ctx,items):
    report=[]
    for s in ctx['source']:
        item=items[s['index']]
        f=s['field']
        locator=s['locator']
        flags=[]
        if not s['located']:
            flags.append('缺原文或图区' if item.get('missing') else '来源定位失效')
        elif s['kind']=='text':
            flags=warnings(f,locator['quote'],ctx['text'][:locator['start']])
        elif item.get('score',1)<.80:
            flags=['候选分数低，请复看选区']
        status='待教师确认'
        if s['decision']:status=s['decision']
        if item.get('missing') and not s['decision']:status='未取到'
        report.append(dict(id=s['id'],field=f,status=status,located=s['located'],
                           source=locator,flags=flags,value=s['value']))
    return report

def options(ctx,quality,events):
    """Only unresolved requirements can trigger actions. Budget never resets after a review."""
    history=[e for e in events if e['op']=='next']
    used={e['selection']['key'] for e in history}
    state=ctx['baseline']
    if state.get('disposition')=='转交' or ctx['plan'].get('incomplete'):return [],'按规则转教师'
    if any(e['snapshot']==ctx.get('snapshot') and e['output'].get('question') for e in history):
        return [],'等待补答 · 无法回答时转教师'
    if not state['missing']:return [],'分歧未解 · 转教师' if state['conflict'] else '前提齐全 · 本轮结束'
    if len(history)>=LIMIT:return [],'补核预算已用完 · 未决项转教师'
    allowed=[]
    for f in state['missing']:
        rows=[s for s in quality if s['field']==f]
        relevant=[s for s in rows if s['located'] and s['value'] is None]
        relevant.sort(key=lambda s:not s['flags'])
        if relevant:
            entry=relevant[0]
            kind='read' if f in ASK else 'view'
            title=('回读原句 · ' if kind=='read' else '复看选区 · ')+ctx['plan']['labels'][f]
            key=kind+':'+entry['id']
            if key not in used:
                allowed.append(dict(key=key,field=f,eid=entry['id'],title=title,
                    priority=0 if entry['flags'] else 2,reason='、'.join(entry['flags']) or '尚未复核'))
                continue
        if f in ASK and 'ask:'+f not in used:
            allowed.append(dict(key='ask:'+f,field=f,eid=rows[0]['id'],title='追问 · '+ASK[f],
                                priority=1,reason='尚无唯一、已确认的采用值'))
    allowed.sort(key=lambda r:r['priority'])
    return allowed,('待补核' if allowed else '无可用补核动作 · 转教师')

def step(ctx,allowed,policy,choose=None):
    if not allowed:raise ValueError('no permitted action')
    i=0
    method='fixed' if len(allowed)>1 else 'forced'
    meta={}
    if policy=='model' and len(allowed)>1:
        try:
            i,meta=assessment.rank(choose or planner_client.choose,
                {'审核项':ctx['plan']['name'],'学生依据':ctx['student'][:200],'原文':ctx['text'][:360]},
                [o['title']+'（'+o['reason']+'）' for o in allowed])
            method='model'
        except assessment.FAILURES:
            method='fallback'
    action=allowed[i]
    row=next(r for r in ctx['source'] if r['id']==action['eid'])
    loc=row['locator']
    if action['key'].startswith('ask:'):
        output=dict(question=ASK[action['field']])
    elif row['kind']=='text':
        output=dict(quote=loc['quote'],context=ctx['text'][max(0,loc['start']-45):loc['end']+45],source=loc)
    else:
        output=dict(box=loc['box'],source=loc)
    return dict(selection=action,method=method,meta=meta,allowed=allowed,output=output,
                resume=ctx['plan']['goal'],before=ctx['baseline'])

def session(con,rid):
    ctx,items,_=provenance.context(con,rid)
    row=con.execute('SELECT payload FROM evidence_runs WHERE id=?',(rid,)).fetchone()
    raw=json.loads(row['payload'])
    events=[json.loads(e[0]) for e in con.execute('SELECT packet FROM follow19 WHERE run=? ORDER BY seq',(rid,))]
    quality=checks(ctx,items)
    actions,status=options(ctx,quality,events)
    blocked=[s for s in ctx['flags'] if not s.startswith('请先在执行图')]
    if raw.get('edition')!='1.9':blocked.append('历史记录，重跑后可补核')
    if any(s['status']!='未取到' and not s['located'] and '来源定位失效' in s['flags'] for s in quality):
        blocked.append('来源定位失效')
    if blocked:actions,status=[], ' · '.join(blocked)
    signature=digest([ctx['snapshot'],quality,events,status])
    view=dict(token=signature,owner=ctx['plan']['goal'],status=status,quality=quality,
              actions=actions,events=events,readonly=bool(blocked),limit=LIMIT,
              used=sum(e['op']=='next' for e in events),configured=bool(os.getenv('MZ_AUDITOR_PATH')),
              snapshot=ctx['snapshot'],calibration='未校准 · 无独立病例校准集',
              baseline=ctx['baseline'],case=ctx['case'],rev=ctx['rev'],run=rid)
    return view,ctx,raw

def install(app,db):
    @app.route('/api/follow19/<int:rid>',methods=['GET','POST'])
    def follow(rid):
        con=db()
        view,ctx,raw=session(con,rid)
        if request.method=='GET':return jsonify(view)
        def check(v):
            if v['readonly'] or v['token']!=request.form.get('token'):
                abort(409,description='记录已改变或只读，请刷新')
        check(view)
        op=request.form.get('op')
        started=time.monotonic()
        if op=='next':
            if not view['actions']:abort(409,description=view['status'])
            if any(e['op']=='next' and e['snapshot']==view['snapshot'] and e['output'].get('question')
                   for e in view['events']):
                abort(409,description='请先回答当前追问或转教师')
            packet=step(ctx,view['actions'],raw['requested'])
        elif op=='audit':
            if any(e['op']=='audit' and e['audit']['status']=='已完成' for e in view['events']):
                abort(409,description='本次原始候选已独立核查')
            blob=con.execute('SELECT photo FROM cases WHERE id=?',(ctx['case'],)).fetchone()[0]
            packet=dict(audit=audit19.inspect(ctx['text'],ctx['plan']['fields'],raw['items'],
                                              blob=blob,sources=ctx['source']))
        else:abort(400,description='不允许此动作')
        packet.update(op=op,owner=view['owner'],snapshot=ctx['snapshot'],stamp=int(time.time()),
                      ms=round((time.monotonic()-started)*1000))
        with con:
            con.execute('BEGIN IMMEDIATE')
            check(session(con,rid)[0])
            con.execute('INSERT INTO follow19 VALUES(?,?,?,?)',
                        (rid,len(view['events']),ctx['snapshot'],encode(packet)))
            return jsonify(session(con,rid)[0])
