"""Serve a numeric allowlist only, never open research files from an HTTP parameter."""
import json
import os
import math
from pathlib import Path
from flask import jsonify
from dataset_check import ATTRS

def summary(doc):
    if (doc['version']!='2.1.3.2' or doc['source']!='DX10' or doc['verified'] is not True
            or type(doc['archive_verified'])!=bool):raise ValueError('invalid release')
    scores={}
    for split,total,test in [('strict',5075,891),('official',5109,895)]:
        scores[split]={}
        for part,num in [('test',test),('oof',total-test)]:
            out={}
            for k in (*ATTRS,'macro'):
                q=doc['scores'][split][part][k]
                metrics=('auc','ap','ba') if k=='macro' else ('auc','ap','ba','sensitivity','specificity')
                if any(type(q[m]) not in (int,float) or not 0<=q[m]<=1 for m in metrics):
                    raise ValueError('invalid score')
                out[k]={m:q[m] for m in metrics}
                if k!='macro':
                    if type(q['n'])!=int or q['n']!=num or type(q['positive'])!=int or not 0<q['positive']<num:
                        raise ValueError('invalid counts')
                    out[k].update(n=num,positive=q['positive'])
            for m in ('auc','ap','ba'):
                if not math.isclose(sum(out[k][m] for k in ATTRS)/len(ATTRS),out['macro'][m],abs_tol=1e-10):
                    raise ValueError('macro mismatch')
            scores[split][part]=out
    return dict(ready=True,archive_verified=doc['archive_verified'],scores=scores)

def install(app):
    @app.get('/api/dx213')
    def dx213():
        path=app.config.get('DX_REPORT') or os.getenv('MZ_DX_REPORT')
        if not path:return jsonify(ready=False)
        try:return jsonify(summary(json.loads(Path(path).read_text(encoding='utf8'))))
        except (OSError,ValueError,KeyError,TypeError,OverflowError):
            return jsonify(ready=False),503
