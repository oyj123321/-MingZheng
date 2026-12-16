"""Topic probes. Reference remapping is local and exploratory."""
import argparse,json,re
from pathlib import Path
import interview,spans,research,models
from benchmark import sha,save,ROOT

DIGEST='437c230f8073a8607b21ee4cca4dcabe00bce48a187d787f9077dd1cfb7846a9'
# Fixed before inference. Select single-topic literal symptom fragments only.
PATTERNS={
    '口渴':'口干|口燥|口渴|作渴|咽干思饮',
    '寒热感受':'畏寒|恶寒|怕冷|发热|壮热|高热|寒热|体冷|肢俱冷|手心热|手足凉|身有微热|掌心灼热',
    '出汗':'汗出|出汗|自汗|盗汗|无汗|汗流',
    '睡眠':'失眠|嗜睡|难眠|不能眠|入睡|寐少|少寐|不安卧',
    '食欲':'不欲食|纳呆|纳差|少纳|食减|食少|食欲不振|饮食日少|纳食久呆',
    '精神':'疲乏|神疲|疲瘁|精神怠倦|乏力|气短'
}
SYNTHETIC=[
    ['爱喝热茶','我一般点冰水','喜欢喝凉水','喝水要加冰才行','饮料想要常温的'],
    ['口渴','总觉得嘴巴干','没有口干','嗓子干得想找水','近来一直觉得渴'],
    ['畏寒','别人穿短袖我还得披外套','一吹风就觉得冷','以前特别怕热','手脚冰凉'],
    ['盗汗','稍微走动就汗流浃背','满背都是汗','出汗比过去多','醒来枕巾全被汗浸湿'],
    ['难以入睡','夜里翻来覆去睡不着','总在凌晨四点醒','这两天不再失眠','夜里多梦'],
    ['食欲下降','看见饭菜也不想吃','最近胃口差','吃什么都没胃口','午饭勉强吃了几口就不想吃'],
    ['白天总是疲倦','上楼就觉得没力气','整天提不起精神','今天没有乏力','休息后仍然很累'],
    ['今天星期二','下周到图书馆','刚换了新手机','课程安排有变化','窗边放着一盆花']
]

def select(path):
    if sha(path)!=DIGEST:raise ValueError('MTCMB TCMeEE SHA-256 mismatch')
    items=[]
    stats=dict(records=0,invalid=0,selected_records=0,ambiguous=0)
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        rec=json.loads(line)
        stats['records']+=1
        try:symptoms=json.loads(rec['answer'])['Symptoms']
        except (ValueError,KeyError,TypeError):
            stats['invalid']+=1
            continue
        start=len(items)
        for s in dict.fromkeys(re.split('[;；，、,]',symptoms)):
            s=s.strip()
            if not s or s not in rec['Medical_case']:continue
            labels=[k for k,pat in PATTERNS.items() if re.search(pat,s)]
            if len(labels)>1:stats['ambiguous']+=1
            if len(labels)==1:items.append((s,labels[0]))
        stats['selected_records']+=len(items)>start
    return items,stats

def run(path,out):
    if path:
        samples,stats=select(path)
        key='text'
        meta=dict(source='MTCMB · TCMeEE · Zenodo 20465629 · CC BY 4.0',
                  reference='https://doi.org/10.5281/zenodo.20465629',sha256=DIGEST,
                  split='derived topic subset')
    else:
        samples=[(s,k) for k,lines in zip(interview.TOPICS,SYNTHETIC) for s in lines]
        key='synthetic'
        stats={}
        meta=dict(source='明证 · 自编虚构短句 01',reference='',sha256=sha(Path(__file__)),split='synthetic')
    if not samples:raise ValueError('empty sample')
    preds=interview.classify([s for s,_ in samples])
    rows=[]
    for i,((s,gold),pred) in enumerate(zip(samples,preds),1):
        cats={m['category'] for m in spans.extract(s)}
        rows.append(dict(id=i,gold=gold,pred=pred,rule=next(iter(cats)) if len(cats)==1 else '未定'))
    summary={mode:research.matrix(interview.TOPICS,[(r['gold'],r[mode]) for r in rows]) for mode in ('pred','rule')}
    summary.update(stats,unique=len(set(s for s,_ in samples)))
    print(key,len(rows),stats,[(k,summary[k]['accuracy'],summary[k]['macro']) for k in ('pred','rule')],flush=True)
    save(out,key,dict(**meta,model=interview.VERSION+' / '+spans.VERSION,
         weights=models.FILES['qwen/model.safetensors'],summary=summary,rows=rows),
         ['topics','research','interview','spans'],['transformers','torch'])

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--public',type=Path)
    cli.add_argument('--out',type=Path,default=ROOT/'instance'/'research')
    args=cli.parse_args()
    if args.public:run(args.public,args.out)
    run(None,args.out)
