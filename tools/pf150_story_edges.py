#!/usr/bin/env python3
"""Native acceptance for the last story event and distinct saved choices."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path
from subprocess import TimeoutExpired

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from psyforge.pf4.pf150_story import build_story_record, fork_story
from tools import pf150_accept as native
from tools.pf150_story_accept import PROBE, WHEEL, save_state


def plan(early: dict, alternate: dict, tail: dict) -> dict:
    def op(name, value=None, *, id_=None, png=False):
        return {"op": name, "value": value, **({"id": id_, "png": png} if id_ else {})}

    def check(id_, png=False):
        return op("observe", id_=id_, png=png)

    return {
        "create": [
            op("entry"), op("step", "›"), op("choose", "StoryAction_agree"), check("created-e002"),
            op("panel", "К исходной истории"), op("choose", "StoryAction_defer"), check("created-e002-alt"),
            op("panel", "К исходной истории"), op("tab", "Шкала"),
            op("choose", "StoryEvent_E020"), check("selected-e020", True),
            op("step", "›"), check("right-edge"), op("step", "‹"), check("back-e019"),
            op("step", "›"), op("tab", "Событие"), check("canonical-e020"),
            op("choose", "StoryAction_pause"), check("created-e020", True),
            op("choose", "StoryWhy"), check("why-e020", True),
        ],
        "reopen": [
            op("entry"), check("menu-after-restart"),
            op("open_saved", tail["id"]), check("opened-e020"),
            op("open_saved", early["id"]), check("opened-e002"),
            op("open_saved", alternate["id"]), check("opened-e002-alt", True),
            op("tab", "Шкала"), op("choose", "StoryEvent_E004"), op("show_story_summary"),
            check("summary-of-e002-alt", True),
            op("choose", "StoryEvent_E006"), op("choose", "StorySummaryJump_E004"),
            check("summary-jump-e004", True),
            op("choose_visible", "StoryWhy"), check("why-e004", True),
            op("choose_visible", "StoryWhyBack"), check("why-back-e004"),
            op("open_saved", tail["id"]), check("reopened-e020", True),
            op("arm", "B"), check("swapped-e020-facts", True), op("arm", "A"),
            op("speed"), op("play"), check("manual-e020-play", True),
            op("wait_reply"), check("auto-e020-reply", True),
            op("wait_end", 20), check("manual-e020-end"),
            op("step", "‹"), check("equal-e019"), op("play"),
            op("wait_progress", 0.4), op("play"), check("paused-e019"),
            op("hold", 0.25), check("held-e019"), op("play"), check("resumed-e019"),
            op("wait_end", 19), check("natural-e020-end", True),
            op("play"), check("restart-e001"), op("play"), op("source", "LOCAL-v1.1"),
            check("switch-from-paused-story"), op("source", "A · E020 · Взять паузу"),
            op("tab", "Шкала"), check("timeline-e020-all"),
            op("play"), op("wait_progress", 0.4), op("filter", "Мама"), check("timeline-e020-mother", True),
            op("hold", 0.25), check("timeline-e020-mother-held"),
            op("choose", "StoryResetFilter"), check("timeline-e020-reset"),
            op("filter", "Ведущий"), check("timeline-e020-guide"),
            op("filter", "Коллега"), check("timeline-e020-colleague"),
            op("choose", "StoryEvent_E007"), check("timeline-e007-colleague", True),
            op("filter", "Все собеседники"), check("timeline-e007-all"),
            op("play"), op("wait_progress", 0.4), op("choose", "StorySearchToggle"), check("search-open-paused"),
            op("search_keys", ["a", "b", "space", "c", "Left"]), check("search-keyboard-isolated"),
            op("search", "Е003"), check("search-by-id", True),
            op("search", "ВЕДУЩИЙ   ЖДЕТ"), check("search-by-observation", True),
            op("filter", "Мама"), check("search-and-partner-empty"),
            op("choose", "StoryResetFilter"), check("search-reset-all"),
            op("search", "Я пока не отвечаю"), check("search-excludes-private-reply"),
            op("search", "2"), check("search-number"),
            op("choose", "StoryEvent_E002"), check("search-pick-e002", True),
            op("search", ""), check("search-clear"),
            op("choose", "StorySearchToggle"), check("search-closed"),
            op("choose", "StoryEvent_E007"), check("long-context-e007-answer"),
            op("phase"), check("long-context-e007-situation", True),
            op("choose", "StoryEvent_E020"), op("tab", "Событие"),
            op("panel", "К исходной истории"), check("original-e020"),
            op("open_saved", tail["id"]), check("camera-initial"),
            op("camera_link"), op("camera_orbit", 1), check("camera-right-orbit", True),
            op("pair_toggle"), op("camera_orbit", 0), op("camera_zoom", 0), check("camera-solo-adjusted"),
            op("camera_preset"), check("camera-solo-top"),
            op("camera_preset"), check("camera-solo-angle"),
            op("camera_orbit", 0), op("camera_zoom", 0), check("camera-solo-before-reopen"),
            op("pair_toggle"), check("camera-restored-pair", True),
            op("tab", "Шкала"), op("choose", "StoryEvent_E007"), check("camera-seek"),
            op("source", "LOCAL-v1.1"), check("camera-local"),
            op("source", "A · E020 · Взять паузу"), check("camera-return-story"),
            op("camera_link"), check("camera-relinked"),
            op("tab", "Карта"), op("source", "REF-v1"), check("ref-keeps-map", True),
            op("source", "Жизнь Романа"), check("story-keeps-map", True),
            op("tab", "Память"), op("source", "REF-v1"), check("ref-keeps-memory"),
            op("source", "Жизнь Романа"), check("story-keeps-memory"),
            op("tab", "Шкала"), op("source", "REF-v1"), check("ref-default-map"),
            op("source", "Жизнь Романа"), op("tab", "Шкала"),
            op("source", "LOCAL-v1.1"), check("local-default-coverage", True),
            op("source", "Жизнь Романа"), check("story-default-event"),
        ],
        "damaged": [
            op("entry"), check("skipped-damaged-fork", True),
            op("open_saved", alternate["id"]), check("opened-intact-e002"),
            op("open_saved", tail["id"]), check("opened-intact-e020"),
            op("open_saved", alternate["id"]), op("panel", "К исходной истории"),
            op("choose", "StoryAction_agree"), check("existing-file-not-overwritten"),
            op("open_saved", tail["id"]), check("intact-after-error"),
        ],
    }


def run(temp: Path, output: Path, size: str) -> None:
    early, alternate, tail = fork_story("A", 2, "agree"), fork_story("A", 2, "defer"), fork_story("A", 20, "pause")
    base = build_story_record("A")
    native.require(tail["events"][:19] == base["events"][:19] and tail["changed_steps"] == [20],
                   "last choice rewrites the canonical prefix")
    phases = plan(early, alternate, tail)
    project = native.make_probe_project(temp)
    (temp / "psyforge").symlink_to(ROOT / "psyforge", target_is_directory=True)
    config = project / "project.godot"
    config.write_text(config.read_text(encoding="utf-8").replace(
        "*res://pf150_observer.gd", "*res://pf150_story_probe.gd",
    ), encoding="utf-8")
    (project / "pf150_story_probe.gd").write_text(PROBE, encoding="utf-8")
    engine, xinput, spec = (temp / n for n in ("engine", "input.py", "plan.json"))
    engine.write_text(native.WRAPPER, encoding="utf-8")
    engine.chmod(0o700)
    xinput.write_text(native.XINPUT.replace('elif op in ("click",', WHEEL + 'elif op in ("click",', 1),
                      encoding="utf-8")
    store = temp / "story-forks"
    env = {
        "GODOT_BIN": str(engine), "PF150_ENGINE": json.dumps([native.find_godot(), str(native.PROJECT), str(project)]),
        "PF150_PRIVATE_X11": "true", "PF150_PYTHON": sys.executable,
        "PF150_XINPUT": str(xinput), "PF150_PLAN": str(spec),
    }
    trace, pids = {}, {}
    saved = None
    damaged = None
    expected_forks = {f"{fork['id']}.json": fork for fork in (early, alternate, tail)}
    for phase, actions in phases.items():
        if phase == "damaged":
            # Deliberately truncate only one file in this run's temporary store.
            target = store / f"{early['id']}.json"
            target.write_bytes(target.read_bytes()[:57])
            damaged = save_state(store)
        capture = temp / phase
        capture.mkdir()
        spec.write_text(json.dumps({"actions": actions, "capture": str(capture)}, ensure_ascii=False), encoding="utf-8")
        sockets = output / f"{phase}.syscalls"
        argv = [
            "xvfb-run", "-a", "-s", "-screen 0 2200x1300x24 -nolisten tcp",
            "env", *(f"{k}={v}" for k, v in env.items()),
            "strace", "-f", "-e", "trace=connect", "-o", str(sockets),
            "./start-psyforge.sh", "case", "--story-save", str(store), "--resolution", size,
        ]
        try:
            result = native.run_command(argv, temp, 60)
        except TimeoutExpired as exc:
            log = exc.output or b""
            native.write_evidence(output / f"{phase}.log", log if isinstance(log, bytes) else log.encode("utf-8"))
            raise
        native.write_evidence(output / f"{phase}.log", result.stdout.encode("utf-8"))
        keys = {action["id"]: True for action in actions if "id" in action}
        rows, errors = native.parse_trace(result.stdout, result.returncode, keys)
        native.require(not errors, f"{phase}: {'; '.join(errors)}")
        native.require("AF_INET" not in sockets.read_text(), f"{phase}: network connection during replay")
        pids[phase] = sorted({row["pid"] for row in rows.values()})
        trace.update(rows)
        after = save_state(store)
        if phase == "create":
            native.require({name: json.loads(value[0]) for name, value in after.items()} == expected_forks,
                           "UI did not create exactly three distinct, correct fork files")
            saved = after
        elif phase == "damaged":
            native.require(after == damaged, "a damaged or intact file was rewritten during recovery")
        else:
            native.require(after == saved, "viewing or reopening a fork rewrote the saved journal")
        for action in (a for a in actions if a.get("png")):
            path = capture / (action["id"] + ".png")
            data = path.read_bytes()
            native.require(data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", data[16:24])
                           == tuple(map(int, size.split("x"))), f"{path.name}: wrong capture size")
            native.write_evidence(output / path.name, data)

    native.require(all(len(p) == 1 for p in pids.values()) and len({p[0] for p in pids.values()}) == len(phases),
                   "no fresh process for at least one phase")
    for key, source, tab in (
        ("ref-keeps-map", "reference", "Карта"),
        ("story-keeps-map", "story", "Карта"),
        ("ref-keeps-memory", "reference", "Память"),
        ("story-keeps-memory", "story", "Память"),
        ("ref-default-map", "reference", "Карта"),
        ("local-default-coverage", "ollama", "График"),
        ("story-default-event", "story", "Событие"),
    ):
        state = trace[key]
        native.require((state["source"], state["tab"], state["tab_pressed"]) == (source, tab, True),
                       f"{key}: unrelated tab unexpectedly replaced {tab}: {state['tab']}")
    native.require(trace["local-default-coverage"]["coverage"], "new LOCAL graph does not open its coverage")
    for key, wk in {"selected-e020": 20, "right-edge": 20, "back-e019": 19, "canonical-e020": 20,
                    "original-e020": 20}.items():
        state = trace[key]
        native.require(state["week"] == wk and state["experiment"] == "STORY"
                       and state["rooms"][0]["action"] == base["events"][wk - 1]["decision"]["action"],
                       f"{key}: wrong canonical event/action")
    saved_labels = {early["id"]: "A · E002 · Дать обещание", alternate["id"]: "A · E002 · Оставить открытым",
                    tail["id"]: "A · E020 · Взять паузу"}
    native.require(trace["menu-after-restart"]["saved_menu_labels"] == saved_labels,
                   "restart menu does not identify each choice, including the two at E002")
    for key, fork in {"created-e002": early, "opened-e002": early,
                      "created-e002-alt": alternate, "opened-e002-alt": alternate, "created-e020": tail,
                      "why-e020": tail, "opened-e020": tail, "reopened-e020": tail}.items():
        state = trace[key]
        wk = fork["step"]
        expected = [record["events"][wk - 1]["decision"] for record in (base, fork)]
        native.require(state["experiment"] == fork["id"] and state["schedule_hash"] == base["schedule_hash"]
                       and state["week"] == wk and state["together"] and state["layout_ok"]
                       and [(room["action"], room["line"]) for room in state["rooms"]]
                       == [(row["action"], row["line"]) for row in expected],
                       f"{key}: wrong fork, scene or provenance")
    explanation = "\n".join(trace["why-e020"]["panel"])
    native.require("Почему отличается?" in explanation and "E020" in explanation
                   and "На выбранном шаге журнал совпадает." not in explanation, "E020 difference not explained")
    native.require(not any(room["reply_needs_scroll"] for room in trace["opened-e002-alt"]["rooms"]),
                   "ordinary E002 replies should not need scrolling in either room")
    summary = trace["summary-of-e002-alt"]
    expected_ids = [f"E{step:03d}" for step in alternate["changed_steps"]]
    original_e004, alternate_e004 = (record["events"][3] for record in (base, alternate))
    native.require(summary["week"] == 4 and summary["experiment"] == alternate["id"]
                   and original_e004["decision"] == alternate_e004["decision"]
                   and original_e004["item"] != alternate_e004["item"]
                   and [room["prop_place"] for room in summary["rooms"]] == ["common", "roman"]
                   and any(label.endswith(", ".join(expected_ids)) for label in summary["panel_unclipped"]),
                   "the visible summary misses an equal-action event with a different item consequence")
    jump = trace["summary-jump-e004"]
    native.require(jump["tab"] == "Событие" and jump["week"] == 4 and jump["experiment"] == alternate["id"]
                   and [room["prop_place"] for room in jump["rooms"]] == ["common", "roman"]
                   and "E004  /  Дом" in jump["panel_unclipped"],
                   "the E004 summary link did not open the saved comparison itself")
    native.require(all("Лист вечера: " + place in jump["panel_unclipped"]
                       for place in ("общая зона", "у Романа · вопрос открыт")),
                   "one of the two E004 item positions is hidden below the viewport")
    why = trace["why-e004"]
    returned = trace["why-back-e004"]
    native.require(why["experiment"] == returned["experiment"] == alternate["id"]
                   and why["week"] == returned["week"] == 4
                   and "Почему отличается?" in why["panel"]
                   and any(label.startswith("E002 · ") for label in why["panel"])
                   and "E004  /  Дом" in returned["panel_unclipped"],
                   "the direct explanation and return did not keep the E004 comparison")
    widths = [frame["room_widths"] for frame in (jump, why, returned)]
    native.require(widths[0] == widths[1] == widths[2], f"opening the explanation resized the rooms: {widths}")
    accepted = "Отказ (проверка): — → принят"
    unconfirmed = "Отказ (проверка): — → принятие не подтверждено"
    for key, left_arm, right_arm, left_result, right_result in (
        ("reopened-e020", "A", "B", accepted, unconfirmed),
        ("swapped-e020-facts", "B", "A", unconfirmed, accepted),
    ):
        state = trace[key]
        labels = state["panel_unclipped"]
        left = next((i for i, label in enumerate(labels) if label.startswith("Слева · " + left_arm)), -1)
        right = next((i for i, label in enumerate(labels) if label.startswith("Справа · " + right_arm)), -1)
        native.require(0 <= left < right and left_result in labels[left:right] and right_result in labels[right:]
                       and [room["arm"] for room in state["rooms"]] == [left_arm, right_arm],
                       f"{key}: the visible consequences do not identify their room")
        native.require(any(label.startswith("Журнал слева · " + left_arm) for label in state["panel"]),
                       f"{key}: detailed journal does not identify its source branch")
        if size == "850x620":
            native.require(state["toolbar_single_row"] and not any(room["reply_needs_scroll"] for room in state["rooms"]),
                           f"{key}: saved variants wrap the toolbar or clip the E020 reply")
    native.require("Итог шага одинаков в обеих ветках" in trace["equal-e019"]["panel"],
                   "equal E019 outcomes should be shown once")
    for key in ("manual-e020-play", "manual-e020-end", "paused-e019", "held-e019",
                "resumed-e019", "natural-e020-end", "restart-e001"):
        state = trace[key]
        playback = state["playback"]
        native.require(state["experiment"] == tail["id"] and playback["speed"] == 2
                       and native.same_numeric_tree(*playback["clocks"]), f"{key}: room clocks drifted")
    native.require(trace["manual-e020-play"]["week"] == 20 and trace["manual-e020-play"]["playing"],
                   "manually selecting E020 should allow playing the last event without rewinding")
    entering, answering = trace["manual-e020-play"], trace["auto-e020-reply"]
    native.require(entering["phase"] == "Ситуация" and not entering["why_enabled"]
                   and not any("Отказ (проверка):" in label for label in entering["panel"]),
                   "automatic situation phase exposed the effects of the decision")
    native.require(answering["week"] == 20 and answering["phase"] == "Ответ" and answering["why_enabled"]
                   and {accepted, unconfirmed} <= set(answering["panel_unclipped"]),
                   "both outcomes should appear at the transition into the reply without another click")
    paused, held, resumed = (trace[key]["playback"] for key in ("paused-e019", "held-e019", "resumed-e019"))
    native.require(not trace["paused-e019"]["playing"] and not trace["held-e019"]["playing"]
                   and paused["week"] == held["week"] == resumed["week"] == 19
                   and paused["elapsed"] == held["elapsed"] >= 0.4 and paused["phase"] == held["phase"]
                   and paused["clocks"] == held["clocks"] and held["time_ms"] - paused["time_ms"] >= 250
                   and trace["resumed-e019"]["playing"] and resumed["elapsed"] > held["elapsed"],
                   "pause/resume did not preserve the position within E019")
    for key in ("manual-e020-end", "natural-e020-end"):
        state = trace[key]
        native.require(state["week"] == 20 and not state["playing"] and state["phase"] == "Ответ"
                       and state["playback"]["label"] == "С начала", f"{key}: no explicit restart at the final stop")
    native.require(trace["restart-e001"]["playing"] and trace["restart-e001"]["week"] == 1
                   and trace["restart-e001"]["phase"] == "Ситуация", "restart button did not play from E001")
    switched = trace["switch-from-paused-story"]
    playback = switched["playback"]
    native.require(switched["experiment"] == "LOCAL-v1.1" and switched["source"] == "ollama"
                   and not switched["playing"] and playback["week"] == 1 and playback["elapsed"] == 0
                   and playback["paused_offset"] < 0 and playback["phase"] == "Ответ"
                   and playback["replies"][0].endswith("Давай подтвердим конкретную дату."),
                   "switching to real LOCAL replay inherited the paused story phase or text")
    for key, partner, wk in (
        ("timeline-e020-all", "", 20), ("timeline-e020-mother", "mother", 20),
        ("timeline-e020-mother-held", "mother", 20), ("timeline-e020-reset", "", 20),
        ("timeline-e020-guide", "guide", 20), ("timeline-e020-colleague", "colleague", 20),
        ("timeline-e007-colleague", "colleague", 7), ("timeline-e007-all", "", 7),
    ):
        state = trace[key]
        matching = [event["event_id"] for event in base["events"] if not partner or event["partner_id"] == partner]
        eid = f"E{wk:03d}"
        visible = eid in matching
        native.require(state["tab"] == "Шкала" and not state["playing"] and state["timeline_events"] == matching
                       and state["week"] == wk and state["experiment"] == tail["id"]
                       and state["timeline_selected"] == visible
                       and all(room["event"] == eid and room["week"] == wk for room in state["rooms"])
                       and f"Показано событий: {len(matching)} из 20" in state["panel"]
                       and (f"{eid} скрыт фильтром" in state["panel"]) != visible,
                       f"{key}: filter changed position/provenance or rendered the wrong calendar")
    filtered, held_filter, reset = (trace[key]["playback"] for key in (
        "timeline-e020-mother", "timeline-e020-mother-held", "timeline-e020-reset",
    ))
    native.require(filtered["elapsed"] >= 0.4 and filtered["elapsed"] == held_filter["elapsed"] == reset["elapsed"]
                   and filtered["clocks"] == held_filter["clocks"] == reset["clocks"]
                   and filtered["phase"] == held_filter["phase"] == reset["phase"],
                   "filter popup and reset changed the paused playback position")
    search_open = trace["search-open-paused"]
    all_events = [event["event_id"] for event in base["events"]]
    for key, query, ids, wk in (
        ("search-open-paused", "", all_events, 7),
        ("search-keyboard-isolated", "ab c", [], 7),
        ("search-by-id", "Е003", ["E003"], 7),
        ("search-by-observation", "ВЕДУЩИЙ   ЖДЕТ", ["E017"], 7),
        ("search-and-partner-empty", "ВЕДУЩИЙ   ЖДЕТ", [], 7),
        ("search-reset-all", "", all_events, 7),
        ("search-excludes-private-reply", "Я пока не отвечаю", [], 7),
        ("search-number", "2", ["E002"], 7),
        ("search-pick-e002", "2", ["E002"], 2),
        ("search-clear", "", all_events, 2),
        ("search-closed", None, all_events, 2),
    ):
        state = trace[key]
        search = state["timeline_search"]
        native.require((search[0] if search is not None else None) == query
                       and state["timeline_events"] == ids and state["tab"] == "Шкала"
                       and state["week"] == wk and not state["playing"] and state["experiment"] == tail["id"]
                       and [room["arm"] for room in state["rooms"]] == ["A", "B"]
                       and all(room["week"] == wk for room in state["rooms"])
                       and f"Показано событий: {len(ids)} из 20" in state["panel"]
                       and ("Нет событий по этим условиям." in state["panel"]) == (not ids),
                       f"{key}: wrong search result, playback or comparison sources")
        if wk == 7:
            playback = state["playback"]
            original = search_open["playback"]
            native.require(playback["elapsed"] == original["elapsed"] >= 0.4
                           and playback["clocks"] == original["clocks"] and playback["phase"] == original["phase"],
                           f"{key}: searching moved a paused scene")
        if len(ids) == 1:
            title = base["events"][int(ids[0][1:]) - 1]["title"]
            native.require(any(eid == ids[0] and text.startswith(eid + " · ") and text.endswith(title)
                               for eid, text in state["timeline_unclipped_events"]),
                           f"{key}: the only search hit is clipped or missing its title")
    native.require(trace["search-keyboard-isolated"]["timeline_search"] == ["ab c", True, 3]
                   and "E007 скрыт поиском" in trace["search-by-id"]["panel"]
                   and "E007 скрыт фильтром и поиском" in trace["search-and-partner-empty"]["panel"],
                   "typing or combining search and participant filter did not preserve editor and hidden-step context")
    answer, before = (trace[f"long-context-e007-{phase}"] for phase in ("answer", "situation"))
    native.require(answer["week"] == before["week"] == 7 and answer["phase"] == "Ответ"
                   and before["phase"] == "Ситуация" and answer["room_heights"] == before["room_heights"]
                   and before["prompt_hud"].endswith(base["events"][6]["prompt_visible"])
                   and all(room["reply"] == f"{room['arm']}  /  Ситуация" for room in before["rooms"]),
                   "displaying the long incoming prompt shifted the rooms or revealed future replies")
    if size == "850x620":
        native.require(not before["prompt_needs_scroll"], "the complete incoming E007 text is clipped in Situation")
    camera = {key: state["camera_settings"] for key, state in trace.items() if key.startswith("camera-")}
    initial, orbit, solo = (camera[f"camera-{name}"] for name in ("initial", "right-orbit", "solo-adjusted"))
    native.require(initial[0] == initial[1] and orbit[0] == initial[0] and orbit[1] != initial[1],
                   "independent orbit did not change just the right camera")
    native.require(not trace["camera-solo-adjusted"]["pair_visible"]
                   and not trace["camera-solo-adjusted"]["linked_cameras_visible"]
                   and solo[0][:2] != orbit[0][:2] and solo[0][2] > orbit[0][2] and solo[1] == orbit[1],
                   f"orbit/zoom on the solo room changed the hidden independent right camera: {orbit!r} → {solo!r}")
    top, angled = camera["camera-solo-top"], camera["camera-solo-angle"]
    native.require(top[0][1] > 1.3 and angled[0][1] < 1.3 and top[1] == angled[1] == orbit[1],
                   "camera preset in solo view changed the hidden independent camera")
    restored = camera["camera-restored-pair"]
    solo_before_reopen = camera["camera-solo-before-reopen"]
    native.require(solo_before_reopen[0] != angled[0] and solo_before_reopen[1] == orbit[1]
                   and trace["camera-restored-pair"]["pair_visible"] and restored == solo_before_reopen,
                   "reopening the second room did not preserve both independently adjusted perspectives")
    for key, source, wk in (("camera-seek", "story", 7), ("camera-local", "ollama", 1),
                            ("camera-return-story", "story", 20)):
        state = trace[key]
        native.require(state["source"] == source and state["playback"]["week"] == wk and state["pair_visible"]
                       and camera[key] == restored, f"{key}: changed recorded step or independent cameras")
    native.require(camera["camera-relinked"] == [restored[0]] * 2 and trace["camera-relinked"]["camera_linked"]
                   and native.same_numeric_tree(*(room["camera"] for room in trace["camera-relinked"]["rooms"])),
                   "relink must adopt the visible left camera in both rooms")
    skipped = trace["skipped-damaged-fork"]
    native.require(skipped["experiment"] == "STORY" and skipped["week"] == 1
                   and skipped["saved_menu_labels"] == {fork["id"]: saved_labels[fork["id"]] for fork in (alternate, tail)}
                   and "Не удалось прочитать сохранения: 1. Файлы не изменены." in skipped["panel_unclipped"],
                   "damage should be visible without blocking canonical story or intact choices")
    blocked = trace["existing-file-not-overwritten"]
    native.require(blocked["experiment"] == "STORY" and blocked["week"] == 2
                   and blocked["error"].startswith("Не удалось сохранить вариант:")
                   and "не перезаписан" in blocked["error"],
                   "recreating a damaged immutable ID did not report failure or moved to another event")
    for key, fork in {"opened-intact-e002": alternate, "opened-intact-e020": tail,
                      "intact-after-error": tail}.items():
        state = trace[key]
        native.require(state["experiment"] == fork["id"] and state["week"] == fork["step"]
                       and state["rooms"][1]["action"] == fork["action"] and not state["error"],
                       f"{key}: a valid fork did not open after damage")
    summary = {"status": "PASS", "window": size, "pids": pids, "unchanged_tail_prefix": 19,
               "fork_hashes": {name: hashlib.sha256(value[0]).hexdigest() for name, value in saved.items()},
               "checkpoints": trace}
    native.write_evidence(output / "accept.json", json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8"))
    print(f"PF150 STORY EDGES {size}: PASS — {len(trace)} checkpoints, three forks", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=native.OUT / "story-edges")
    parser.add_argument("--resolution", action="append", choices=("850x620", "1152x720", "1920x1080"))
    args = parser.parse_args()
    root = args.out.resolve()
    if not root.is_relative_to(native.OUT.resolve()):
        parser.error("--out must be inside runs/pf150-current")

    failed = False
    with tempfile.TemporaryDirectory(prefix="pf150-story-edges-") as directory:
        for size in dict.fromkeys(args.resolution or ("1152x720", "1920x1080")):
            temp = Path(directory) / size
            temp.mkdir()
            out = root / size
            if out.resolve() != out:
                parser.error(f"evidence directory is redirected: {out}")
            out.mkdir(parents=True, exist_ok=True)
            manifest = out / "accept.json"
            native.write_evidence(manifest, b'{"status":"IN_PROGRESS"}\n')
            try:
                run(temp, out, size)
            except (native.SmokeFailure, OSError, TimeoutExpired) as exc:
                failed = True
                result = {"status": "FAIL", "size": size, "error": str(exc)}
                native.write_evidence(manifest, json.dumps(result, ensure_ascii=False).encode("utf-8"))
                print(f"PF150 STORY EDGES {size}: FAIL — {exc}", file=sys.stderr, flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
