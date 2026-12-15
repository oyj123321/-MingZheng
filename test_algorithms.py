import io
import unittest
from PIL import Image
from spans import extract
from calibrate import evaluate
from vision import analyze

class AlgorithmTests(unittest.TestCase):
    def test_context(self):
        text='母亲曾有失眠，否认口渴。喜欢喝热水，偶尔怕冷。'
        items=extract(text)
        self.assertEqual(len(items),4)
        for m in items:self.assertEqual(m['hit'],text[m['start']:m['end']])
        self.assertIn('非本人待核',items[0]['flags'])
        self.assertIn('否定线索',items[1]['flags'])
        self.assertEqual(items[2]['flags'],['原文提及'])
        self.assertIn('待确认',items[3]['flags'])

    def test_tw(self):
        self.assertEqual([r['hit'] for r in extract('以前盜汗，現在喜歡喝涼水。')],['盜汗','喜歡喝涼水'])
        self.assertEqual(extract('未记录。'),[])

    def test_quality(self):
        b=io.BytesIO()
        Image.effect_noise((140,140),40).convert('RGB').save(b,format='PNG')
        self.assertIn('颜色',analyze(b.getvalue(),[0,0,1000,1000])['warning'])
        self.assertIn('64',analyze(b.getvalue(),[0,0,100,100])['warning'])
        b=io.BytesIO()
        Image.new('RGB',(200,200),'white').save(b,format='PNG')
        self.assertIn('过亮',analyze(b.getvalue(),[0,0,1000,1000])['warning'])

    def test_calibration(self):
        rows=[dict(group_id=str(i),split='cal' if i<9 else 'test',gold='白',白=.8,黄=.15,灰黑=.05) for i in range(11)]
        rows[-1]['gold']='黄'
        task='tongue_coat_color'
        report=evaluate(rows,task)
        self.assertEqual(report['observed_coverage'],.5)
        self.assertEqual(report['mean_size'],1)
        self.assertTrue(evaluate(rows[1:],task)['small_calibration'])
        with self.assertRaises(ValueError):evaluate(rows+[rows[0]],task)
        with self.assertRaises(ValueError):evaluate(rows[:9],task)
        rows[3]['白']=float('nan')
        with self.assertRaises(ValueError):evaluate(rows,task)
