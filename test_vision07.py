import io,json,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image, ImageDraw
import app,vision,morphology
from importlib.util import find_spec

class Features(unittest.TestCase):
    def test_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            app.app.config['DB']=tmp+'/test.sqlite'
            app.init()
            client=app.app.test_client()
            def post(path,**data):
                return client.post('/api/'+path,data=data,headers={'X-MZ':'local'})
            key=str(post('sandbox').json['id'])
            payload=dict(who='A',shape='偏宽',notch='无',crack='有',thickness='薄',reason='示例')
            path='case/'+key+'/features'
            self.assertEqual(post(path,rev=1,**payload).status_code,400)
            with patch('vision.analyze',return_value={'models':{'x':[]}}):
                post('vision/'+key,confirmed='yes',rev=1)
                self.assertEqual(post(path,rev=2,**dict(payload,notch='invalid')).status_code,400)
                self.assertEqual(post(path,rev=2,**payload).status_code,200)
                self.assertEqual(post(path,rev=2,**payload).status_code,409)
                post('vision/'+key,confirmed='yes',rev=3)
            snapshot=client.get('/api/data').json
            self.assertIsNone(snapshot['cases'][0]['feature_review'])
            self.assertEqual(snapshot['events'][1]['snapshot']['data']['feature_review']['values']['notch'],'无')
            self.assertEqual(snapshot['cases'][0]['q'],'')
            self.assertEqual(snapshot['cases'][0]['t'],'')

    @unittest.skipUnless(find_spec('cv2'),'OpenCV optional')
    def test_outline(self):
        import numpy as np
        im=Image.new('L',(220,170))
        p=ImageDraw.Draw(im)
        p.rectangle((5,6,215,164),fill=255)
        self.assertEqual(morphology.outline(np.asarray(im))['notches'],[])
        p.polygon([(215,50),(202,65),(215,80)],fill=0)
        result=morphology.outline(np.asarray(im))
        self.assertEqual(result['shape'],'横向较宽')
        self.assertEqual(len(result['notches']),1)
        self.assertIsNone(morphology.outline(np.zeros((120,120),np.uint8)))

    @unittest.skipUnless(find_spec('cv2'),'OpenCV optional')
    def test_texture(self):
        im=Image.new('RGB',(240,200),'#b6524a')
        f,paths=morphology.lines(im)
        self.assertFalse(paths)
        ImageDraw.Draw(im).line((110,40,115,160),fill='#4a2927',width=4)
        result=morphology.measure(im,None,Path('weights'))
        self.assertIsNone(result['outline'])
        self.assertTrue(result['paths'])
        self.assertNotIn('crack',result)
        self.assertEqual(len(f),57)

    @unittest.skipUnless(find_spec('cv2'),'OpenCV optional')
    def test_candidates(self):
        import coat_transfer,coat_local,numpy as np
        crop=Image.new('RGB',(100,180),'pink')
        vec=coat_local.features(crop)
        self.assertEqual(vec.shape,(1260,))
        self.assertTrue(np.isfinite(vec).all())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'coat04.json'
            d=dict(names=['local'],version='Coat-04',labels=['白','黄','灰黑'],
                   coef=[[0]*1260]*3,intercept=[0,1,2])
            path.write_text(json.dumps(d))
            result=coat_transfer.predict(crop,coat_transfer.load_head(Path(tmp),'04'))
            self.assertEqual(result[0]['label'],'灰黑')
            d['coef'][0].pop()
            path.write_text(json.dumps(d))
            with self.assertRaises(ValueError):coat_transfer.load_head(Path(tmp),'04')

    def test_no_experimental_override(self):
        with tempfile.TemporaryDirectory() as tmp,patch('vision.DIR',Path(tmp)):
            for code in ('02','03','04'):
                (vision.DIR/f'coat{code}.json').touch()
            self.assertIn('Coat-02',vision.active_version())

    def test_review_threshold(self):
        im=Image.new('RGB',(128,128),'red')
        ImageDraw.Draw(im).rectangle((10,10,90,90),fill='pink')
        buf=io.BytesIO()
        im.save(buf,'PNG')
        with tempfile.TemporaryDirectory() as tmp,patch('vision.DIR',Path(tmp)),patch('vision.has_coat',return_value=True),patch('vision.ready',return_value=True),patch('vision.digests',return_value={}),patch('morphology.measure',side_effect=ValueError):
            for score,expected in [(.799,True),(.8,False)]:
                with patch('vision.classify',return_value={vision.COAT:[dict(score=score)]}):
                    result=vision.analyze(buf.getvalue(),[0,0,1000,1000],details=True)
                    self.assertEqual(result['priority_review'],expected)
                    self.assertIn('morph_error',result)
                    self.assertIn('models',result)

    @unittest.skipUnless((vision.DIR/'thickness.pth').is_file(),'optional weights')
    def test_thickness(self):
        rows=vision.classify(Image.new('RGB',(130,130),'pink'),['thickness'])['thickness']
        self.assertEqual(set(r['label'] for r in rows),{'薄','厚'})
        self.assertAlmostEqual(sum(r['score'] for r in rows),1,places=5)
