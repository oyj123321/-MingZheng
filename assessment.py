"""Teaching-only assessment router. Group codes are synthetic test fixtures, not medical rules."""
from pathlib import Path
from hashlib import sha256
import json
import re
import time

import planner_client
import spans
import vision

FILE=Path(__file__).parent/'static'/'ontology.json'
SPEC=json.loads(FILE.read_text(encoding='utf8'))
TITLE={'body':'核对图区 · 舌体色','coat':'核对图区 · 苔色','interview':'提取当前自述',
       'handoff':'未满足采集条件 · 转教师','evaluate':'检查前提与候选组'}
IMAGE={'body':'tongue_color','coat':vision.COAT}
TEXT={'E15':('寒热感受','冷感','热感'),'E16':('饮水偏好','偏温','偏凉')}
FAILURES=(OSError,RuntimeError,ValueError,KeyError,TypeError,IndexError,EOFError,ImportError)
MAX_CLAUSES=12

def compile_goal(spec,goal):
    if goal not in spec['active']:raise ValueError('未启用的审核项')
    name,inputs,required,exclude,action=spec['checks'][int(goal[1:])-1]
    fields=['E%02d'%(i+1) for i in inputs]
    if not fields or len(set(fields))!=len(fields):raise ValueError('字段重复或缺失')
    routes={}
    for field in fields:
        tool=spec['providers'][field]
        if tool not in (*IMAGE,'interview'):raise ValueError('未注册的能力')
        if field not in {'body':{'E05'},'coat':{'E07'},'interview':set(TEXT)}[tool]:
            raise ValueError('工具不支持该字段')
        routes.setdefault(tool,[]).append(field)
    return dict(goal=goal,name=name,rule='R'+goal[1:],version=spec['version'],
                fingerprint=sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest(),
                fields=fields,routes=routes,required=required,exclude=exclude,action=action,
                labels={k:spec['labels'][k] for k in fields},
                groups={k:spec['groups'][k] for k in fields})

def rank(choose,state,opts):
    idx,meta=choose(state,opts)
    if type(idx)!=int or not 0<=idx<len(opts):raise ValueError('选择越界')
    return idx,meta

def lexical(clause,field):
    topic,first,second=TEXT[field]
    hits=set()
    for hit in spans.extract(clause):
        if hit['category']!=topic or hit['flags']!=['原文提及']:continue
        value=hit['hit']
        if field=='E15':
            hits.add(first if re.search('冷|寒|凉|涼',value) else second)
        else:hits.add(first if re.search('温|溫|热|熱',value) else second)
    return next(iter(hits)) if len(hits)==1 else None

def interview(text,fields,choose=None):
    """Offsets are exact Python code point spans. Never generate quotes."""
    found=[]
    log=[]
    parts=list(re.finditer(r'[^，,。；;！!？?\n]+[？?]?',text))
    for m in parts[:MAX_CLAUSES]:
        raw=m.group()
        for field in fields:
            topic,first,second=TEXT[field]
            options=['未提及或不适用',first,second]
            method='lexical'
            meta={}
            if choose and len(raw)<=240:
                try:
                    i,meta=rank(choose,{'task':'extract','原句':raw,'字段':topic},options)
                    value=options[i] if i else None
                    method='model'
                except FAILURES:
                    choose=None
                    method='fallback'
                    value=lexical(raw,field)
            else:
                value=lexical(raw,field)
                if choose:method='fallback'
            log.append(dict(field=field,start=m.start(),end=m.end(),method=method,value=value,meta=meta))
            if value:
                found.append(dict(field=field,value=value,start=m.start(),end=m.end(),quote=raw,
                    source='问诊',version=meta.get('model',spans.VERSION),method=method))
    return found,log,len(parts)>MAX_CLAUSES

def assess(plan,items,decisions):
    # Read only ratified field values. Duplicated mentions never become extra votes.
    missing=[]
    groups={}
    values={}
    for field in plan['fields']:
        rows=[i for i in items if i.get('field')==field]
        accepted=set()
        pending=False
        for row in rows:
            value=decisions.get(row['id'])
            if value is None:pending=True
            elif value!='排除':accepted.add(value)
        if pending or len(accepted)!=1:
            missing.append(field)
            continue
        value=next(iter(accepted))
        group=next((k for k,v in plan['groups'][field].items() if value in v),None)
        values[field]=value
        if group not in ('甲','乙'):missing.append(field)
        else:groups[field]=group
    conflict=len(set(groups.values()))>1
    if plan.get('incomplete'):out='材料超限 · 转教师'
    elif missing:out='缺前提 · 待补核'
    elif conflict:out='分组冲突 · 转教师'
    else:out='同组 · '+next(iter(groups.values()))
    state=dict(result=out,missing=missing,groups=groups,values=values,conflict=conflict)
    if plan.get('review'):
        # A reviewed teaching route never resolves a disagreement by majority vote.
        if plan.get('incomplete'):decision='转交'
        elif conflict and missing:decision=plan['review']['priority']
        elif missing:decision='补核'
        elif conflict:decision='转交'
        else:decision='采纳'
        state['disposition']=decision
        if conflict and missing:
            state['result']='分歧兼缺项 · '+decision
    return state

