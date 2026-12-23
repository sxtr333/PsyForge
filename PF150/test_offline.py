import unittest,tempfile,json,time
from pathlib import Path
import local,work
from unittest.mock import patch
def fake(path,b=None):
    if path=="/api/tags": return dict(models=[dict(name=local.p.MODEL,digest="test")])
    body=json.loads(b["messages"][1]["content"])
    x=dict(action="listen",line="Слушаю.",note="Репетиция" if body["exercise"] else "")
    return dict(model=local.p.MODEL,done=True,message={"content":json.dumps(x)})
class Off(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dest=Path(d.name)/"test"
        self.diag=dict(safe_to_budget=True,previous_hash="mock",reserved=23)
    def runfake(self,invoke=fake,prior=23,active=lambda:True):
        return local.perform(self.dest,self.diag,prior,invoke,active)
    def test_clock(self):
        self.dest.mkdir()
        with patch.object(work,"OUT",self.dest),patch.object(work,"ROOT",self.dest.parent):
            work.save(self.dest/"clock.json",dict(start=time.time(),end=time.time()+9000))
            self.assertEqual(work.status()[0],"WORK")
            work.save(self.dest/"clock.json",dict(start=time.time()-8200,end=time.time()+800))
            self.assertEqual(work.status()[0],"FINAL")
            (self.dest/"STOP").touch()
            self.assertEqual(work.status()[0],"STOP")
    def test_resume(self):
        n=[]
        def meter(path,b=None):
            if b: n.append(b)
            return fake(path,b)
        self.assertEqual(self.runfake(meter,active=lambda:len(n)<9),"CLOCK_STOP")
        self.assertEqual(self.runfake(meter),"COMPLETE")
        self.assertEqual(self.runfake(meter),"COMPLETE")
        self.assertEqual(len(n),48)
        self.assertEqual(work.read(self.dest/"progress.json")["valid"],2)
    def test_retry(self):
        n=[]
        def wrong(path,b=None):
            data=fake(path,b)
            if b:
                n.append(b)
                if len(n)==1: data["message"]["content"]="oops"
            return data
        self.assertEqual(self.runfake(wrong),"COMPLETE")
        self.assertEqual(len(n),49)
    def test_reject(self):
        def bad(path,b=None):
            data=fake(path,b)
            if b: data["message"]["content"]="bad"
            return data
        self.assertEqual(self.runfake(bad),"PARTIAL")
        self.assertEqual(work.read(self.dest/"progress.json")["valid"],0)
        self.assertEqual(work.read(self.dest/"progress.json")["reserved"],12)
    def test_budget(self):
        self.assertEqual(self.runfake(prior=72),"PARTIAL_BUDGET")
        self.assertEqual(work.read(self.dest/"progress.json")["reserved"],24)
        with self.assertRaises(ValueError): self.runfake(prior=0)
    def test_interrupted(self):
        def timeout(path,b=None):
            if b: raise TimeoutError
            return fake(path)
        for f in (timeout,fake):
            self.assertEqual(self.runfake(f),"UNCERTAIN_DO_NOT_REPEAT")
        self.assertEqual(work.read(self.dest/"progress.json")["reserved"],1)
    def test_cause(self):
        self.assertEqual(local.why('{"action":"ask","line":"ok","note":""}',1),"note_missing")
        self.assertEqual(local.why(None,1),"unknown")
        q=local.request(local.p.load_profile(),"B",48001,6,6,[],1)
        self.assertEqual(q["format"]["properties"]["note"]["enum"],[""])
        self.assertNotIn("enum",local.p.SCHEMA["properties"]["note"])
if __name__=="__main__": unittest.main()

