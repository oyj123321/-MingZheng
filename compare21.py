"""Generate an offline, per-case audit outside the teaching web root."""
import argparse
from collections import Counter
from html import escape
from pathlib import Path
import experiment21 as e

def compare(folder,reference=None):
    fp=e.load(folder/'manifest.json')
    rows=e.load(folder/'materials.json')
    progress=e.load(folder/'progress.json')
    if fp['cohort']!=e.batch(rows) or progress['run']!=e.digest(fp) or not progress['complete']:
        raise ValueError('need matching complete run')
    scores=e.evaluate(folder,e.load(reference)) if reference else None
    details=[]
    diffs=[]
    problems=Counter()
    results=[]
    for i,r in enumerate(rows):
        methods={}
        for m in fp['methods']:
            a=e.load(folder/f'{i:04d}-{m}.json')
            if (a['case']!=e.digest(r) or a['run']!=progress['run'] or a['method']!=m
                    or a['input']!=e.digest(e.visible(r)) or a['id']!=r['id']):
                raise ValueError('different evidence or method')
            left=list(k for k in e.ACTIONS if k in r['returns'])
            history={}
            for s in a['steps']:
                key=s['selected']
                if (s['allowed']!=left or key not in left or s['output']!=r['returns'][key]
                    or s['owner']!=r['goal'] or s['resume']!=s['owner']
                    or s['request']['初始材料']!=e.visible(r) or s['request']['已调取']!=history):
                    raise ValueError('invalid evidence chain')
                left.remove(key)
                history[key]=s['output']
                if s['method']=='fallback':problems[s['meta']['failure']]+=1
            if (left!=a['unselected'] or len(history)!=min(len(r['returns']),fp['budget'])
                or a['first']!=next(iter(history),a['disposition'])):raise ValueError('broken budget')
            methods[m]=a
            results.append(a)
        if 'fixed' in methods and 'model' in methods:
            if methods['fixed']['first']!=methods['model']['first']:diffs.append(r['id'])
        actions={**e.ACTIONS,**e.STOP}
        line=''.join('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in (
            m,actions[q['first']],'、'.join(q['flags']) or '无',q['stop'],q['ms']))+'</tr>'
            for m,q in methods.items())
        details.append('<details><summary>'+escape(r['id'])+(' · 首步不同' if r['id'] in diffs else '')+
                       '</summary><p>'+escape(r['text'])+'</p><p>学生　'+escape(r['student'])+
                       '</p><table><tr><th>方法</th><th>首步</th><th>待核线索</th><th>停止原因</th><th>毫秒</th></tr>'+
                       line+'</table><details><summary>展开调用记录</summary><pre>'+
                       escape(e.json.dumps(methods,ensure_ascii=False,indent=2))+'</pre></details></details>')
    if e.summarize(results,fp['methods'])!=progress['methods']:raise ValueError('summary mismatch')
    title='配对计分' if scores else '执行核对 · 未载入参考'
    page=('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>明证 · 离线实验</title><style>body{font:16px/1.7 sans-serif;color:#133e38;background:#f1f5ef;max-width:1100px;margin:auto;padding:3%}
details{background:white;padding:14px;margin-bottom:9px;border-radius:8px;overflow:auto}summary{font-weight:bold;cursor:pointer}
td,th{padding:7px;text-align:left;border-bottom:1px solid #d0ddd4}pre{white-space:pre-wrap;overflow-wrap:anywhere}table{width:100%}</style>'''
          +'<h1>明证　/　'+title+'</h1><p>仅限虚构教学材料。首步不同不代表有优劣。回放时间包含加载等待。</p>'
          +'<pre>'+escape(e.json.dumps(dict(run=progress,disagree=diffs,failures=problems,scores=scores),
                                           ensure_ascii=False,indent=2))+'</pre>'+''.join(details)+'</html>')
    return page,diffs

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--reference',type=Path)
    args=p.parse_args()
    page,diffs=compare(args.folder,args.reference)
    file=args.folder/('comparison-'+e.digest(page)[:12]+'.html')
    file.write_text(page,encoding='utf8')
    print(file,'different first choices',diffs)
