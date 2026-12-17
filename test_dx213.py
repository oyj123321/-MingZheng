"""Test aggregates with fictitious counts, without requiring the research archive."""
from copy import deepcopy
from pathlib import Path
import unittest
import json
import tempfile
import app
import dx_report
from dx_assets import collect
from dataset_check import ATTRS

def example():
    v=dict(auc=.5,ba=.5,ap=.5)
    def part(n):
        return dict(macro=v,**{k:dict(**v,n=n,positive=n//2,sensitivity=.4,specificity=.6) for k in ATTRS})
    return dict(version='2.1.3.2',source='DX10',verified=True,archive_verified=False,
                scores=dict(strict=dict(test=part(891),oof=part(4184)),
                            official=dict(test=part(895),oof=part(4214))))

class DX213(unittest.TestCase):
    def test_reject_wrong_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'data.npz').write_bytes(b'not the original')
            with self.assertRaises(ValueError):collect(Path(tmp))
    def test_report(self):
        for key,value in [('n',895),('positive',0),('ap',float('nan')),('auc',1.2),('ba',True)]:
            d=example()
            d['scores']['strict']['test']['Spot'][key]=value
            with self.assertRaises(ValueError):dx_report.summary(d)
        d=deepcopy(example())
        d['scores']['strict']['test']['Spot']['ap']=.7
        with self.assertRaises(ValueError):dx_report.summary(d)
    def test_web_whitelist(self):
        with tempfile.TemporaryDirectory() as tmp:
            app.app.config['DX_REPORT']=str(Path(tmp)/'summary.json')
            self.addCleanup(app.app.config.pop,'DX_REPORT')
            c=app.app.test_client()
            api='/api/dx213'
            self.assertEqual(c.get(api).status_code,503)
            d=example()
            d['scores']['strict']['test']['Spot']['image_path']='PRIVATE'
            d['notes']='PRIVATE'
            Path(app.app.config['DX_REPORT']).write_text(json.dumps(d))
            r=c.get(api)
            self.assertTrue(r.json['ready'])
            self.assertNotIn('PRIVATE',r.text)
            self.assertFalse(r.json['archive_verified'])
            self.assertEqual(c.post(api,headers={'X-MZ':'local'}).status_code,405)
