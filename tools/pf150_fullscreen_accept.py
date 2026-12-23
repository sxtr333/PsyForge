#!/usr/bin/env python3
"""Verify desktop shortcuts and fullscreen transitions in the real case."""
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

MANAGED = r'''
import os
import subprocess
import sys
import time

env = dict(os.environ)
for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
    env[key] = os.getcwd() + "/openbox-private"
with subprocess.Popen(["openbox", "--sm-disable"], env=env,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as wm:
    try:
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            check = subprocess.run(["xprop", "-root", "_NET_SUPPORTING_WM_CHECK"],
                                   capture_output=True, text=True, timeout=1)
            if "window id #" in check.stdout and not check.stdout.rstrip().endswith("0x0"):
                break
            try:
                wm.wait(timeout=0.05)
            except subprocess.TimeoutExpired:
                continue
            sys.exit("Openbox exited before managing the private display")
        else:
            sys.exit("Openbox did not manage the private display in time")
        sys.exit(subprocess.run(sys.argv[1:]).returncode)
    finally:
        if wm.poll() is None:
            wm.terminate()
'''

KEYS = r'''		"key":
			if not _native("key", [str(op.value)]):
				return false
			await _frames()
			return true
		"mode":
			var deadline := Time.get_ticks_msec() + 1800
			while Time.get_ticks_msec() < deadline:
				if lab.root.mode == int(op.value):
					await _frames(5)
					return true
				await _frames(1)
			return _fail("expected window mode %d, received %d" % [int(op.value), lab.root.mode])
		"focus_scrubber": return await _click(lab.scrubber)
		"scrub_end":
			var bar := _rect(lab.scrubber)
			return await _click_at(Vector2(bar.end.x - 3.0, bar.get_center().y))
		"settle_layout":
			await _frames(4)
			return true
'''
WINDOW = r'''		"window_mode": lab.root.mode, "window_position": [lab.root.position.x, lab.root.position.y],
		"hud_parts": [lab.head.visible, lab.footer.visible, lab.sidebar.visible],
		"slider_focused": lab.scrubber.has_focus(),
		"timeline_scroll": lab.panel_scroll.scroll_vertical,
		"timeline_visible": marker != null and marker.is_visible_in_tree() and _rect(lab.panel_scroll).grow(1).encloses(_rect(marker)),
		"coverage_visible": last_cell != null and pane.encloses(_rect(last_cell)),
		"chart_visible": chart != null and pane.encloses(_rect(chart)),
		"chart_height": chart.size.y if chart != null else null,
'''
VIEWPORT_PROBE = r'''func _state() -> Dictionary:
	var marker := _button_in(lab.panel_body, "name", "StoryEvent_E%03d" % (lab.step + 1))
	var last_cell := _button_in(lab.panel_body, "name", "CoverageCell_B_8")
	var chart: Control
	for node in lab.panel_body.get_children():
		if node is Control and node.has_method("show_series"):
			chart = node
			break
	var pane := _rect(lab.panel_scroll).grow(1)
'''


def plan(compact: bool = False) -> list[dict]:
    def op(name, value=None):
        return {"op": name, "value": value}

    def check(id_, png=False):
        return {"op": "observe", "id": id_, "png": png}

    graph_checks = [
        check("compact-coverage", True), op("panel", "Кривые"), check("compact-chart", True),
        op("key", "F11"), op("mode", 3), check("expanded-chart"),
        op("key", "Escape"), op("mode", 0), check("restored-compact-chart", True),
        op("panel", "Покрытие"), check("restored-coverage"),
    ] if compact else []
    return graph_checks + [
        op("entry"), op("step", "›"), op("choose", "StoryAction_agree"), op("tab", "Шкала"),
        check("comparison-window", True),
        op("key", "F11"), op("mode", 3), check("comparison-fullscreen", True),
        op("key", "Right"), check("arrow-next"), op("key", "Left"), check("arrow-back"),
        op("key", "b"), check("branch-b"), op("key", "a"), check("branch-a"),
        op("focus_scrubber"), check("slider-click"),
        op("key", "Right"), check("slider-arrow-next"), op("key", "Left"), check("slider-arrow-back"),
        op("key", "space"), op("wait_progress", 0.4), check("keyboard-playing"),
        op("key", "space"), op("hold", 0.2), check("keyboard-paused"),
        op("key", "h"), check("hide-hud"), op("key", "h"), check("restore-hud"),
        op("key", "Escape"), op("mode", 0), check("restored-window", True),
        op("key", "F11"), op("mode", 3), op("key", "F11"), op("mode", 0), check("restored-with-f11"),
        op("scrub_end"), op("settle_layout"), check("seek-last-visible", True),
        op("scroll", -12), check("manual-scroll-top"),
        op("key", "b"), check("manual-scroll-kept"),
        op("key", "Left"), op("settle_layout"), check("seek-previous-visible"),
    ]


