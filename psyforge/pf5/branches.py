"""PF5 fork, causal comparison, deterministic replay and versioned save API.

``fork(state, before_id=None, *, branch_id=None)`` produces a fresh branch at
the current choice or immediately before an already recorded event. W1 itself
is fixed. ``replay(state, frame=None)`` rebuilds from commands (no HTTP/model).
``verify(state)`` is True or raises ``BranchError``. ``project`` in world.py
is the lighter read-only navigation API.

``save(path, state, *, root=None)``/``load(path, *, root=None)`` persist one
branch. ``save_session``/``load_session`` support a bridge's
``{"active": slot, "branches": {slot: state}}`` document. Paths must stay
under the rooted directory and must avoid symlinks. Parent directories must
exist. Corrupt records are rejected, optionally quarantined by the caller.
"""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from secrets import token_hex
from typing import Any
import json
import os
import re
import stat

from . import world


SAVE_SCHEMA = "pf5.save/1"
MAX_SAVE_BYTES = 64 * 1024 * 1024
_BRANCH_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}\Z")
_EVENT_ID = re.compile(r"E[0-9]{4,}-[0-9a-f]{24}\Z")


class BranchError(ValueError):
    """Unverifiable branch, invalid choice of frame, or corrupt save."""


def _without_text_refs(value: Any, event_ids: dict, key: str = "") -> Any:
    if key in {"line", "quote", "label", "title", "text"}:
        return value
    if isinstance(value, dict):
        return {k: _without_text_refs(v, event_ids, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_without_text_refs(v, event_ids, key) for v in value]
    if isinstance(value, str):
        if value in event_ids:
            return event_ids[value]
        if value.startswith("B-E"):
            event_id = value[2:].rsplit("-", 1)[0]
            if event_id in event_ids:
                return "B-" + event_ids[event_id] + "-" + value.rsplit("-", 1)[1]
    return value


def prefix_hash(events: list[dict]) -> str:
    """Hash a tape prefix without branch namespaces or derived record hashes."""
    ids = {event["id"]: f"T{event['ordinal']}" for event in events}
    return world.digest([
        _without_text_refs({k: v for k, v in event.items() if k not in {"record_hash", "previous_hash"}}, ids)
        for event in events
    ])


def common_prefix(left: dict, right: dict) -> dict:
    """Find the exact shared sequence and its normalized hash."""
    count = 0
    for a, b in zip(left["events"], right["events"]):
        if a["record_hash"] != b["record_hash"]:
            break
        count += 1
    return {"count": count, "hash": prefix_hash(left["events"][:count]),
            "same_world": left["world_hash"] == right["world_hash"]}


def _activate(state: dict, segment: dict) -> None:
    if (set(segment) != {"branch_id", "parent_id", "fork_before", "prefix_len", "prefix_hash"}
            or type(segment["branch_id"]) is not str or not _BRANCH_ID.fullmatch(segment["branch_id"])
            or type(segment["parent_id"]) is not str or not _BRANCH_ID.fullmatch(segment["parent_id"])
            or segment["branch_id"] == segment["parent_id"]
            or segment["branch_id"] in {state["branch_id"], *(s["branch_id"] for s in state["segments"])}
            or type(segment["prefix_len"]) is not int or segment["prefix_len"] != len(state["events"])
            or segment["prefix_hash"] != prefix_hash(state["events"])):
        raise BranchError("Некорректная развилка или подпись общего прошлого.")
    before = segment["fork_before"]
    if before is not None and (type(before) is not str or not _EVENT_ID.fullmatch(before)
                               or int(before.split("-")[0][1:]) != segment["prefix_len"] + 1):
        raise BranchError("Метка развилки не совпадает с её шагом.")
    state["segments"].append(deepcopy(segment))
    state.update({key: value for key, value in segment.items() if key != "prefix_len"})
    # Private contents are never inherited. The public fact that a sheet was
    # drafted/sealed stays in the common prefix; there is no inherited text.
    state["private"] = {}


def _private(state: dict, rebuilt: dict) -> dict:
    private = state["private"]
    if not private:
        if type(private) is not dict:
            raise BranchError("Некорректный закрытый черновик.")
        return {}
    if (type(private) is not dict or set(private) != {"letter"} or type(private["letter"]) is not dict
            or set(private["letter"]) != {"text", "branch_id"}
            or private["letter"]["branch_id"] != rebuilt["branch_id"]
            or rebuilt["chapter"] != "S05" or rebuilt["objects"]["sheet"]["status"] not in {"draft", "sealed"}):
        raise BranchError("Закрытый черновик не принадлежит этой ветке.")
    last_write = next((e for e in reversed(rebuilt["events"]) if e["action"] == "write_letter"), None)
    if last_write is None or (rebuilt["segments"] and last_write["ordinal"] <= rebuilt["segments"][-1]["prefix_len"]):
        raise BranchError("Закрытый текст не может быть унаследован другой веткой.")
    world._text(private["letter"]["text"], limit=4096, multiline=True)
    return deepcopy(private)


def replay(state: dict, frame: int | str | None = None) -> dict:
    """Rebuild validated commands through a frame; historical state has no private text."""
    try:
        if (state["case_id"], state["story_version"], state["schema_version"], state["source"]) != (
            world.CASE_ID, world.STORY_VERSION, world.SCHEMA_VERSION, world.SOURCE,
        ):
            raise BranchError("Версия или источник сохранения не поддерживается.")
        index = world._frame_index(state, frame)
        if index == 0:
            raise BranchError("Для T0 без событий используйте world.project(state, 0).")
        rebuilt = world.initial_state(state["chapter"], channel=state["channel"], seed=state["seed"])
        commands, segments = state["commands"], state["segments"]
        if type(commands) is not list or type(segments) is not list or len(commands) != len(state["events"]) - 1:
            raise BranchError("Команды не совпадают с длиной истории.")
        if any(type(s.get("prefix_len")) is not int or not 1 <= s["prefix_len"] <= len(state["events"])
               for s in segments) or any(
            a["prefix_len"] > b["prefix_len"] for a, b in zip(segments, segments[1:])
        ):
            raise BranchError("Нарушена последовательность развилок.")
        segment_index = 0
        for prefix_len in range(1, index + 1):
            while segment_index < len(segments) and segments[segment_index]["prefix_len"] == prefix_len:
                _activate(rebuilt, segments[segment_index])
                segment_index += 1
            if prefix_len == index:
                break
            row = commands[prefix_len - 1]
            if type(row) is not dict or set(row) != {"action", "payload", "event_id"}:
                raise BranchError("Некорректная сохранённая команда.")
            if row["action"] == "write_letter" and row["payload"] == {}:
                _, actor = world._prepare_payload(rebuilt, row["action"], {"text": "Черновик закрыт"})
                payload = {}
            else:
                payload, actor = world._prepare_payload(rebuilt, row["action"], row["payload"])
            world._commit(rebuilt, row["action"], payload, actor, replaying=True)
            if rebuilt["events"][-1]["id"] != row["event_id"]:
                raise BranchError("Подпись сохранённой команды не совпала.")
        if world.canonical(rebuilt["events"]) != world.canonical(state["events"][:index]):
            raise BranchError("События или их хеши не совпадают с воспроизведением.")
        world._set_hash(rebuilt)
        if index == len(state["events"]):
            rebuilt["private"] = _private(state, rebuilt)
            if world.canonical(rebuilt) != world.canonical(state):
                raise BranchError("Снимок сохранения не совпадает с воспроизведением.")
        return rebuilt
    except BranchError:
        raise
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, UnicodeError, OverflowError) as exc:
        raise BranchError("Некорректная история PF5.") from exc


