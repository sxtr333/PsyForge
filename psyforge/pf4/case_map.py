"""Две карты PF4: P-01 (публикация) и R-01 (Роман). Без сетевых вызовов."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "pf4-case-map-v1"

ROMAN_PROMPT_KEYS = ("profile", "goal", "resources", "context")

P01_ID = "P-01"
ROMAN_ID = "R-01"

P01_ENTRY_EDGES = 9
P01_ENTRY_NODES = 6
ROMAN_EDGES = 7
ROMAN_NODES = 6
OBSERVED_TIME_POINTS = 3
OBSERVED_SERIES_COUNT = 5

# Подстроки, которые не должны попадать в промпт Романа (см. NETWORK.md, test_pilot4).
ROMAN_PROMPT_FORBIDDEN = (
    "P-01",
    "Энди",
    "10.1037",
    "BEST",
    "YSQ",
    "Chakhssi",
    "need",
    "winner",
    "судебно-психиатрическ",
    "сексуальн",
)


class CaseMapError(ValueError):
    """Некорректная карта, утечка между ветками или нарушение времени."""


@dataclass(frozen=True)
class CasePaths:
    pf4_root: Path
    avatar: Path
    entry: Path
    observed: Path


@dataclass(frozen=True)
class CaseBundle:
    paths: CasePaths
    avatar: dict[str, Any]
    entry: dict[str, Any]
    observed: dict[str, Any]


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_paths(root: Path | None = None) -> CasePaths:
    pf4 = (root or repo_root()) / "PF4"
    return CasePaths(
        pf4_root=pf4,
        avatar=pf4 / "case" / "avatar.json",
        entry=pf4 / "case" / "entry.json",
        observed=pf4 / "research" / "observed.json",
    )


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CaseMapError(f"не удалось прочитать {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CaseMapError(f"ожидался объект JSON в {path}")
    return data


def load_bundle(paths: CasePaths | None = None) -> CaseBundle:
    paths = paths or default_paths()
    avatar = _read_json(paths.avatar)
    entry = _read_json(paths.entry)
    observed = _read_json(paths.observed)
    verify_bundle_integrity(avatar, entry, observed)
    return CaseBundle(paths=paths, avatar=avatar, entry=entry, observed=observed)


def _node_index(nodes: Sequence[Sequence[str]]) -> dict[str, str]:
    if len(nodes) != len({row[0] for row in nodes}):
        raise CaseMapError("дублирующиеся идентификаторы узлов")
    return {row[0]: row[1] for row in nodes}


def validate_roman_card(card: Mapping[str, Any]) -> None:
    if card.get("id") != ROMAN_ID:
        raise CaseMapError(f"карта Романа должна иметь id {ROMAN_ID!r}")
    for key in ROMAN_PROMPT_KEYS:
        if key not in card:
            raise CaseMapError(f"в карте Романа отсутствует поле {key!r}")
        if key == "resources" and not isinstance(card[key], list):
            raise CaseMapError("resources должны быть списком")
        if key == "context" and not isinstance(card[key], list):
            raise CaseMapError("context должны быть списком")
        if key in ("profile", "goal") and not isinstance(card[key], str):
            raise CaseMapError(f"{key} должно быть строкой")
    nodes = card.get("nodes")
    edges = card.get("edges")
    if not isinstance(nodes, list) or len(nodes) != ROMAN_NODES:
        raise CaseMapError(f"ожидалось {ROMAN_NODES} узлов у Романа")
    if not isinstance(edges, list) or len(edges) != ROMAN_EDGES:
        raise CaseMapError(f"ожидалось {ROMAN_EDGES} связей у Романа")
    _node_index(nodes)
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 3:
            raise CaseMapError("связь Романа — три поля: from, to, описание")
        a, b, text = edge
        if not (isinstance(a, str) and isinstance(b, str) and isinstance(text, str)):
            raise CaseMapError("поля связи Романа должны быть строками")


def validate_p01_entry(entry: Mapping[str, Any]) -> None:
    if entry.get("id") != P01_ID:
        raise CaseMapError(f"карта наблюдения должна иметь id {P01_ID!r}")
    nodes = entry.get("nodes")
    edges = entry.get("edges")
    unknowns = entry.get("unknowns")
    if not isinstance(nodes, list) or len(nodes) != P01_ENTRY_NODES:
        raise CaseMapError(f"ожидалось {P01_ENTRY_NODES} узлов у P-01")
    if not isinstance(edges, list) or len(edges) != P01_ENTRY_EDGES:
        raise CaseMapError(f"ожидалось {P01_ENTRY_EDGES} связей у P-01")
    if not isinstance(unknowns, list) or not unknowns:
        raise CaseMapError("список unknowns не должен быть пустым")
    _node_index(nodes)
    columns = entry.get("edge_columns")
    if columns != ["from", "to", "description", "attribution", "locator"]:
        raise CaseMapError("неверный порядок edge_columns у P-01")
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 5:
            raise CaseMapError("связь P-01 — пять полей с атрибуцией")
        frm, to, desc, attribution, locator = edge
        if not all(isinstance(x, str) and x.strip() for x in (frm, to, desc, attribution, locator)):
            raise CaseMapError("поля связи P-01 должны быть непустыми строками")


def validate_observed_times(observed: Mapping[str, Any]) -> None:
    if observed.get("id") != P01_ID:
        raise CaseMapError(f"observed.json должен иметь id {P01_ID!r}")
    times = observed.get("times")
    series = observed.get("series")
    if not isinstance(times, list) or len(times) != OBSERVED_TIME_POINTS:
        raise CaseMapError(f"ожидалось ровно {OBSERVED_TIME_POINTS} временных меток")
    if not all(isinstance(t, str) and t.strip() for t in times):
        raise CaseMapError("временные метки должны быть непустыми строками")
    if not isinstance(series, list) or len(series) != OBSERVED_SERIES_COUNT:
        raise CaseMapError(f"ожидалось {OBSERVED_SERIES_COUNT} рядов в observed.json")
    for row in series:
        if not isinstance(row, list) or len(row) != 3:
            raise CaseMapError("ряд: [название, значения, направление]")
        name, values, direction = row
        if not isinstance(name, str) or not name.strip():
            raise CaseMapError("название ряда должно быть строкой")
        if direction not in ("↑", "↓"):
            raise CaseMapError("направление ряда — ↑ или ↓")
        if not isinstance(values, list) or len(values) != len(times):
            raise CaseMapError("число значений должно совпадать с числом меток времени")
        for v in values:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise CaseMapError("значения рядов — только числа без интерполяции")


def verify_bundle_integrity(
    avatar: Mapping[str, Any],
    entry: Mapping[str, Any],
    observed: Mapping[str, Any],
) -> None:
    validate_roman_card(avatar)
    validate_p01_entry(entry)
    validate_observed_times(observed)
    if avatar.get("id") == entry.get("id"):
        raise CaseMapError("карты Романа и P-01 не должны совпадать по id")


def roman_prompt_projection(card: Mapping[str, Any]) -> dict[str, Any]:
    """Белый список полей для локального пилота (NETWORK.md § LOCAL-v1)."""
    validate_roman_card(card)
    return {key: card[key] for key in ROMAN_PROMPT_KEYS}


def describe_p01_edges(entry: Mapping[str, Any]) -> list[dict[str, str]]:
    validate_p01_entry(entry)
    labels = _node_index(entry["nodes"])
    rows: list[dict[str, str]] = []
    for frm, to, desc, attribution, locator in entry["edges"]:
        rows.append(
            {
                "from": labels[frm],
                "to": labels[to],
                "description": desc,
                "attribution": attribution,
                "locator": locator,
                "fact_status": "со слов пациента"
                if "со слов" in attribution.lower()
                else "из публикации",
            }
        )
    return rows


def describe_roman_edges(card: Mapping[str, Any]) -> list[dict[str, str]]:
    validate_roman_card(card)
    labels = _node_index(card["nodes"])
    return [
        {"from": labels[a], "to": labels[b], "description": text, "fact_status": "synthetic"}
        for a, b, text in card["edges"]
    ]


def p01_reference_panel(entry: Mapping[str, Any], observed: Mapping[str, Any]) -> dict[str, Any]:
    """Только справочная панель; не передаётся в промпт Романа."""
    validate_p01_entry(entry)
    validate_observed_times(observed)
    return {
        "id": P01_ID,
        "alias": entry.get("alias"),
        "context": entry.get("context"),
        "unknowns": list(entry["unknowns"]),
        "edges": describe_p01_edges(entry),
        "times": list(observed["times"]),
        "series": observed["series"],
        "conditions": observed.get("conditions"),
        "limits": observed.get("limits"),
        "source": observed.get("source"),
    }


def prompt_forbidden_tokens(extra: Sequence[str] = ()) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*ROMAN_PROMPT_FORBIDDEN, *extra)))


def scan_roman_prompt_leaks(text: str, *, extra: Sequence[str] = ()) -> list[str]:
    if not isinstance(text, str):
        raise CaseMapError("текст для проверки должен быть строкой")
    found = [tok for tok in prompt_forbidden_tokens(extra) if tok in text]
    return found


def assert_roman_prompt_clean(text: str, *, extra: Sequence[str] = ()) -> None:
    leaks = scan_roman_prompt_leaks(text, extra=extra)
    if leaks:
        preview = ", ".join(leaks[:5])
        raise CaseMapError(f"в промпт Романа попали запрещённые фрагменты: {preview}")


def _journal_step(entry: Mapping[str, Any]) -> int:
    for key in ("step", "week", "t"):
        if key in entry:
            val = entry[key]
            if isinstance(val, int) and not isinstance(val, bool):
                return val
            raise CaseMapError(f"поле {key!r} журнала должно быть целым шагом")
    raise CaseMapError("запись журнала без номера шага")


def branch_journal(
    arm: str,
    journal: Sequence[Mapping[str, Any]],
    *,
    step: int,
    limit: int = 4,
) -> list[dict[str, str]]:
    """Память ветки: только прошлые шаги той же arm, без будущего."""
    if arm not in ("A", "B", "C"):
        raise CaseMapError("arm должен быть A, B или C")
    if step < 0:
        raise CaseMapError("step не может быть отрицательным")
    kept: list[dict[str, str]] = []
    for raw in journal:
        entry_arm = raw.get("arm")
        if entry_arm != arm:
            continue
        entry_step = _journal_step(raw)
        if entry_step >= step:
            raise CaseMapError("запрет переноса будущего: в журнале есть шаг >= текущего")
        for field in ("event", "line", "note"):
            if field not in raw or not isinstance(raw[field], str):
                raise CaseMapError(f"в журнале отсутствует строковое поле {field!r}")
        kept.append({"event": raw["event"], "line": raw["line"], "note": raw["note"]})
    if len(kept) > limit:
        kept = kept[-limit:]
    return kept


def assert_branch_isolated(viewer_arm: str, journal: Sequence[Mapping[str, Any]]) -> None:
    for raw in journal:
        arm = raw.get("arm")
        if arm is None:
            raise CaseMapError("запись журнала без arm")
        if arm != viewer_arm:
            raise CaseMapError("факты другой ветки недоступны памяти персонажа")


def assert_no_cross_branch_facts(
    viewer_arm: str,
    payload: Mapping[str, Any],
    *,
    other_lines: Sequence[str] = (),
) -> None:
    """Запрет переноса чужих реплик/фактов родных между ветками в видимый ввод."""
    journal = payload.get("journal")
    if journal is not None:
        if not isinstance(journal, list):
            raise CaseMapError("journal должен быть списком")
        if any(isinstance(row, Mapping) and "arm" in row for row in journal):
            assert_branch_isolated(viewer_arm, journal)
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    for line in other_lines:
        if line and line in blob:
            raise CaseMapError("в видимый ввод попала реплика из другой ветки")


def dumps_stable(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True)


__all__ = [
    "SCHEMA_VERSION",
    "ROMAN_PROMPT_KEYS",
    "CaseMapError",
    "CaseBundle",
    "CasePaths",
    "default_paths",
    "load_bundle",
    "roman_prompt_projection",
    "describe_p01_edges",
    "describe_roman_edges",
    "p01_reference_panel",
    "validate_observed_times",
    "validate_p01_entry",
    "validate_roman_card",
    "verify_bundle_integrity",
    "branch_journal",
    "assert_branch_isolated",
    "assert_no_cross_branch_facts",
    "assert_roman_prompt_clean",
    "scan_roman_prompt_leaks",
    "prompt_forbidden_tokens",
    "dumps_stable",
]