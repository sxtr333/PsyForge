"""P1.3: подмена ответа на HTTP-пути меняет кадр session.json."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pfkit.contracts import Decision
from psyforge import roles
from psyforge.app import _decide, run_to_directory
from psyforge.config import build_config


class ProviderSessionTests(unittest.IsolatedAsyncioTestCase):
    def _line_tick2_branch_a(self, out: Path) -> str:
        session = json.loads((out / "session.json").read_text(encoding="utf-8"))
        return session["branches"]["A"][2]["line"]

    async def test_http_path_offer_slot_changes_session_frame(self):
        real_decide = _decide

        async def fake_decide(config, actor, view, state, **kw):
            decision = roles.mock(view)
            if view.tick == 2 and actor == "self" and view.allowed == ("offer",):
                decision = Decision(
                    action="offer",
                    slot="20:00",
                    line=decision.line,
                    mood=decision.mood,
                    dx=decision.dx,
                    dz=decision.dz,
                    yaw=decision.yaw,
                )
            return decision, "ollama", ()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mock_dir = root / "mock"
            await run_to_directory(build_config("mock"), 42, mock_dir, probe_local=False)
            mock_line = self._line_tick2_branch_a(mock_dir)

            with patch("psyforge.app._decide", side_effect=fake_decide):
                prov_dir = root / "prov"
                await run_to_directory(build_config("local"), 42, prov_dir, probe_local=False)
            prov_line = self._line_tick2_branch_a(prov_dir)

        self.assertIn("18:00", mock_line)
        self.assertIn("20:00", prov_line)
        self.assertNotEqual(mock_line, prov_line)


if __name__ == "__main__":
    unittest.main()