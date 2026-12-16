from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import json
import re

import app
import assessment
import teaching17 as t
import test_agent
import testset17


class TeachingTests(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    post=test_agent.EvidenceTests.post

    def get(self):
        return self.c.get('/api/teaching17').json

    def send(self,op,code=200,**kwargs):
        payload=dict(batch=t.DIGEST,author='TEST',reason='合成素材测试')
        payload.update(kwargs)
        r=self.c.post('/api/teaching17/'+op,headers={'X-MZ':'local'},json=payload)
        self.assertEqual(r.status_code,code,r.json.get('error'))
        return r.json

    def draft(self,goal='A06'):
        r=self.get()['rules'][goal]
        return dict(goal=goal,signature=r['signature'],revision=r['revision'],votes=['通过']*4,
                    priority='补核',status='通过',source='演示',location='1',excerpt='测试')

    def test_review_gate_and_lineage(self):
        d=self.draft()
        for changes in [dict(location=''),dict(priority='采纳'),dict(author=' '),
                        dict(votes=['退修']*4),dict(votes=['通过']*3),dict(excerpt='')]:
            self.send('review',400,**dict(d,**changes))
        self.send('label',409,revision=0)
        self.send('review',**dict(d,status='退修',votes=['退修']*4))
        self.send('review',409,**d)
        d=self.draft()
        r=self.send('review',**d)['rules']['A06']
        self.assertEqual(r['history'][0]['previous'],r['history'][1]['id'])
        self.assertEqual(r['status'],'通过')
        with patch.dict(assessment.SPEC,version='changed'):
            self.assertEqual(self.get()['rules']['A06']['status'],'需重审')
            self.send('label',409,revision=r['revision'])

    def test_snapshot_and_retirement(self):
        args=dict(mode='fixed',confirm='yes',rev=1,goal='A10',review=1)
        self.assertEqual(self.post('agent/3',**args).status_code,409)
        self.send('review',**self.draft('A10'))
        rid=self.post('agent/3',**args).json['id']
        path='trace/'+str(rid)
        for n in range(2):
            resp=self.post(path,sequence=n,who='T',decision='确认',eid='E00'+str(n+1)).json
        self.assertEqual(resp['state']['disposition'],'采纳')
        self.send('review',**dict(self.draft('A10'),status='撤回'))
        read=self.c.get('/api/'+path).json
        self.assertTrue(read['stale'] and read['retired'])
        self.assertEqual(read['plan']['review']['source'],'演示')
        self.assertEqual(self.post(path,sequence=2,who='T',decision='确认',eid='E001').status_code,409)
        self.assertEqual(self.post('agent/3',**args).status_code,409)

    def test_priority_changes_action(self):
        plan=assessment.compile_goal(assessment.SPEC,'A06')
        items=[dict(id=f,field=f) for f in plan['fields']]
        for action in ['补核','转交']:
            state=assessment.assess(dict(plan,review=dict(priority=action)),items,dict(E05='淡白',E15='热感'))
            self.assertTrue(state['conflict'])
            self.assertEqual(state['missing'],['E16'])
            self.assertEqual(state['disposition'],action)

    def populate(self):
        d=self.send('review',**self.draft())
        self.send('score',409)
        self.send('freeze',409,revision=1,labels_hash=d['labels_hash'])
        for row in d['cohort']:
            d=self.send('label',sample=row['id'],action='转交',conflict=False,revision=1,previous=0)
            self.assertIsNone(d['report'])
        return d

    def test_blind_and_freeze(self):
        with patch('teaching17.predict',side_effect=AssertionError):
            d=self.populate()
            update=dict(sample='B01',action='采纳',conflict=True,revision=1)
            self.send('label',409,previous=0,**update)
            later=self.send('label',previous=d['answers']['B01']['id'],**update)
            self.send('freeze',409,revision=1,labels_hash=d['labels_hash'])
            d=self.send('freeze',revision=1,labels_hash=later['labels_hash'])
            self.send('label',409,previous=1,**update)
            self.send('score',409,lock='other')
        token=d['packet']['hash']
        report=self.send('score',lock=token)['report']
        self.assertEqual(report['n'],30)
        self.assertEqual(report['conflicts'],1)
        self.assertEqual(report['controls'],29)
        self.assertEqual(report['hits']+report['misses'],1)
        self.assertEqual(report['transfers'],29)
        self.assertEqual(report['lock'],token)
        self.assertEqual(report,self.get()['report'])
        self.send('score',409,lock=token)

    def test_freeze_after_rule_change(self):
        d=self.populate()
        lock=self.send('freeze',revision=1,labels_hash=d['labels_hash'])['packet']
        self.send('review',**dict(self.draft(),status='撤回'))
        self.send('score',409,lock=lock['hash'])
        self.assertEqual(self.get()['packet'],lock)

    def test_measure(self):
        out=t.measure({'x':dict(action='采纳',conflict=False),'y':dict(action='补核',conflict=True)},
                      {'x':dict(action='转交',conflict=True),'y':dict(action='补核',conflict=False)})
        for k in ['unsafe','action_hits','false_positives','misses']:self.assertEqual(out[k],1)
        with self.assertRaises(ValueError):t.measure({'x':{}},{})

    def test_inputs_and_reproducibility(self):
        rows=t.cohort()
        self.assertEqual(len(set(r['id'] for r in rows)),30)
        self.assertEqual(len(set(tuple(r['values'].values()) for r in rows)),30)
        for r in rows:self.assertEqual(set(r),{'id','text','values'})
        plan=dict(assessment.compile_goal(assessment.SPEC,'A06'),review={'priority':'补核'})
        self.assertEqual(sum(x['conflict'] for x in t.predict(plan,rows).values()),20)
        cases=testset17.load('t17_inputs.json',testset17.INPUTS)
        keys=testset17.load('t17_keys.json',testset17.KEYS)
        original=json.loads(Path(__file__).with_name('acceptance165.results.json').read_text('utf8'))
        texts=[x['text'] for x in original['T4']['fixed']['rows']+cases+rows]
        self.assertEqual(len(set(re.sub(r'\W','',s) for s in texts)),70)
        results=json.loads(Path(__file__).with_name('t17_results.json').read_text('utf8'))
        self.assertEqual(len(cases),24)
        self.assertEqual(results['inputs'],testset17.INPUTS)
        self.assertEqual(results['keys'],testset17.KEYS)
        for mode in ['fixed','model']:
            self.assertEqual(testset17.grade(results['rows'][mode],keys),results['totals'][mode])
        for key,row in testset17.predict(cases,None).items():
            self.assertEqual(row['actual'],results['rows']['fixed'][key]['actual'])
