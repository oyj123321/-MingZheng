"""Locked mechanical checks on synthetic geometry. No teacher sign-offs or clinical scoring."""
import json
from pathlib import Path
import sys
from hashlib import sha256

import app
import assessment
import attribution18 as a

LOCK='cccf5be929d781f587f1465094df2372441a0ce63f48f84707c7b14156a7b427'

def fixtures():
    text=Path(__file__).with_name('c18_fixtures.json').read_text(encoding='utf8')
    if sha256(text.encode()).hexdigest()!=LOCK:raise ValueError('Fixture manifest changed')
    return json.loads(text)

def run():
    rows=fixtures()
    blob=app.demo_image()
    outcomes=[]
    arms=[]
    counts={'image':[0,0],'text':[0,0]}
    weights={}
    for r in rows:
        d=dict(name=r['id'],text=r['text'],roi=r['roi'],student='请回看依据。',demo=True)
        raw=assessment.execute(d,blob,'fixed',r['goal'])
        locators=a.sources(raw,blob,[])
        found=[]
        for f,wanted in r['wanted'].items():
            kind='image' if isinstance(wanted,list) else 'text'
            counts[kind][1]+=1
            matches=[item for item in locators if item['field']==f]
            item=matches[0] if len(matches)==1 else None
            ref=item['locator'] if item and item['located'] else None
            if kind=='image':
                box=[round(x*(400 if i%2==0 else 280)/1000) for i,x in enumerate(wanted)]
                ok=bool(ref and ref['box']==box and ref['roi']==wanted and item['weights'])
                if ok:weights[f]=item['weights']
            else:
                ok=bool(ref and ref['quote']==wanted and ref['start']==r['text'].index(wanted)
                        and ref['end']==r['text'].index(wanted)+len(wanted))
            found.append(dict(field=f,hit=ok,locator=ref))
            counts[kind][0]+=int(ok)
        # Fixed synthetic decisions isolate rule behavior from classifier performance.
        adopted={i['id']:r['values'][i['field']] for i in locators if i['located']}
        trial=a.simulate(raw['plan'],raw['items'],adopted,r['expected'])
        outcomes.append(dict(id=r['id'],sources=found,**trial))
        arms.extend(trial['arms'])
    return dict(engine=a.ENGINE,manifest=LOCK,ontology=raw['plan']['fingerprint'],weights=weights,
        geometry_sha256=sha256(blob).hexdigest(),locations=counts,summary=a.metrics(arms),cases=outcomes)

if __name__=='__main__':
    report=run()
    with Path(sys.argv[1]).open('x',encoding='utf8') as out:
        json.dump(report,out,ensure_ascii=False,indent=2)
        out.write('\n')
    print(report['locations'],report['summary'],flush=True)
    if len(report['weights'])!=2:raise RuntimeError('Missing required visual models')
