"""Pack only the published Studio example, local dependencies and associated checks."""
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
DOCS = Path("docs/studio/v5")
DEMOS = ("20261222-172913-b8400dddba4a", "20261222-123932-b8a0c55410aa", "20261215-122752-b02cfd93", "20261215-105006-50928c94", "20261215-105035-cf519a9e", "20261215-105811-ff86ccf3")


def build():
    series = json.loads((ROOT / DOCS / "series.json").read_text(encoding="utf-8"))["id"]
    if not re.fullmatch("[a-f0-9]{32}", series):
        raise ValueError("Invalid reference study")
    study = json.loads((ROOT / "docs/studio/v6/series.json").read_text(encoding="utf-8"))["id"]
    if not re.fullmatch("[a-f0-9]{32}", study):
        raise ValueError("Invalid agent study")
    paths = [
        "tools/_engine/studio_holdout.py",
        f"runs/studio/series/{study}.sqlite",
        "tests/test_studio_agents.py", "tools/studio_agents_browser.cjs",
        "docs/studio/v6/README.md", "docs/studio/v6/checks.md",
        "docs/studio/v6/series.json", "docs/studio/v6/replay.json", "docs/studio/v6/v5-replay.json",
        "docs/studio/v6/scene.png", "docs/studio/v6/research.png", "docs/studio/v6/forecast-example.json",
        "psyforge/__init__.py", "psyforge/pf6/__init__.py", "psyforge/pf6/client_map.py",
        "psyforge/pf6/archive.py", "psyforge/pf6/catalog.py", "psyforge/pf6/compare.py", "psyforge/pf6/paths.py",
        "psyforge/pf6/field.py", "PF5/data/document.json", "PF5/data/workshop.json",
        "tools/studio_bargaining.cpp", "tools/studio_raters.html", "tests/__init__.py", "tests/test_studio.py", "tests/test_studio_research.py",
        "tools/studio_benchmark.py", "tools/studio_browser.cjs", "tools/studio_bundle.py",
        "docs/studio/v5/series.json", "docs/studio/v5/replay.json", "docs/studio/v5/README.md",
        "docs/studio/v5/lab.png", "docs/studio/v5/research.png",
        "docs/studio/v5/patterns.json", "docs/studio/v5/methods.md", f"runs/studio/series/{series}.sqlite",
        *(f"runs/studio/{name}.json" for name in DEMOS),
    ]
    for pattern in ("psyforge/studio/*.py", "psyforge/studio/static/*.js",
                    "psyforge/studio/static/*.html", "psyforge/studio/static/*.css",
                    "psyforge/studio/static/THREE-LICENSE.txt"):
        paths.extend(str(p.relative_to(ROOT)) for p in ROOT.glob(pattern))
    for pattern in ("tools/studio_*.py","tools/studio_*.cjs","tests/test_studio*.py",
                    "docs/studio/v7/*.md","docs/studio/v7/*.png"):
        paths.extend(str(p.relative_to(ROOT)) for p in ROOT.glob(pattern))
    reports = ("rules-1","rules-2","series-1","series-2","series-8")
    for name in reports:
        report = ROOT / f"docs/studio/v7/{name}.json"
        if not report.exists() and name.startswith("series-"):
            continue
        key = json.loads(report.read_bytes())["id"]
        if not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError(name)
        paths.extend([str(report.relative_to(ROOT)),f"runs/studio/series/{key}.sqlite"])
    for name in ("symbols-association","symbols-course","symbols-order","symbols-early","symbols-late","scale-stops","scale-prefix","scale-checkpoint","scale-engine","live","horizon","bargaining","chronology-demo","meeting","meeting-verify","bc3","bc3-verify","voice","voice-verify","swap-demo","leaders","leaders-verify","adaptive-demo","goods","goods-verify","dpg","errors","quartet","acts","confidence","transfer","ballots","ballots-audit","forward-demo","recal","power-grid","helping","norbury","norbury-forecast","diary","screen-score","screen-holdout","screen-probes","change-demo","learning-fixed","learning-verify","learning-score","learning-model","learning-transfer","disagreement-demo","paired-choice","paired-repeat","paired-scenarios","paired-transfer","intake-demo","discussions","memory-control-demo","twin","plans-input","plans-a","plans-b","intentions-fixed","intentions-blind","intentions-score",
                 "intentions-review","intentions-a","intentions-b","intention-echo-fixed","intention-echo-blind",
                 "intention-echo-score","intention-echo-review","intention-echo-a","intention-echo-b",
                 "stop-unseen","stop-answers","stop-unseen-blind","stop-unseen-score","stops-replay","empathy-recheck","stop-probe","stop-holdout","stop-final","stop-review","stop-review3","stop-reader-blind","stop-reader-score","stop-lines","stop-run","curves","long-course","dyads","dyads-time","dyads-switch","cases-followup","cases-input","cases-observed","cases-blind","cases-score","stability-blind","stability-score","observations","final-turn-blind","final-turn-score","coding-controls","cooperation-diagnostic","holdout-demo","positions-blind","positions-score","forced-blind","forced-score","deepseek-cost","empathy-archive","empathy-roles","empathy-new","empathy-summary",
                 "replay-8","course-audit-8","plan8-review","panel","synthetic-keys","stimuli","ai-agreement","ai-review","vulkan-review",
                 "person-panel-demo","cooperation-score","training-1","plan-review-1","casino-plan","casino-score","replay-rules","preview-audit","course-audit-1","course-audit-2","replay-1","replay-2"):
        report = ROOT / f"docs/studio/v7/{name}.json"
        if report.exists():
            paths.append(str(report.relative_to(ROOT)))
    paths.extend(["docs/studio/v7/association-plan.sha256","docs/studio/v7/association-tests.log","docs/studio/v7/symbols-plan.sha256","docs/studio/v7/symbols-tests.log","docs/studio/v7/scale-panel-tests.log","docs/studio/v7/scale-tests.log","docs/studio/v7/live-tests.log","docs/studio/v7/inputcheck-tests.log","docs/studio/v7/boundary-tests.log","docs/studio/v7/blind-tests.log","docs/studio/v7/bargaining-tests.log","docs/studio/v7/chronology-tests.log","docs/studio/v7/meeting-tests.log","docs/studio/v7/bc3-tests.log","docs/studio/v7/voice-tests.log","docs/studio/v7/goods-tests.log","docs/studio/v7/observer-tests.log","docs/studio/v7/overlap-tests.log","docs/studio/v7/errors-tests.log","docs/studio/v7/quartet-tests.log","docs/studio/v7/acts-tests.log","docs/studio/v7/confidence-tests.log","docs/studio/v7/transfer-tests.log","docs/studio/v7/ballots-tests.log","docs/studio/v7/forward-tests.log","docs/studio/v7/recal-tests.log","docs/studio/v7/field-tests.log","docs/studio/v7/screen-tests.log","docs/studio/v7/learning-tests.log","docs/studio/v7/disagreement-tests.log","docs/studio/v7/paired-tests.log","docs/studio/v7/intake-tests.log","docs/studio/v7/memory-control-tests.log","docs/studio/v7/twin-tests.log","docs/studio/v7/intentions-tests.log","docs/studio/v7/stops-tests.log","docs/studio/v7/long-course-tests.log","docs/studio/v7/dyads-tests.log","docs/studio/v7/published-tests.log", "docs/studio/v7/stability-tests.log", "docs/studio/v7/raters-demo.html", "docs/studio/v7/observations-tests.log","docs/studio/v7/holdout-tests.log","docs/studio/v7/tests-22.log","docs/studio/v7/archive-check-22.log","docs/studio/v7/tests-21.log","docs/studio/v7/pilot-tests.log"])
    output = ROOT / "dist/PsyForge-Studio-7.zip"
    output.parent.mkdir(exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as z:
        def add(name, data, mode=0o644):
            info = ZipInfo("PsyForge/" + name, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100000 | mode) << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
        add("start.sh", '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec python3 -m psyforge.studio "$@"\n', 0o755)
        add("README.md", "# PsyForge Studio 7\n\nРаспакуйте архив. Запустите `./start.sh` или `python3 -m psyforge.studio` из этой папки. Нужен Python 3.11+. [Руководство](docs/studio/v7/README.md)\n")
        for path in sorted(set(paths)):
            source = ROOT / path
            if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
                raise ValueError(path)
            info = ZipInfo("PsyForge/" + path, (2026, 12, 15, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = ZIP_DEFLATED
            # Preserve chronological order of example databases in the selector.
            if path.endswith(study+".sqlite"):
                info.date_time = (2026, 12, 15, 12, 0, 0)
            if path.endswith(".sqlite") and "/series/" in path:
                with closing(sqlite3.connect(source.resolve().as_uri()+"?mode=ro",uri=True)) as db:
                    stamp=json.loads(db.execute("SELECT body FROM manifest").fetchone()[0])["date"]
                info.date_time=datetime.fromisoformat(stamp).timetuple()[:6]
            z.writestr(info,source.read_bytes())
    checksum = sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(f"{checksum}  {output.name}\n")
    print(output, output.stat().st_size, checksum)


if __name__ == "__main__":
    build()
