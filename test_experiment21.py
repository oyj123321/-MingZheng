from copy import deepcopy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import experiment21 as ex
import review21 as rev
import compare21
import suite21

def fake(state,options):
    assert 'returns' not in str(state) and 'stratum' not in str(state)
    return len(options)-1,dict(model='test')

class Lab(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.folder=self.root/'run'
        self.rows=ex.cohort()
    def run_pairs(self,**kw):
        return ex.generate(self.folder,self.rows,['fixed','model'],choose=fake,**kw)
    def test_matching_and_resume(self):
        first=self.run_pairs(limit=3)
        self.assertFalse(first['complete'])
        before=(self.folder/'0000-model.json').read_bytes()
        with self.assertRaises(ValueError):
            ex.generate(self.folder,self.rows,['fixed'],resume=True)
        report=self.run_pairs(resume=True)
        self.assertEqual(before,(self.folder/'0000-model.json').read_bytes())
        self.assertTrue(report['complete'])
        self.assertEqual(report['methods']['model']['calls'],10)
        self.assertEqual(report['methods']['model']['forced'],6)
        self.assertEqual(report['methods']['fixed']['calls'],0)
        row=ex.load(self.folder/'0001-model.json')
        self.assertEqual(row['first'],'ask')
        self.assertEqual(row['steps'][0]['request']['已调取'],{})
        self.assertEqual(row['steps'][0]['resume'],row['steps'][0]['owner'])
        with self.assertRaises(ValueError):
            ex.generate(self.folder,list(reversed(self.rows)),['fixed','model'],resume=True,choose=fake)
        (self.folder/'0001-model.json').write_text('{"data":1,"sha256":""}')
        with self.assertRaises(ValueError):self.run_pairs(resume=True)
    def test_model_failure(self):
        r=ex.run_one(self.rows[0],'model',lambda *a:(999,{}))
        self.assertEqual(r['steps'][0]['method'],'fallback')
        self.assertEqual(r['first'],'read')
        self.assertEqual(len(r['steps']),2)
        self.assertEqual(ex.run_one(self.rows[4],'fixed')['unselected'],['source'])
    def test_offline_audit(self):
        self.run_pairs()
        html,diffs=compare21.compare(self.folder)
        self.assertEqual(len(diffs),8)
        self.assertIn('未载入参考',html)
        path=self.folder/'0000-model.json'
        record=ex.load(path)
        record['steps'][0]['resume']='A09'
        ex.save(path,record)
        with self.assertRaises(ValueError):compare21.compare(self.folder)
    def test_prepare(self):
        suite21.prepare(self.folder,self.rows)
        q=ex.load(self.folder/'questions.json')
        self.assertNotIn('stratum',str(q))
        self.assertNotIn('returns',str(q))
        self.assertEqual(len(ex.load(self.folder/'slots.json')['slots']),60)
    def test_suite_resume(self):
        def call(args):
            Path(args[-1]).write_text('[]')
            return type('P',(),{'returncode':0})
        with patch.object(suite21.subprocess,'run',side_effect=call) as run:
            self.assertEqual(suite21.regression(self.folder,['G24'])['G24'],'complete')
            self.assertEqual(suite21.regression(self.folder,['G24'],True)['G24'],'cached')
            run.assert_called_once()
    def test_retry_failed(self):
        real=ex.run_one
        def bad(r,m,c):
            if r['id']=='D01' and m=='model':raise RuntimeError('broken')
            return real(r,m,c)
        with patch.object(ex,'run_one',bad):
            self.assertEqual(self.run_pairs()['failed'],1)
        self.assertTrue(self.run_pairs(resume=True)['complete'])
    def test_design(self):
        with self.assertRaises(ValueError):ex.validate(self.rows,True)
        items=[]
        for i,q in enumerate(self.rows):
            for j in range(5):
                uid=f'S{i}-{j}'
                items.append(dict(q,id=uid,text=q['text']+uid,group=uid))
        self.assertEqual(len(ex.validate(items,True)),60)
        items[0]['gold']='no'
        with self.assertRaises(ValueError):ex.validate(items,True)
        items[0]=items[1]
        with self.assertRaises(ValueError):ex.validate(items,True)
    def test_gates(self):
        self.assertFalse(ex.gates(self.rows[0],0))
        self.assertIn('其他主体',ex.gates(self.rows[0],1))
        self.assertTrue(any('上游' in s for s in ex.gates(self.rows[0],2)))
        self.assertIn('独立性待核',ex.gates(self.rows[6],3))
        self.assertEqual(ex.run_one(self.rows[-1],'fixed')['first'],'refer')
    def test_pair_score(self):
        self.run_pairs()
        labels={r['id']:{'first':[next(iter(ex.choices(r)))]} for r in self.rows}
        ref=dict(cohort=ex.batch(self.rows),labels=labels)
        labels['D01']['first']=['ask','read']
        self.assertEqual(ex.evaluate(self.folder,ref)['paired']['10'],7)
        ref['cohort']='old'
        with self.assertRaises(ValueError):ex.evaluate(self.folder,ref)
    def test_blind(self):
        temp=self.root/'temp.sqlite'
        app.app.config['DB']=str(temp)
        app.init()
        c=app.app.test_client()
        api='/api/review21'
        self.assertNotIn('returns',c.get(api).text)
        def send(role,op='open',status=200,**kw):
            d=dict(role=role,op=op,cohort=ex.batch(self.rows),code='password-'+role,bind=True)
            d.update(kw)
            res=c.post(api,json=d,headers={'X-MZ':'local'})
            self.assertEqual(res.status_code,status,res.text)
            return res.json
        send('C',status=409)
        a=send('A')
        self.assertNotIn('revealed',a)
        self.assertNotIn('stratum',str(a))
        send('B',code='password-A',status=400)
        send('A',code='wrongpassword',status=409)
        send('A','final',status=409,token=a['token'],first=['read'],reason='test')
        send('A','first',status=400,token=a['token'],first=['view'],reason='test')
        send('A','first',status=409,token='stale')
        with patch.object(rev,'check_password_hash',return_value=True):
            a=send('A','first',token=a['token'],first=['read'],reason='test')
            self.assertEqual(a['revealed'],self.rows[0]['returns'])
            self.assertEqual(a,send('A'))
        # Keep the test fast while exercising every database transition.
        send('B')
        args=dict(decision='check',issue='主体',condition='前提',source='原句')
        with patch.object(rev,'check_password_hash',return_value=True):
            for role in 'AB':
                v=send(role)
                for i,r in enumerate(self.rows):
                    self.assertNotIn('opinions',v)
                    if 'revealed' not in v:
                        v=send(role,'first',token=v['token'],first=['ask' if role=='B' and not i else next(iter(ex.choices(r)))],reason='test')
                    v=send(role,'final',token=v['token'],first=['bad'],**args)
                self.assertEqual(v['done'],12)
                if role=='A':send('C',status=409)
        v=send('C')
        self.assertEqual(v['size'],1)
        self.assertEqual(len(v['opinions']),2)
        send('C','lock',status=409,token=v['token'],confirm=True)
        v=send('C','final',token=v['token'],first=['ask'],reason='test',**args)
        self.assertTrue(v['canLock'])
        f=send('C','lock',token=v['token'],confirm=True)
        send('C','lock',token=v['token'],confirm=True,status=409)
        send('B','export',token=send('B')['token'],status=409)
        doc=send('C','export',token=f['token'])
        self.assertEqual(doc['sha256'],ex.digest(doc['data']))
        self.assertEqual(doc['data']['agreement']['first'],11)
        self.assertEqual(doc['data']['labels']['D01']['first'],['ask'])
        self.assertNotIn('password',str(doc))
        self.run_pairs()
        self.assertEqual(ex.evaluate(self.folder,doc['data'])['n'],8)
