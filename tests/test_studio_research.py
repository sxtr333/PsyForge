"""Acceptance checks for the longitudinal experiment, persistence and evaluation."""
import csv
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from psyforge.studio import studies, blind, model
from psyforge.studio.__main__ import parameters
from psyforge.studio.space import ROLES


class Longitudinal(unittest.TestCase):
    def test_calendar_and_three_phases(self):
        run=model.trajectory(7,30,baseline=5,followup=5,cadence=2)
        studies.verify_run(run)
        for i,b in enumerate(run["branches"]):
            events=b["episodes"]
            self.assertEqual(len(set(e["event"] for e in events[:12])),12)
            self.assertEqual([j for j,e in enumerate(events) if e["frames"]],
                             [] if i==7 else list(range(5,25,2)))
            self.assertEqual([e["phase"] for e in events],["до"]*5+["курс"]*20+["после"]*5)
            for a,c in zip(events,events[1:]):
                self.assertEqual(a["date"]+a["interval"]["days"],c["date"])
            for index,e in enumerate(events):
                s=e["session"]
                if s["remembered"]:
                    source=events[s["remembered"]["day"]]
                    self.assertLessEqual(s["remembered"]["day"],index)
                    self.assertEqual(s["remembered"]["line"],source["experience"])
                    self.assertLessEqual(e["date"]-source["date"],28)

    def test_no_future_or_branch_leak(self):
        short=model.trajectory(71,12)
        long=model.trajectory(71,30,combination=[5,3])
        for i,b in enumerate(short["branches"]):
            if i!=6:
                self.assertEqual(b["episodes"],long["branches"][i]["episodes"][:12])
        self.assertIsNot(short["branches"][0]["episodes"][0]["after"],short["branches"][1]["episodes"][0]["after"])

    def test_variant_and_interlocutor_history(self):
        a,b=[model.trajectory(53,24,v) for v in (-1,1)]
        self.assertNotEqual(a["profile"],b["profile"])
        def events(r):return r["branches"][7]["episodes"]
        self.assertEqual([e["event"] for e in events(a)],[e["event"] for e in events(b)])
        for k,e in enumerate(events(a)):
            prior=[p for p in events(a)[:k] if p["who"]==e["who"]]
            self.assertEqual(e["counterpart"]["encounters"],len(prior)+1)
            if prior:
                self.assertEqual(e["trust"][0],prior[-1]["trust"][1])
                self.assertEqual(e["counterpart"]["before"],prior[-1]["counterpart"]["after"])

    def test_agent_snapshots(self):
        calls=[]
        def ask(model,view,seed,opts):
            if view["role"] in ROLES:
                calls.append(view)
                self.assertFalse(set(view)&{"state","stress","memory","last","recent"})
                for p in view["places"].values():
                    self.assertEqual(set(p),{"x","z"})
                return 2
            return 0
        with patch("psyforge.studio.model.local_choice",ask):
            r=model.trajectory(13,1,model="test",autonomous=True)
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0]["places"],calls[-1]["places"])
        frames=r["branches"][0]["episodes"][0]["frames"]
        self.assertEqual(len([f for f in frames if f.get("action")=="Остановиться"]),3)

    def test_bounds(self):
        for kwargs in (dict(baseline=9,followup=1),dict(cadence=0),dict(followup=-1)):
            with self.assertRaises(ValueError):
                studies.configure(dict(count=10,**kwargs))
        for bad in (1.1,True,-1,1000000001):
            with self.assertRaises(ValueError):
                parameters(dict(seed=bad,count=30,repeats=3,variant=0))


