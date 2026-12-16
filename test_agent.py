import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import case_agent as agent


def fixture():
    return dict(name='示例',student='声称「怕冷」和「未出现的句子」',
                text='去年怕冷。今天没有发热，口渴。',quote='',q='',t='',roi=None)


class DecisionTests(unittest.TestCase):
    def test_planner_options(self):
        def last(state,opts):
            return len(opts)-1,{'model':'mock'}
        r=agent.execute(fixture(),None,'model',last)
        self.assertEqual(r['steps'][0]['action'],'image')
        self.assertEqual(r['steps'][-1]['action'],'ask_compare')
        self.assertTrue(any(i['kind']=='引文待核' for i in r['items']))
        self.assertTrue(any(i.get('flags')==['既往'] for i in r['items']))
        self.assertEqual(len(r['steps']),len(set(x['action'] for x in r['steps'])))
        for e in r['items']:
            if 'start' in e:self.assertEqual(r['origin']['text'][e['start']:e['end']],e['value'])
        self.assertEqual(agent.execute(fixture(),None,'fixed')['steps'][-1]['action'],'ask_text')

    def test_bad_plan(self):
        for invalid in (-1,True,42):
            r=agent.execute(fixture(),None,'model',lambda *_:(invalid,{}))
            self.assertEqual(r['steps'][0]['method'],'fallback')
            self.assertIn('trace',[s['action'] for s in r['steps']])

    def test_quality(self):
        d=dict(fixture(),roi=[0,0,1000,1000])
        with patch('vision.analyze',return_value={'warning':'模拟过暗'}):
            r=agent.execute(d,b'image','fixed')
        self.assertIn('模拟过暗',r['alerts'])
        self.assertFalse(any('score' in e for e in r['items']))

    def test_no_unneeded_request(self):
        d=dict(fixture(),text='怕冷',student='核对',t='寒',q='寒',roi=[0,0,1000,1000])
        tasks=['tongue_color','tongue_coat_color']
        output=dict(version='demo',models={k:[dict(label='demo',score=.9)] for k in tasks},
                    digests=dict.fromkeys(tasks,'x'))
        with patch('vision.analyze',return_value=output):
            r=agent.execute(d,b'image','fixed')
        self.assertEqual(r['alerts'],[])
        self.assertEqual(r['steps'][-1]['action'],'trace')


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=app.app.config['DB']
        self.addCleanup(app.app.config.update,DB=old)
        app.app.config['DB']=str(Path(tmp.name)/'demo.sqlite')
        app.init()
        self.c=app.app.test_client()

    def post(self,url,**kwargs):
        return self.c.post('/api/'+url,headers={'X-MZ':'local'},data=kwargs)

    def test_run_notes_and_stale(self):
        self.assertEqual(self.post('agent/1',mode='model',rev=1).status_code,400)
        self.assertEqual(self.post('agent/1',mode='bad',confirm='yes',rev=1).status_code,400)
        self.assertEqual(self.post('agent/1',mode='fixed',confirm='yes',rev=2).status_code,409)
        run=self.post('agent/1',mode='fixed',confirm='yes',rev=1).json
        path='trace/'+str(run['id'])
        self.assertEqual(self.post(path,eid='no',who='T',decision='确认').status_code,400)
        note=dict(eid='E001',who='T',decision='纠正',note='复看')
        self.assertEqual(len(self.post(path,**note).json['notes']),1)
        self.assertEqual(len(self.post(path,**note).json['notes']),2)
        self.assertEqual(self.post('case/1/edit',text='改版',rev=1).status_code,200)
        self.assertTrue(self.c.get('/api/'+path).json['stale'])
        self.assertEqual(self.post(path,**note).status_code,409)
        self.assertEqual(len(self.c.get('/api/agent/1').json['runs']),1)

    def test_revision_during_run(self):
        def update(*args):
            with app.db() as con:con.execute('UPDATE cases SET rev=rev+1 WHERE id=1')
            return {}
        with patch('case_agent.execute',side_effect=update):
            self.assertEqual(self.post('agent/1',mode='fixed',confirm='yes',rev=1).status_code,409)
        self.assertEqual(self.c.get('/api/agent/1').json['runs'],[])
