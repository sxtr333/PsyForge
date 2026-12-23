"""K3: next_protocol.json v2 (offline structure from trials bank)."""
from __future__ import annotations

import json
from pathlib import Path

from psyforge.pf4.trials import build_next_protocol_v2, validate_protocol_v2


def write_next_protocol(run_dir: Path) -> Path:
    doc = build_next_protocol_v2()
    validate_protocol_v2(doc)
    path = run_dir / "next_protocol.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path