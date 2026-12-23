"""Local, request/response transport between the PF5 reducer and Godot.

The interface opens recordings without model traffic. Godot submits local
actions, not Python code, and never constructs a model view.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):
    # Godot may use its project directory as cwd. Start the bridge by absolute
    # path without relying on or mutating PYTHONPATH of the caller.
    sys.path.insert(0, str(ROOT))
    __package__ = "psyforge.pf5"

from . import cycle, hypotheses, memory, research, world
from .catalog import load_case


DEFAULT_STORE = ROOT / "runs" / "pf5-s01" / "workshop"
_HISTORY = re.compile(r"history:S0[1-6]:[0-9a-f]{24}")


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        name = Path(temp.name)
        try:
            json.dump(data, temp, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(name, path)
        finally:
            name.unlink(missing_ok=True)


def _default_hypothesis(state: dict, peer: dict | None) -> dict | None:
    events = state.get("events", [])
    close = next((event for event in events
                  if event.get("world_id") == "W1" and event.get("action") in {"close_meeting", "finish"}), None)
    outside = next((event for event in events
                    if event.get("type") == "outside_decision" and event.get("actor_id") == "client"), None)
    if close is None or outside is None:
        return None
    return hypotheses.check_hypothesis(
        state, anchor_event_id=close["id"], watched_action=outside.get("action"),
        watched_phase=outside.get("world_id"), control_branch=peer,
    )


def project(state: dict, rules, peer: dict | None = None) -> dict:
    public = {key: value for key, value in state.items() if key not in {"private", "commands", "world_schedule"}}
    events = state.get("events", [])
    return {"state": public, "actions": rules.available_actions(state) if rules else [],
            "research": research.project(events),
            "cycle": cycle.project(events),
            "hypothesis": _default_hypothesis(state, peer),
            "report": research.chapter_report(state, peer)}


def _session_projection(session: dict, rules, store: Path) -> dict:
    from . import branches

    active = session["active"]
    state = session["branches"][active]
    paired = next(((name, candidate) for name, candidate in session["branches"].items()
                   if name in {"main", "variant"} and name != active), None)
    completed = [(name, branch) for name, branch in session["branches"].items() if _HISTORY.fullmatch(name)]
    peer = paired[1] if paired else None
    result = project(state, rules, peer)
    result.update({
        "chapters": list(rules.IMPLEMENTED_CHAPTERS),
        "has_save": any(store.glob("save-*.json")),
        "workshop_status": {
            "active": active, "variants": [name for name in session["branches"] if name in {"main", "variant"}],
            "channels": bool(state["channel"]),
            "can_fork": paired is None,
            "can_continue": state["phase"] == "done",
        },
        "memory": memory.build(state, (branch for _, branch in completed)),
        "campaign_history": [{"chapter": branch["chapter"], "branch": branch["branch_id"],
                              "events": branch["events"], "t0": branch["t0"]} for _, branch in completed],
    })
    if peer:
        def consequence(branch: dict, counterpart: dict) -> dict:
            target = next((e for e in branch["events"] if e["world_id"] == "W2"
                           and e["type"] in {"receipt", "undelivered", "talk_held", "talk_missed"}), None)
            choice = next((e for e in branch["events"] if e["world_id"] == "W2"
                           and e["type"] == "outside_decision"), None)
            return {"choice": choice, "result": target,
                    "cause": branches.explain(branch, target["id"], other=counterpart) if target else None}

        result["comparison"] = {
            **branches.compare(state, peer), "peer": paired[0], "world_equal": state["world_hash"] == peer["world_hash"],
            "peer_state": project(peer, rules)["state"], "peer_research": research.project(peer["events"]),
            "left": consequence(state, peer), "right": consequence(peer, state),
        }
    return result


def _check_save(path: Path) -> dict:
    from . import branches

    session = branches.load_session(path, root=path.parent)
    states = session["branches"]
    if "main" not in states or session["active"] not in {"main", "variant"}:
        raise ValueError(f"Недостоверное сохранение: {path.name}")
    for key, value in states.items():
        if key not in {"main", "variant"} and (not _HISTORY.fullmatch(key) or value["phase"] != "done"
                or key != f"history:{value['chapter']}:{value['content_hash'][:24]}"):
            raise ValueError(f"Недостоверная кампания: {path.name}")
    if "variant" in states:
        a, b = states["main"], states["variant"]
        common = branches.common_prefix(a, b)
        if (a["world_hash"] != b["world_hash"] or not b["segments"]
                or b["segments"][0]["parent_id"] != a["branch_id"]
                or common["count"] < b["segments"][0]["prefix_len"]):
            raise ValueError(f"Вариант не относится к сохранённому исходному сценарию: {path.name}")
    return session


def _resume(store: Path) -> tuple[dict, str]:
    warning = ""
    paths = sorted(store.glob("save-*.json"), key=lambda path: path.lstat().st_mtime_ns, reverse=True)
    pointer = store / "latest.json"
    if pointer.is_file() and not pointer.is_symlink():
        try:
            favorite = _read(pointer).get("name", "")
            if re.fullmatch(r"save-[0-9a-f]{24}\.json", favorite):
                target = store / favorite
                paths = [target, *(path for path in paths if path != target)]
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    for path in paths:
        if not re.fullmatch(r"save-[0-9a-f]{24}\.json", path.name) or path.is_symlink():
            warning = "Одно из сохранений не прочитано и оставлено без изменений."
            continue
        try:
            return _check_save(path), warning
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            warning = "Повреждённое сохранение пропущено. Открыта более ранняя запись."
    raise ValueError("Нет читаемых сохранённых сеансов. Повреждённые файлы оставлены без изменений.")


def boot(chapter: str, store: Path, session_file: Path) -> dict:
    catalog = load_case()
    if chapter not in world.IMPLEMENTED_CHAPTERS:
        raise ValueError(f"{chapter} пока не готова. Для мастерской доступны: {', '.join(world.IMPLEMENTED_CHAPTERS)}.")
    else:
        state = world.initial_state(chapter)
    session = {"active": "main", "branches": {"main": state}}
    _write(session_file, session)
    return {"schema": "psyforge.pf5.ui/1", "catalog": catalog,
            **_session_projection(session, world, store)}


def dispatch(request: dict, store: Path, session_file: Path) -> dict:
    rules = world
    op = request.get("op")
    if op == "local":
        from .local_view import load

        return {"local": load()}
    session = _read(session_file)
    state = session["branches"][session["active"]]
    notice = ""
    if op == "new":
        state = rules.initial_state(request["chapter"], channel=request.get("channel", True))
        session = {"active": "main", "branches": {"main": state}}
    elif op == "continue":
        if state["phase"] != "done":
            raise ValueError("Сначала завершите главу или откройте отдельный сеанс через оглавление.")
        next_chapter = request["chapter"]
        if next_chapter <= state["chapter"]:
            raise ValueError("Для повтора создайте отдельный сеанс: память кампании не переписывается назад.")
        next_state = rules.initial_state(next_chapter)
        history = {key: value for key, value in session["branches"].items() if _HISTORY.fullmatch(key)}
        history[f"history:{state['chapter']}:{state['content_hash'][:24]}"] = state
        session = {"active": "main", "branches": {"main": next_state, **history}}
        notice = "История выбранного варианта сохранена в памяти кампании."
    elif op == "act":
        # Authoritative JSON lives in Python. Godot's Variant numbers round-trip
        # differently and must never invalidate a committed event hash.
        payload = request.get("payload")
        if payload is not None and not isinstance(payload, dict):
            raise TypeError("Параметры действия должны быть объектом.")
        state = rules.reduce(state, request["action"], payload)
        session["branches"][session["active"]] = state
    elif op == "place":
        payload = request["payload"]
        state = rules.reduce(state, "preview_placement", payload)
        state = rules.reduce(state, "confirm_placement")
        session["branches"][session["active"]] = state
    elif op == "fork":
        from . import branches

        if "variant" in session["branches"]:
            raise ValueError("В этом сеансе уже есть вариант или нельзя изолировать W2.")
        changed = next((e["id"] for e in state["events"] if e["world_id"] == "W2"
                        and e["type"] == "outside_decision"), None)
        if changed is None and state["phase"] != "outside_choice":
            raise ValueError("Сначала дойдите до решения о запросе в W2.")
        session["branches"]["variant"] = branches.fork(state, changed)
        session["active"] = "variant"
    elif op == "switch":
        selected = request["branch"]
        if selected not in {"main", "variant"} or selected not in session["branches"]:
            raise ValueError("Нет такого варианта.")
        session["active"] = selected
    elif op == "save":
        from . import branches

        sha = rules.digest(session)
        target = store / f"save-{sha[:24]}.json"
        # A damaged old record remains available for diagnosis.
        if target.exists():
            _check_save(target)
        else:
            store.mkdir(parents=True, exist_ok=True)
            branches.save_session(target, session, root=store)
        _write(store / "latest.json", {"name": target.name})
        notice = "Сеанс сохранён."
    elif op == "resume":
        session, warning = _resume(store)
        notice = warning or "Сохранённый сеанс открыт."
    else:
        raise ValueError(f"Неизвестная операция: {op}")
    _write(session_file, session)
    return {"notice": notice, **_session_projection(session, rules, store)}


def launch(godot: str, *, chapter: str, headless: bool, capture_dir: Path | None,
           resolution: str | None, store: Path | None) -> int:
    if chapter not in {"S01", "S02", "S03", "S04", "S05", "S06"}:
        raise SystemExit(f"Неизвестная глава: {chapter}")
    with TemporaryDirectory(prefix="psyforge-pf5-") as work:
        folder = Path(work)
        destination = (store or (folder / "test-saves" if capture_dir or headless else DEFAULT_STORE)).resolve()
        try:
            _write(folder / "boot.json", boot(chapter, destination, folder / "session.json"))
        except (OSError, ValueError, KeyError) as exc:
            raise SystemExit(f"Не удалось открыть P-01-LAB: {exc}") from exc
        args = [godot, "--path", str(ROOT / "PsyForgeWhite"), "--script", "res://pf5/lab_main.gd"]
        if headless:
            args.append("--headless")
        else:
            args.extend(["--max-fps", "60"])
        if resolution:
            args.extend(["--resolution", resolution])
        args.extend(["--", f"--work={folder}", f"--python={sys.executable}",
                     f"--workspace={ROOT}", f"--store={destination}"])
        if qa_dir := os.environ.get("PSYFORGE_PF5_QA_DIR"):
            qa = Path(qa_dir).resolve()
            qa.mkdir(parents=True, exist_ok=True)
            args.append(f"--qa={qa}")
        if headless:
            args.append("--verify=1")
        if capture_dir:
            capture_dir.mkdir(parents=True, exist_ok=True)
            args.append(f"--capture={capture_dir.resolve()}")
        return subprocess.run(args, cwd=ROOT, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--response", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--session", type=Path, required=True)
    args = parser.parse_args()
    try:
        response = {"ok": True, **dispatch(_read(args.request), args.store, args.session)}
    except (OSError, TypeError, ValueError, KeyError) as exc:
        response = {"ok": False, "error": str(exc)}
    _write(args.response, response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
