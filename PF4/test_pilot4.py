import json, tempfile, unittest
from pathlib import Path
if __package__:
    from . import pilot as p
else:
    import pilot as p
def fake(path,b=None):
    if path=="/api/tags": return {"models":[dict(name=p.MODEL,digest="test-only")]}
    req=json.loads(b["messages"][1]["content"])
    x=dict(action="ask",line="Когда именно?",note="Уточняю." if req["exercise"] else "")
    return dict(model=p.MODEL,done=True,message={"content":json.dumps(x)})
class PilotTests(unittest.TestCase):
    def test_pairing_blind(self):
        for seed in p.SEEDS:
            self.assertEqual(sorted(p.deck(seed)),list(range(8)))
            for t,j in enumerate(p.deck(seed)):
                q=[p.request(p.load_profile(),arm,seed,t,j,[]) for arm in p.ARMS]
                self.assertEqual(len(set(p.dumps(r) for r in q)),3 if t<4 else 1)
                row=json.loads(q[0]["messages"][1]["content"])
                self.assertEqual(set(row),{"profile","partner","options","exercise","event","journal"})
                self.assertFalse(any(k in p.dumps(q) for k in ("P-01","Энди","10.1037","BEST","need","winner")))
    def test_run(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/"run"
            r=p.run(out,fake)
            self.assertEqual(len(r),4)
            if __package__:
                from . import pilot_report
            else:
                import pilot_report
            self.assertEqual(pilot_report.report(out),4)
            self.assertEqual(len(list((out/"report").glob("scene-*.json"))),4)
            self.assertEqual(len((out/"turns.jsonl").read_text().splitlines()),96)
            self.assertTrue(all(x["valid"] and set(x["scores"].values())=={.25} for x in r))
            with self.assertRaises(FileExistsError): p.run(out,fake)
    def test_fail_closed(self):
        def bad(path,b=None):
            data=fake(path,b)
            if b: data["message"]["content"]="bad!"
            return data
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)/"run"
            self.assertTrue(all(not x["valid"] and set(x["scores"].values())=={None} for x in p.run(out,bad)))
            self.assertEqual(len((out/"turns.jsonl").read_text().splitlines()),12)
    def test_reject(self):
        for raw in ('{"line":"ok","note":"","action":"ask","action":"ask"}','{"line":"ok","note":"","action":"extra"}','{}','[]'):
            with self.assertRaises(ValueError): p.validate(dict(model=p.MODEL,done=True,message=dict(content=raw)),4)
    def test_no_model(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError): p.run(Path(folder)/"run",lambda path: {"models":[]})

