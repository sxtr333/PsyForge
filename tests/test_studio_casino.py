"""Artificial pairs only, no network or GPU."""
import json
from pathlib import Path
import tempfile
import unittest
from tools import studio_casino as c


def member(n):
    return dict(id=c.digest("speaker",n), big_five=dict.fromkeys(c.TRAITS,4),
                svo="proself",priorities=["food","water","firewood"],
                self_need=[False,False,n%3==0,True])


def sample(n=15):
    return dict(release=c.digest("test"), synthetic=True, approved=True, annotated=True,
                dialogues=[dict(id=c.digest(i),speakers=[member(2*i),member(2*i+1)]) for i in range(n)])


def guesses(review):
    return dict(config=c.digest("settings"), profile=review["labels"].copy(),
                context=dict.fromkeys(review["labels"],0.5))


class Casino(unittest.TestCase):
    def test_isolation(self):
        data=sample()
        data["dialogues"].append(dict(id=c.digest(88),speakers=[member(2),member(35)]))
        data["dialogues"][-2]["speakers"][0]["self_need"]=[]
        plans, r = c.prepare(data)
        self.assertEqual(r["excluded"],dict(overlap=1,no_text=1))
        self.assertEqual((r["train"],r["test"]),(9,5))
        data["dialogues"].reverse()
        for d in data["dialogues"]:
            d["speakers"].reverse()
        self.assertEqual((plans,r), c.prepare(data))
        for d in data["dialogues"]:
            for p in d["speakers"]:
                if p["self_need"]:
                    p["self_need"]=[False]*3+[True]
        inputs, changed=c.prepare(data)
        self.assertEqual(inputs,plans)
        self.assertFalse(any(changed["labels"].values()))
        self.assertNotIn("svo",json.dumps(inputs["context"]))
        self.assertNotIn("self_need",json.dumps(inputs))

    def test_invalid_inputs(self):
        for k in ("approved","annotated"):
            with self.assertRaises(ValueError):
                c.prepare(sample()|{k:False})
        for k,v in (("id","speaker"),("self_need",[None]),("text","No free text"),
                    ("svo","unknown"),("priorities",["food"]*3)):
            data=sample()
            data["dialogues"][0]["speakers"][0][k]=v
            with self.assertRaises(ValueError):
                c.prepare(data)

    def test_forecast(self):
        plans, r=c.prepare(sample(100))
        sealed=c.predictions(plans,guesses(r))
        result=c.evaluate(r,sealed)
        self.assertEqual(result["profile"]["brier"],0)
        self.assertEqual(result["context"]["brier"],.25)
        self.assertLess(result["profile"]["vs_base"]["interval"][1],0)
        self.assertFalse(result["better_on_task"])
        for bad in (False,-1,1.1,float("nan"),float("inf"),None):
            f=guesses(r)
            f["profile"][next(iter(r["labels"]))]=bad
            with self.assertRaises(ValueError):
                c.predictions(plans,f)
        with self.assertRaises(ValueError):
            c.predictions(plans,guesses(r)|dict(context={}))
        plans["context"][0]["priorities"]=["water","food","firewood"]
        with self.assertRaises(ValueError):
            c.predictions(plans,guesses(r))

    def test_seal(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"file.json"
            f.write_text('{"a":1}')
            stamp=c.digest(c.read(f))
            f.write_text('{"a":0}')
            with self.assertRaises(ValueError):
                c.read(f,stamp)
            f.write_text('{"a":1,"a":0}')
            with self.assertRaises(ValueError):
                c.read(f)