def verify(state: dict) -> bool:
    replay(state)
    return True


def fork(state: dict, before_id: int | str | None = None, *, branch_id: str | None = None) -> dict:
    """Fork right before an event (or at the current tip if omitted)."""
    verify(state)
    if before_id is None:
        keep = len(state["events"])
        before = None
    else:
        try:
            keep = world._frame_index(state, before_id) - 1
        except world.WorldError as exc:
            raise BranchError(str(exc)) from exc
        if keep < 1:
            raise BranchError("Начальное внешнее условие W1 нельзя изменить развилкой.")
        before = state["events"][keep]["id"]
    rebuilt = replay(state, keep)
    shared = prefix_hash(rebuilt["events"])
    parent = state["branch_id"]
    if branch_id is None:
        branch_id = "variant:" + world.digest([parent, before, keep, shared])[:24]
    if type(branch_id) is not str or not _BRANCH_ID.fullmatch(branch_id):
        raise BranchError("Некорректное имя ветки.")
    if branch_id in {state["run_id"] + ":original", parent, *(row["branch_id"] for row in state["segments"])}:
        raise BranchError("Имя ветки должно отличаться от имён её предков.")
    _activate(rebuilt, {"branch_id": branch_id, "parent_id": parent, "fork_before": before,
                        "prefix_len": keep, "prefix_hash": shared})
    world._set_hash(rebuilt)
    return rebuilt