def run(temp: Path, out: Path, size: tuple[int, int]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    project = native.make_probe_project(temp)
    (temp / "psyforge").symlink_to(ROOT / "psyforge", target_is_directory=True)
    body = PROBE.replace('\t\t"observe": return true', KEYS + '\t\t"observe": return true')
    body = body.replace("func _state() -> Dictionary:\n", VIEWPORT_PROBE)
    body = body.replace('\t\t"banner": lab.banner.text,', WINDOW + '\t\t"banner": lab.banner.text,')
    (project / "pf150_desktop_probe.gd").write_text(body, encoding="utf-8")
    config = project / "project.godot"
    config.write_text(config.read_text(encoding="utf-8").replace(
        "*res://pf150_observer.gd", "*res://pf150_desktop_probe.gd"), encoding="utf-8")
    script, keys, spec = (temp / n for n in ("engine", "input.py", "plan.json"))
    script.write_text(native.WRAPPER, encoding="utf-8")
    script.chmod(0o700)
    keys.write_text(native.XINPUT.replace('elif op in ("click",', WHEEL + 'elif op in ("click",', 1), encoding="utf-8")
    actions = plan(size[0] < 1000)
    spec.write_text(json.dumps({"actions": actions, "capture": str(temp)}), encoding="utf-8")
    env = {
        "GODOT_BIN": str(script), "PF150_ENGINE": json.dumps([native.find_godot(), str(native.PROJECT), str(project)]),
        "PF150_PRIVATE_X11": "true", "PF150_PYTHON": sys.executable,
        "PF150_XINPUT": str(keys), "PF150_PLAN": str(spec),
        "MESA_SHADER_CACHE_DISABLE": "true",
    }
    argv = ["xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp",
            "env", *(f"{k}={v}" for k, v in env.items()), sys.executable, "-B", "-c", MANAGED,
            "strace", "-f", "-e", "trace=connect", "-o", str(out / "connect.log"),
            "./start-psyforge.sh", "case", "--story-save", str(temp / "forks"),
            "--resolution", "%dx%d" % size]
    result = native.run_command(argv, temp, 35)
    native.write_evidence(out / "godot.log", result.stdout.encode("utf-8"))
    trace, errors = native.parse_trace(result.stdout, result.returncode, {op["id"]: True for op in actions if "id" in op})
    native.require(not errors, "; ".join(errors))
    native.require("AF_INET" not in (out / "connect.log").read_text(), "offline replay connected to network")
    base, full = trace["comparison-window"], trace["comparison-fullscreen"]
    native.require(base["size"] == list(size) and base["window_mode"] == 0
                   and full["size"] == [2200, 1300] and full["window_mode"] == 3
                   and full["week"] == base["week"] and full["playback"]["clocks"] == base["playback"]["clocks"],
                   "fullscreen did not resize in Openbox or changed the replay position")
    native.require(all(row["experiment"] == base["experiment"] and row["pair_visible"] and row["tab"] == "Шкала"
                       for row in trace.values() if row["source"] == "story"),
                   "a shortcut lost the comparison, fork or tab")
    if size[0] < 1000:
        cov, chart, expanded, restored, final = (trace[tag] for tag in (
            "compact-coverage", "compact-chart", "expanded-chart", "restored-compact-chart", "restored-coverage"))
        for row in (cov, chart, expanded, restored, final):
            native.require(row["experiment"] == "LOCAL-v1.1" and row["tab"] == "График"
                           and row["pair_visible"] and row["playback"]["week"] == cov["playback"]["week"],
                           "compact graph transition lost the recording, tab, pair or step")
        native.require(all(row["coverage_visible"] and row["coverage"] for row in (cov, final))
                       and all(row["chart_visible"] and not row["coverage"] for row in (chart, expanded, restored))
                       and chart["chart_height"] == restored["chart_height"] < expanded["chart_height"]
                       and restored["size"] == cov["size"] and restored["window_position"] == cov["window_position"],
                       "shrinking back clipped the graph or lost its selected mode")
    native.require(trace["arrow-next"]["week"] == 3 and trace["arrow-back"]["week"] == 2
                   and [room["arm"] for room in trace["branch-b"]["rooms"]] == ["B", "A"]
                   and [room["arm"] for room in trace["branch-a"]["rooms"]] == ["A", "B"], "arrow or arm key not applied")
    clicked = trace["slider-click"]
    native.require(clicked["slider_focused"] and all(trace[key]["slider_focused"] for key in ("slider-arrow-next", "slider-arrow-back"))
                   and trace["slider-arrow-next"]["week"] == clicked["week"] + 1
                   and trace["slider-arrow-back"]["week"] == clicked["week"], "focused slider processed an arrow twice")
    paused = trace["keyboard-paused"]
    native.require(trace["keyboard-playing"]["playing"] and not paused["playing"]
                   and paused["playback"]["elapsed"] >= 0.4, "Space did not pause playback in place")
    native.require(trace["hide-hud"]["hud_parts"] == [False] * 3 and trace["restore-hud"]["hud_parts"] == [True] * 3,
                   "H did not hide and restore controls")
    for tag in ("restored-window", "restored-with-f11"):
        row = trace[tag]
        native.require(row["size"] == base["size"] and row["window_position"] == base["window_position"]
                       and row["window_mode"] == 0 and row["layout_ok"]
                       and not row["playing"] and row["week"] == paused["week"]
                       and row["phase"] == paused["phase"] and row["playback"]["clocks"] == paused["playback"]["clocks"],
                       f"{tag}: failed to restore window bounds or reset the playback position")
        native.require(row["timeline_visible"], f"{tag}: active tile is clipped after restoring the window")
    last, read_top, kept, prev = (trace[tag] for tag in (
        "seek-last-visible", "manual-scroll-top", "manual-scroll-kept", "seek-previous-visible",
    ))
    native.require(last["week"] == 20 and last["timeline_visible"]
                   and prev["week"] == 19 and prev["timeline_visible"], "seek left the active tile hidden")
    if size == (1152, 720):
        native.require(read_top["timeline_scroll"] < last["timeline_scroll"] and not read_top["timeline_visible"],
                       "manual scrolling did not reach a different part of the compact timeline")
    if read_top["timeline_scroll"] < last["timeline_scroll"]:
        native.require(kept["week"] == 20 and kept["timeline_scroll"] == read_top["timeline_scroll"],
                       "an unrelated branch switch discarded the reader's scroll position")
    for action in (a for a in actions if a.get("png")):
        tag = action["id"]
        name = f"{tag}.png"
        image = (temp / name).read_bytes()
        native.require(image[:8] == b"\x89PNG\r\n\x1a\n" and list(struct.unpack(">II", image[16:24])) == trace[tag]["size"],
                       f"{tag}: wrong native screenshot size")
        native.write_evidence(out / name, image)
    native.write_evidence(out / "accept.json", json.dumps({"status": "PASS", "checkpoints": trace}, ensure_ascii=False).encode())
    print(f"PF150 DESKTOP {size[0]}x{size[1]}: PASS — {len(trace)} checkpoints", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=native.OUT / "desktop-accept")
    parser.add_argument("--resolution", action="append", choices=("850x620", "1152x720", "1920x1080"))
    args = parser.parse_args()
    root = args.out.resolve()
    if not root.is_relative_to(native.OUT.resolve()):
        parser.error("--out must be inside runs/pf150-current")
    failed = False
    with tempfile.TemporaryDirectory(prefix="pf150-desktop-") as directory:
        for name in dict.fromkeys(args.resolution or ("850x620", "1152x720", "1920x1080")):
            size = tuple(map(int, name.split("x")))
            temp = Path(directory) / name
            temp.mkdir()
            out = root / name
            try:
                run(temp, out, size)
            except (native.SmokeFailure, OSError, ValueError, TimeoutExpired) as exc:
                failed = True
                native.write_evidence(out / "accept.json", json.dumps({"status": "FAIL", "reason": str(exc)}).encode())
                print(f"PF150 DESKTOP {name}: FAIL — {exc}", file=sys.stderr, flush=True)
    raise SystemExit(int(failed))
