#!/usr/bin/env python3
"""Exercise the embeddable PF5 stage with native mouse/keyboard on private Xvfb."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs" / "pf5-s01"
sys.path.insert(0, str(ROOT))
from psyforge.godot import find_godot


class ProofError(RuntimeError):
    pass


def require(condition, explanation: str) -> None:
    if not condition:
        raise ProofError(explanation)


def close(actual, expected, tolerance=.02) -> bool:
    return abs(actual - expected) <= tolerance


class NativeInput:
    def __init__(self) -> None:
        auth = Path(os.environ.get("XAUTHORITY", ""))
        require(auth.is_file() and auth.parent.name.startswith("xvfb-run."),
                "Input is only sent to a freshly created xvfb-run display")
        x11, xtest = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
        p, i, u, long, text = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong, ctypes.c_char_p

        def bind(library, name, returns, *args):
            function = getattr(library, name)
            function.restype, function.argtypes = returns, args
            return function

        self.display = bind(x11, "XOpenDisplay", p, text)(None)
        require(self.display, "Cannot open the private X11 display")
        self._focus = bind(x11, "XSetInputFocus", i, p, long, i, long)
        self._sync = bind(x11, "XSync", i, p, i)
        self._end = bind(x11, "XCloseDisplay", i, p)
        self._symbol = bind(x11, "XStringToKeysym", long, text)
        self._keycode = bind(x11, "XKeysymToKeycode", ctypes.c_ubyte, p, long)
        self._key = bind(xtest, "XTestFakeKeyEvent", i, p, u, i, long)
        self._move = bind(xtest, "XTestFakeMotionEvent", i, p, i, i, i, long)
        self._button = bind(xtest, "XTestFakeButtonEvent", i, p, u, i, long)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._end(self.display)

    def focus(self, window):
        self._focus(self.display, window, 1, 0)
        self._sync(self.display, 0)

    def move(self, point):
        require(self._move(self.display, -1, *map(round, point), 0), "Cannot move X11 pointer")
        self._sync(self.display, 0)

    def button(self, down, number=1):
        require(self._button(self.display, number, down, 0), "Cannot send X11 mouse button")
        self._sync(self.display, 0)

    def click(self, point, number=1):
        self.move(point)
        self.button(True, number)
        self.button(False, number)

    def key(self, name):
        code = self._keycode(self.display, self._symbol(name.encode("ascii")))
        require(code and self._key(self.display, code, True, 0)
                and self._key(self.display, code, False, 0), f"Cannot send X11 key {name}")
        self._sync(self.display, 0)


class Probe:
    def __init__(self, folder: Path, process: subprocess.Popen) -> None:
        self.folder, self.process = folder, process
        self.checkpoints: list[dict] = []

    def wait(self, name, predicate, *, checkpoint=True):
        until = time.monotonic() + 8
        last: dict = {}
        while time.monotonic() < until and self.process.poll() is None:
            path = self.folder / "observation"
            if path.exists():
                last = json.loads(path.read_text(encoding="utf-8"))
                if predicate(last):
                    if checkpoint:
                        self.checkpoints.append({"step": name, **last})
                    return last
            time.sleep(.025)
        raise ProofError(f"Native checkpoint {name!r} timed out: {last!r}")

    def command(self, name):
        temporary = self.folder / "command.new"
        temporary.write_text(name, encoding="utf-8")
        temporary.replace(self.folder / "command")

    def frame(self, name):
        self.command(name)
        result = self.wait(name, lambda state: state["phase"] == name)
        for pane in ("left", "right"):
            tags = result[pane]["tags"]
            require(tags["overlap"] == tags["overflow"] == 0, f"{name}: {pane} tags overlap/overflow")
            bounds = result[pane]["footer"]
            if bounds:
                x, y, w, h = bounds
                width, height = result[pane]["pane_size"]
                require(x >= 0 and y >= 0 and x + w <= width and y + h <= height
                        and w >= width * .8 and h <= 104,
                        f"{name}: {pane} footer is clipped or masks the room: {bounds}")
        return result


def exercise(probe: Probe, controls: NativeInput, size: tuple[int, int]) -> None:
    opening = probe.wait("opening", lambda state: state["phase"] == "opening")
    require(tuple(opening["size"]) == size and opening["window"] > 0, "Godot did not open the requested native window")
    require(opening["left"]["chair"] and not opening["left"]["f2"] and not opening["left"]["ghost"],
            "Initial room should have one person, empty chair and no exercise figure/ghost")
    require(set(opening["left"]["props"]) == {"time_card"}, "Initial room should show only time card")
    require({"actor/client", "chair", "object/time_card"} <= opening["left"]["tags"]["labels"].keys(),
            "Initial Andy, chair and time-card labels must all be readable")
    controls.focus(opening["window"])
    cast = probe.frame("cast")
    require(cast["separate_worlds"] and not cast["left"]["chair"], "Comparison must have independent worlds and an entered guide")
    require(cast["left"]["f2"]["label"] == "Ожидание" and "actor/f2" in cast["left"]["tags"]["labels"],
            f"Bound role label is absent: {cast['left']}")
    require(close(cast["left"]["relation"]["distance"], math.hypot(1.34, .3))
            and close(cast["left"]["relation"]["relative_yaw"], -25.0, .1),
            "Relative geometry must use local floor model basis")
    controls.click(cast["targets"]["f2"])
    probe.wait("selected-f2", lambda state: state["picks"] == ["f2"] and state["left"]["ring"])
    controls.key("1")
    probe.wait("selected-f1-by-keyboard", lambda state: state["left"]["selected"] == "f1")
    controls.key("2")
    probe.wait("selected-f2-by-keyboard", lambda state: state["left"]["selected"] == "f2")
    controls.click(cast["targets"]["floor"])
    preview = probe.wait("mouse-preview", lambda state: state["left"]["ghost"])
    require(close(preview["left"]["candidate"][0], 1.30) and close(preview["left"]["candidate"][1], 1.27),
            "Native pointer was not converted to room-local floor coordinates")
    require(preview["left"]["f2"] == cast["left"]["f2"], "Preview must not mutate staged pose")
    controls.key("Right")
    controls.key("e")
    turned = probe.wait("keyboard-translation-rotation",
                        lambda state: state["left"]["preview"] and close(state["left"]["candidate"][2], 10.0))
    require(close(turned["left"]["candidate"][0], 1.45), "Room-local keyboard movement was not 0.15 m")
    probe.frame("preview")
    controls.key("Escape")
    probe.wait("canceled", lambda state: not state["left"]["ghost"] and "отменена" in state["left"]["status"])
    controls.click(cast["targets"]["floor"])
    controls.key("e")
    clickable = probe.wait("confirmation-button", lambda s: s["left"]["preview"] and close(s["left"]["candidate"][2], 10.0))
    controls.click(clickable["targets"]["confirm"])
    offered = probe.wait("proposal", lambda state: len(state["moves"]) == 1 and not state["left"]["ghost"])
    proposal = offered["moves"][0]
    require(proposal["figure"] == "f2" and close(proposal["x"], 1.30)
            and close(proposal["z"], 1.27) and close(proposal["yaw"], 10.0), "Wrong pose emitted to host")
    require(offered["left"]["f2"] == cast["left"]["f2"] == offered["right"]["f2"],
            "A proposal must not update canonical poses")
    applied = probe.frame("apply")
    require(all(close(applied["left"]["node_f2"][i], proposal[k]) for i, k in enumerate(("x", "z", "yaw"))),
            "Accepted snapshot did not drive the model transform")
    require(applied["right"]["f2"] == cast["right"]["f2"], "Live room changed comparison side")

    controls.click(applied["targets"]["right_f2"])
    controls.key("Return")
    require(probe.wait("read-only", lambda s: s["phase"] == "apply")["right_events"] == 0,
            "Read-only room emitted editing input")
    obstacles = (("occupied", "занята"), ("chair", "креслом"), ("outside", "границы"))
    for rejection_count, (target, token) in enumerate(obstacles, start=1):
        start = (applied["targets"]["floor"][0] + 30, applied["targets"]["floor"][1] + 5)
        controls.move(start)
        controls.button(True)
        probe.wait(f"drag-{target}", lambda s: s["left"]["preview"], checkpoint=False)
        controls.move(applied["targets"][target])
        probe.wait(f"visible-{target}", lambda s: token in s["left"]["status"], checkpoint=False)
        controls.button(False)
        controls.key("Return")
        probe.wait(f"rejected-{target}", lambda s: len(s["rejects"]) == rejection_count
                   and token in s["rejects"][-1]["reason"])
        controls.key("Escape")
        probe.wait(f"clear-{target}", lambda s: not s["left"]["preview"], checkpoint=False)

    pre_camera = probe.wait("pre-orbit", lambda state: not state["left"]["preview"], checkpoint=False)
    controls.click(applied["targets"]["floor"], number=4)
    post_camera = probe.wait("synchronized-camera", lambda state: state["camera_events"] > pre_camera["camera_events"])
    require(post_camera["left"]["relation"] == pre_camera["left"]["relation"]
            and post_camera["right"]["relation"] == pre_camera["right"]["relation"],
            "Camera changed local relationships")
    release = probe.frame("release")
    require(release["left"]["f2"]["label"] == "Фигура 2"
            and not release["left"]["ring"]
            and "Ожидание" not in release["left"]["tags"]["labels"].values(), "Released actor retained role")
    transfer = probe.frame("transfer")
    require(transfer["left"]["props"]["time_card"][3] == "client", "Card is not held by its single active holder")
    probe.wait("object-reached-hand", lambda s: s["left"]["card_to_hand"] < .01)
    outside = probe.frame("outside")
    require(outside["left"]["props"]["receipt"][3] == "client"
            and set(outside["right"]["props"]) == {"time_card"}
            and outside["right"]["props"]["time_card"][3] == "notice_board",
            "Receipt leaked to a comparison snapshot without that event")
    replay = probe.frame("replay")
    require(replay["left"]["f2"] == applied["left"]["f2"]
            and replay["left"]["node_f2"] == applied["left"]["node_f2"],
            "Replay did not restore exact last accepted pose and yaw")
    require(replay["right_events"] == 0 and len(replay["moves"]) == 1 and len(replay["rejects"]) == 3,
            "Locked/invalid/canceled room emitted an accepted placement")


def native(args) -> int:
    size = tuple(map(int, args.size.split("x")))
    with NativeInput() as controls, tempfile.TemporaryDirectory(prefix="pf5-stage-") as directory:
        work = Path(directory)
        log = work / "godot.log"
        command = [
            find_godot(), "--path", str(ROOT / "PsyForgeWhite"),
            "--script", "res://pf5/stage/test_stage.gd", "--display-driver", "x11",
            "--audio-driver", "Dummy", "--resolution", args.size,
            "--position", "16,16", "--max-fps", "60", "--", f"--probe={work}",
        ]
        with log.open("wb") as stream, subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT) as process:
            probe = Probe(work, process)
            try:
                exercise(probe, controls, size)
                probe.command("done")
                require(process.wait(timeout=8) == 0, "Graphical Godot process failed")
            except BaseException:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                print(log.read_text(encoding="utf-8"), file=sys.stderr)
                raise
        stdout = log.read_text(encoding="utf-8")
        require("PF5_STAGE_NATIVE_PASS" in stdout and not re.search(r"(?m)^(?:SCRIPT )?ERROR:", stdout),
                f"Godot reported errors:\n{stdout}")
        pngs = {}
        for path in sorted(work.glob("*.png")):
            data = path.read_bytes()
            require(data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", data[16:24]) == size,
                    f"Wrong dimensions/format in {path.name}")
            pngs[path.name] = hashlib.sha256(data).hexdigest()
        require(set(pngs) == {f"{s}.png" for s in ("opening", "cast", "preview", "apply", "release", "outside")},
                "Incomplete native capture set")
        report = {"result": "PASS", "driver": "native X11 / XTest", "size": size,
                  "checkpoints": probe.checkpoints, "png_sha256": pngs}
        if args.out:
            destination = args.out.resolve()
            require(destination.is_relative_to(OUT.resolve()) and destination.is_relative_to(ROOT),
                    f"Stage evidence must remain in {OUT.relative_to(ROOT)}")
            destination.mkdir(parents=True, exist_ok=True)
            for name in [*pngs, log.name, "stage-acceptance.json"]:
                require(not (destination / name).is_symlink(), f"Evidence target must not be a symlink: {name}")
            for name in pngs:
                shutil.copyfile(work / name, destination / name)
            shutil.copyfile(log, destination / log.name)
            (destination / "stage-acceptance.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"PF5_STAGE_NATIVE_PASS {args.size} · {len(probe.checkpoints)} checkpoints · {len(pngs)} PNG")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", help="Native window e.g. 1152x720", default="1152x720")
    parser.add_argument("--out", type=Path, help="Optional artifact directory inside runs/pf5-s01")
    parser.add_argument("--private", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch(r"[1-9]\d{2,3}x[1-9]\d{2,3}", args.size):
        parser.error("--size must look like 1152x720")
    if args.private:
        try:
            return native(args)
        except (OSError, ProofError, subprocess.SubprocessError) as exc:
            print(f"PF5_STAGE_NATIVE_FAIL: {exc}", file=sys.stderr)
            return 1
    require(shutil.which("xvfb-run") is not None, "xvfb-run is unavailable")
    w, h = map(int, args.size.split("x"))
    return subprocess.run(
        ["xvfb-run", "-a", "-s", f"-screen 0 {w+96}x{h+96}x24",
         sys.executable, "-B", __file__, *sys.argv[1:], "--private"], cwd=ROOT, check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
