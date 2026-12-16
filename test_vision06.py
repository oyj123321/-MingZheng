import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image
import app, benchmark, coat_features, segment, vision

def rectangle(box):
    im=Image.new('L',(512,512))
    im.paste(255,box)
    return im

class VisualRegression(unittest.TestCase):
    def test_refine_small(self):
        im=Image.new('RGB',(512,512))
        coarse=rectangle((200,200,260,260))
        with patch('segment.foreground',return_value=coarse):
            with self.assertRaises(ValueError):segment.detect(im,0)
        local=Image.new('L',(210,210))
        local.paste(255,(69,69,141,141))
        with patch('segment.foreground',side_effect=[coarse,local]):
            mask,zoom,initial,final=segment.detect(im,3.5)
        self.assertTrue(zoom)
        self.assertLess(initial,.03)
        self.assertGreater(final,initial)
        self.assertEqual(mask.getbbox(),(194,194,266,266))

    def test_reject_shift(self):
        im=Image.new('RGB',(512,512))
        local=Image.new('L',(210,210))
        local.paste(255,(0,0,60,60))
        for bad in [None,local]:
            with patch('segment.foreground',side_effect=[rectangle((200,200,260,260)),bad]):
                with self.assertRaises(ValueError):segment.detect(im,3.5)

    def test_boundary(self):
        rows=[dict(iou=x,dice=2*x/(1+x),error='' if x else 'no output') for x in (0,.49,.5,.75)]
        m=benchmark.segment_metrics(rows)
        self.assertEqual((m['accepted'],m['detected']),(3,2))
        self.assertLess(m['dice'],m['accepted_dice'])

    def test_live_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            app.app.config['DB']=str(Path(tmp)/'fixture.db')
            app.init()
            c=app.app.test_client()
            old=json.dumps(dict(digests={'tongue_coat_color':'previous'}))
            with app.app.app_context(),app.db() as db:
                db.execute("INSERT INTO samples VALUES(1,'G1','test','digest',?,?)",(b'fixture',old))
                db.executemany('INSERT INTO votes VALUES(?,?,?,?,0)',[(1,'A','红','白'),(1,'B','红','白')])
            self.assertEqual(c.get('/api/blind').json['queue'][0]['state'],'ready')
            self.assertEqual(c.get('/api/research').json['live']['results'][vision.COAT]['n'],0)
            models={k:[dict(label=x,score=float(x in ['红','白'])) for x in task[1]]
                    for k,task in vision.TASKS.items()}
            with patch('vision.analyze',return_value=dict(models=models,digests=vision.digests())):
                self.assertEqual(c.post('/api/blind/1/score',headers={'X-MZ':'local'}).status_code,200)
            self.assertEqual(c.get('/api/research').json['live']['results'][vision.COAT]['n'],1)
            with app.app.app_context():
                self.assertEqual(app.db().execute('SELECT prediction FROM previous_scores').fetchone()[0],old)

    def test_optional_weights(self):
        with tempfile.TemporaryDirectory() as tmp,patch('vision.DIR',Path(tmp)):
            self.assertFalse(vision.has_coat())
            self.assertEqual(vision.digests()[vision.COAT],vision.TASKS[vision.COAT][0])

    @unittest.skipUnless(vision.has_coat(),'local Coat-02 not trained')
    def test_coat(self):
        params=coat_features.load(vision.DIR/'coat02.json')
        self.assertEqual(vision.digests()[vision.COAT],params[2])
        pred=coat_features.predict(Image.new('RGB',(128,128),'pink'),params)
        self.assertEqual(set(x['label'] for x in pred),set(vision.TASKS[vision.COAT][1]))
        self.assertAlmostEqual(sum(x['score'] for x in pred),1,places=5)