def execute(d,blob,policy,goal='A06',*,spec=None,choose=None,available=None,analyze=None):
    plan=compile_goal(SPEC if spec is None else spec,goal)
    choose=choose or planner_client.choose
    analyze=analyze or vision.analyze
    items,steps,alerts=[],[],[]
    def add(source,kind,value,**more):
        items.append(dict(id='E%03d'%(len(items)+1),action=action,source=source,
                          kind=kind,value=value,**more))
    def eligible(tool):
        if available is not None:return tool in available
        return tool=='interview' or vision.ready([IMAGE[tool]])
    # Do not offer an absent provider to the planner, even if a cached result exists.
    pending={t:list(fs) for t,fs in plan['routes'].items()}
    unavailable={}
    for tool in list(pending):
        if not eligible(tool):reason='能力未安装'
        elif tool in IMAGE and not (blob and d.get('roi')):reason='图像或选区缺失'
        else:continue
        unavailable[tool]=dict(fields=pending.pop(tool),reason=reason)
    model=policy in ('model','planning_only')
    degraded=False
    truncated=False
    names=plan['labels']
    while pending or unavailable:
        before=len(items)
        start=time.monotonic()
        options=list(pending) or ['handoff']
        action=options[0]
        method='forced' if len(options)==1 else ('fallback' if degraded else 'fixed')
        meta={}
        needs=[f for fs in pending.values() for f in fs]
        if model and len(options)>1:
            try:
                idx,meta=rank(choose,{'task':'route','目标':plan['name'],'待获取':[names[f] for f in needs],
                    '证据':[e['kind'] for e in items],'学生依据':d['student'][:200],
                    '缺失工具':list(unavailable)},[TITLE[t]+'（'+('问诊原文' if t=='interview' else '原图选区')+'：'+'、'.join(names[f] for f in pending[t])+'）' for t in options])
                action=options[idx]
                method='model'
            except FAILURES:
                method='fallback'
                meta={'reason':'规划不可用，改为固定顺序'}
                model=False
                degraded=True
        if action=='handoff':
            fields=[]
            for tool,entry in unavailable.items():
                for f in entry['fields']:
                    add('人工',names[f],entry['reason'],field=f,missing=True,
                        roi=d.get('roi') if tool in IMAGE and blob else None)
                    alerts.append(names[f]+'：'+entry['reason']+'，转人工。')
                    fields.append(f)
            unavailable.clear()
        else:
            fields=pending.pop(action)
            if action in IMAGE:
                task=IMAGE[action]
                field=fields[0]
                try:
                    info=analyze(blob,d['roi'],only=task)
                    if info.get('warning'):raise ValueError('图像质量或模型未通过')
                    pred=info['models'][task][0]
                    add('舌图',names[field],pred['label'],roi=info.get('roi',d['roi']),score=pred['score'],
                        input_box=info.get('box'),input_hash=info.get('source'),
                        version=info['version'],digest=info['digests'][task],field=field)
                    if pred['score']<.8:alerts.append(names[field]+' 低分，请核对选区。')
                except FAILURES:
                    unavailable[action]=dict(fields=fields,reason='图像质量或模型未通过')
                    add('舌图','暂停','请人工复看',roi=d['roi'])
            else:
                found,log,truncated=interview(d['text'],fields,choose if model and policy=='model' else None)
                meta['extractions']=log
                if any(x['method']=='fallback' for x in log) or (degraded and policy=='model'):
                    meta['reason']='部分字段降级为词表抽取'
                    method='fallback'
                    degraded=True
                    model=False
                if truncated:alerts.append('超过 12 个分句，仅分析前 12 句，需人工通读。')
                for row in found:add(kind=names[row['field']],**row)
                for f in fields:
                    if not any(x['field']==f for x in found):
                        add('问诊',names[f],'未找到当前自述',field=f,missing=True)
        steps.append(dict(action=action,options=options,title=TITLE[action],method=method,
            required=fields,remaining=needs,meta=meta,evidence=[e['id'] for e in items[before:]],
            ms=round((time.monotonic()-start)*1000)))
    # Offer only source-linked follow-ups for fields that still need work.
    plan["incomplete"]=truncated
    initial=assess(plan,items,{})
    shortlist=list(dict.fromkeys(i['field'] for i in items if i.get('missing') or i.get('score',1)<.80))
    if not shortlist:shortlist=list(plan['fields'])
    suggestions={f:'先核对'+names[f] for f in shortlist}
    ordered=list(suggestions)
    method='forced' if len(ordered)==1 else ('fallback' if degraded else 'fixed')
    pick=0
    meta={}
    start=time.monotonic()
    if model and len(ordered)>1:
        try:
            pick,meta=rank(choose,{'目标':plan['name'],'学生依据':d['student'][:200],
                '已获得':[e['kind']+' '+e['value'][:16] for e in items[:12]],'提示':alerts[:6]},
                list(suggestions.values()))
            method='model'
        except FAILURES:
            method='fallback'
            meta={'reason':'补核排序失败，已按依赖顺序展示'}
    priority=ordered[pick]
    refs=[e['id'] for e in items if e.get('field')==priority]
    action='review_'+priority
    add('复查','首项补核',suggestions[priority],refs=refs)
    steps.append(dict(action=action,title='选择首项补核',method=method,
        options=['review_'+f for f in ordered],meta=meta,evidence=[items[-1]['id']],
        ms=round((time.monotonic()-start)*1000)))
    return dict(version='MZ-1.6.5',requested=policy,tools={**TITLE,**{'review_'+k:v for k,v in suggestions.items()}},plan=plan,steps=steps,
        items=items,result=initial['result'],initial=initial,alerts=alerts,truncated=truncated,
        origin=dict(name=d['name'],text=d['text'],student=d['student'],demo=d.get('demo',False),
                    roi=d.get('roi'),image=sha256(blob).hexdigest() if blob else None))
