"""PF5 catalog and model-boundary checks; no Godot, Ollama or HTTP."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from psyforge.pf5 import catalog


_DATA = Path(__file__).resolve().parents[2] / "PF5" / "data"


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.case = catalog.load_case()
        self.cards = {row["id"]: row for row in self.case["document"]["items"]}

    def test_reference_and_workshop_are_complete_separate_sources(self):
        self.assertEqual(set(self.case), {"document", "workshop", "baseline", "family"})
        self.assertEqual(json.loads(json.dumps(self.case, allow_nan=False)), self.case)
        document, workshop = self.case["document"], self.case["workshop"]
        for key in ("document", "workshop"):
            self.assertEqual(
                self.case[key], json.loads((_DATA / f"{key}.json").read_text(encoding="utf-8"))
            )
        self.assertEqual(document["case_id"], "P-01")
        self.assertEqual(document["doi"], "10.1037/a0035773")
        self.assertEqual(list(self.cards), [f"D{i:02}" for i in range(1, 16)])
        self.assertEqual(self.cards["D05"]["page"], 9)
        self.assertEqual(self.cards["D05"]["kind"], "наблюдение")
        self.assertEqual(self.cards["D06"]["kind"], "интерпретация")
        self.assertNotIn(workshop["request"], json.dumps(document, ensure_ascii=False))
        self.assertEqual(workshop["case_id"], "P-01-LAB")
        self.assertEqual([ch["id"] for ch in workshop["chapters"]], [f"S{i:02}" for i in range(1, 7)])
        for chapter in workshop["chapters"]:
            self.assertLessEqual(set(chapter["links"]), self.cards.keys())
            self.assertLessEqual(set(chapter["roles"]), workshop["roles"].keys())

    def test_baseline_labels_and_citations(self):
        baseline = self.case["baseline"]
        self.assertEqual(
            set(baseline),
            {
                "biography", "family", "past", "parents", "beliefs", "contradictions",
                "responsibility", "others", "self", "emotions", "conflict", "therapy",
                "motivation", "resources",
            },
        )
        ids = []
        seen = set()
        for category, claims in baseline.items():
            with self.subTest(category=category):
                self.assertTrue(any(c["scope"] == "historical" for c in claims))
                self.assertTrue(any(c["scope"] == "t0" and c["provenance"] == "UNKNOWN" for c in claims))
                for claim in claims:
                    ids.append(claim["id"])
                    seen.add(claim["provenance"])
                    self.assertTrue(claim["text"])
                    if claim["citation_ids"]:
                        self.assertEqual(len(claim["citation_ids"]), 1)
                        card = self.cards[claim["citation_ids"][0]]
                        self.assertEqual(claim["scope"], "historical")
                        self.assertEqual(claim["source"], "P-01")
                        self.assertEqual(claim["period"], card["period"])
                        self.assertEqual(claim["source_kind"], card["kind"])
                        self.assertEqual(claim["text"], card["text"])
                    elif claim["provenance"] == "SYNTHETIC":
                        self.assertEqual(claim["scope"], "t0")
                        self.assertEqual(claim["source"], "P-01-LAB")
                        self.assertIn(claim["text"], self.case["workshop"][claim["source_ref"]])
                    else:
                        self.assertEqual(claim["provenance"], "UNKNOWN")
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(seen, {"DOCUMENTED", "INTERPRETATION", "SYNTHETIC", "OBSERVED", "UNKNOWN"})

    def test_late_periods_and_unreported_information_are_not_t0_facts(self):
        claims = [claim for rows in self.case["baseline"].values() for claim in rows]
        by_citation = {}
        for claim in claims:
            for citation in claim["citation_ids"]:
                by_citation[citation] = claim
        self.assertEqual(by_citation["D02"]["source_kind"], "воспоминание")
        self.assertEqual(by_citation["D05"]["provenance"], "OBSERVED")
        self.assertEqual(by_citation["D06"]["provenance"], "INTERPRETATION")
        self.assertEqual(by_citation["D12"]["provenance"], "INTERPRETATION")
        self.assertEqual(by_citation["D14"]["source_kind"], "самоотчёт")
        self.assertEqual(by_citation["D15"]["period"], "Через три года после лечения")
        for cid in ("D09", "D10", "D11", "D13", "D14", "D15"):
            self.assertEqual(by_citation[cid]["scope"], "historical")
        gaps = [c for c in claims if c["scope"] == "historical" and c["provenance"] == "UNKNOWN"]
        self.assertEqual(len(gaps), len(self.case["document"]["unknown"]))
        self.assertTrue(all(c["text"].startswith("В статье не указано:") for c in gaps))

    def test_family_graph_has_no_inferred_relatives_or_unlabelled_edges(self):
        graph = self.case["family"]
        nodes = {node["id"]: node for node in graph["nodes"]}
        self.assertEqual(set(nodes), {"F-client", "F-father", "F-mother", "F-family-followup"})
        rows = graph["edges"] + graph["nodes"]
        self.assertEqual(len({row["id"] for row in rows}), len(rows))
        for row in rows:
            self.assertEqual(row["scope"], "historical")
            self.assertEqual(row["source"], "P-01")
            self.assertIn(row["origin"], {"DOCUMENTED", "OBSERVED", "INTERPRETATION"})
            self.assertTrue(row["citation_ids"])
            self.assertLessEqual(set(row["citation_ids"]), self.cards.keys())
        for edge in graph["edges"]:
            self.assertIn(edge["from"], nodes)
            self.assertIn(edge["to"], nodes)
        closeness = next(row for row in graph["edges"] if row["citation_ids"] == ["D12"])
        self.assertEqual(closeness["origin"], "INTERPRETATION")
        self.assertEqual(nodes["F-family-followup"]["citation_ids"], ["D15"])

    def test_callers_cannot_mutate_another_view(self):
        self.case["document"]["items"][0]["text"] = "modified"
        self.case["workshop"]["chapters"][0]["title"] = "modified"
        self.case["baseline"]["family"].clear()
        self.case["family"]["nodes"].clear()
        original = catalog.load_case()
        self.assertNotEqual(original["document"]["items"][0]["text"], "modified")
        self.assertEqual(original["workshop"]["chapters"][0]["title"], "Пустое кресло")
        self.assertTrue(original["baseline"]["family"])
        self.assertTrue(original["family"]["nodes"])

    def test_source_symlink_cannot_escape_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            data = root / "PF5" / "data"
            data.mkdir(parents=True)
            (data / "document.json").symlink_to(_DATA / "document.json")
            with patch.object(catalog, "_PROJECT_ROOT", root):
                with self.assertRaisesRegex(ValueError, "source leaves project"):
                    catalog.load_document()

    def test_role_projection_is_a_small_allowlist(self):
        workshop = self.case["workshop"]
        expected = {"profile": workshop["profile"], "request": workshop["request"]}
        self.assertEqual(catalog.role_prompt_projection("client"), expected)
        self.assertEqual(catalog.role_prompt_projection("guide"), {})
        self.assertEqual(
            catalog.role_prompt_projection("guide", request_agreed=True),
            {"request": workshop["request"]},
        )
        for role in ("representative", "staff"):
            self.assertEqual(catalog.role_prompt_projection(role, request_agreed=True), {})
        with self.assertRaises(ValueError):
            catalog.role_prompt_projection("father_image")
        with self.assertRaises(ValueError):
            catalog.role_prompt_projection("guide", request_agreed="true")

    def test_no_document_later_scene_or_private_data_in_role_projections(self):
        marker = "FUTURE_PRIVATE_MARKER"
        workshop = self.case["workshop"]
        workshop["private_note"] = marker
        workshop["chapters"][0]["outside"] = marker
        workshop["chapters"][0]["recall"] = marker
        workshop["chapters"][-1]["opening"] = marker
        self.cards["D15"]["text"] = marker
        forbidden = re.compile(r"Энди|P-01|D\d{2}|S0[1-6]|10\.1037|Chakhssi|" + marker, re.I)
        with patch.object(catalog, "load_workshop", return_value=workshop), patch.object(
            catalog, "load_document", side_effect=AssertionError("Model cannot read the document")
        ):
            for role in ("client", "guide", "representative", "staff"):
                with self.subTest(role=role):
                    projected = catalog.role_prompt_projection(role, request_agreed=True)
                    serialized = json.dumps(projected, ensure_ascii=False)
                    self.assertIsNone(forbidden.search(serialized))
                    for card in self.cards.values():
                        self.assertNotIn(card["text"], serialized)


if __name__ == "__main__":
    unittest.main()
