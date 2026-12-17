import json
import unittest
from pathlib import Path
from copy import deepcopy
from clean214 import parse, project, partition
from dual_report import summary
from audit215 import blind, MODEL
from PIL import Image
import io


class Cleaning(unittest.TestCase):
    def test_geometry(self):
        self.assertEqual(len(parse('11 .5 .5 1 1\n11 .5 .5 1 1\n')),1)
        for text in ('', '10 0 nan 1 1','20 .5 .5 .3 .3','7 .1 .5 .4 .7','9 .1 .1 -1 0'):
            with self.assertRaises(ValueError):
                parse(text)

    def test_multilabel(self):
        self.assertIsNone(project({1,7})['FurYellow'])
        self.assertIsNone(project({9,10})['FurYellow'])
        self.assertIsNone(project({10,11})['FurYellow'])
        self.assertEqual(project({7,8,10}),dict(Crack=1,Toothmark=1,FurYellow=1))
        self.assertEqual(project({9,11})['FurYellow'],0)

    def test_exclude_every_copy(self):
        def row(k,s,tag):
            return dict(sha=k,split=s,boxes=[(tag,)],unknown=0,reasons=[])
        rows=[row('a','train',7),row('a','test',8),row('b','test',7),row('c','test',8)]
        clean,bad,c=partition(rows,{'b'})
        self.assertEqual([r['sha'] for r in clean],['c'])
        self.assertEqual(len(bad),3)
        self.assertEqual((c['cross_split'],c['conflicting_groups'],c['cross_db']),(1,1,1))

    def test_review_has_no_answer(self):
        def choose(state,options,audit):
            self.assertTrue(audit)
            self.assertEqual(set(state),{'task','字段','crop'})
            return 2,dict(model=MODEL,tokens=123)
        b=io.BytesIO()
        Image.new('RGB',(64,64)).save(b,format='PNG')
        self.assertEqual(blind(b.getvalue(),choose)['vote'],2)


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(__file__).with_name('dual215.results.json').read_text())

    def test_counts_and_privacy(self):
        x=deepcopy(self.data)
        x['tmc']['private']='path'
        x['dx']['scores']['guided']['private']='path'
        self.assertNotIn('private',json.dumps(summary(x)))
        for section,key,value in [('count','agree',0),('delta','high',float('nan')),('count','roi',True)]:
            d=deepcopy(x)
            d['tmc'][section][key]=value
            with self.assertRaises(ValueError):
                summary(d)

    def test_bad_pair(self):
        d=deepcopy(self.data)
        d['dx']['scores']['guided']['n']-=1
        with self.assertRaises(ValueError):
            summary(d)

    def test_web(self):
        import app
        resp=app.app.test_client().get('/api/dual215')
        self.assertEqual(resp.status_code,200)
        self.assertEqual(resp.json,summary(self.data))


class Scoring(unittest.TestCase):
    def test_replay(self):
        from compare215 import route
        self.assertEqual(route(None,0),(None,'missing'))
        self.assertEqual(route({},2),(None,'abstain'))
        self.assertEqual(route({'coat02':.8},1),(1,'agree'))
        self.assertEqual(route({'coat02':.8,'resnet':.2},0),(0,'verify'))

    def test_ranking(self):
        from compare215 import metric
        self.assertEqual(metric([(1,.1),(0,.1)],'dx10')['auc'],.5)
        self.assertEqual(metric([(1,.2),(0,-.4)],'dx10')['ba'],1)
        self.assertIsNone(metric([(1,.8)],'coat02')['auc'])
        self.assertIsNone(metric([(1,1),(0,0)],'teacher')['auc'])
        with self.assertRaises(ValueError):
            metric([(1,float('inf'))],'dx10')

    def test_pairing_and_abstention(self):
        from compare215 import summarize
        rows=[dict(sha=k,ref=dict(FurYellow=1,Crack=0,Toothmark=1)) for k in 'abc']
        s=dict(dx10=.3,coat02=.8,resnet=.1,Crack=.1,Toothmark=.1)
        pred={k:dict(box=[0,0,3,3],mask='a',scores=s,raw=s) for k in 'abc'}
        teacher={k:dict(vote=i) for i,k in enumerate('abc')}
        d,trace=summarize(rows,pred,teacher)
        self.assertEqual(d['count']['abstain'],1)
        self.assertEqual(d['scores']['majority']['n'],2)
        self.assertEqual(d['delta']['worse'],1)
        self.assertIn('resnet',trace['a']['tools'])
        self.assertNotIn('resnet',trace['b']['tools'])
        with self.assertRaises(ValueError):
            summarize(rows,pred,{})
