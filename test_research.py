import tempfile, unittest
from pathlib import Path
from PIL import Image
import app, research
from benchmark import overlap

class Evaluation(unittest.TestCase):
    def test_matrix(self):
        m=research.matrix(['A','B','C'],[('A','A'),('B','A'),('B','未定')])
        self.assertAlmostEqual(m['accuracy'],1/3)
        self.assertEqual(m['metrics'][0]['precision'],.5)
        self.assertIsNone(m['metrics'][1]['precision'])
        self.assertIsNone(m['metrics'][2]['recall'])
        self.assertAlmostEqual(m['macro'],1/3)
        self.assertIsNone(research.matrix(['A'],[])['accuracy'])

    def test_kappa(self):
        self.assertIsNone(research.agreement([])['kappa'])
        self.assertIsNone(research.agreement([('A','A')])['kappa'])
        self.assertEqual(research.agreement([('B','A'),('A','B')])['kappa'],-1)
        self.assertEqual(research.agreement([('A','A'),('B','B')])['kappa'],1)

    def test_masks(self):
        ref=Image.new('L',(2,2),0)
        ref.putpixel((0,0),128)
        pred=ref.copy()
        pred.putpixel((0,1),255)
        self.assertEqual(overlap(ref,pred),(2/3,.5))
        self.assertEqual(overlap(ref,None),(0,0))
        with self.assertRaises(ValueError):overlap(ref,Image.new('L',(1,1)))
        with self.assertRaises(ValueError):overlap(Image.new('L',(2,2)),None)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        app.app.config['DB']=str(self.path/'test.db')
        app.init()
        self.c=app.app.test_client()

    def test_no_data(self):
        r=self.c.get('/api/research').json
        self.assertFalse(r['runs'])
        self.assertEqual(r['live']['total'],0)
        (self.path/'research').mkdir()
        (self.path/'research/text.json').write_text('{')
        self.assertEqual(self.c.get('/api/research').json['errors'],['text'])

    def test_raters(self):
        def post(route,**kwargs):
            return self.c.post('/api/blind/'+route,data=kwargs,headers={'X-MZ':'local'})
        payload=dict(who='T01',password='test-only',repeat='test-only')
        self.assertEqual(post('register',**payload).status_code,200)
        self.assertEqual(post('register',**payload).status_code,409)
        self.assertEqual(post('1/vote',who='T01',password='wrong-test').status_code,400)
        with app.app.app_context(), app.db() as con:
            self.assertNotEqual(con.execute('SELECT verifier FROM raters').fetchone()[0],'test-only')
            con.executemany('INSERT INTO votes VALUES(?,?,?,?,0)',[
                (1,'T01','红','白'),(1,'T02','淡红','白'),(1,'T03','红','白'),
                (2,'T02','淡红','?'),(2,'T01','淡红','黄')])
        r=self.c.get('/api/research').json
        self.assertNotIn('T01',str(r))
        m=r['live']['pairs'][0]
        self.assertEqual(m['tasks'][0]['rate'],.5)
        self.assertEqual(m['tasks'][1]['n'],1)
        self.assertEqual(m['tasks'][1]['rate'],1)
