import unittest, json
from pathlib import Path
if __package__:
    from . import example as e
else:
    import example as e
class Contract(unittest.TestCase):
    def test_content(self):
        doc=json.loads((Path(__file__).parent/"data/document.json").read_text())
        facts={v["id"] for v in doc["items"]}
        self.assertEqual(len(facts),15)
        self.assertEqual(len(e.DATA["chapters"]),6)
        for c in e.DATA["chapters"]:
            self.assertTrue(set(c["links"])<=facts)
            self.assertTrue(set(c["roles"])<=e.DATA["roles"].keys())
    def test_shared_prefix(self):
        a,b=e.play(),e.play("B","hold","wait")
        self.assertEqual(a["prefix_sha"],b["prefix_sha"])
        self.assertNotEqual(a["sha"],b["sha"])
        world=lambda r:[(x["world_id"],x["line"]) for x in r["events"] if x["kind"]=="world"]
        self.assertEqual(world(a),world(b))
    def test_action_and_consequence(self):
        a,b=e.play(),e.play(later="wait")
        self.assertEqual(a["events"][-1]["quote"],b["events"][-1]["quote"])
        self.assertNotEqual(a["outcome"]["receipt"],b["outcome"]["receipt"])
    def test_no_forced_advantage(self):
        for d in ("ask","hold","pause","finish"):
            self.assertEqual(e.play("A",d)["outcome"],e.play("B",d)["outcome"])
    def test_no_role(self):
        for x in [e.play(accept=False),e.play(consent=False)]:
            self.assertFalse(any(y["kind"] in ("assign","observation","release") for y in x["events"]))
    def test_stop(self):
        for x in ("pause","finish"):
            self.assertFalse(e.play(decision=x)["outcome"]["recall"])
    def test_bad_positions(self):
        for pos in [(0,0),(0,4),(float("nan"),1)]:
            with self.assertRaises(ValueError):e.play(pos=pos)
    def test_invalid_role(self):
        with self.assertRaises(ValueError):e.play(role="intruder")
    def test_no_future(self):
        r=e.play()
        self.assertEqual(e.view(r,1)[-1]["kind"],"world")
        d=e.view(r,1)
        d[0]["line"]="x"
        self.assertNotEqual(e.view(r,1)[0]["line"],"x")
    def test_no_permission(self):
        self.assertFalse(any("quote" in r for r in e.play(return_ok=False)["events"]))
    def test_no_channel(self):
        r=e.play(channel=False)
        self.assertFalse(r["outcome"]["receipt"])
        self.assertTrue(any(x["kind"]=="undelivered" for x in r["events"]))
        self.assertFalse(any(x["kind"]=="receipt" for x in r["events"]))
    def test_survey(self):
        variants=e.survey()
        self.assertEqual(len(variants),96)
        for r in variants:
            for x in r["events"]:
                self.assertTrue(all(k<x["id"] for k in x["parents"]))
                if x["kind"]=="recall":
                    self.assertEqual(x["quote"],r["events"][x["quote_ref"]-1]["line"])
            self.assertEqual(r["sha"],e.digest({k:v for k,v in r.items() if k!="sha"}))
if __name__=="__main__":unittest.main()

