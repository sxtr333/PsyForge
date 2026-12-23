import unittest
from unittest.mock import patch
from psyforge.studio.model import trajectory, series, summarize
from psyforge.studio.__main__ import parameters


class Studio(unittest.TestCase):
    def test_paired(self):
        run = trajectory()
        self.assertEqual(run, trajectory())
        branches = run["branches"]
        self.assertEqual(8, len(branches))
        for rows in zip(*(b["episodes"] for b in branches)):
            self.assertEqual(1, len({(e["event"], e["load"]) for e in rows}))
            self.assertFalse(rows[-1]["frames"])
            self.assertIsNone(rows[-1]["experience"])
        for branch in branches:
            episodes = branch["episodes"]
            self.assertEqual(branches[0]["episodes"][0]["before"], episodes[0]["before"])
            for i, e in enumerate(episodes[1:], 1):
                self.assertEqual(episodes[i-1]["after"], e["before"])
                if e["prior"] is not None:
                    prev = episodes[e["prior"]]
                    self.assertEqual(e["who"], prev["who"])
                    self.assertEqual(e["memory"], prev["answer"])
                if e["frames"]:
                    self.assertIn(episodes[i-1]["experience"], e["frames"][-2]["line"])

    def test_role_visibility(self):
        calls = []
        def choose(model, visible, seed, *args):
            calls.append(visible)
            return 0
        with patch("psyforge.studio.model.local_choice", choose):
            trajectory(count=2, model="test")
        self.assertEqual(len(calls), 60)
        for v in calls:
            if v["role"] != "Клиент":
                self.assertFalse(set(v) & {"state","emotion","memory","conflict","tension","experience"})
            if v["role"] in ("Ведущая","Терапевт"):
                self.assertNotIn("trust", v)
                self.assertNotIn("figures", str(v["heard"]))

    def test_totals(self):
        totals = summarize(series(9, 3, 20, -1))
        self.assertEqual([60]*8, [sum(c.values()) for c in totals])
        with self.assertRaises(ValueError):
            parameters(dict(seed=2, count=501, variant=0, repeats=10))

    def test_validation(self):
        from psyforge.studio.model import investigate
        r = investigate(31, 4, 6, 0)
        self.assertEqual(35, r["first"])
        self.assertEqual(2, len(set(r["candidate"])))
        self.assertEqual(r["validation"][-1], summarize(series(35, 4, 6, 0))[-1])
        for totals in r["validation"]:
            self.assertEqual(sum(totals.values()), 24)

    def test_no_transfer_negative_control(self):
        for seed in range(10):
            branches = trajectory(seed, 16, enable_transfer=False)["branches"]
            for row in zip(*(b["episodes"] for b in branches)):
                for key in ("before", "after", "line", "answer", "trust", "perception", "action"):
                    self.assertTrue(all(e[key] == row[-1][key] for e in row), (seed,key))

    def test_protocol_coverage_and_no_future(self):
        from psyforge.studio.protocols import GUIDES
        from psyforge.studio.model import SITUATIONS
        changed = [("СЕКРЕТ", *SITUATIONS[0][1:])]
        for i,b in enumerate(trajectory(count=1, situations=changed)["branches"]):
            e = b["episodes"][0]
            self.assertNotIn("СЕКРЕТ", str(e["frames"]))
            if i != 7:
                self.assertEqual(list(dict.fromkeys(f["phase"] for f in e["frames"])),
                                 GUIDES[e["session"]["tech"]]["stages"])
                self.assertTrue(GUIDES[e["session"]["tech"]]["links"])

    def test_voice_validation(self):
        from psyforge.studio.model import validated_speech
        for line in (None, "Да。晚", "<svg>", "42"):
            self.assertEqual((0, "Ответ", "Запасная реплика"), validated_speech(0,line,["Ответ"]))
        self.assertEqual((0,"Я не уверен.","Ollama"), validated_speech(0,"Я не уверен.",["Ответ"]))

    def test_pair_counts_and_plans(self):
        from psyforge.studio.model import investigate
        r = investigate(42, 8, 8, 0)
        for p in r["pairs"]:
            self.assertEqual(8, p["less"]+p["equal"]+p["more"])
            self.assertLessEqual(p["aligned"], p["observable"])
            self.assertLessEqual(p["observable"],p["plans"])
        self.assertEqual(8,r["pairs"][-1]["equal"])
        self.assertEqual(0,r["pairs"][-1]["plans"])

    def test_autonomous_private_views_and_stop(self):
        def choose(model, view, seed, options):
            if view["role"] in ("Ведущая", "Терапевт"):
                self.assertNotIn("recent", view)
                self.assertNotIn("state", view)
                return 0,"Вопрос","Ollama"
            if "recent" in view:
                return 1, "Я хочу остановиться.", "Ollama"
            return 0,"Ответ","Ollama"
        with patch("psyforge.studio.model.local_choice", choose):
            r = trajectory(count=2,model="test",autonomous=True)
        for b in r["branches"][:-1]:
            for e in b["episodes"]:
                self.assertEqual(e["session"]["outcome"],"Остановка")
                self.assertIsNone(e["session"]["skill"])
                self.assertEqual(e["frames"][-1]["line"],"Я хочу остановиться.")
                self.assertTrue(all(f["phase"]==e["frames"][0]["phase"] for f in e["frames"]))

    def test_published_events_are_public_and_match_saved(self):
        public=[]
        run=trajectory(count=3, observe=public.append)
        expected=[]
        for branch in run["branches"]:
            for index,e in enumerate(branch["episodes"]):
                for f in e["frames"]:
                    expected.append(f["line"])
                expected.extend([e["line"],e["answer"]])
        self.assertEqual(expected,[item["line"] for item in public])
        for item in public:
            self.assertFalse({"state","history","memory","trust","conflict"} & item.keys())

    def test_intervals_are_paired_and_no_skill_for_declining(self):
        with patch("psyforge.studio.model.local_choice", return_value=1):
            branches=trajectory(count=4,model="test")["branches"]
        for rows in zip(*(b["episodes"] for b in branches)):
            for e in rows:
                self.assertEqual(e["interval"],rows[-1]["interval"])
                self.assertEqual(e["after"],rows[-1]["after"])
                self.assertIsNone(e["session"]["skill"])

    def test_retry_malformed_ollama_answer(self):
        import io
        from psyforge.studio.model import local_choice
        with patch("psyforge.studio.model.urlopen", side_effect=[
            io.BytesIO(b'{"response":"{"}'),
            io.BytesIO(b'{"response":"{\\"action\\":1}"}')
        ]) as send:
            self.assertEqual((1,"Нет","Запасная реплика"), local_choice('test',{'role':'Клиент'},0,['Да','Нет']))
            self.assertEqual(2,send.call_count)

    def test_uncorroborated_intention(self):
        from psyforge.studio.protocols import plan_evidence
        self.assertFalse(plan_evidence(2, "Давайте поговорим о ваших чувствах."))
        self.assertTrue(plan_evidence(2, "Я уточню, что произошло."))
