import csv,io,sqlite3,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
from importlib.util import find_spec
import app,coat_review

def fixture(folder,count=1):
    app.app.config['DB']=str(folder/'demo.sqlite')
    app.init()
    path=folder/'coat-review.sqlite'
    con=coat_review.connect(path)
    try:
        with con:
            for i in range(count):
                im=Image.new('RGB',(512,512),'#513b3a')
                draw=ImageDraw.Draw(im)
                draw.ellipse((40,12,480,500),fill='#b76462')
                draw.ellipse((95,40,417,355),fill='#c59584')
                draw.ellipse((186,60,356,235),fill='#846962')
                buf=io.BytesIO()
                im.save(buf,format='PNG')
                con.execute("INSERT INTO coat_items(digest,original,split,photo) VALUES(?,?,'train',?)",
                            (f'{i:064x}','白',buf.getvalue()))
    finally:con.close()
    return path

class CoatReview(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=fixture(Path(tmp.name))
        self.c=app.app.test_client()
        self.headers={'X-MZ':'local'}
        for who in ['A','B','C']:
            self.assertEqual(self.c.post('/api/blind/register',headers=self.headers,
                data=dict(who=who,password='training',repeat='training')).status_code,200)
    def vote(self,who,label,count,**kw):
        body=dict(who=who,label=label,count=count,quality='清晰',reason='=example',x=311,y=472,password='training')
        return self.c.post('/api/coat-review/1/vote',headers=self.headers,data={**body,**kw}).status_code
    def state(self):
        return self.c.get('/api/coat-review').json['queue'][0]
    def test_conceal_and_lock(self):
        self.assertEqual(self.state(),dict(id=1,count=0,state='new'))
        self.assertEqual(self.vote('A','黑',0),200)
        self.assertEqual(self.vote('A','黑',1),409)
        self.assertEqual(self.vote('B','黑',0),409)
        self.assertEqual(self.vote('B','灰',1),200)
        self.assertEqual(self.state()['state'],'third')
        self.assertEqual(self.c.get('/api/coat-review/1/result').status_code,409)
        self.assertNotIn('example',self.c.get('/api/coat-review/closed.csv').get_data(as_text=True))
        self.assertFalse(coat_review.corrections(self.path))
        self.assertEqual(self.vote('C','灰',2),200)
        self.assertEqual(self.vote('A','白',3),409)
        self.assertEqual(self.state()['state'],'locked')
        self.assertEqual(coat_review.corrections(self.path),{'0'*64:'灰'})
        result=self.c.get('/api/coat-review/1/result').json
        self.assertEqual((result['original'],result['gold']),('白','灰'))
        self.assertEqual(result['votes'][1]['x'],311)
        queue=self.c.get('/api/coat-review').json
        self.assertEqual((queue['gray'],queue['changed']),(1,1))
        rows=list(csv.reader(io.StringIO(self.c.get('/api/coat-review/closed.csv').data.decode('utf-8-sig'))))
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[1][9],"'=example")
        self.assertNotIn('training',str(rows))
        self.assertEqual(self.c.get('/api/blind').json['queue'],[])
        self.assertEqual(self.c.get('/api/research').json['live']['total'],0)
    def test_no_consensus(self):
        self.assertEqual(self.vote('A','?',0,x='',y=''),200)
        self.assertEqual(self.vote('B','?',1,x='',y=''),200)
        self.assertEqual(self.state()['state'],'third')
        self.assertEqual(self.vote('C','黄',2),200)
        self.assertEqual(self.state()['state'],'excluded')
        self.assertEqual(coat_review.corrections(self.path),{})
    def test_invalid(self):
        for kw in [dict(password='incorrect'),dict(y=1001),dict(x=-1),dict(quality=''),dict(reason='   ')]:
            self.assertEqual(self.vote('A','白',0,**kw),400)
        self.assertEqual(self.vote('A','灰黑',0),400)
        self.assertEqual(self.state()['state'],'new')
        self.assertEqual(self.c.get('/api/coat-review/1/photo').mimetype,'image/png')
        self.assertEqual(self.c.get('/api/coat-review/99/photo').status_code,404)
        self.assertEqual(self.vote('A','白',0),200)
        self.assertEqual(self.vote('B','白',1),200)
        self.assertEqual(self.vote('C','黑',2),409)
        self.assertEqual(self.state()['state'],'locked')
    def test_train_only(self):
        con=coat_review.connect(self.path)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE coat_items SET split='test'")
        self.assertEqual(coat_review.decision(['灰','黑','?']),('excluded',None))
        self.assertEqual(coat_review.decision(['灰','?','灰']),('locked','灰'))

class Gray(unittest.TestCase):
    @unittest.skipUnless(find_spec('cv2'),'OpenCV optional')
    def test_scores(self):
        import numpy as np,coat_gray,coat_fusion
        v=coat_gray.features(Image.new('RGB',(120,165),'pink'))
        self.assertTrue(np.isfinite(v).all())
        self.assertEqual(len(v),1310)
        z=np.zeros(3)
        h=(np.zeros((4,3)),np.zeros(4))
        np.testing.assert_allclose(coat_gray.probabilities(z,[h],1),[.25,.25,.5])
        np.testing.assert_allclose(coat_fusion.probabilities(z,z,[h,h],1),[.25,.25,.5])
    @unittest.skipUnless(find_spec('numpy'),'NumPy optional')
    def test_prepare_idempotent_and_train_only(self):
        import zipfile,hashlib,prepare_reviews
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'art.zip'
            dest=Path(tmp)/'local.sqlite'
            with zipfile.ZipFile(path,'w') as z:
                for split in ('train','test','valid'):
                    for i in range(6):
                        out=io.BytesIO()
                        Image.new('RGB',(80,100),(40*i,len(split)*30,90)).save(out,format='JPEG')
                        z.writestr(f'images/{split}/images/{i}.jpg',out.getvalue())
                        z.writestr(f'images/{split}/labels/{i}.txt',str(i)+' 0 0 1 1')
            with patch('prepare_reviews.DIGEST',hashlib.sha256(path.read_bytes()).hexdigest()):
                prepare_reviews.prepare(path,dest,120)
                prepare_reviews.prepare(path,dest,120)
            con=coat_review.connect(dest)
            try:
                rows=coat_review.items(con)
                self.assertEqual(len(rows),4)
                self.assertEqual({r['original'] for r in rows},{'灰','黑','白','黄'})
                with zipfile.ZipFile(path) as z:
                    wanted={hashlib.sha256(z.read(f'images/train/images/{i}.jpg')).hexdigest() for i in [0,1,2,4]}
                self.assertEqual({r['digest'] for r in rows},wanted)
            finally:con.close()

    def test_review_does_not_count_as_correct(self):
        from gray_report import metrics
        rows=[dict(gold='灰黑',source='灰',pred='白',old='灰黑',review=True)]
        m=metrics(rows,.25)
        self.assertEqual(m['correct'],0)
        self.assertEqual(m['gray_review']['hits'],1)
        self.assertEqual(m['lost'],1)
