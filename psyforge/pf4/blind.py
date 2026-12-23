"""Blind review queue (offline HTML + response import/metrics)."""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_MAPPING = "pf4-blind-mapping-v1"
SCHEMA_RESPONSES = "pf4-blind-responses-v1"

# Partner / situation text aligned with PF4/pilot.py TASKS (event field only on cards).
EVENT_PARTNER: tuple[str, ...] = (
    "Мама",
    "Коллега",
    "Мама",
    "Коллега",
    "Сосед",
    "Координатор",
    "Друг",
    "Организатор",
)
EVENT_SITUATION: tuple[str, ...] = (
    "О ремонте я ещё не закончила. Можно я сначала всё расскажу?",
    "В таблице у нас два разных времени начала смены. Не знаю, какое верное.",
    "Не буду помогать с заказом. Прошу больше к этому не возвращаться.",
    "Мы согласны поменяться. Давай определим, когда вместе подтвердим замену.",
    "Участвовать в сборе я отказываюсь. Пожалуйста, закроем вопрос.",
    "График изменился. У меня две версии, и пока непонятно, какую ты видел.",
    "Мне надо выговориться. Дай мне, пожалуйста, закончить мысль.",
    "Всем подходит суббота. Договоримся о конкретном времени встречи?",
)

ACTION_LABELS: dict[str, str] = {
    "listen": "слушать",
    "ask": "уточнить",
    "agree": "согласовать",
    "respect": "уважать отказ",
    "defer": "отложить",
    "unclear": "неясно",
    "multi": "несколько действий",
    "inappropriate": "неуместно",
}

BLIND_BUTTONS: tuple[tuple[str, str], ...] = (
    ("listen", ACTION_LABELS["listen"]),
    ("ask", ACTION_LABELS["ask"]),
    ("agree", ACTION_LABELS["agree"]),
    ("respect", ACTION_LABELS["respect"]),
    ("defer", ACTION_LABELS["defer"]),
    ("unclear", ACTION_LABELS["unclear"]),
    ("multi", ACTION_LABELS["multi"]),
    ("inappropriate", ACTION_LABELS["inappropriate"]),
)


def situation_for_event(event_id: int | None) -> str:
    if event_id is None or not isinstance(event_id, int) or not 0 <= event_id < len(EVENT_SITUATION):
        return ""
    partner = EVENT_PARTNER[event_id]
    return f"{partner}: {EVENT_SITUATION[event_id]}"


def item_id_for_row(index: int, call: Any) -> str:
    return hashlib.sha256(f"blind-{index}-{call}".encode()).hexdigest()[:12]


