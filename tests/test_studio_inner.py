"""Controlled role inputs. No generated line or profile here is a human reference."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from psyforge.studio import mind, studies
from psyforge.studio.actors import sha

EVENT = [("Отец перенёс встречу.", "Отец", "D06")]


class Roles:
    model = "test"
    digest = "fixture"

    def __init__(self):
        self.private, self.public = [], []
        self.days = {}

    def emit(self, progress):
        self.day = progress["day"]
        self.method = progress["method"]

    def ask(self, role, task, view, codes, seed):
        if role == "Клиент":
            self.private.append((self.method, self.day, deepcopy(view)))
            # Illustrative decision policy, letting us inspect the effect of the input.
            unresolved = any(m["впечатление"] == mind.MEANING[2] and not m["сейчас"]
                             for m in view["воспоминания"])
            code = 2 if unresolved else (
                1 if view["защитный_импульс"] != "явного импульса нет" else 0)
            line = f"Выбираю {codes[code]}"
            feeling = "спокойствие"
        else:
            self.public.append((self.method, self.day, deepcopy(view)))
            code = 3 if self.day % 2 == 0 else 0
            line = f"Ответ {self.day}"
            feeling = "стыд"
        return dict(role=role, line=line, feeling=feeling, code=code, voice="Ollama", intent=codes[code],
                    draw=sha(str((role, seed, view))))


def simulate(actor, count=4, **options):
    """The same mock pause at every consultation isolates the life model."""
    def fake_session(actor, tech, seed, personal, previous):
        actor.days[actor.method, actor.day] = deepcopy(personal["проба"])
        previous.append(dict(tech=tech))
        frame=dict(role="Клиент", voice="Ollama", line="Пока остановимся.", feeling="усталость", draw=sha("stop"))
        return [frame], None, dict(tech=tech, skill=None, outcome="Остановка", assessment=None)
    with patch.object(mind, "session", side_effect=fake_session):
        return mind.matched_lives(actor, seed=39, count=count, events=EVENT, **options)


class InnerTests(unittest.TestCase):
    def test_variant_same_inside_every_fork_but_changes_private_context(self):
        starts, perceptions, actions = [], [], []
        for v in (-1, 0, 1):
            actor = Roles()
            run = simulate(actor, variant=v, baseline=1)
            studies.verify_run(run)
            e = run["branches"][-1]["episodes"][0]
            self.assertTrue(all(b["episodes"][0] == e for b in run["branches"]))
            starts.append(e["before"])
            perceptions.append(e["perception"])
            actions.append(e["action"])
            view = actor.private[0][2]
            for key, field in (("чувства","feeling"), ("конфликт","conflict"), ("защитный_импульс","defense"),
                               ("важно_сейчас","need"), ("ценю","value"), ("восприятие","perception")):
                self.assertEqual(view[key], e["inner"][field])
            self.assertIn(" и ", view["чувства"])
        self.assertEqual([s["rejection"] for s in starts], [41, 54, 67])
        self.assertGreater(len(set(perceptions)), 1)
        self.assertNotEqual(actions[0], actions[-1])

    def test_no_private_context_or_cross_branch_transfer(self):
        actor = Roles()
        run = simulate(actor, count=8, enable_transfer=False)
        studies.verify_run(run, neutral=True)
        for method, day, view in actor.public:
            self.assertEqual(set(view), {"ситуация","услышано","цель","стиль","доверие","настроение","разговоры"})
            self.assertEqual(len(view["разговоры"]), min(day, 4))
        for method, day, view in actor.private:
            self.assertNotIn("что_я_сказал_на_встрече", view)
            self.assertNotIn("доверие", view)
            self.assertNotIn("настроение", view)
            for m in view["воспоминания"]:
                self.assertLess(int(m["ответ"].split()[-1]), day)
        self.assertTrue(all(b["episodes"][1]["after"] == run["branches"][7]["episodes"][1]["after"]
                            for b in run["branches"]))

    def test_trials_only_include_events_since_previous_meeting(self):
        actor = Roles()
        r = simulate(actor, count=24, baseline=2, cadence=10)
        self.assertEqual(actor.days[0,2], [])
        for i in (12,22):
            trials = actor.days[0,i]
            self.assertEqual([t["day"] for t in trials], list(range(i-8,i)))
            for t in trials:
                self.assertEqual(set(t), {"day","event","action","line","answer","emotion"})
                self.assertEqual(t["answer"], r["branches"][0]["episodes"][t["day"]]["answer"])

    def test_reinterpretation_is_non_mutating_with_dated_evidence(self):
        short = simulate(Roles(), count=2)["branches"][7]["episodes"]
        long = simulate(Roles(), count=6)["branches"][7]["episodes"]
        self.assertEqual(long[:2], short)
        before = deepcopy(long)
        retrieved = mind.recall(long, "Отец", "D06", long[2]["date"])
        self.assertEqual(retrieved, long[2]["memories"])
        m = next(m for m in retrieved if m["day"] == 0)
        self.assertEqual((m["response"], m["evidence"]), (short[0]["answer"], 1))
        self.assertEqual(m["interpretation"], short[0]["inner"]["imprint"]["interpretation"])
        self.assertTrue(m["revision"])
        self.assertIsNone(short[1]["memories"][0]["revision"])
        self.assertEqual(before, long)

    def test_forgetting_relevance_and_recall_ablation(self):
        actor, ablated = Roles(), Roles()
        es = simulate(actor, variant=1)["branches"][7]["episodes"]
        off = simulate(ablated, variant=1, enable_recall=False)["branches"][7]["episodes"]
        self.assertEqual(es[1]["before"], off[1]["before"])
        self.assertNotEqual(es[1]["tension"], off[1]["tension"])
        self.assertNotEqual(es[1]["action"], off[1]["action"])
        self.assertEqual(es[0]["action"], es[2]["action"])
        self.assertLess(es[0]["trust"][1], es[0]["trust"][0])
        self.assertGreater(es[0]["after"]["rejection"], es[0]["before"]["rejection"])
        self.assertLess(es[1]["after"]["rejection"], es[1]["before"]["rejection"])
        self.assertTrue(all(not v["воспоминания"] and v["воспоминание"] == mind.ANCHORS["D06"]
                            for _, _, v in ablated.private))
        first = es[:1]
        self.assertEqual(mind.recall(first, "Коллега", "D03", 2), [])
        self.assertTrue(mind.recall(first, "Коллега", "D06", 2)[0]["topic"])
        self.assertTrue(mind.recall(first, "Отец", "D03", 2)[0]["match"])
        self.assertGreater(mind.strength(first[0], 2), mind.strength(first[0], 41))
        recent = mind.recall(first, "Отец", "D06", 2)
        forgotten = mind.recall(first, "Отец", "D06", 200)
        self.assertEqual(forgotten, [])
        args = (simulate(Roles())["profile"], es[0]["before"], dict(load=20, noise=0), "D06")
        self.assertGreater(mind.appraisal(*args, recent)["tension"], mind.appraisal(*args, forgotten)["tension"])
        weak = deepcopy(first[0])
        weak["inner"]["imprint"]["pressure"] = 0
        self.assertLess(mind.strength(weak, 41), mind.strength(first[0], 41))

    @unittest.skipUnless(shutil.which("node"), "requires node to render ES module")
    def test_inner_markup_and_recurrence(self):
        run = simulate(Roles(), variant=1)
        events = run["branches"][7]["episodes"]
        events[2]["line"] = '<em onclick="x()">hello</em>'
        events[3]["event"] = "future marker"
        code = """
            import assert from 'node:assert/strict'
            import fs from 'node:fs'
            const mod = fs.readFileSync('psyforge/studio/static/inner.js').toString('base64')
            const {inner,changes} = await import('data:text/javascript;base64,' + mod)
            const run = JSON.parse(fs.readFileSync(0,'utf-8'))
            const html = inner(run,7,2)
            assert(html.includes('trace:7:1') && html.includes('trace:7:0'))
            assert(html.includes('Новый взгляд') && html.includes('возвратов 1'))
            assert(html.includes('&lt;em') && !html.includes('<em') && !html.includes('future marker'))
            const events = run.branches[7].episodes
            assert.deepEqual(changes(events).slice(0,3).map(r=>r.status), ['первый','смена','возврат'])
            events[2].who = 'Мать'
            assert.equal(changes(events)[2].status, 'первый')
            delete events[0].inner
            assert.equal(inner(run,7,0), '')
        """
        p = subprocess.run(["node","--input-type=module","-e",code], input=json.dumps(run),
                           cwd=Path(__file__).resolve().parents[1], text=True, capture_output=True)
        self.assertEqual(p.returncode,0,p.stderr)
