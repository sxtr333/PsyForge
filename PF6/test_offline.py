"""Private temp fixtures only. No HTTP, no clock, no study directory."""
import unittest, tempfile
from pathlib import Path
import pilot as p
import report as r

class Stub:
    def __init__(self,mode="ok"):
        self.n=0
        self.mode=mode
    def __call__(self,q):
        self.n+=1
        if self.mode=="timeout":raise TimeoutError()
        props=q["format"]["properties"]
        x={k:v["enum"][0] for k,v in props.items() if "enum" in v}
        x["line"]="Проверка </script> — №"+str(self.n)
        actions=props["action"]["enum"]
        if "ask" in actions:x["action"]="ask" if q["options"]["seed"]%10==8 else "accept"
        elif "place" in actions and self.mode!="speak":x["action"]="place"
        if "pause" in actions and self.mode=="pause":x["action"]="pause"
        if self.mode=="decline" and "decline" in actions:x["action"]="decline"
        if self.mode=="bad" or (self.mode=="retry" and self.n==1):x={}
        return {"done":True,"model":p.P["model"],"message":{"content":p.dump(x)}}
class Offline(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.d=Path(td.name)/"study"
    def go(self,stub,limit=800):
        return p.run(self.d,"fake",stub,lambda:stub.n<limit,"fixture")
    def test_complete_replay_and_zero(self):
        stub=Stub()
        b=self.go(stub)
        self.assertEqual(stub.n,392)
        self.assertEqual(len(b),12)
        self.assertTrue(all(z["state"]=="complete" for z in b))
        self.assertEqual(len(r.gather(self.d)),16)
        self.assertEqual(sum(bool(x["summary"]["spatial"]) for x in b),4)
        self.assertTrue(r.verify(self.d))
        for z in b:
            self.assertTrue(all(a["end_ms"]==y["start_ms"] for a,y in zip(z["events"],z["events"][1:])))
            for e in z["events"]:
                self.assertTrue(all(0<j<e["id"] for j in e.get("context_refs",[])))
                if z["arm"]!="S":self.assertFalse(e.get("figures"))
        self.go(stub)
        self.assertEqual(stub.n,392)
        out=self.d.parent/"reader"
        a=r.export(self.d,out)
        self.assertTrue(all((v["n"],v["pp"])==(4,0) for v in a["comparisons"]))
        self.assertEqual((out/"index.html").read_text().count("</script>"),1)
    def test_pause_no_estimate(self):
        b=self.go(Stub("pause"))
        self.assertTrue(all(z["state"]=="paused" for z in b))
        self.assertTrue(all(z["pp"] is None for z in r.analyse(b)))
        self.assertTrue(r.verify(self.d))
    def test_resume(self):
        stub=Stub()
        with self.assertRaisesRegex(p.Halt,"TIME_OR_STOP"):self.go(stub,30)
        self.assertTrue(r.verify(self.d))
        self.go(stub)
        self.assertEqual(stub.n,392)
        r.verify(self.d)
    def test_retry(self):
        stub=Stub("retry")
        self.go(stub)
        self.assertEqual(stub.n,393)
        r.verify(self.d)
    def test_bad(self):
        stub=Stub("bad")
        self.assertEqual(self.go(stub),[])
        self.assertEqual(stub.n,8)
        r.verify(self.d)
    def test_reserved_is_not_retried(self):
        stub=Stub("timeout")
        for _ in range(2):
            with self.assertRaisesRegex(p.Halt,"UNCERTAIN"):self.go(stub)
        self.assertEqual(stub.n,1)
    def test_declined(self):
        b=self.go(Stub("decline"))
        self.assertFalse(any(z["summary"]["spatial"] for z in b))
        self.assertTrue(any(e.get("change")=="released" for z in b for e in z["events"]))
    def test_tampering(self):
        self.go(Stub("pause"))
        path=self.d/"61001-S.json"
        x=p.read(path)
        x["events"][0]["line"]="Замена"
        x.pop("sha")
        x["sha"]=p.digest(x)
        p.save(path,x)
        with self.assertRaises(ValueError):r.verify(self.d)
        path=self.d/"attempts"/"0002.json"
        p.save(path,{**p.read(path),"wall_ms":-17})
        with self.assertRaisesRegex(p.Halt,"BAD_HASH"):r.verify(self.d)
if __name__=="__main__":unittest.main()
