import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from psyforge.studio import jobs, scale_status as status


class Status(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.key = "a"*32
        (self.root/"jobs").mkdir()
        self.path = self.root/"jobs"/(self.key+".json")

    def create(self):
        task = dict(params=status.plan(0), model=status.DEFAULT, digest=status.DIGEST, series=True,
                    id=self.key, state="running", method=0, day=3, part="training",
                    error="secret", branch="secret", lines=["secret"], reused=10000)
        jobs.persist(self.path,task)
        with closing(sqlite3.connect(self.path.with_suffix(".sqlite"))) as db, db:
            db.execute("CREATE TABLE choices (body TEXT)")
            db.execute("INSERT INTO choices VALUES ('secret')")
        return task

    def test_missing_bad_database_and_tampering(self):
        self.assertEqual(status.snapshot(self.root), {})
        self.assertFalse((self.root/"worker.lock").exists())
        task = self.create()
        task["params"]["count"] = 9999
        jobs.persist(self.path,task)
        self.assertEqual(status.snapshot(self.root), dict(state="unavailable"))
        task["params"] = status.plan(0)
        jobs.persist(self.path,task)
        self.path.with_suffix(".sqlite").write_bytes(b"not a database")
        self.assertEqual(status.snapshot(self.root), dict(state="unavailable"))

    def test_lock_and_private_fields(self):
        try:
            import fcntl
        except ImportError:
            self.skipTest("Linux only")
        task = self.create()
        with (self.root/"worker.lock").open("a") as lock:
            self.assertEqual(status.summary(self.root)["state"],"interrupted")
            fcntl.flock(lock,fcntl.LOCK_EX)
            data = status.summary(self.root)
            self.assertEqual(data["state"],"running")
            self.assertEqual((data["answers"],data["main"],data["neutral"]),(1,1,0))
            self.assertNotIn("secret",json.dumps(data))
            (self.root/"PAUSE").touch()
            self.assertEqual(status.summary(self.root)["state"],"pausing")
        task.update(state="paused", method=3, day=6, done=2, part="neutral")
        jobs.persist(self.path,task)
        data = status.summary(self.root)
        self.assertEqual((data["state"],data["main"],data["neutral"]),("paused",504,112))

    def test_all_positions(self):
        completed = 0
        for phase, part in enumerate(status.PARTS):
            t = dict(state="running",part=part,done=phase)
            self.assertEqual(status.position(t),(completed,None))
            for method in range(8):
                for day in range(44):
                    t.update(method=method,day=day)
                    self.assertEqual(status.position(t)[0],completed)
                    completed += int(method < 7 and 2 <= day < 38)
            t.update(done=phase+1)
            self.assertEqual(status.position(t),(completed,None))
        self.assertEqual(completed,756)

    def test_stage_boundary(self):
        queue=jobs.Queue(self.root,lambda:{status.DEFAULT:status.DIGEST})
        def create(root,p,update,actor,key):
            update(dict(part="training",done=0,seed=92600))
            update(dict(method=7,day=43,count=44,branch="Без терапии"))
            update(dict(part="training",done=1))
            update(dict(part="validation",done=1,seed=92601))
            self.boundary=queue.get(key)
            raise jobs.Paused()
        with patch.object(jobs.studies,"create",side_effect=create):
            queue.start(status.plan(0),True)
            queue.thread.join(5)
        self.assertNotIn("day",self.boundary)
        self.assertNotIn("branch",self.boundary)
        self.assertEqual(status.position(self.boundary),(252,None))
