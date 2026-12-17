import json
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import app
import audit19
import benchmark19 as bench
import follow19
import test_agent
import uncertainty19 as u

class Active(TestCase):
    setUp=test_agent.EvidenceTests.setUp
    post=test_agent.EvidenceTests.post

    def start(self,cid=3,goal='A10'):
        rid=self.post('agent/'+str(cid),rev=1,mode='fixed',goal=goal,confirm='yes').json['id']
        self.path='follow19/'+str(rid)
        self.trace='trace/'+str(rid)
        return self.c.get('/api/'+self.path).json

    def step(self,v,op='next'):
        return self.post(self.path,op=op,token=v['token'])

    def test_loop(self):
        v=self.start()
        self.assertEqual(self.step(v,'reject').status_code,400)
        one=self.step(v).json
        self.assertEqual(self.step(v).status_code,409)
        self.assertEqual(one['events'][0]['resume'],'A10')
        self.assertEqual(one['events'][0]['output']['quote'],'近来怕冷')
        self.assertNotIn(one['events'][0]['selection']['key'],[i['key'] for i in one['actions']])
        two=self.step(one).json
        self.assertIn('转教师',two['status'])
        self.assertEqual(self.step(two).status_code,409)
        self.assertEqual(two,self.c.get('/api/'+self.path).json)

    def test_question(self):
        v=self.start(2)
        self.assertEqual(self.post(self.path+'/answer',reply='我怕冷',token=v['token']).status_code,409)
        one=self.step(v).json
        self.assertIn('question',one['events'][0]['output'])
        reply=self.post(self.path+'/answer',reply='我怕冷',token=one['token'])
        self.assertEqual(reply.json['rev'],2)
        self.assertEqual(self.step(one).status_code,409)
        self.assertNotIn('怕冷',self.c.get('/api/'+self.trace).json['origin']['text'])
        self.assertTrue(self.c.get('/api/'+self.path).json['readonly'])
        self.assertEqual(self.post('agent/2',mode='fixed',confirm='yes',goal='A10',rev=2).status_code,200)

    def test_audit_does_not_write_candidates(self):
        v=self.start()
        before=self.c.get('/api/'+self.trace).json
        def stub(state,opts,**kw):
            self.assertEqual(set(state),{'task','字段','候选','核查原句','上句'})
            self.assertTrue(kw['audit'])
            return 0,dict(model='fake')
        with patch('planner_client.choose',stub):one=self.step(v,'audit').json
        self.assertEqual(one['events'][0]['audit']['status'],'已完成')
        self.assertEqual(before,self.c.get('/api/'+self.trace).json)
        self.assertEqual(self.step(one,'audit').status_code,409)
        self.post(self.trace,sequence=0,eid='E001',who='X',decision='确认')
        self.assertEqual(self.step(one).status_code,409)
        after=self.c.get('/api/'+self.path).json
        self.assertEqual(after['baseline']['missing'],['E16'])
        self.assertNotEqual(after['snapshot'],one['snapshot'])

    def test_t04(self):
        cid=self.post('case',text='我喝饮料总得加冰块才喜欢',student='测试',name='合成 T04').json['id']
        with patch('assessment.lexical',side_effect=['冷感','偏凉']):v=self.start(cid)
        self.assertIn('不能单独',v['quality'][0]['flags'][0])
        rec=dict(sequence=0,eid='E001',who='T',note='工程测试')
        self.assertEqual(self.post(self.trace,decision='确认',**rec).status_code,400)
        self.assertEqual(self.post(self.trace,decision='排除',**rec).status_code,200)
        self.post(self.trace,sequence=1,eid='E002',who='T',decision='确认')
        after=self.c.get('/api/'+self.path).json
        self.assertEqual(after['baseline']['values'],{'E16':'偏凉'})
        self.assertEqual(after['actions'][0]['key'],'ask:E15')

    def test_downgrade(self):
        v=self.start()
        with patch('planner_client.choose',side_effect=TimeoutError()):
            one=self.step(v,'audit').json
        self.assertEqual(one['events'][0]['audit']['status'],'核查超时')
        self.assertEqual(one['used'],0)
        with patch.dict(os.environ,MZ_PLANNER_PATH='x',MZ_AUDITOR_PATH='x'):
            self.assertNotEqual(self.step(one,'audit').json['events'][-1]['audit']['status'],'已完成')
        self.assertEqual(audit19.inspect('嗨',['E16'],[],lambda *_:(99,{}))['status'],'模型或选项无效')
        self.assertEqual(audit19.inspect('嗨',['E16'],[dict(field='E16',quote='假')])['status'],'引用无效')
        self.assertTrue(follow19.warnings('E15','很怕冷','这是我同学。'))

    def test_stale_image(self):
        cid=self.post('sandbox').json['id']
        with patch('vision.ready',return_value=True),patch('vision.analyze',return_value=dict(
            version='unit',digests={'tongue_color':'abc'},box=[48,8,352,273],
            source=__import__('hashlib').sha256(app.demo_image()).hexdigest(),
            models={'tongue_color':[dict(label='红',score=.98)]})):
            v=self.start(cid,'A06')
        self.assertTrue(v['quality'][0]['located'])
        with app.app.app_context(),app.db() as con:
            con.execute('UPDATE cases SET photo=NULL WHERE id=?',(cid,))
        self.assertEqual(self.step(v).status_code,409)
        self.assertEqual(self.post(self.trace,sequence=0,eid='E001',who='X',decision='确认').status_code,409)

class Research(TestCase):
    def test_frozen(self):
        inputs=bench.load('inputs',bench.INPUT)
        keys=dict(bench.load('keys',bench.KEY))
        packet=json.loads(Path(bench.__file__).with_name('n19_results.json').read_text(encoding='utf8'))
        self.assertEqual([i['id'] for i in inputs],[r['id'] for r in packet['rows']])
        self.assertEqual(len(set(r['text'] for r in inputs)),60)
        self.assertEqual(bench.grade(packet['rows'],keys),packet['totals'])
        for item,row in zip(inputs,packet['rows']):
            for a in row['audit']['rows']:
                src=a['source']
                self.assertEqual(item['text'][src['start']:src['end']],src['quote'])

    def test_split(self):
        rows=[dict(group_id=str(i),split='cal' if i<9 else 'test',gold='X',
                   eligible=i!=9,score_version='demo',scores={'X':.8,'Y':.2}) for i in range(11)]
        score=u.evaluate(rows,['X','Y'])
        self.assertEqual(score['ci95'],[1.,1.])
        self.assertEqual(score['handoff_rate'],.5)
        for bad in [rows[2],dict(rows[0],group_id='Z',score_version='changed'),
                    dict(rows[0],group_id='Z',scores=dict(X=0,Y=0))]:
            with self.assertRaises(ValueError):u.evaluate(rows+[bad],['X','Y'])
        with self.assertRaises(ValueError):u.evaluate(rows[2:],['X','Y'])

    def test_paired(self):
        row=dict(group_id='a',split='test',text_sha256='x',image_sha256='y',gold='A',must_refer=True,
                 predictions=dict(text='A',vocab=None,combined='B',reviewed=None))
        scores=u.paired([row])
        self.assertEqual(scores['combined']['wrong_accept'],[1,1])
        self.assertEqual(scores['reviewed']['first_correct'],0)
        with self.assertRaises(ValueError):u.paired([dict(row,image_sha256='')])