class Research(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.plan=dict(count=12,baseline=2,followup=3,cadence=2,seed=610,variant=0,repeats=3,
                       endpoint="withdrawals",window="после")

    def test_stored_data_is_not_resimulated(self):
        r=studies.create(self.root,self.plan)
        self.assertEqual(r["totals"]["episodes"],864)
        self.assertEqual(r["neutral_checked"],3)
        self.assertEqual(r["first"],613)
        with patch("psyforge.studio.studies.trajectory",side_effect=AssertionError):
            with closing(studies.open_study(self.root,r["id"])) as db:
                self.assertEqual(studies.integrity(db)["events"],864)
                for part in studies.PARTS:
                    lines=list(studies.download(db,part,"jsonl"))
                    self.assertEqual(len(lines),3)
                    rows=list(csv.DictReader(b"".join(studies.download(db,part,"csv")).decode("utf-8-sig").splitlines()))
                    self.assertEqual(len(rows),288)
                    self.assertEqual(rows[0]["action"],json.loads(lines[0])["branches"][0]["episodes"][0]["action"])
                    self.assertEqual(len(rows[0]),len(studies.HEADER))
        again=studies.create(self.root,self.plan)
        self.assertNotEqual(again["id"],r["id"])
        self.assertEqual(again["fingerprint"],r["fingerprint"])

    def test_sabotaged_table_detected(self):
        r=studies.create(self.root,self.plan)
        with closing(sqlite3.connect(self.root/(r["id"]+".sqlite"))) as db:
            db.execute("UPDATE observations SET action='XXX' WHERE rowid=1")
            with self.assertRaises(ValueError):
                studies.integrity(db)

    def test_interruption_invisible_and_invalid_interval(self):
        def stop(_):
            raise BrokenPipeError
        with self.assertRaises(BrokenPipeError):
            studies.create(self.root,self.plan,stop)
        self.assertFalse(studies.listing(self.root))
        with self.assertRaises(ValueError):
            studies.create(self.root,dict(self.plan,followup=0))
        self.assertIsNone(studies.interval([0]*9)["bounds"])
        self.assertEqual(studies.interval([.1]*10)["bounds"],[.1,.1])

    def test_custom_composition_and_neutral(self):
        r=studies.create(self.root,dict(self.plan,order="205"))
        with closing(studies.open_study(self.root,r["id"])) as db:
            o=json.loads(studies.recording(db,"validation",r["first"]))
            self.assertEqual(o["combination"],[2,0,5])
            self.assertEqual([e["session"]["tech"] for e in o["branches"][6]["episodes"] if e["frames"]],[2,0,5,2])
            neutral=json.loads(studies.recording(db,"neutral",r["first"]))
            studies.verify_run(neutral,True)
            neutral["branches"][0]["episodes"][3]["action"]="XXX"
            with self.assertRaises(ValueError):
                studies.verify_run(neutral,True)

    def test_two_step_evaluation(self):
        with self.assertRaises(ValueError):
            blind.predict([dict(blind.EXAMPLE[0],action="Уйти")])
        f=blind.predict(blind.EXAMPLE,draws=4)
        key=blind.seal(self.root,f)
        self.assertFalse("actual" in json.dumps(f))
        with self.assertRaises(ValueError):
            blind.reveal(self.root,key,blind.LABELS[:1])
        report=blind.reveal(self.root,key,blind.LABELS)
        self.assertGreaterEqual(report["brier"],0)
        self.assertLessEqual(report["brier"],2)
        with self.assertRaises(ValueError):
            blind.reveal(self.root,key,[dict(e,action="Уйти") for e in blind.LABELS])
        (self.root/(key+".json")).write_text("{}")
        with self.assertRaises(ValueError):
            blind.reveal(self.root,key,blind.LABELS)

    def test_score_uniform(self):
        p={"predictions":[{"id":"case","frequencies":[.25]*4}],"example":False}
        r=blind.score(p,[{"id":"case","action":"Взять паузу"}])
        self.assertEqual((r["brier"],r["ties"],r["unambiguous_hits"]),(.75,1,0))


class Patterns(unittest.TestCase):
    def test_overlapping_windows_and_isolation(self):
        from psyforge.studio.patterns import transitions
        rows = [(1, 0, 4, i+1, "после" if i>=2 else "курс", action, 4)
                for i, action in enumerate("ABAACCDB")]
        rows.extend([(2, 0, 4, 1, "до", "D", 1), (2, 1, 4, 2, "до", "A", 3),
                     (2, 1, 5, 3, "до", "D", 3)])
        first, second = transitions(rows, 2)
        self.assertEqual(first["triples"], 6)
        self.assertEqual(first["changed"], 4)
        self.assertEqual((first["returned"], first["retained"], first["other"]), (1, 2, 1))
        self.assertEqual(first["after_returns"], 1)
        self.assertEqual([x["episode"] for x in first["example"]["sequence"]], [1, 2, 3])
        self.assertEqual(second["triples"], 0)

    def test_verified_validation_only(self):
        from psyforge.studio.patterns import report
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            m = studies.create(root, dict(seed=12, repeats=2, count=36, variant=0, followup=5))
            with closing(studies.open_study(root, m["id"])) as db:
                result = report(db)
            for branch in result["branches"]:
                self.assertEqual(branch["triples"], 24)
                if branch["example"]:
                    self.assertIn(branch["example"]["seed"], (14, 15))