def explain(state: dict, event_id: str, changed_event_id: str | None = None, *,
            other: dict | None = None) -> dict:
    """Find the shortest recorded causal path from a changed decision to an event."""
    target = world._find(state, event_id)
    if changed_event_id is None:
        if other is not None:
            if state["world_hash"] != other["world_hash"]:
                return {"chain": [], "status": "different_world",
                        "label": "Внешние условия различаются."}
            keep = common_prefix(state, other)["count"]
            changed_event_id = _first_changed_action(state, other, keep)
        else:
            keep = state["segments"][-1]["prefix_len"] if state["segments"] else len(state["events"])
            changed_event_id = next((event["id"] for event in state["events"][keep:]
                                     if event["type"] != "world"), None)
    else:
        world._find(state, changed_event_id)
    queue = deque([(target["id"],)])
    by_id = {event["id"]: event for event in state["events"]}
    visited = set()
    while queue and changed_event_id is not None:
        path = queue.popleft()
        current = path[-1]
        if current == changed_event_id:
            return {"chain": list(reversed(path)), "status": "linked",
                    "label": "Связь подтверждена ссылками событий."}
        if current in visited:
            continue
        visited.add(current)
        queue.extend((*path, ref) for ref in by_id[current]["cause_refs"] if ref not in visited)
    return {"chain": [], "status": "unlinked", "label": "Связь не установлена."}


def _event_key(event: dict) -> tuple:
    # Two branches may emit different event types within one opportunity (e.g.
    # contact vs wait); align by the external stage and pre-action phase.
    return event["world_id"], event["phase"]


def _first_changed_action(left: dict, right: dict, shared_count: int) -> str | None:
    def suffix(state):
        return [event for event in state["events"][shared_count:] if event["type"] != "world"]

    def ids(state):
        return {event["id"]: f"T{event['ordinal']}" for event in state["events"]}

    def signature(event, refs):
        return tuple(_without_text_refs(event[key], refs, key)
                     for key in ("type", "actor_id", "action", "line", "outcome"))

    a_ids, b_ids = ids(left), ids(right)
    for a, b in _align_events(suffix(left), suffix(right)):
        if a is None:
            # The first changed action exists only in the counterpart. No
            # recorded path to that event can be proven in the current branch.
            return None
        if b is None or signature(a, a_ids) != signature(b, b_ids):
            return a["id"]
    return None


