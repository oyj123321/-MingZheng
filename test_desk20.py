import copy
from unittest import TestCase
from unittest.mock import patch
import app
import desk20
import study20
import test_agent

class Desk(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    post=test_agent.EvidenceTests.post

    def send(self,path,code=200,**data):
        r=self.c.post('/api/'+path,json=data,headers={'X-MZ':'local'})
        self.assertEqual(r.status_code,code,r.get_data(as_text=True)[:200])
        return r.json

    def start(self):
        cid=self.post('sandbox',exercise='context20').json['id']
        self.cid=cid
        rid=self.post('agent/'+str(cid),goal='A10',rev=1,mode='fixed',confirm='yes').json['id']
        self.path='desk20/'+str(rid)
        self.trace='trace/'+str(rid)
        return self.c.get('/api/'+self.path).json

    def test_routes(self):
        facts=desk20.scan('去年我喜欢喝冰茶。','“我喜欢喝冰茶”说明怕冷。')
        result={q['id']:q for q in desk20.evaluate(facts)}
        self.assertIn('cross',result['A07']['risks'])
        self.assertIn('pastOnly',result['A05']['risks'])
        self.assertIn('A05',result['A07']['blocked'])
        self.assertFalse(result['A04']['missing'])
        self.assertIn('A01',result['A02']['blocked'])
        self.assertEqual(len(result),7)
        spec=copy.deepcopy(desk20.SPEC)
        spec['checks'][0]['all'].append('invalid')
        with self.assertRaises(ValueError):desk20.compile_checks(spec)
        spec=copy.deepcopy(desk20.SPEC)
        spec['checks'][0]['depends']=['A08']
        with self.assertRaises(ValueError):desk20.compile_checks(spec)
        self.assertIn('repeat',desk20.scan('📍我怕冷。','“怕冷”和“怕冷”'))
        self.assertIn('broken',desk20.scan('怕冷，怕冷。','“怕冷”'))
        self.assertIn('opposite',desk20.scan('我不怕热','我怕热'))
        self.assertIn('other',desk20.scan('室友怕热','体感热'))

    def test_sign_and_replay(self):
        start=self.start()
        before=self.c.get('/api/'+self.trace).json
        self.assertGreater(len(start['suggestions']),1)
        with patch('planner_client.choose',return_value=(1,{'model':'test'})):
            d=self.send(self.path,op='draft',mode='model',token=start['token'])
        last=d['history'][-1]
        self.assertEqual(last['chosen'],last['options'][1])
        self.assertTrue(all(r['refs'] for r in last['lines']))
        self.send(self.path,409,op='draft',mode='fixed',token=start['token'])
        sign=dict(op='sign',author='test',parent=last['id'],token=d['token'])
        self.send(self.path,400,**sign,edits={'F99':'bad'})
        edits={r['id']:'已修改' for r in last['lines']}
        final=self.send(self.path,**sign,edits=edits)
        self.assertEqual(final['history'][0],last)
        self.assertEqual(final['history'][-1]['lines'][0]['refs'],last['lines'][0]['refs'])
        self.assertEqual(self.c.get('/api/'+self.trace).json,before)
        self.assertEqual(self.c.get('/api/'+self.path).json,final)
        self.send(self.path,409,**sign,edits=edits)

    def test_change_during_generation(self):
        start=self.start()
        def chooser(state,opts):
            with app.app.app_context(),app.db() as con:
                con.execute('UPDATE cases SET rev=rev+1 WHERE id=?',(self.cid,))
            return 0,{}
        with patch('planner_client.choose',chooser):
            self.send(self.path,409,op='draft',mode='model',token=start['token'])
        now=self.c.get('/api/'+self.path).json
        self.assertTrue(now['readonly'])
        self.assertFalse(now['history'])

    def test_same_image_not_two_votes(self):
        data=[dict(id=k,field=f,located=True,source=dict(box=[0,0,80,90],sha256='same'),
                   value=v,flags=[]) for k,f,v in [('E001','E05','红'),('E002','E07','白')]]
        facts=desk20.scan('今天','测试',data)
        self.assertEqual(len(facts['image']),1)
        self.assertEqual(len(facts['sharedImage']),2)
        self.assertIn('sharedImage',desk20.evaluate(facts)[-1]['risks'])

    def test_invalid_choice_and_review(self):
        start=self.start()
        with patch('planner_client.choose',return_value=(55,{})):
            d=self.send(self.path,op='draft',mode='model',token=start['token'])
        self.assertEqual(d['history'][0]['method'],'fallback')
        payload=dict(name='A04',version=d['version'],seq=0,author='test',reason='测试',status='通过')
        self.send('protocol20',400,**payload)
        result=self.send('protocol20',**payload,source='合成',location='一',excerpt='测试')
        self.assertEqual(result['reviews']['A04']['status'],'通过')
        self.send(self.path,409,op='draft',mode='fixed',token=d['token'])
        payload.update(status='撤回',seq=1)
        self.assertEqual(len(self.send('protocol20',**payload)['history']),2)
        self.send('protocol20',409,**payload)
        self.assertFalse(self.c.get('/api/agent/'+str(self.cid)).json['reviews'])

    def test_review_invalidates_feedback(self):
        first=self.start()
        self.post(self.trace,eid='E001',decision='排除',note='模拟',sequence=0,who='T')
        self.send(self.path,409,op='draft',token=first['token'],mode='fixed')

class Study(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    send=Desk.send
    def op(self,op,v=None,code=200,**kw):
        return self.send('study20',code,author='F20-demo',op=op,token=v and v['token'],**kw)

    def test_two_rounds(self):
        now=1000
        answer=dict(issues=['subject'],checks=study20.CHECKS,rating=4,reason='模拟')
        with patch('study20.time.time',side_effect=lambda:now):
            v=self.op('create')
            self.assertEqual(v['phase'],'manual')
            self.op('create',code=409)
            manual=[]
            assisted=[]
            for i in range(24):
                if i==12:
                    self.assertEqual(v['phase'],'wait')
                    self.op('start',v,409)
                    now+=86399
                    self.op('start',v,409)
                    now+=1
                    v=self.op('open')
                old=v
                v=self.op('start',v)
                self.op('start',old,409)
                self.assertEqual(set(v['material']),{'text','student','obs','id'})
                self.assertNotIn('reference',v)
                self.assertEqual('tips' in v,i>=12)
                (manual if i<12 else assisted).append(v['material']['id'])
                self.op('export',v,409)
                if i==0:
                    v=self.op('save',v,**answer)
                    self.assertEqual(self.op('open'),v)
                    v=self.op('save',v,**dict(answer,rating=3))
                    self.assertEqual(v['edits'],1)
                    self.op('finish',v,400,**dict(answer,issues=['unknown']))
                    self.op('finish',v,400,**dict(answer,rating=True))
                now+=5 if i<12 else 2
                v=self.op('skip',v) if i==14 else self.op('finish',v,**answer)
            self.assertEqual(set(manual),set(assisted))
            self.assertNotEqual(manual,assisted)
            self.assertEqual(v['phase'],'complete')
            self.assertEqual(v['report']['unpaired'],[assisted[2]])
            self.assertEqual(v['report']['median_delta'],-3)
            self.assertEqual(v['report']['manual']['complete'],[33,33])
            self.assertEqual(len(self.op('export',v)['records']),24)
            self.op('start',v,409)

    def test_frozen(self):
        v=self.op('create')
        with patch('study20.hints',side_effect=AssertionError):
            self.assertEqual(v['token'],self.op('open')['token'])
        with app.app.app_context(),app.db() as con:
            con.execute("UPDATE study20 SET frozen='{}'")
        self.op('open',code=409)

    def test_empty_and_keys(self):
        frozen=study20.freeze()
        self.assertEqual(len({s['material']['id'] for s in frozen['rows']}),12)
        for s in frozen['rows']:
            self.assertTrue(set(s['reference'])<=study20.ISSUES.keys())
            self.assertEqual(study20.hints(s['material']),s['tips'])
        self.assertIsNone(study20.score(frozen,[])['median_delta'])
