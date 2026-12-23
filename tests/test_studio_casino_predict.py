"""Only synthetic local responses, no Ollama or GPU."""
from pathlib import Path
import tempfile
import unittest
import json
from tools import studio_casino_predict as p
from tests.test_studio_casino import c, sample


class CasinoPrediction(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.inputs,self.review=c.prepare(sample())
        self.requests=[]
        self.reply='{"percent":73}'
        self.plan=p.config(self.api)

    def api(self,path,body=None):
        if path=="tags":
            return {"models":[dict(name=p.MODEL,digest="f"*64)]}
        if path=="version":
            return dict(version="test")
        self.assertEqual(path,"generate")
        self.requests.append(body)
        return dict(done=True,model=p.MODEL,done_reason="stop",response=self.reply)

    def test_roundtrip(self):
        outputs=[]
        for run in ("run1","run2"):
            folders={}
            self.requests.clear()
            for arm in c.ARMS:
                self.requests.clear()
                folders[arm]=self.root/(run+arm)
                p.predict(self.plan,arm,self.inputs[arm],folders[arm],self.api)
                for req in self.requests:
                    values=json.loads(req["prompt"].removeprefix(p.TASK))
                    self.assertEqual(set(values),{"priorities"} if arm=="context" else
                                     {"priorities","big_five","svo"})
                    self.assertNotIn("context",req)
            outputs.append(p.merge(self.plan,self.inputs,folders))
        self.assertEqual(outputs[0],outputs[1])
        sealed=c.predictions(self.inputs,outputs[0])
        self.assertTrue(c.evaluate(self.review,sealed)["synthetic"])
        self.assertEqual(set(outputs[0]["profile"].values()),{.73})
        with self.assertRaises(ValueError):
            p.merge(self.plan,self.inputs,dict.fromkeys(c.ARMS,folders["context"]))
        record=folders["profile"]/"0.json"
        record.write_bytes(p.encode(c.read(record)|dict(request="x")))
        with self.assertRaises(ValueError):
            p.merge(self.plan,self.inputs,folders)

    def test_stop_if_invalid(self):
        for i,r in enumerate(['{"percent":1,"percent":0}', '{"percent":true}',
                              '{"percent":0.1}', '{"percent":101}', 'xx']):
            self.reply=r
            target=self.root/str(i)
            with self.assertRaises(ValueError):
                p.predict(self.plan,"profile",self.inputs["profile"],target,self.api)
            self.assertTrue((target/"error.json").exists())
            self.assertFalse((target/"complete.json").exists())

    def test_preflight(self):
        for items in (self.inputs["profile"], self.inputs["context"]*2,
                      [self.inputs["context"][0]|dict(labels=True)]):
            with self.assertRaises(ValueError):
                p.predict(self.plan,"context",items,self.root/"run",self.api)
        with self.assertRaises(ValueError):
            p.predict(self.plan|dict(model_digest="0"*64),"profile",self.inputs["profile"],
                      self.root/"run",self.api)
        self.assertFalse(self.requests)