def compare(left: dict, right: dict) -> dict:
    """Compare four layers at aligned opportunities, plus causal reconvergence."""
    shared = common_prefix(left, right)
    layers = ("line", "action", "roles_objects", "consequences")
    first = dict.fromkeys(layers)
    equal_words_different_state = []
    aligned = []
    for a, b in _align_events(left["events"][shared["count"]:],
                              right["events"][shared["count"]:]):
        def observable(row, key):
            if row is None:
                return None
            if key == "line":
                return row["line"]
            if key == "action":
                return row["action"]
            if key == "roles_objects":
                snap = row["snapshot"]
                roles = {fid: (binding["role_id"], binding["label"]) for fid, binding in snap["roles"].items()}
                figures = {fid: (pose["x"], pose["z"], pose["yaw"], pose["placed"])
                           for fid, pose in snap["figures"].items()}
                return roles, figures, snap["objects"]
            return {k: v for k, v in row["observable_facts"].items() if k != "world_id"}

        diff = [layer for layer in layers if observable(a, layer) != observable(b, layer)]
        ids = {"left": a["id"] if a else None, "right": b["id"] if b else None}
        aligned.append({**ids, "world_id": (a or b)["world_id"], "phase": (a or b)["phase"], "different": diff})
        if a and b and "line" not in diff and a["line"] and any(layer in diff for layer in layers[2:]):
            equal_words_different_state.append(ids)
        for layer in diff:
            if first[layer] is None:
                first[layer] = ids
    return {"shared": shared, "first_difference": first, "aligned": aligned,
            "same_words_different_state": equal_words_different_state}


def _align_events(a: list[dict], b: list[dict]) -> list[tuple]:
    # LCS keeps W2 and W3 in sync when the branches have different lengths.
    n, m = len(a), len(b)
    size = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            size[i][j] = 1 + size[i + 1][j + 1] if _event_key(a[i]) == _event_key(b[j]) else max(
                size[i][j + 1], size[i + 1][j])
    i = j = 0
    aligned = []
    while i < n or j < m:
        if i < n and j < m and _event_key(a[i]) == _event_key(b[j]):
            aligned.append((a[i], b[j]))
            i += 1
            j += 1
        elif i < n and (j == m or size[i + 1][j] >= size[i][j + 1]):
            aligned.append((a[i], None))
            i += 1
        else:
            aligned.append((None, b[j]))
            j += 1
    return aligned


_DEMO_CABINET = (
    "begin", "note_lateness", "offer_figures", "agree_figures", "nominate", "accept_role", "accept_role",
    "preview_placement", "confirm_placement", "preview_placement", "confirm_placement",
    "invite_observation", "observe", "accept_observation", "question_a", "ask", "acknowledge_lateness",
    "keep_placement", "close_meeting", "advance_world",
)


def demonstration_pair(*, channel: bool = True, seed: int = 0, return_ok: bool = True) -> tuple[dict, dict]:
    """Authored S01 pair: same room; contact/wait or blocked contact/contact."""
    if type(return_ok) is not bool:
        raise BranchError("Нужно явное решение о возвращении.")
    base = world.initial_state(channel=channel, seed=seed)
    for action in _DEMO_CABINET:
        base = world.reduce(base, action)
    pair = []
    for label, choice in (("left", "contact"), ("right", "wait" if channel else "contact")):
        state = fork(base, branch_id=f"demo:{label}:{base['run_id']}")
        actions = [choice, *(["check_delivery"] if choice == "contact" else []), "advance_world"]
        actions += ["enter_return", "permit_memory", "recall", "end_return"] if return_ok else ["skip_return"]
        for action in actions:
            state = world.reduce(state, action)
        pair.append(state)
    return tuple(pair)


@contextmanager
def _directory(path: str | os.PathLike, root: str | os.PathLike | None):
    base = Path.cwd() if root is None else Path(root).absolute()
    target = Path(path)
    if ".." in base.parts or ".." in target.parts:
        raise BranchError("Путь к сохранению выходит из каталога.")
    if target.is_absolute():
        try:
            target = target.relative_to(base)
        except ValueError as exc:
            raise BranchError("Путь к сохранению выходит из каталога.") from exc
    if not target.parts or base.resolve(strict=True) != base:
        raise BranchError("Для сохранений нужен обычный каталог без символьных ссылок.")
    # Traversal relative to an open directory prevents replacement of an
    # intermediate directory with a symlink between path check and open.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(base, flags)
    try:
        for component in target.parts[:-1]:
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        yield fd, target.name
    finally:
        os.close(fd)


def _regular_entry(fd: int, name: str, *, missing_ok: bool = False) -> os.stat_result | None:
    try:
        entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        if missing_ok:
            return None
        raise
    if not stat.S_ISREG(entry.st_mode):
        raise BranchError("Сохранение должно быть обычным файлом, не ссылкой или устройством.")
    return entry


