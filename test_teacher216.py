import json
import unittest
from pathlib import Path
from screen216 import measure, evaluate, select, MODELS


class Teachers(unittest.TestCase):
    def test_abstention(self):
        m = measure([0,0,1,1],[0,1,2,1])
        self.assertEqual((m['balanced'],m['coverage'],m['a1']),(.5,.75,1))
        for bad in ([False,1],[0,3],[0]):
            with self.assertRaises(ValueError):
                measure([0,1],bad)

    def test_selection(self):
        val = dict(qwen=dict(coverage=.89,balanced=.95),sz=dict(coverage=1,balanced=.69))
        self.assertEqual(select(val),'none')
        val['sz']['balanced']=.70
        self.assertEqual(select(val),'sz')
        val['qwen']['coverage']=.90
        self.assertEqual(select(val),'qwen')

    def test_same_pixels_and_routing(self):
        rows=[dict(sha=i,ref=dict(FurYellow=i)) for i in (0,1,None)]
        models={k:{i:dict(pixels='ab'*32,vote=1) for i in (0,1,None)} for k in MODELS}
        small={i:dict(scores=dict(coat02=.1,resnet=.8)) for i in (0,1)}
        result,trace=evaluate(rows,models,small)
        self.assertEqual(result['n'],2)
        self.assertEqual(trace[0]['sz'],'broken')
        self.assertEqual(trace[1]['sz'],'fixed')
        models['sz'][1]['pixels']='11'*32
        with self.assertRaises(ValueError):
            evaluate(rows,models)
        del models['sz'][1]
        with self.assertRaises(ValueError):
            evaluate(rows,models)

    def test_published_counts(self):
        data=json.loads((Path(__file__).parent/'static/teachers216.json').read_text())
        self.assertEqual(data['selected'],select(data['val']['metrics']))
        for name,n in [('val',390),('tmc',491),('dx',891)]:
            d=data[name]
            self.assertEqual(n,d['n'])
            self.assertEqual(sum(d['pairs'].values()),n)
            for k in MODELS:
                m=d['metrics'][k]
                self.assertEqual(sum(m[key] for key in ('tp','tn','fp','fn','a0','a1')),n)
                self.assertAlmostEqual(m['coverage'],1-(m['a0']+m['a1'])/n)
                if d['replay']:
                    r=d['replay'][k]
                    self.assertEqual(r['fixed']+r['broken'],r['changed'])
                    self.assertLessEqual(r['changed'],r['used'])
