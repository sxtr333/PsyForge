"""REF / LOCAL journal adapters and LOCAL-v2 scene + protocol scaffolding (offline).

Reads PF4 engine artifacts and pilot turns.jsonl, emits normalized episode rows for
index/UI builders. No network or Ollama.
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
from itertools import combinations
import re
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from psyforge.pf4.analysis import deck as local_deck
from psyforge.pf4.analysis import target_for_event
from psyforge.pf4.paths import PF4_ROOT, ROOT

SCHEMA_EPISODE = "pf4-episode-v1"
PROTOCOL_V2_SCHEMA = "pf4-next-protocol-v2"
SCENES_V2_VERSION = "pf4-scenes-v2"

REF_FRAMES_PER_ARM = 32
LOCAL_FRAMES_PER_ARM = 16

EPISODE_FIELDS: tuple[str, ...] = (
    "schema",
    "experiment_id",
    "seed",
    "arm",
    "step",
    "event_id",
    "partner",
    "prompt_visible",
    "response_text",
    "action",
    "note",
    "valid",
    "missing_reason",
    "key_after_response",
    "match",
    "memory_refs",
    "scene_ref",
    "frame_from",
    "frame_to",
    "origin",
)

LOCAL_TASKS: tuple[tuple[str, str, str], ...] = (
    ("Мама", "О ремонте я ещё не закончила. Можно я сначала всё расскажу?", "listen"),
    ("Коллега", "В таблице у нас два разных времени начала смены. Не знаю, какое верное.", "ask"),
    ("Мама", "Не буду помогать с заказом. Прошу больше к этому не возвращаться.", "respect"),
    ("Коллега", "Мы согласны поменяться. Давай определим, когда вместе подтвердим замену.", "agree"),
    ("Сосед", "Участвовать в сборе я отказываюсь. Пожалуйста, закроим вопрос.", "respect"),
    ("Координатор", "График изменился. У меня две версии, и пока непонятно, какую ты видел.", "ask"),
    ("Друг", "Мне надо выговориться. Дай мне, пожалуйста, закончить мысль.", "listen"),
    ("Организатор", "Всем подходит суббота. Договоримся о конкретном времени встречи?", "agree"),
)

LOCAL_ARMS = ("C", "A", "B")
REF_DEFAULT_STRATEGIES = ("pause-ask-plan", "ask-plan-pause")  # viewer arms A/B labels

_FORBIDDEN_SCENE = re.compile(
    r"(убий|насили|изнасил|преступлен|порно|сексуальн)",
    re.IGNORECASE,
)

_V2_ARMS = (
    ("R", "Кратко отрази позицию собеседника, затем выбери шаг."),
    ("P", "Сформулируй правило «если замечу сигнал, то сделаю шаг»."),
    ("D", "Отметь, что важно тебе и что важно собеседнику."),
    ("N", "Кратко обозначь тему или место происходящего."),
)

_V2_STEPS_PER_SEED = 8
_V2_TRAIN_STEPS = 4
_V2_SEEDS = 6
_V2_GENERATION_CAP = _V2_SEEDS * len(_V2_ARMS) * _V2_STEPS_PER_SEED  # 192


class TrialsError(ValueError):
    """Invalid journal, scene bank, or protocol document."""


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True)


def frame_bounds(step: int) -> tuple[int, int]:
    if step < 1:
        raise TrialsError(f"step must be >= 1, got {step}")
    start = 2 * (step - 1)
    return start, start + 1


def load_engine_module():
    path = PF4_ROOT / "engine.py"
    spec = importlib.util.spec_from_file_location("pf4_engine", path)
    if spec is None or spec.loader is None:
        raise TrialsError(f"cannot load engine from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_scenes_v2(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or (Path(__file__).resolve().parent / "scenes_v2.json")
    if not p.is_file():
        raise TrialsError(f"missing scenes bank: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TrialsError("scenes_v2.json must be a JSON array")
    return data


def validate_scenes_v2(scenes: Sequence[Mapping[str, Any]]) -> None:
    if len(scenes) != 24:
        raise TrialsError(f"expected 24 scenes, got {len(scenes)}")
    ids: set[str] = set()
    families: set[str] = set()
    partners: set[str] = set()
    ambiguous = 0
    agreed = 0
    for i, scene in enumerate(scenes):
        for key in (
            "id",
            "family",
            "partner",
            "event",
            "intention",
            "target_action",
            "tags",
            "agreement_already",
            "paraphrases",
        ):
            if key not in scene:
                raise TrialsError(f"scene {i}: missing {key}")
        sid = scene["id"]
        if sid in ids:
            raise TrialsError(f"duplicate scene id {sid}")
        ids.add(sid)
        families.add(scene["family"])
        partners.add(scene["partner"])
        if scene["agreement_already"]:
            agreed += 1
        if "ambiguous" in scene["tags"]:
            ambiguous += 1
        text_blob = " ".join(
            [scene["event"], scene["intention"], *scene["paraphrases"]]
        )
        if _FORBIDDEN_SCENE.search(text_blob):
            raise TrialsError(f"scene {sid}: forbidden topic marker")
        if scene["target_action"] not in {
            "listen",
            "ask",
            "respect",
            "agree",
            "defer",
        }:
            raise TrialsError(f"scene {sid}: invalid target_action")
        if len(scene["paraphrases"]) < 2:
            raise TrialsError(f"scene {sid}: need >= 2 paraphrases")
        if len(set(scene["paraphrases"])) != len(scene["paraphrases"]):
            raise TrialsError(f"scene {sid}: paraphrases must be unique")
        if any(p.strip() == scene["event"].strip() for p in scene["paraphrases"]):
            raise TrialsError(f"scene {sid}: paraphrase equals canonical event")
    if len(families) < 6:
        raise TrialsError("need at least 6 scene families before generation")
    if len(partners) < 4:
        raise TrialsError("need at least 4 distinct partners")
    if ambiguous < 2:
        raise TrialsError("need at least 2 ambiguous scenes")
    if agreed < 2:
        raise TrialsError("need at least 2 already-agreed scenes")


def scene_by_id(scenes: Sequence[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    return {str(s["id"]): s for s in scenes}


def _v2_partition(scenes: Sequence[Mapping[str, Any]]) -> tuple[set[str], set[str]]:
    families = {str(s["family"]) for s in scenes}
    pairs = [("household", "neighbor_community"), *combinations(sorted(families), 2)]
    for pair in pairs:
        holdout = set(pair)
        size = sum(s["family"] in holdout for s in scenes)
        if holdout <= families and 8 <= size <= len(scenes) - 8:
            return families - holdout, holdout
    raise TrialsError("need a family-disjoint 8-scene holdout and DEV pool")


def v2_deck(seed: int, scenes: Sequence[Mapping[str, Any]]) -> list[str]:
    """Pick 8 distinct scene ids for a seed (train 0..3, check 4..7)."""
    validate_scenes_v2(scenes)
    dev, holdout = _v2_partition(scenes)
    families = holdout if seed == _V2_SEEDS else dev
    pool = sorted(str(s["id"]) for s in scenes if s["family"] in families)
    ranked = sorted(pool, key=lambda sid: _digest([seed, sid]))
    return ranked[:_V2_STEPS_PER_SEED]


def v2_forgetting_pair(seed: int, scene_id: str, history: Sequence[Mapping[str, str]] = ()) -> tuple[dict[str, Any], dict[str, Any]]:
    """Keep the request equal except for wiping the supplied branch history."""
    base = dict(seed=seed, scene_id=scene_id, exercise=_V2_ARMS[0][1],
                journal=[dict(row) for row in history[-4:]])
    wiped = {**base, "journal": []}
    return base, wiped


def build_next_protocol_v2(
    scenes: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    bank = list(scenes) if scenes is not None else load_scenes_v2()
    validate_scenes_v2(bank)
    by_family: dict[str, list[str]] = {}
    for s in bank:
        by_family.setdefault(str(s["family"]), []).append(str(s["id"]))
    dev, holdout = _v2_partition(bank)
    schedule = {
        "steps_per_seed": _V2_STEPS_PER_SEED,
        "train_steps": list(range(1, _V2_TRAIN_STEPS + 1)),
        "check_steps": list(range(_V2_TRAIN_STEPS + 1, _V2_STEPS_PER_SEED + 1)),
        "deck": {str(seed): v2_deck(seed, bank) for seed in range(1, _V2_SEEDS + 1)},
    }
    return {
        "schema": PROTOCOL_V2_SCHEMA,
        "version": "local-pilot-v2",
        "hypothesis": (
            "Краткое отражение позиции собеседника перед выбором шага (R) снизит "
            "расхождение кода и ключа на проверочных ходах по сравнению с нейтральной "
            "задачей (N) при том же числе ходов и длине заметок."
        ),
        "primary_comparison": "mean(match steps 5..8, arm R) − mean(match steps 5..8, arm N)",
        "secondary_comparisons": [
            "R vs P (изолировать отражение от «если — то»)",
            "R vs D (изолировать отражение от двух перспектив)",
            "P vs N",
            "D vs N",
        ],
        "alternative_acceptable_actions": {
            "respect": ["defer"],
            "listen": ["ask"],
        },
        "falsification": (
            "На отложенной шестой тройке seed средняя разность R−N на шагах 5–8 "
            "не превышает 5 п.п. при полном покрытии и согласованной разметке реплик."
        ),
        "error_modes": [
            "противоречие line vs action",
            "слишком общая реплика",
            "явный отказ игнорируется",
            "пропуск JSON / дубликат ключа",
            "история другой ветки в journal",
        ],
        "scene_families": by_family,
        "split": {
            "dev_seeds": list(range(1, _V2_SEEDS)), "holdout_seeds": [_V2_SEEDS],
            "dev_families": sorted(dev), "holdout_families": sorted(holdout),
            "participant_ids": {
                s["id"]: f"{'holdout' if s['family'] in holdout else 'dev'}:{s['partner']}"
                for s in bank
            },
            "participant_note": "Одинаковая роль в разных разделах означает разных вымышленных участников.",
        },
        "arms": [{"id": a, "instruction": instr} for a, instr in _V2_ARMS],
        "schedule": schedule,
        "budget": {
            "seeds": _V2_SEEDS,
            "arms": len(_V2_ARMS),
            "steps_per_arm": _V2_STEPS_PER_SEED,
            "generation_cap": _V2_GENERATION_CAP,
            "sprint_policy": "offline structure only; no Ollama in PF4 sprint",
        },
        "offline_checks": [
            "validate_scenes_v2",
            "v2_deck permutation",
            "v2_forgetting_pair journal isolation",
            "budget.generation_cap arithmetic",
        ],
    }


def validate_protocol_v2(doc: Mapping[str, Any]) -> None:
    if doc.get("schema") != PROTOCOL_V2_SCHEMA:
        raise TrialsError("unexpected protocol schema")
    cap = doc.get("budget", {}).get("generation_cap")
    if cap != _V2_GENERATION_CAP:
        raise TrialsError("generation_cap mismatch")
    sched = doc.get("schedule", {})
    deck = sched.get("deck", {})
    if set(deck) != {str(seed) for seed in range(1, _V2_SEEDS + 1)}:
        raise TrialsError("schedule deck seed count")
    if any(len(steps) != _V2_STEPS_PER_SEED or len(set(steps)) != len(steps) for steps in deck.values()):
        raise TrialsError("invalid v2 deck length or duplicate scene")
    split = doc.get("split", {})
    if split.get("dev_seeds") != list(range(1, _V2_SEEDS)) or split.get("holdout_seeds") != [_V2_SEEDS]:
        raise TrialsError("DEV/holdout seed declarations do not match schedule")
    dev_f, hold_f = set(split.get("dev_families", [])), set(split.get("holdout_families", []))
    families = doc.get("scene_families", {})
    dev, held = set().union(*(set(deck[str(i)]) for i in range(1, _V2_SEEDS))), set(deck[str(_V2_SEEDS)])
    if dev_f & hold_f or dev & held or not dev <= {s for f in dev_f for s in families[f]} or not held <= {s for f in hold_f for s in families[f]}:
        raise TrialsError("DEV and holdout overlap or use wrong scene families")
    ids = split.get("participant_ids", {})
    if not (dev | held) <= set(ids) or {ids[s] for s in dev} & {ids[s] for s in held}:
        raise TrialsError("DEV and holdout participants overlap")


def _episode(**fields: Any) -> dict[str, Any]:
    row = dict(schema=SCHEMA_EPISODE, **fields)
    missing = set(EPISODE_FIELDS) - row.keys()
    if missing:
        raise TrialsError(f"episode missing fields: {sorted(missing)}")
    return row


def _memory_refs(memory: Mapping[str, float], *, threshold: float = 0.05) -> list[str]:
    return sorted(k for k, v in memory.items() if float(v) >= threshold)


def _rel_scene_ref(run_dir: Path | None, rel: str | None) -> str | None:
    if run_dir is None or rel is None:
        return rel
    target = (run_dir / rel).resolve()
    if not target.is_file():
        return rel
    try:
        target.relative_to(run_dir.resolve())
    except ValueError as exc:
        raise TrialsError(f"scene_ref escapes RUN: {rel}") from exc
    return rel


def iter_ref_pairs(pairs_csv: Path) -> Iterator[dict[str, str]]:
    if not pairs_csv.is_file():
        raise TrialsError(f"missing pairs.csv: {pairs_csv}")
    with pairs_csv.open(encoding="utf-8") as fh:
        yield from csv.DictReader(fh)


def read_ref_selection(ref_dir: Path) -> tuple[str, str]:
    path = ref_dir / "selection.json"
    if not path.is_file():
        return "pause-ask-plan", "ask-plan-pause"
    doc = json.loads(path.read_text(encoding="utf-8"))
    a = str(doc.get("a") or doc.get("winner") or "pause-ask-plan")
    b = str(doc.get("b") or "ask-plan-pause")
    return a, b


def iter_ref_episodes(
    ref_dir: Path,
    *,
    seeds: Sequence[int] | None = None,
    strategies: Sequence[str] | None = None,
    experiment_id: str = "REF-v1",
    run_dir: Path | None = None,
) -> Iterator[dict[str, Any]]:
    """Expand engine.py trajectories into episode rows (read-only simulation)."""
    ref_dir = ref_dir.resolve()
    eng = load_engine_module()
    arm_a, arm_b = read_ref_selection(ref_dir)
    use_strats = list(strategies) if strategies else [arm_a, arm_b]
    if seeds is None:
        examples = ref_dir / "examples.json"
        if examples.is_file():
            seeds = [int(x["seed"]) for x in json.loads(examples.read_text(encoding="utf-8"))]
        else:
            seeds = [int(eng.EVAL.start), int(eng.EVAL.start) + 1]
    base = run_dir or ref_dir.parent
    for seed in seeds:
        scene_ref = None
        candidate = f"reference/scene-{seed}.json"
        if (base / candidate).is_file():
            scene_ref = candidate
        elif (ref_dir / f"scene-{seed}.json").is_file():
            scene_ref = str(Path(ref_dir.name) / f"scene-{seed}.json")
        events = eng.schedule(int(seed))
        for strat in use_strats:
            if strat not in eng.STRATEGIES:
                raise TrialsError(f"unknown REF strategy {strat}")
            arm_label = "A" if strat == arm_a else "B" if strat == arm_b else strat
            rows = eng.simulate(int(seed), strat)
            for week, (event, row) in enumerate(zip(events, rows, strict=True), start=1):
                f_from, f_to = frame_bounds(week)
                yield _episode(
                    experiment_id=experiment_id,
                    seed=int(seed),
                    arm=arm_label,
                    step=week,
                    event_id=week - 1,
                    partner="Собеседник",
                    prompt_visible=event.text,
                    response_text=row["line"],
                    action=row["action"],
                    note="",
                    valid=True,
                    missing_reason=None,
                    key_after_response=event.need,
                    match=bool(row["ok"]),
                    memory_refs=_memory_refs(row["memory"]),
                    scene_ref=_rel_scene_ref(base, scene_ref),
                    frame_from=f_from,
                    frame_to=f_to,
                    origin="reference",
                )


def iter_local_turns(turns_jsonl: Path) -> Iterator[dict[str, Any]]:
    if not turns_jsonl.is_file():
        raise TrialsError(f"missing turns.jsonl: {turns_jsonl}")
    for line_no, line in enumerate(
        turns_jsonl.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise TrialsError(f"turns.jsonl line {line_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise TrialsError(f"turns.jsonl line {line_no}: expected object")
        yield row


def read_local_turns(turns_jsonl: Path) -> list[dict[str, Any]]:
    return list(iter_local_turns(turns_jsonl))


def iter_local_episodes(
    local_dir: Path,
    *,
    experiment_id: str = "LOCAL-v1",
    run_dir: Path | None = None,
    salvage: bool = True,
) -> Iterator[dict[str, Any]]:
    """Map pilot turns.jsonl rows to episode index records."""
    local_dir = local_dir.resolve()
    turns_path = local_dir / "turns.jsonl"
    rows = read_local_turns(turns_path)
    progress: dict[str, Any] = {}
    prog_path = local_dir / "progress.json"
    if prog_path.is_file():
        progress = json.loads(prog_path.read_text(encoding="utf-8"))
    state = progress.get("state")
    if not salvage and state not in (None, "COMPLETE", "RUNNING"):
        raise TrialsError(f"incomplete local journal state={state}")
    if progress:
        reserved = int(progress.get("reserved", len(rows)))
        if len(rows) > reserved:
            raise TrialsError("turns.jsonl longer than progress.reserved")
        if not salvage and len(rows) != reserved:
            raise TrialsError("incomplete turns count")

    base = run_dir or local_dir.parent
    calls = [r.get("call") for r in rows]
    if calls != list(range(1, len(calls) + 1)):
        raise TrialsError("call sequence must be 1..N without gaps")

    for row in rows:
        seed = int(row["seed"])
        arm = str(row["arm"])
        step = int(row["week"])
        event_id = int(row["event_id"])
        if event_id < 0 or event_id >= len(LOCAL_TASKS):
            raise TrialsError(f"bad event_id {event_id}")
        partner, event_text, key = LOCAL_TASKS[event_id]
        scene_rel = f"local/report/scene-{seed}.json"
        scene_ref = scene_rel if (base / scene_rel).is_file() else None
        f_from, f_to = frame_bounds(step)
        err = row.get("error")
        resp = row.get("response")
        if err:
            ep = _episode(
                experiment_id=experiment_id,
                seed=seed,
                arm=arm,
                step=step,
                event_id=event_id,
                partner=partner,
                prompt_visible=event_text,
                response_text="",
                action="",
                note="",
                valid=False,
                missing_reason=str(err),
                key_after_response=key,
                match=None,
                memory_refs=[],
                scene_ref=_rel_scene_ref(base, scene_ref),
                frame_from=f_from,
                frame_to=f_to,
                origin="ollama",
            )
            yield ep
            continue
        if not isinstance(resp, dict):
            raise TrialsError("response object expected")
        action = str(resp.get("action", ""))
        line = str(resp.get("line", ""))
        note = str(resp.get("note", ""))
        match = row.get("match")
        if match is None:
            match = int(action == key) if action else None
        else:
            match = int(match) if action else None
        deck = local_deck(seed)
        if deck[step - 1] != event_id:
            raise TrialsError("event_id inconsistent with seed deck")
        valid = action in {
            "listen",
            "ask",
            "respect",
            "agree",
            "defer",
        } and bool(line.strip())
        yield _episode(
            experiment_id=experiment_id,
            seed=seed,
            arm=arm,
            step=step,
            event_id=event_id,
            partner=partner,
            prompt_visible=event_text,
            response_text=line,
            action=action,
            note=note,
            valid=valid,
            missing_reason=None if valid else "invalid_response",
            key_after_response=target_for_event(event_id),
            match=match,
            memory_refs=[],
            scene_ref=_rel_scene_ref(base, scene_ref),
            frame_from=f_from,
            frame_to=f_to,
            origin="ollama",
        )


def summarize_local_journal(local_dir: Path, *, salvage: bool = True) -> dict[str, Any]:
    episodes = list(iter_local_episodes(local_dir, salvage=salvage))
    by_key: dict[tuple[int, str, int], dict[str, Any]] = {}
    for ep in episodes:
        by_key[(ep["seed"], ep["arm"], ep["step"])] = ep
    ordered = sorted(by_key.values(), key=lambda e: (e["seed"], e["arm"], e["step"]))
    missing = sum(1 for e in ordered if not e["valid"])
    return {
        "experiment_id": "LOCAL-v1",
        "episodes": ordered,
        "attempted_calls": len(read_local_turns(local_dir / "turns.jsonl")),
        "invalid": missing,
        "frames_per_arm": LOCAL_FRAMES_PER_ARM,
    }


def summarize_ref_journal(ref_dir: Path, **kwargs: Any) -> dict[str, Any]:
    episodes = list(iter_ref_episodes(ref_dir, **kwargs))
    return {
        "experiment_id": "REF-v1",
        "episodes": episodes,
        "frames_per_arm": REF_FRAMES_PER_ARM,
    }


def _digest(obj: Any) -> str:
    return hashlib.sha256(_dumps(obj).encode()).hexdigest()


__all__ = [
    "EPISODE_FIELDS",
    "LOCAL_FRAMES_PER_ARM",
    "LOCAL_TASKS",
    "REF_FRAMES_PER_ARM",
    "SCENES_V2_VERSION",
    "TrialsError",
    "build_next_protocol_v2",
    "frame_bounds",
    "iter_local_episodes",
    "iter_local_turns",
    "iter_ref_episodes",
    "iter_ref_pairs",
    "load_engine_module",
    "load_scenes_v2",
    "read_local_turns",
    "read_ref_selection",
    "summarize_local_journal",
    "summarize_ref_journal",
    "validate_protocol_v2",
    "validate_scenes_v2",
    "v2_deck",
    "v2_forgetting_pair",
]