import hashlib
import json
from pathlib import Path
import unittest

from psyforge.studio import course
from tools import studio_association as study

ROOT=Path(__file__).resolve().parents[1]
DOCS=ROOT/"docs/studio/v7"


class PublishedAssociation(unittest.TestCase):
    def test_plan_and_counts(self):
        hashes=(DOCS/"association-plan.sha256").read_text().splitlines()
        expected=["docs/studio/v7/association-plan.md","psyforge/studio/association.py",
                  "tools/studio_association.py","tools/studio_symbols.py"]
        self.assertEqual(len(hashes),len(expected))
        for line,filename in zip(hashes,expected):
            stamp,name=line.split()
            self.assertEqual(name,filename)
            self.assertEqual(stamp,hashlib.sha256((ROOT/filename).read_bytes()).hexdigest())
        data=json.loads((DOCS/"symbols-association.json").read_bytes())
        self.assertEqual(data,study.report(data["rows"]))
        self.assertEqual([(r["visit"],r["choice"]) for r in data["rows"]],
                         [(v,k) for v in (13,14,16,18,23,24) for k in ([2] if v==23 else [2,3])])
        draws=set()
        allowed={"draw","stamp","intent","stop","refusal","named","explicit","retries"}
        for arm in study.ARMS:
            count=data[arm]
            self.assertEqual(sum(count[k] for k in ("match","different","unnamed","stop","refusal")),11)
            self.assertLessEqual(count["explicit"],count["match"])
            self.assertEqual(sum(count["symbols"].values()),count["match"])
            for row in data["rows"]:
                record=row[arm]
                self.assertEqual(set(record),{"first","answers","decision"})
                signals=list(record["answers"].values())
                if record["first"]:
                    signals.append(record["first"])
                for s in signals:
                    self.assertEqual(set(s),allowed)
                    self.assertNotIn(s["draw"],draws)
                    draws.add(s["draw"])
                    self.assertRegex(s["stamp"],"^[a-f0-9]{64}$")
                    self.assertIn(s["intent"], (*course.SYMBOLS,study.assay.FREE,study.assay.STOP,study.assay.SKIP))
                if any(s["stop"] for s in signals):
                    self.assertEqual(record["decision"],"stop")
                elif any(s["refusal"] for s in signals):
                    self.assertEqual(record["decision"],"refusal")
                if record["decision"]=="match":
                    pair=record["answers"]
                    self.assertTrue(all(s["named"] for s in pair.values()))
                    self.assertEqual(pair["forward"]["intent"],pair["reverse"]["intent"])
