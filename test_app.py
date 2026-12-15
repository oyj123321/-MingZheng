import os, unittest, tempfile, io
import app

class TestMZ(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app.app.config['DB']=os.path.join(tmp.name,'test.sqlite')
        app.init()
        self.c=app.app.test_client()

    def post(self,url,**kw):
        return self.c.post('/api/'+url,headers={'X-MZ':'local'},data=kw)

    def test_persistence(self):
        f=dict(text='快照示例',quote='示例',q='寒',obs='教学示意',t='寒',rev=1)
        self.assertEqual(self.post('case/2/edit',**f).status_code,200)
        self.assertEqual(self.post('case/2/edit',**f).status_code,409)
        app.init()
        snap=app.app.test_client().get('/api/data').json
        self.assertEqual(len(snap['cases']),3)
        self.assertEqual(snap['cases'][1]['result'][0],'R02')
        self.assertEqual(len(snap['events']),4)

    def test_source(self):
        f=dict(name='T',text='原文',student='讨论',q='热',quote='编造')
        self.assertEqual(self.post('case',**f).status_code,400)
        f.update(quote='原文',photo=(io.BytesIO(b'not a picture'),'test.png'))
        self.assertEqual(self.post('case',**f).status_code,400)

    def test_rules(self):
        self.assertEqual([v['result'][0] for v in self.c.get('/api/data').json['cases']],['R03','R01','R02'])
        self.assertEqual(self.post('case/2/review',rev=1,who='T',reason='x',decision='x').status_code,400)

    def test_trial(self):
        tid=self.post('trial/1',mode='人工',teacher='A').json['tid']
        f=dict(tid=tid,score=3,checked=80,missed=1)
        self.assertEqual(self.post('trial/1',**f).status_code,409)
        self.post('stop/1',tid=tid)
        self.assertEqual(self.post('trial/1',**f).status_code,200)
        self.assertEqual(self.post('trial/1',**f).status_code,409)
