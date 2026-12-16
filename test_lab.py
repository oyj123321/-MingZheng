import csv
import io
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
import app, blind, interview, vision
from calibrate import evaluate

class LabTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app.app.config['DB']=tmp.name+'/lab.sqlite'
        app.init()
        self.c=app.app.test_client()

    def post(self,path,**data):
        return self.c.post('/api/'+path,headers={'X-MZ':'local'},data=data)

    def add(self,group='G1',split='cal',value=50):
        b=io.BytesIO()
        Image.new('RGB',(150,150),(value,100,10)).save(b,format='PNG')
        b.seek(0)
        return self.post('blind',group=group,split=split,independent='yes',photo=(b,'img.png'))

    def vote(self,sid,n,who,color='红'):
        self.post('blind/register',who=who,password='test-only',repeat='test-only')
        return self.post(f'blind/{sid}/vote',who=who,password='test-only',count=n,tongue_color=color,tongue_coat_color='白')

    def status(self):
        return self.c.get('/api/blind').json

    def test_independence(self):
        self.assertEqual(self.status()['reports'],{})
        self.assertEqual(self.add().status_code,200)
        self.assertEqual(self.add('g1','test',12).status_code,409)
        self.assertEqual(self.add('G2','test').status_code,409)
        self.assertEqual(self.add('=g1','test',1).status_code,400)
        r=self.post('blind',group='G4',split='cal',independent='yes',
                    photo=(io.BytesIO(app.demo_image()),'demo.jpg'))
        self.assertEqual(r.status_code,400)
        self.assertEqual(len(self.status()['queue']),1)

    def test_disagreement(self):
        self.add()
        self.assertEqual(self.vote(1,0,'T01').status_code,200)
        self.assertEqual(self.vote(1,1,'t01').status_code,409)
        self.assertEqual(self.vote(1,0,'T02').status_code,409)
        self.assertEqual(self.vote(1,1,'T02','绛').status_code,200)
        self.assertEqual(self.status()['queue'][0]['state'],'dispute')
        self.assertNotIn('T01',str(self.status()))
        self.assertEqual(self.post('blind/1/score').status_code,409)
        self.assertEqual(self.vote(1,2,'T03','?').status_code,200)
        self.assertEqual(self.status()['queue'][0]['state'],'excluded')
        self.assertIsNone(blind.gold([('?','白')]*2))
        self.assertEqual(blind.gold([('红','白'),('红','黄'),('红','白')])['tongue_coat_color'],'白')

    def test_export(self):
        models={k:[dict(label=l,score=float(l in ['白','红'])) for l in v[1]] for k,v in vision.TASKS.items()}
        with patch('vision.analyze',return_value=dict(models=models,digests=vision.digests())):
            for n,split in enumerate(('cal','test'),1):
                self.assertEqual(self.add('G'+str(n),split,n*80).status_code,200)
                self.vote(n,0,'A')
                self.vote(n,1,'B')
                self.assertEqual(self.post(f'blind/{n}/score').status_code,200)
                self.assertEqual(self.post(f'blind/{n}/score').status_code,409)
        app.init()
        for task in vision.TASKS:
            text=self.c.get(f'/api/blind/{task}.csv').data.decode('utf-8-sig')
            report=evaluate(csv.DictReader(io.StringIO(text)),task)
            self.assertTrue(report['small_calibration'])
            self.assertEqual(report,self.status()['reports'][task])

    def test_preview_requires_confirmation(self):
        cid=self.post('sandbox').json['id']
        route='vision/'+str(cid)
        with patch('app.proposal',return_value=(None,dict(digest='new'))):
            self.assertEqual(self.post(route,rev=1,digest='new').status_code,400)
            self.assertEqual(self.post(route,rev=1,confirmed='yes',digest='old').status_code,409)
            self.assertEqual(self.post(route,rev=1,confirmed='yes',roi='4,5,1,0').status_code,400)
            self.assertEqual(self.c.get('/api/data').json['cases'][0]['rev'],1)

    def test_literal(self):
        text='  😊以前失眠，否认口渴。\n怕冷'
        with patch('interview.models.FILES',{}),patch('interview.classify',return_value=['睡眠','口渴','寒热感受']):
            items=self.post('extract',mode='llm',text=text).json['mentions']
            self.assertEqual(len(items),3)
            for m in items:self.assertEqual(m['hit'],text[m['start']:m['end']])
            self.assertIn('否定线索',items[1]['flags'])
            self.assertEqual(self.post('extract',mode='llm',text='a，'*25).status_code,400)
            self.assertEqual(self.post('case',name='S',text=text,quote='怕冷',offset=items[2]['offset'],
                                       student='示例',q='寒').status_code,200)
