import io,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import app,coat_review,dataset_check
from test_coat_review import fixture
from importlib.util import find_spec

class Attributes(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=fixture(Path(tmp.name),3)
        self.c=app.app.test_client()
        self.auth=patch('blind.authenticate',side_effect=lambda con:app.request.form['who'])
        self.auth.start()
        self.addCleanup(self.auth.stop)

    def vote(self,task,who,label,count,id=1):
        return self.c.post(f'/api/coat-review/{id}/vote?task='+task,
             headers={'X-MZ':'local'},data=dict(who=who,label=label,count=count,
             reason='观察',quality='清晰',x=320,y=140)).status_code

    def queue(self,task):
        return self.c.get('/api/coat-review?task='+task).json

    def test_independent(self):
        for k,(_,vals) in coat_review.TASKS.items():
            self.assertEqual(self.vote(k,'T1',vals[0],0),200)
            self.assertEqual(self.vote(k,'T1',vals[0],1),409)
            self.assertEqual(self.vote(k,'T2',vals[0],1),200)
            self.assertEqual(self.queue(k)['distribution'],{vals[0]:1})
            result=self.c.get('/api/coat-review/1/result?task='+k).json
            self.assertEqual(result['original'],'白' if k=='coat' else None)
            self.assertEqual(result['gold'],vals[0])
            self.assertEqual(self.vote(k,'T3',vals[1],2),409)
        self.assertEqual(len(coat_review.corrections(self.db)),1)
        self.assertEqual(self.vote('alien','T1','白',0),400)
        self.assertEqual(self.vote('body','T1','厚',0,2),400)

    def test_dispute(self):
        self.vote('tooth','T1','有',0)
        self.vote('tooth','T2','无',1)
        self.assertEqual(self.queue('tooth')['pairs'],[])
        self.assertEqual(self.c.get('/api/coat-review/1/result?task=tooth').status_code,409)
        self.vote('tooth','T3','无',2)
        self.vote('tooth','T2','有',0,2)
        self.vote('tooth','T1','无',1,2)
        self.vote('tooth','T3','?',2,2)
        self.vote('tooth','T1','?',0,3)
        self.vote('tooth','T2','无',1,3)
        self.vote('tooth','T3','无',2,3)
        stats=self.queue('tooth')['pairs'][0]
        self.assertEqual((stats['n'],stats['total'],stats['same'],stats['kappa']),(2,3,0,-1))
        self.assertEqual(self.queue('crack')['counts'],{'new':3})
        self.assertNotIn('T3',self.c.get('/api/coat-review/closed.csv?task=crack').get_data(as_text=True))
        self.assertIn('T3',self.c.get('/api/coat-review/closed.csv?task=tooth').get_data(as_text=True))

    def test_mixed(self):
        self.vote('coat','T1','混合',0)
        self.vote('coat','T2','混合',1)
        self.assertEqual(self.queue('coat')['usable'],0)
        self.assertEqual(coat_review.corrections(self.db),{})

class Intake(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'tiny.zip'
        f=io.BytesIO()
        Image.new('RGB',(80,80),'pink').save(f,format='PNG')
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('train/images/a.png',f.getvalue())
            z.writestr('test/images/b.png',f.getvalue())
            z.writestr('train/labels/a.txt','11 0.2 0.4 0.3 0.2')
            z.writestr('labels.csv','id,image_path,'+','.join(dataset_check.ATTRS)+'\n1,a.png,1,1,0,0,1,1,0,0\n2,b.png,0,0,0,0,1,0,0,0')
    def test_dx(self):
        report=dataset_check.inspect(self.path,'dx')
        self.assertEqual(report['positive_counts']['Crack'],2)
        self.assertEqual(report['exact_duplicates'],1)
        self.assertNotIn('a.png',str(report))
        invalid=self.path.with_suffix('.csv')
        invalid.write_text('id,image_path\n1,abc')
        with self.assertRaises(ValueError):dataset_check.inspect(self.path,'dx',invalid)
    def test_tmc(self):
        with self.assertRaises(ValueError):dataset_check.inspect(self.path,'tmc')
        with patch('dataset_check.TMC_SIZE',self.path.stat().st_size),patch('dataset_check.TMC_SHA',dataset_check.digest(self.path)):
            report=dataset_check.inspect(self.path,'tmc')
        self.assertEqual(report['cross_split_hashes'],1)
        self.assertEqual(report['files_by_class_id'],{11:1})

@unittest.skipUnless(find_spec('numpy'),'optional training dependencies')
class Study(unittest.TestCase):
    @unittest.skipUnless(find_spec('sklearn') and find_spec('cv2'),'optional training stack')
    def test_paired_run_on_synthetic_inputs(self):
        import review_experiment as study
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            path=dest/'input.zip'
            groups=[]
            with zipfile.ZipFile(path,'w') as z:
                for i in range(3):
                    group={}
                    for j in range(9):
                        key=str(9*i+j)
                        buffer=io.BytesIO()
                        Image.new('RGB',(84,84),(50+5*j,80+10*i,70+5*(j%3))).save(buffer,format='PNG')
                        z.writestr(key,buffer.getvalue())
                        group[key]=(key,['白','黄','灰黑'][j%3])
                    groups.append(group)
            with patch.object(study,'partitions',return_value=groups),patch.object(coat_review,'corrections',return_value={'0':'黑'}):
                r=study.run(path,None,dest)
                self.assertEqual(r['changed'],1)
                self.assertEqual(r['regression']['reviewed']['n'],9)
                self.assertTrue((dest/r['review_digest']/'summary.json').is_file())
            with patch.object(study,'partitions',return_value=groups),patch.object(coat_review,'corrections',return_value={'2':'灰'}):
                with self.assertRaises(ValueError):study.run(path,None,dest)

    def test_pair(self):
        from review_experiment import compare,check
        d={'a':('', '白'),'b':('', '黄'),'c':('', '灰黑'),'d':('', '白')}
        with self.assertRaises(ValueError):check(d,{'test':'黑'})
        before,after=check(d,{'c':'黑','d':'灰'})
        self.assertEqual(after[-1],'灰黑')
        results=compare(after,before,after)
        self.assertEqual((results['gained'],results['lost']),(1,0))
        self.assertEqual(results['reviewed']['accuracy'],1)
        self.assertTrue(results['paired_delta']['gray_recall']['n']>0)

class Worker(unittest.TestCase):
    def test_retry(self):
        import interview
        with patch.object(interview.os,'name','nt'),patch.object(interview,'_classify_worker',side_effect=[EOFError(),['睡眠']]) as worker:
            self.assertEqual(interview.classify(['测试']),['睡眠'])
            self.assertEqual(worker.call_count,2)
        with patch.object(interview.os,'name','nt'),patch.object(interview,'_classify_worker',side_effect=EOFError()) as worker:
            with self.assertRaises(EOFError):interview.classify(['测试'])
            self.assertEqual(worker.call_count,2)