def _session_check(session: dict) -> None:
    if (type(session) is not dict or set(session) != {"active", "branches"} or type(session["active"]) is not str
            or type(session["branches"]) is not dict or session["active"] not in session["branches"]
            or not all(type(key) is str and _BRANCH_ID.fullmatch(key) for key in session["branches"])):
        raise BranchError("Некорректный список сохранённых вариантов.")
    for state in session["branches"].values():
        verify(state)


def save_session(path: str | os.PathLike, session: dict, *, root: str | os.PathLike | None = None) -> None:
    """Atomically save a verified group; the envelope also checksums private data."""
    _session_check(session)
    envelope = {"schema": SAVE_SCHEMA, "session": session, "checksum": world.digest([SAVE_SCHEMA, session])}
    encoded = world.canonical(envelope) + b"\n"
    if len(encoded) > MAX_SAVE_BYTES:
        raise BranchError("Сохранение превышает допустимый размер.")
    with _directory(path, root) as (fd, name):
        _regular_entry(fd, name, missing_ok=True)
        temp = f".pf5-{token_hex(12)}.tmp"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        descriptor = os.open(temp, flags, 0o600, dir_fd=fd)
        try:
            with os.fdopen(descriptor, "wb") as file:
                file.write(encoded)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
            os.fsync(fd)
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass


def _unique_pairs(pairs: list[tuple]) -> dict:
    unique = {}
    for key, value in pairs:
        if key in unique:
            raise BranchError("В сохранении повторяется ключ JSON.")
        unique[key] = value
    return unique


def _nonfinite(value: str):
    raise BranchError("Неконечное число в сохранении: " + value)


def _read_session(fd: int, name: str) -> dict:
    entry = _regular_entry(fd, name)
    if entry.st_size > MAX_SAVE_BYTES:
        raise BranchError("Сохранение превышает допустимый размер.")
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(descriptor, "rb") as file:
        opened = os.fstat(file.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (entry.st_dev, entry.st_ino):
            raise BranchError("Сохранение изменилось при открытии.")
        encoded = file.read(MAX_SAVE_BYTES + 1)
    if len(encoded) > MAX_SAVE_BYTES:
        raise BranchError("Сохранение превышает допустимый размер.")
    try:
        record = json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_nonfinite)
        if (type(record) is not dict or set(record) != {"schema", "session", "checksum"}
                or record["schema"] != SAVE_SCHEMA):
            raise BranchError("Версия сохранения PF5 не поддерживается.")
        if record["checksum"] != world.digest([record["schema"], record["session"]]):
            raise BranchError("Контрольная сумма сохранения не совпала.")
        _session_check(record["session"])
        return record["session"]
    except BranchError:
        raise
    except (ValueError, UnicodeError, RecursionError, OverflowError) as exc:
        raise BranchError("Повреждённое сохранение PF5.") from exc


def load_session(path: str | os.PathLike, *, root: str | os.PathLike | None = None,
                 quarantine: bool = False) -> dict:
    """Reopen and verify a save; optionally isolate a damaged file without deleting it."""
    with _directory(path, root) as (fd, name):
        entry = _regular_entry(fd, name)
        try:
            return _read_session(fd, name)
        except BranchError:
            if quarantine:
                current = _regular_entry(fd, name, missing_ok=True)
                if current is not None and (current.st_dev, current.st_ino) == (entry.st_dev, entry.st_ino):
                    dest = f"pf5-corrupt-{token_hex(12)}.json"
                    # Preserve original bytes; hard-link publication is
                    # exclusive, and nothing follows a directory-entry symlink.
                    os.link(name, dest, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                    os.unlink(name, dir_fd=fd)
                    os.fsync(fd)
            raise


def save(path: str | os.PathLike, state: dict, *, root: str | os.PathLike | None = None) -> None:
    save_session(path, {"active": "main", "branches": {"main": state}}, root=root)


def load(path: str | os.PathLike, *, root: str | os.PathLike | None = None,
         quarantine: bool = False) -> dict:
    record = load_session(path, root=root, quarantine=quarantine)
    return record["branches"][record["active"]]

