import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from psyforge.studio import studies, actors, replay, discovery
from tests.test_studio_agents import fake, PLAN


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.plan=dict(PLAN,order="discover",repeats=2)
        patcher=patch("psyforge.studio.actors.request",side_effect=fake)
        self.network=patcher.start()
        self.addCleanup(patcher.stop)
        self.actor=actors.Interview(":memory:",actors.DEFAULT,"digest")
        self.addCleanup(self.actor.close)

    def test_paired_frozen_and_replay(self):
        events=[]
        r=studies.create(self.root,self.plan,actor=self.actor,progress=events.append)
        freeze=next(i for i,e in enumerate(events) if "commitment" in e)
        self.assertEqual([e["part"] for e in events[:freeze]],["training"]*2)
        self.assertEqual(events[freeze+1]["part"],"validation")
        self.assertEqual(events[freeze]["commitment"],r["discovery"]["commitment"])
        self.assertEqual(len(set(r["candidate"])),2)
        self.assertEqual(sum(r["directions"][7].values()),2)
        with closing(studies.open_study(self.root,r["id"])) as db:
            studies.integrity(db)
            self.network.reset_mock()
            self.assertTrue(replay.reproduce(db)["reproduced"])
            self.network.assert_not_called()
            r["candidate"].reverse()
            with self.assertRaises(ValueError):
                discovery.check(db,r)

    def test_only_training_affects_proposal(self):
        r=studies.create(self.root,self.plan)
        with closing(studies.open_study(self.root,r["id"])) as db:
            import sqlite3
            with closing(sqlite3.connect(":memory:")) as tmp:
                db.backup(tmp)
                tmp.execute("DELETE FROM observations WHERE partition!='training'")
                discovery.check(tmp,r)
                tmp.execute("UPDATE observations SET stress_after=999 WHERE branch=0")
                with self.assertRaises(ValueError):
                    discovery.check(tmp,r)

    def test_two_cycles_and_no_reuse(self):
        first=studies.create(self.root,self.plan,actor=self.actor)
        prior=discovery.continuation(first)
        self.assertEqual(prior["decision"],"reverse")
        self.network.reset_mock()
        for bad in (dict(seed=80),dict(seed=81,variant=-1),dict(seed=81,endpoint="demands")):
            with self.assertRaises(ValueError):
                studies.create(self.root,self.plan|bad|dict(prior=prior),actor=self.actor)
        self.network.assert_not_called()
        second=studies.create(self.root,self.plan|dict(seed=81,prior=prior),actor=self.actor)
        self.assertEqual(second["candidate"],first["candidate"][::-1])
        self.assertEqual(second["discovery"]["plan"]["cycle"],2)
        with closing(studies.open_study(self.root,second["id"])) as db:
            studies.integrity(db)
            self.assertTrue(replay.reproduce(db)["reproduced"])

    def test_recurrences_and_neutral_ties(self):
        r=studies.create(self.root,self.plan|dict(count=40))
        c=r["discovery"]["plan"]["training"]["training_control"]
        self.assertGreater(c["triples"],0)
        self.assertEqual(c["changed"],c["retained"]+c["other"]+c["returned"])
        self.assertEqual(r["directions"][6]["equal"],2)
        with self.assertRaises(ValueError):
            studies.create(self.root,self.plan|dict(count=3))

    def test_replication_is_strict(self):
        r=studies.create(self.root,self.plan)
        for t in [r["estimates"][6]]+r["contrasts"]:
            t["bounds"]=[-3,-1]
        self.assertEqual(discovery.continuation(r)["decision"],"replicate")
        r["contrasts"][1]["bounds"]=[-3,0]
        self.assertEqual(discovery.continuation(r)["decision"],"reverse")
