from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
import json
import app
import assessment
import attribution18 as a
import benchmark18
import test_agent
import test_teaching17


class ReplayTests(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    post=test_agent.EvidenceTests.post
    send=test_teaching17.TeachingTests.send
    draft=test_teaching17.TeachingTests.draft
    get=test_teaching17.TeachingTests.get

    def start(self,goal='A10',cid=3,**kw):
        r=self.post('agent/'+str(cid),goal=goal,mode='fixed',rev=1,confirm='yes',**kw)
        self.rid=str(r.json['id'])
        self.url='/api/attribution/'+self.rid
        self.path='trace/'+self.rid
        self.seq=0
        return self.fetch()

    def fetch(self):return self.c.get(self.url).json

    def adopt(self,eid,**kw):
        args=dict(eid=eid,sequence=self.seq,who='T',decision='确认')
        args.update(kw)
        res=self.post(self.path,**args)
        self.assertEqual(res.status_code,200)
        self.seq+=1

    def act(self,op,status=200,**kw):
        obj=dict(op=op,snapshot=self.fetch()['snapshot'],author='T',reason='合成测试')
        obj.update(kw)
        res=self.c.post(self.url,json=obj,headers={'X-MZ':'local'})
        self.assertEqual(res.status_code,status,res.json.get('error'))
        return res.json

    def test_remove_without_overwrite(self):
        expected=dict(image='不变',text='转待核',student='不变',E15='方向翻转')
        before=self.start()
        self.act('declare',409,expected=expected)
        self.adopt('E001')
        self.adopt('E002')
        ref=self.c.get('/api/'+self.path).json
        self.act('declare',409,snapshot=before['snapshot'],expected=expected)
        self.act('score',409)
        self.act('declare',400,expected={'image':'不变'})
        self.act('declare',400,expected=dict(expected,unknown='不变'))
        self.act('declare',400,expected=dict(expected,text='bad'))
        out=self.act('declare',expected=expected)['experiments'][0]
        self.assertIsNone(out['report'])
        self.act('declare',409,expected=expected)
        self.act('score',409,lock='wrong')
        with patch('assessment.execute',side_effect=AssertionError):
            out=self.act('score',lock=out['packet']['hash'])['experiments'][0]
        self.assertEqual(out['report']['summary']['all']['hits'],3)
        self.assertEqual(out['report']['summary']['all']['counts']['方向翻转'],0)
        self.assertEqual(out['report']['baseline'],ref['state'])
        self.assertEqual(self.c.get('/api/'+self.path).json,ref)
        self.act('score',409,lock=out['packet']['hash'])
        self.adopt('E001',decision='纠正',note='模拟',value='热感')
        changed=self.fetch()
        self.assertNotEqual(changed['snapshot'],out['packet']['snapshot'])
        self.assertEqual(changed['experiments'][0],out)
        self.act('score',409,lock=out['packet']['hash'])
        self.assertEqual(self.c.get('/api/attribution/summary').json['groups']['演示']['all']['n'],0)

    def test_citation_and_checks(self):
        self.send('review',**self.draft('A10'))
        d=self.start(review=1)
        self.assertTrue(d['valid_rule'])
        self.adopt('E001')
        self.assertEqual(self.fetch()['source'][0]['locator']['quote'],'近来怕冷')
        self.act('audit',target='rule',sequence=0,verdict='吻合')
        self.act('audit',409,target='E001',sequence=0,verdict='吻合')
        self.act('audit',target='E001',sequence=1,verdict='吻合')
        data=self.c.get('/api/attribution/summary').json
        self.assertEqual(data['gap'],98)
        self.assertEqual(data['locations']['hits'],1)
        self.assertEqual(data['references']['hits'],1)
        self.send('review',**dict(self.draft('A10'),status='撤回'))
        self.assertTrue(self.fetch()['flags'])
        self.act('declare',409,expected=dict(image='不变',text='不变',student='不变'))

    def test_missing_and_manual_span(self):
        with patch('assessment.lexical',return_value=None):
            start=self.start()
        self.assertEqual(start['locations']['hits'],0)
        self.act('audit',409,target='E001',sequence=0,verdict='吻合')
        self.adopt('E001',decision='补录',quote='怕冷',value='冷感',note='模拟')
        self.assertEqual(self.fetch()['source'][0]['locator']['start'],2)
        self.post('case/3/edit',rev=1,text='修订')
        self.assertIn('病例已改版',self.fetch()['flags'])

    def test_identity_and_exact_links(self):
        blob=app.demo_image()
        image=a.picture(blob)
        origin=dict(image=image['sha256'],roi=[0,100,900,1000],text='🙂怕冷，怕冷')
        item=dict(roi=origin['roi'],input_box=[0,28,360,280],input_hash=image['sha256'])
        self.assertEqual(a.locate(item,origin,image,{},'image')['box'],item['input_box'])
        for bad in [dict(input_box=[]),dict(input_hash='other'),dict(roi=[0,1,2,3])]:
            self.assertIsNone(a.locate(dict(item,**bad),origin,image,{},'image'))
        self.assertIsNone(a.locate(item,origin,None,{},'image'))
        t=dict(start=4,end=6,quote='怕冷')
        self.assertEqual(a.locate(t,origin,None,{},'text')['start'],4)
        self.assertIsNone(a.locate(dict(t,start=3),origin,None,{},'text'))
        self.assertIsNone(a.locate(dict(t,quote='假引文'),origin,None,{},'text'))

    def test_source_removes_every_mention(self):
        plan=assessment.compile_goal(assessment.SPEC,'A10')
        items=[dict(id=k,field=f) for k,f in [('x','E15'),('y','E15'),('z','E16')]]
        d=dict(x='冷感',y='冷感',z='偏温')
        out=a.simulate(plan,items,d,{'text':'转待核','E15':'转待核'})
        self.assertEqual(out['arms'][0]['removed'],list('xyz'))
        self.assertEqual(out['arms'][1]['removed'],list('xy'))
        self.assertEqual(out['arms'][1]['state']['values'],{'E16':'偏温'})
        self.assertEqual(a.change(out['baseline'],dict(out['baseline'],result='同组 · 乙')),'方向翻转')

    def test_manifest_and_results(self):
        cases=benchmark18.fixtures()
        doc=json.loads(Path(__file__).with_name('engineering18.json').read_text('utf8'))
        self.assertEqual(doc['manifest'],benchmark18.LOCK)
        self.assertEqual(len(cases),40)
        self.assertEqual(sum(len(i['wanted']) for i in cases),100)
        self.assertEqual(doc['locations'],dict(image=[60,60],text=[40,40]))
        self.assertEqual([x['id'] for x in cases],[x['id'] for x in doc['cases']])
        arms=[]
        for x,y in zip(cases,doc['cases']):
            plan=assessment.compile_goal(assessment.SPEC,x['goal'])
            items=[dict(id=f'E{i+1:03}',field=f) for i,f in enumerate(plan['fields'])]
            vals={r['id']:x['values'][r['field']] for r in items}
            trial=a.simulate(plan,items,vals,x['expected'])
            self.assertEqual(y['baseline'],trial['baseline'])
            self.assertEqual(y['arms'],trial['arms'])
            arms.extend(trial['arms'])
        self.assertEqual(a.metrics(arms),doc['summary'])
        self.assertEqual([doc['summary'][k]['n'] for k in ('key','absent','control')],[60,20,40])
