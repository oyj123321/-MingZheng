import unittest
import numpy as np
from dx_train import unique_mask,evaluate
from dx_features import features,read_lists,ATTRS
from PIL import Image
import io

class DxTests(unittest.TestCase):
    def test_exclude_both_copies(self):
        self.assertEqual(unique_mask(list('aabcd'),list('efggh')).tolist(),[False]*4+[True])

    def test_black(self):
        f=io.BytesIO()
        Image.new('RGB',(32,32)).save(f,'PNG')
        self.assertEqual(features(f.getvalue()),[0]*310)

    def test_partition(self):
        class Archive:
            def read(self,name):
                ids=[0] if name.endswith('test.csv') else [int(name[-5])]
                if 'train_' in name:ids=[i for i in range(1,6) if i not in ids]
                return ('image_path,'+','.join(ATTRS)+'\n'+'\n'.join(str(i)+',0'*8 for i in ids)).encode()
        self.assertEqual(len(read_lists(Archive())[0]),6)
        class Bad(Archive):
            def read(self,name):return super().read(name.replace('train_','val_'))
        with self.assertRaises(ValueError):read_lists(Bad())

    def test_holdout_never_changes_cv(self):
        f=np.repeat(np.arange(6),4)
        x=np.arange(48).reshape(-1,2).astype(float)
        y=np.tile([[0]*8,[1]*8],(12,1))
        a=evaluate(x,y,f)
        x[f==0]*=-1
        b=evaluate(x,y,f)
        self.assertEqual(a['oof'],b['oof'])
        self.assertNotEqual(a['test'],b['test'])
