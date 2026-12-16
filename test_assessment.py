import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import Mock,patch

import assessment as a
import test_agent


class Routing(TestCase):
    def test_dependencies(self):
        spec=deepcopy(a.SPEC)
        spec['checks'][5][1].append(6)
        self.assertEqual(list(a.compile_goal(spec,'A06')['routes']),['body','interview','coat'])
        self.assertEqual(list(a.compile_goal(spec,'A09')['routes']),['body','coat'])
        with self.assertRaises(ValueError):a.compile_goal(spec,'A01')
        spec['providers']['E05']='coat'
        with self.assertRaises(ValueError):a.compile_goal(spec,'A06')

    def test_unavailable_and_bad_choice(self):
        analyze=Mock()
        r=a.execute(dict(test_agent.fixture(),text='我怕冷。'),None,'model',
                    choose=lambda *_:(True,{}),available=['interview'],analyze=analyze)
        analyze.assert_not_called()
        self.assertEqual([s['action'] for s in r['steps'][:2]],['interview','handoff'])
        self.assertEqual(r['steps'][0]['method'],'fallback')
        self.assertTrue(all('body' not in s['options'] for s in r['steps']))
        self.assertEqual(r['items'][0]['value'],'冷感')
        self.assertEqual(r['initial']['values'],{})

    def test_spans_and_incomplete(self):
        text='📖 我怕冷，喜欢喝热水。'+'好。'*11
        d=dict(test_agent.fixture(),text=text)
        r=a.execute(d,None,'fixed','A10')
        values={}
        for i in r['items']:
            if i.get('field'):
                self.assertEqual(text[i['start']:i['end']],i['quote'])
                values[i['id']]=i['value']
        self.assertEqual(len(values),2)
        self.assertEqual(a.assess(r['plan'],r['items'],values)['result'],'材料超限 · 转教师')

    def test_no_majority_vote(self):
        d=dict(test_agent.fixture(),text='怕冷，怕冷，怕热，喜欢喝热水。')
        r=a.execute(d,None,'fixed','A10')
        v={i['id']:i['value'] for i in r['items'] if i.get('field')}
        self.assertEqual(a.assess(r['plan'],r['items'],v)['missing'],['E15'])
        v['E003']='排除'
        self.assertEqual(a.assess(r['plan'],r['items'],v)['result'],'同组 · 甲')


class Review(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    post=test_agent.EvidenceTests.post

    def start(self,cid,goal='A10'):
        resp=self.post('agent/'+str(cid),goal=goal,mode='fixed',rev=1,confirm='yes')
        self.assertEqual(resp.status_code,200)
        return 'trace/'+str(resp.json['id'])

    def test_recompute_and_replay(self):
        js=self.c.get('/api/ontology.js').get_data(as_text=True)
        self.assertEqual(json.loads(js.split('=',1)[1][:-1]),a.SPEC)
        self.assertEqual(self.post('agent/3',goal='A01',mode='fixed',rev=1,confirm='yes').status_code,400)
        path=self.start(3)
        one=dict(sequence=0,eid='E001',who='T',decision='确认')
        self.assertEqual(self.post(path,**one).json['state']['missing'],['E16'])
        self.assertEqual(self.post(path,**one).status_code,409)
        self.assertEqual(self.post(path,**dict(one,sequence=1,eid='E002')).json['result'],'同组 · 甲')
        edit=dict(one,sequence=2,decision='纠正',value='热感',note='虚构对照')
        self.assertEqual(self.post(path,**dict(edit,value='红')).status_code,400)
        with patch.object(a,'SPEC',{}),patch.object(a,'execute',side_effect=AssertionError):
            self.assertEqual(self.post(path,**edit).json['result'],'分组冲突 · 转教师')
            read=self.c.get('/api/'+path).json
            self.assertEqual(read['items'][0]['value'],'冷感')
            self.assertEqual(read['notes'][-1]['before_state']['result'],'同组 · 甲')
            self.assertEqual(read['effective']['E001'],'热感')
        self.assertEqual(self.post(path,**dict(edit,sequence=3,decision='存疑')).json['state']['missing'],['E15'])
        self.post('case/3/edit',text='新版本',rev=1)
        self.assertEqual(self.post(path,**dict(edit,sequence=4)).status_code,409)

    def test_source_required(self):
        path=self.start(2)
        rec=dict(sequence=0,eid='E001',who='T',decision='补录',value='冷感',note='虚构测试')
        self.assertEqual(self.post(path,**rec,quote='不存在').status_code,400)
        self.assertEqual(self.post(self.start(2,'A09'),**dict(rec,value='红')).status_code,400)
        with patch('assessment.lexical',return_value=None):
            path=self.start(3)
        row=self.post(path,**rec,quote='怕冷').json
        self.assertEqual(row['notes'][0]['source_start'],2)
        self.assertEqual(row['state']['values'],{'E15':'冷感'})
