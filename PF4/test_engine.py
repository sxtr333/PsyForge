"""python3 -B -m unittest discover -s PF4 -p test_engine.py"""
import csv
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import engine as e
else:
    import engine as e


class EngineTest(unittest.TestCase):
    def test_schedule_and_dose(self):
        self.assertTrue(set(e.DEV).isdisjoint(e.EVAL))
        self.assertEqual(len(e.ORDERS), 6)
        for key, order in e.STRATEGIES.items():
            rows = e.simulate(1, key)
            expected = list(order) * 4 if order else [None] * 12
            self.assertEqual([r["exercise"] for r in rows], expected + [None] * 4)
            self.assertTrue(all(0 <= v <= 1 for r in rows for v in r["memory"].values()))
            self.assertTrue(all(r["ok"] == int(r["action"] == event.need)
                                for r, event in zip(rows, e.schedule(1))))
        for texts in e.EVENTS.values():
            self.assertTrue(set(texts[:2]).isdisjoint(texts[2:]))

    def test_target_is_invisible_to_policy(self):
        base = e.simulate(34, e.A)
        events = tuple(replace(ev, need=e.SKILLS[(e.SKILLS.index(ev.need)+1) % 3])
                       for ev in e.schedule(34))
        with patch.object(e, "schedule", return_value=events):
            changed = e.simulate(34, e.A)
        self.assertNotEqual([r["ok"] for r in base], [r["ok"] for r in changed])
        for before, after in zip(base, changed, strict=True):
            for field in ("action", "line", "memory", "exercise"):
                self.assertEqual(before[field], after[field])

    def test_no_future_leak(self):
        before = e.simulate(10, e.A)
        with patch.object(e, "schedule", return_value=e.schedule(10)[:8] + e.schedule(40)[8:]):
            self.assertEqual(e.simulate(10, e.A)[:8], before[:8])

    def test_skill_exchange(self):
        for order in e.ORDERS.values():
            rename = dict(zip(e.SKILLS, order))
            rename["skip"] = "skip"
            events = []
            for ev in e.schedule(2):
                moved = {rename[a]: v for a, v in zip(e.ACTIONS, ev.noise)}
                events.append(replace(ev, cue=rename[ev.cue], need=rename[ev.need],
                                      noise=tuple(moved[a] for a in e.ACTIONS)))
            normal = e.simulate(2, e.A)
            with patch.object(e, "schedule", return_value=tuple(events)):
                changed = e.simulate(2, "-".join(order))
            for x, y in zip(normal, changed, strict=True):
                self.assertEqual(rename[x["action"]], y["action"])
                self.assertEqual(x["ok"], y["ok"])

    def test_order_independence_and_controls(self):
        for seed in range(8):
            expected = {s: e.simulate(seed, s) for s in e.STRATEGIES}
            for s in reversed(e.STRATEGIES):
                self.assertEqual(e.simulate(seed, s), expected[s])
                for world, start in (("placebo", 0), ("no_memory", 12)):
                    actual = e.simulate(seed, s, world)[start:]
                    reference = expected[e.CONTROL][start:]
                    self.assertEqual([r["action"] for r in actual], [r["action"] for r in reference])
                    self.assertEqual([r["memory"] for r in actual], [r["memory"] for r in reference])

    def test_scoring(self):
        rows = [dict(ok=int(i < 12)) for i in range(16)]
        self.assertEqual(e.score(rows), 0)
        rows[-1]["ok"] = 1
        self.assertEqual(e.score(rows), .25)
        with self.assertRaises(ValueError):
            e.score(rows[:-1])
        ab = e.paired([1, 0, 0.5], [0.25, 0.25, 0.5])
        ba = e.paired([0.25, 0.25, 0.5], [1, 0, 0.5])
        self.assertEqual(ab["delta_pp"], -ba["delta_pp"])
        self.assertEqual(ab["ci_pp"], [-v for v in reversed(ba["ci_pp"])])
        self.assertEqual((ab["wins_a"], ab["wins_b"], ab["ties"]), (1, 1, 1))

    def test_a_wins_and_ties(self):
        means = dict.fromkeys(e.STRATEGIES, .5)
        means[e.CONTROL] = 1
        self.assertEqual(e.select(means)["tied_top"], sorted(e.ORDERS))
        means[e.A] = .75
        choice = e.select(means)
        self.assertEqual(choice["winner"], e.A)
        self.assertEqual(choice["b"], choice["rank"][1])

    def test_batch_and_pair_recovery(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sample"
            d = e.run(path)
            self.assertEqual(d["runs"], 15232)
            with self.assertRaises(FileExistsError):
                e.run(path)
            with (path / "pairs.csv").open(encoding="utf-8") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows) * 7, d["runs"])
            self.assertEqual(len({(r["world"], r["seed"]) for r in rows}), len(rows))
            for w in d["worlds"]:
                part = [r for r in rows if r["world"] == w["id"] and r["split"] == "EVAL"]
                self.assertEqual(len(part), 512)
                saved = e.paired([float(r[d["b"]]) for r in part], [float(r[d["a"]]) for r in part])
                for k, v in saved.items():
                    self.assertEqual(w[k], v)
            for s in d["strategies"]:
                self.assertEqual(s["eval"], sum(s["weekly"][-4:]) / 4)
            examples = json.loads((path / "examples.json").read_text(encoding="utf-8"))
            self.assertEqual(examples, d["examples"])
            self.assertEqual(sorted(x["b"] > x["a"] for x in examples), [False, False, True, True])
            for x in examples:
                self.assertEqual(x, e.example(x["seed"], e.A, d["b"]))


if __name__ == "__main__":
    unittest.main()
