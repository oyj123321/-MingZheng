"""Split conformal evaluation of color classes; no patient data or default scores."""
import argparse
import csv
import json
import math
from vision import TASKS

def evaluate(rows, task, target=0.9):
    if not 0<target<1: raise ValueError('Target must be in (0,1)')
    labels=TASKS[task][1]
    seen=set()
    scores=[]
    test=[]
    for i,row in enumerate(rows,2):
        key=row['group_id'].strip()
        if not key or key in seen:raise ValueError(f'Line {i}: group must be unique across splits')
        seen.add(key)
        gold=row['gold'].strip()
        if gold not in labels:raise ValueError(f'Line {i}: unknown class')
        probs={lab:float(row[lab]) for lab in labels}
        if not all(0<=p<=1 for p in probs.values()) or abs(sum(probs.values())-1)>0.0001:
            raise ValueError(f'Line {i}: invalid probabilities')
        if row['split']=='cal':scores.append(1-probs[gold])
        elif row['split']=='test':test.append((gold,probs))
        else:raise ValueError(f'Line {i}: split must be cal or test')
    if not test or not scores:raise ValueError('Both independent splits are required')
    rank=math.ceil((len(scores)+1)*target)
    threshold=sorted(scores)[rank-1] if rank<=len(scores) else 1.0
    sets=[{k for k,v in p.items() if 1-v<=threshold} for _,p in test]
    hits=sum(gold in s for (gold,_),s in zip(test,sets))
    return dict(task=task,target=target,cal_n=len(scores),test_n=len(test),rank=rank,
                threshold=threshold,small_calibration=rank>len(scores),
                hits=hits,observed_coverage=hits/len(test),mean_size=sum(map(len,sets))/len(test),
                empty=sum(not s for s in sets),all_labels=sum(len(s)==len(labels) for s in sets))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('task',choices=TASKS)
    cli.add_argument('csv_file')
    cli.add_argument('--target',type=float,default=.9)
    args=cli.parse_args()
    with open(args.csv_file,encoding='utf-8-sig',newline='') as file:
        print(json.dumps(evaluate(csv.DictReader(file),args.task,args.target),indent=2))
