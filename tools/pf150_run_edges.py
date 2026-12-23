#!/usr/bin/env python3
"""Verify damaged REF and rejected-only LOCAL with real clicks on a disposable RUN."""
from __future__ import annotations

import argparse
import json
import struct
import sys
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import pf150_accept as native
from tools.pf150_story_accept import PROBE, WHEEL

OBSERVER = PROBE[:PROBE.index("func _run() -> void:")] + r'''
func capture(id: String) -> bool:
	await RenderingServer.frame_post_draw
	var path := OS.get_environment("PF150_CAPTURE").path_join(id + ".png")
	return lab.root.get_texture().get_image().save_png(path) == OK or _fail("cannot save " + path)

func _run() -> void:
	await _frames(8)
	if not is_instance_valid(lab.exp_select) or lab.get_script().resource_path != MAIN:
		_fail("the actual case window was not created")
		return
	if not _native("focus", [DisplayServer.window_get_native_handle(DisplayServer.WINDOW_HANDLE, lab.root.get_window_id())]):
		return
	var seeds := PackedStringArray()
	for i in range(lab.seed_select.item_count):
		seeds.append(lab.seed_select.get_item_text(i))
	if lab.exp.id != "REF-v1" or "200000" in seeds or "200002" not in seeds \
			or "отсутствуют или повреждены сцены 200000" not in lab.banner.text:
		_fail("the damaged REF scene was silently reconstructed or the usable scene was lost")
		return
	if not await _option(lab.seed_select, "200002") or not await capture("damaged-ref"):
		return
	if not await _option(lab.exp_select, "LOCAL-v1"):
		return
	if not await _option(lab.seed_select, "47002"):
		return
	var cell := _button_in(lab.panel_body, "name", "CoverageCell_A_2")
	if not await _clip_click(cell, true):
		return
	var diagnostic := lab.panel_body.find_child("CoverageDiagnostic_A", true, false) as Label
	if diagnostic == null or not await _scroll_to(diagnostic, true):
		_fail("the raw rejected attempt is not available in diagnostics")
		return
	var expected_count := int(OS.get_environment("PF150_REJECTED_COUNT"))
	if not _rect(lab.panel_scroll).grow(1).encloses(_rect(diagnostic)) \
			or not diagnostic.text.contains("в тексте пустая note на учебном ходе") \
			or not diagnostic.text.ends_with(OS.get_environment("PF150_RAW")) \
			or not lab.banner.text.contains("Нет принятых ответов · только диагностика · отклонено: %d" % expected_count) \
			or not lab.replies[0].text.contains("Нет ответа") or not lab.play_button.disabled:
		_fail("the rejected-only archive has incorrect counts, response or coverage")
		return
	if not _native("key", ["space"]):
		return
	await _frames(4)
	if lab.playing or lab.step != 1:
		_fail("diagnostic archive allowed playback")
		return
	if not await capture("rejected-only-local"):
		return
	print("PF150_EDGE_OK " + JSON.stringify({"seeds": seeds, "rejected": expected_count, "source": lab.exp.id}))
	lab.quit()
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=native.OUT / "run-edges")
    out = parser.parse_args().out.resolve()
    if not out.is_relative_to(native.OUT.resolve()):
        parser.error("--out must be inside runs/pf150-current")
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pf150-run-edges-") as directory:
        temp = Path(directory)
        run = native.copy_run(native.ARCHIVE, temp)
        scene = run / "reference/scene-200000.json"
        scene.write_text("{ broken", encoding="utf-8")
        journal = run / "local/turns.jsonl"
        rejected = [line for line in journal.read_text(encoding="utf-8").splitlines()
                    if json.loads(line).get("error")]
        journal.write_text("\n".join(rejected) + "\n", encoding="utf-8")
        row = next(r for r in map(json.loads, rejected)
                   if (r["seed"], r["arm"], r["week"]) == (47002, "A", 2))
        before = {p: p.read_bytes() for p in (scene, journal, run / "index.json")}
        project = native.make_probe_project(temp)
        config = project / "project.godot"
        config.write_text(config.read_text(encoding="utf-8").replace(
            "*res://pf150_observer.gd", "*res://pf150_run_probe.gd"), encoding="utf-8")
        (project / "pf150_run_probe.gd").write_text(OBSERVER, encoding="utf-8")
        engine, xinput = temp / "engine", temp / "xinput.py"
        engine.write_text(native.WRAPPER, encoding="utf-8")
        engine.chmod(0o700)
        xinput.write_text(native.XINPUT.replace('elif op in ("click",', WHEEL + 'elif op in ("click",', 1),
                          encoding="utf-8")
        for size in ("850x620", "1152x720", "1920x1080"):
            evidence = out / size
            evidence.mkdir(exist_ok=True)
            capture = temp / size
            capture.mkdir()
            sockets = evidence / "connections.log"
            args = ["xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp", "env",
                    f"GODOT_BIN={engine}", "PF150_PRIVATE_X11=true", f"PF150_PYTHON={sys.executable}",
                    f"PF150_XINPUT={xinput}", f"PF150_CAPTURE={capture}", f"PF150_RAW={row['raw']}",
                    f"PF150_REJECTED_COUNT={len(rejected)}",
                    f"PF150_ENGINE={json.dumps([native.find_godot(), str(native.PROJECT), str(project)])}",
                    "strace", "-f", "-e", "trace=connect", "-o", str(sockets),
                    "./start-psyforge.sh", "case", "--run", str(run), "--story-save", str(temp / "story"),
                    "--resolution", size]
            try:
                result = native.run_command(args, temp, 45)
            except TimeoutExpired as exc:
                output = exc.output or b""
                native.write_evidence(evidence / "godot.log", output if isinstance(output, bytes) else output.encode("utf-8"))
                raise
            native.write_evidence(evidence / "godot.log", result.stdout.encode("utf-8"))
            native.require(result.returncode == 0 and "PF150_EDGE_OK " in result.stdout
                           and not native.ERROR_LINE.search(result.stdout), result.stdout)
            native.require("AF_INET" not in sockets.read_text(), "network connect during replay")
            native.require(before == {p: p.read_bytes() for p in before}, "case wrote to the archived RUN")
            for name in ("damaged-ref.png", "rejected-only-local.png"):
                image = (capture / name).read_bytes()
                native.require(image[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", image[16:24])
                               == tuple(map(int, size.split("x"))), f"invalid evidence: {name}")
                native.write_evidence(evidence / name, image)
            print(f"PF150 RUN EDGES {size}: PASS — corrupt REF excluded, {len(rejected)} rejections, 0 AF_INET", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
