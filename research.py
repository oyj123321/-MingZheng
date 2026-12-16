"""Evaluation methods shared by offline benchmarks and live teaching trials."""
import json
from pathlib import Path
from collections import Counter,defaultdict
from flask import jsonify
import vision

def matrix(labels,pairs):
    """Rows = reference. Abstentions reduce recall. No invented support."""
    pairs=list(pairs)
    cols=list(labels)+(['未定'] if any(p=='未定' for _,p in pairs) else [])
    cells=[[0]*len(cols) for _ in labels]
    for g,p in pairs:
        cells[labels.index(g)][cols.index(p)]+=1
    metrics=[]
    for i,label in enumerate(labels):
        tp=cells[i][i]
        n=sum(cells[i])
        k=sum(r[i] for r in cells)
        metrics.append(dict(label=label,support=n,predicted=k,
            precision=tp/k if k else None,recall=tp/n if n else None,
            f1=2*tp/(n+k) if n+k else None))
    scores=[m['f1'] for m in metrics if m['support']]
    correct=sum(row[i] for i,row in enumerate(cells))
    return dict(labels=labels,columns=cols,cells=cells,metrics=metrics,n=len(pairs),correct=correct,
                accuracy=correct/len(pairs) if pairs else None,macro=sum(scores)/len(scores) if scores else None)

def agreement(pairs):
    pairs=list(pairs)
    n=len(pairs)
    a=Counter(x for x,_ in pairs)
    b=Counter(y for _,y in pairs)
    same=sum(x==y for x,y in pairs)
    expected=sum(a[k]*b[k] for k in a)
    return dict(n=n,same=same,rate=same/n if n else None,
                kappa=(same*n-expected)/(n*n-expected) if n*n!=expected else None)

def live(con):
    groups=defaultdict(list)
    for v in con.execute('SELECT sid,teacher,color,coat FROM votes ORDER BY sid,rowid'):
        groups[v['sid']].append((v['teacher'],v['color'],v['coat']))
    pairs=defaultdict(list)
    for votes in groups.values():
        if len(votes)<2:continue
        first,second=sorted(votes[:2])
        pairs[(first[0],second[0])].append((first,second))
    stats=[]
    for i,pair in enumerate(sorted(pairs),1):
        recs=pairs[pair]
        stats.append(dict(pair=i,n=len(recs),tasks=[agreement((a[j],b[j]) for a,b in recs
                           if '?' not in (a[j],b[j])) for j in (1,2)]))
    results={k:[] for k in vision.TASKS}
    import blind
    active=vision.digests()
    total=0
    for row in con.execute("SELECT id,prediction FROM samples WHERE split='test'"):
        total+=1
        result=blind.current_prediction(row['prediction'],active)
        if not result:continue
        labels=blind.gold([v[1:] for v in groups[row['id']]])
        if labels:
            pred=result['models']
            for k in results:results[k].append((labels[k],pred[k][0]['label']))
    return dict(pairs=stats,total=total,results={k:matrix(vision.TASKS[k][1],v) for k,v in results.items()})

def install(app,db):
    @app.get('/api/research')
    def research():
        folder=Path(app.config['DB']).parent/'research'
        runs={}
        errors=[]
        for name in ('segmentation','text','synthetic','stability','coating','crack'):
            p=folder/(name+'.json')
            if not p.is_file():continue
            try:
                run=json.loads(p.read_text(encoding='utf8'))
                if run.get('schema')!=1 or 'summary' not in run:raise ValueError
                runs[name]=run
            except (ValueError,OSError,AttributeError):
                errors.append(name)
        return jsonify(runs=runs,errors=errors,live=live(db()))