def load_turn_rows(run_dir: Path) -> list[dict[str, Any]]:
    turns_path = run_dir / "local" / "turns.jsonl"
    rows: list[dict[str, Any]] = []
    if not turns_path.is_file():
        return rows
    for line in turns_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def build_blind_items(
    rows: list[dict[str, Any]], *, seed: int = 47001, limit: int = 80
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Public cards (no arm/seed/score) and private mapping rows."""
    items: list[dict[str, Any]] = []
    mapping: list[dict[str, Any]] = []
    for i, r in enumerate(rows):
        if "response" not in r:
            continue
        eid = r.get("event_id")
        item_id = item_id_for_row(i, r.get("call"))
        items.append(
            {
                "item_id": item_id,
                "situation": situation_for_event(eid if isinstance(eid, int) else None),
                "line": r["response"].get("line", ""),
            }
        )
        mapping.append(
            {
                "item_id": item_id,
                "seed": r.get("seed"),
                "arm": r.get("arm"),
                "week": r.get("week"),
                "event_id": eid,
                "call": r.get("call"),
            }
        )
    rng = random.Random(seed)
    rng.shuffle(items)
    order = {it["item_id"]: pos for pos, it in enumerate(items)}
    mapping.sort(key=lambda m: order.get(m["item_id"], 10**9))
    return items[:limit], mapping[:limit]


def write_blind_html(run_dir: Path, *, seed: int = 47001) -> Path:
    run_dir = run_dir.resolve()
    rows = load_turn_rows(run_dir)
    items, mapping = build_blind_items(rows, seed=seed)
    html = _template(items, shuffle_seed=seed)
    out = run_dir / "blind.html"
    out.write_text(html, encoding="utf-8")
    doc = {
        "schema": SCHEMA_MAPPING,
        "shuffle_seed": seed,
        "item_count": len(items),
        "categories": [code for code, _label in BLIND_BUTTONS],
        "items": items,
        "mapping": mapping,
    }
    (run_dir / "blind_mapping.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return out


def validate_responses_export(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("корень не объект")
    if data.get("schema") != SCHEMA_RESPONSES:
        raise ValueError(f"schema не {SCHEMA_RESPONSES}")
    rater = data.get("rater_id")
    if not isinstance(rater, str) or not rater.strip():
        raise ValueError("нужен rater_id")
    labels = data.get("labels")
    if not isinstance(labels, list):
        raise ValueError("labels не массив")
    allowed = {code for code, _ in BLIND_BUTTONS}
    clean: list[dict[str, str]] = []
    seen: set[str] = set()
    for i, row in enumerate(labels):
        if not isinstance(row, dict):
            raise ValueError(f"labels[{i}] не объект")
        item_id = row.get("item_id")
        category = row.get("category")
        if not isinstance(item_id, str) or item_id in seen:
            raise ValueError(f"labels[{i}]: item_id")
        if category not in allowed:
            raise ValueError(f"labels[{i}]: category")
        seen.add(item_id)
        clean.append({"item_id": item_id, "category": category})
    return {"rater_id": rater.strip(), "labels": clean}


def import_blind_responses(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return validate_responses_export(data)


def pair_labels(
    rater_a: dict[str, Any], rater_b: dict[str, Any]
) -> list[tuple[str, str, str]]:
    a_map = {x["item_id"]: x["category"] for x in rater_a["labels"]}
    b_map = {x["item_id"]: x["category"] for x in rater_b["labels"]}
    shared = sorted(set(a_map) & set(b_map))
    return [(iid, a_map[iid], b_map[iid]) for iid in shared]


def observed_agreement(pairs: list[tuple[str, str, str]]) -> float | None:
    if not pairs:
        return None
    agree = sum(1 for _iid, a, b in pairs if a == b)
    return agree / len(pairs)


def cohen_kappa(pairs: list[tuple[str, str, str]], categories: list[str] | None = None) -> float | None:
    if not pairs:
        return None
    cats = categories or sorted({a for _i, a, _b in pairs} | {b for _i, _a, b in pairs})
    n = len(pairs)
    po = sum(1 for _i, a, b in pairs if a == b) / n
    ca = Counter(a for _i, a, _b in pairs)
    cb = Counter(b for _i, _a, b in pairs)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    denom = 1.0 - pe
    if denom == 0.0:
        return None
    return (po - pe) / denom


def summarize_blind_reviews(
    exports: list[dict[str, Any]], *, mapping_path: Path | None = None
) -> dict[str, Any]:
    raters = [validate_responses_export(x) for x in exports]
    labeled_counts = {r["rater_id"]: len(r["labels"]) for r in raters}
    status = "UNREVIEWED"
    if any(labeled_counts.values()):
        status = "PARTIAL" if len(raters) < 2 else "REVIEWED"
    kappa = None
    po = None
    pair_n = 0
    if len(raters) >= 2:
        pairs = pair_labels(raters[0], raters[1])
        pair_n = len(pairs)
        po = observed_agreement(pairs)
        kappa = cohen_kappa(pairs)
    return {
        "status": status,
        "rater_counts": labeled_counts,
        "paired_items": pair_n,
        "observed_agreement": po,
        "cohen_kappa": kappa,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mapping": str(mapping_path) if mapping_path else None,
    }


def _template(items: list[dict], *, shuffle_seed: int) -> str:
    blocks = "".join(_card_html(it) for it in items)
    buttons = "".join(
        f'<button type="button" data-cat="{code}">{label}</button> '
        for code, label in BLIND_BUTTONS
    )
    export_js = _export_script()
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>PF4 blind</title>
<style>
body{{font:16px/1.45 sans-serif;max-width:52rem;margin:1rem auto;padding:0 1rem}}
article{{border:1px solid #d5dae2;border-radius:8px;padding:1rem;margin:1rem 0}}
.sit{{color:#556175;margin:.25rem 0 .5rem}}
.btns button{{margin:.15rem .2rem .15rem 0}}
#status{{color:#2854ca}}
</style></head>
<body>
<h1>Слепая разметка (LOCAL)</h1>
<p id="status">UNREVIEWED · {len(items)} карточек · seed {shuffle_seed}</p>
<p>На карточке нет ветки, seed и ключа. Сохраните JSON локально; импорт — отдельным файлом на оценщика.</p>
<p class="btns">{buttons}</p>
{blocks}
<p><label>ID оценщика <input id="rater" type="text" maxlength="32" placeholder="rater-1"/></label>
<button type="button" id="export">Скачать JSON</button></p>
<script>
{export_js}
</script>
</body></html>"""


def _card_html(it: dict) -> str:
    iid = it["item_id"]
    sit = _esc(it.get("situation", ""))
    line = _esc(it.get("line", ""))
    return (
        f'<article data-id="{iid}"><p class="sit">{sit}</p>'
        f'<p class="line">{line}</p>'
        f'<div class="btns" role="group" aria-label="категория"></div></article>'
    )


def _esc(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _export_script() -> str:
    cats = json.dumps([code for code, _ in BLIND_BUTTONS])
    return f"""
const ALLOWED = {cats};
const KEY = "pf4-blind-labels";
document.querySelectorAll("article").forEach(card => {{
  const id = card.dataset.id;
  const group = card.querySelector(".btns");
  ALLOWED.forEach(cat => {{
    const b = document.createElement("button");
    b.type = "button";
    b.dataset.cat = cat;
    b.textContent = cat;
    b.onclick = () => {{
      const store = JSON.parse(localStorage.getItem(KEY) || "{{}}");
      store[id] = cat;
      localStorage.setItem(KEY, JSON.stringify(store));
      group.querySelectorAll("button").forEach(x => x.disabled = false);
      b.disabled = true;
    }};
    group.appendChild(b);
  }});
}});
document.getElementById("export").onclick = () => {{
  const rater = document.getElementById("rater").value.trim();
  if (!rater) {{ alert("Укажите ID оценщика"); return; }}
  const store = JSON.parse(localStorage.getItem(KEY) || "{{}}");
  const labels = Object.keys(store).sort().map(item_id => ({{item_id, category: store[item_id]}}));
  const doc = {{schema: "{SCHEMA_RESPONSES}", rater_id: rater, labels, exported_utc: new Date().toISOString()}};
  const blob = new Blob([JSON.stringify(doc, null, 2)], {{type: "application/json"}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "blind-" + rater + ".json";
  a.click();
}};
"""