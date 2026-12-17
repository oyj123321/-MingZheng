"""Advisory second read. No diagnoses, planner trace, keys, or teacher notes in the model request."""
import base64
import io
import re
import time
from hashlib import sha256
from PIL import Image
import assessment
import planner_client

def inspect(text,fields,candidates,choose=None,*,blob=None,sources=()):
    choose=choose or (lambda s,o:planner_client.choose(s,o,audit=True))
    rows=[]
    start=time.monotonic()
    calls=0
    def result(status):
        return dict(status=status,rows=rows,calls=calls,ms=round(1000*(time.monotonic()-start)))
    def check(field,values,location,**info):
        nonlocal calls
        state=dict(task='audit',字段=assessment.SPEC['labels'][field],候选=values,**info)
        labels=['无依据或无法判断']+list(assessment.TEXT[field][1:] if field in assessment.TEXT
                               else sum(assessment.SPEC['groups'][field].values(),[]))
        calls+=1
        i,meta=assessment.rank(choose,state,labels)
        val=labels[i] if i else None
        if not values and val:issue='可能遗漏'
        elif values and not val:issue='依据不足'
        elif val and set(values)!={val}:issue='取值分歧'
        else:issue=None
        rows.append(dict(field=field,original=values,suggested=val,issue=issue,source=location,meta=meta))
    try:
        clauses=list(re.finditer(r'[^，,。；;！!？?\n]+[？?]?',text))
        for field in fields:
            selected=[c for c in candidates if c.get('field')==field and not c.get('missing')]
            if field in assessment.TEXT:
                if len(clauses)>12 or any(len(m.group())>240 for m in clauses):return result('材料超限')
                for e in selected:
                    if not any(m.span()==(e.get('start'),e.get('end')) and m.group()==e.get('quote') for m in clauses):
                        return result('引用无效')
                for pos,m in enumerate(clauses):
                    vals=[e['value'] for e in selected if e['start']==m.start()]
                    source=dict(start=m.start(),end=m.end(),quote=m.group())
                    check(field,vals,source,核查原句=m.group(),上句=clauses[pos-1].group() if pos else '')
            else:
                src=next((e['locator'] for e in sources if e['field']==field and e['located']),None)
                if not src or not blob or sha256(blob).hexdigest()!=src['sha256']:return result('缺少可核图区')
                with Image.open(io.BytesIO(blob)) as im:
                    crop=im.crop(src['box'])
                    crop.thumbnail((448,448))
                    raw=io.BytesIO()
                    crop.save(raw,'PNG')
                check(field,[e['value'] for e in selected],src,目标=assessment.SPEC['labels'][field],
                      crop=base64.b64encode(raw.getvalue()).decode())
    except TimeoutError:return result('核查超时')
    except ValueError:return result('模型或选项无效')
    except assessment.FAILURES:return result('核查不可用')
    return result('已完成' if rows else '无可核资料')
