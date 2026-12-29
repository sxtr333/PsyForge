"""Offline long-horizon paired replay with independent synthetic profiles."""
import argparse
import hashlib
import itertools
import json
from types import FunctionType

from psyforge.studio import model

# Each row is a separate contact, conflict and initial memory.
PROFILES = {
    "restorer": (26, 74, "Как я отвечаю, когда заказчик сомневается в моей работе?", [
        ("Заказчик", "Заказчик просит повторно проверить лак.", "Однажды образец потемнел при перевозке."),
        ("Куратор", "Куратор вернул акт без подписи.", "На прошлой сдаче пришлось повторить осмотр."),
        ("Технолог", "Технолог изменил оценку срока сушки.", "После спешки пришлось переделывать раму.")]),
    "dispatcher": (84, 28, "Что со мной происходит, когда я теряю контроль над графиком?", [
        ("Водитель", "Водитель поменял порядок остановок.", "После объезда мы потеряли час."),
        ("Сменщик", "Сменщик просит перенести дежурство.", "Мне уже приходилось оставаться на ночь."),
        ("Механик", "Механик задержал выдачу машины.", "В прошлый раз отменили рейс.")]),
    "organizer": (64, 86, "Как мне сохранить самостоятельность при согласовании выставки?", [
        ("Галерист", "Галерист поменял план зала без согласования.", "Я уже уступал место у входа."),
        ("Художник", "Художник настоял на другом освещении.", "Наш макет однажды отклонили в день открытия."),
        ("Спонсор", "Спонсор требует заменить афишу.", "На прошлой выставке за меня выбрали название.")]),
}
SEEDS = range(91601, 91605)


def bind(fn, **data):
    # Local globals keep the archived v5 implementation and other callers intact.
    return FunctionType(fn.__code__, {**fn.__globals__, **data}, fn.__name__,
                        fn.__defaults__, fn.__closure__)


def run(key, seed, transfer):
    distrust, autonomy, request, rows = PROFILES[key]
    profile = dict(key=key, distrust=distrust, autonomy=autonomy)
    scenes = [(event, who, "Что изменилось?", "Требую вернуть всё как было.",
               "Давайте обсудим причины.", i) for i, (who, event, _) in enumerate(rows)]
    simulate = bind(model.trajectory, REQUEST=request, ANCHORS=[r[2] for r in rows],
                    reconstruct=lambda _: profile.copy(), dialogue=bind(model.dialogue, REQUEST=request))
    return simulate(seed=seed, count=365, baseline=60, followup=185, cadence=4,
                    combination=(1, 2, 5), situations=scenes, enable_transfer=transfer)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def state(e):
    return tuple(e[k] for k in ("before", "after", "action", "answer", "trust", "counterpart",
                                "interval", "perception", "memory", "emotion", "tension", "conflict"))


def audit(trial, off):
    branches = trial["branches"]
    require(len(branches) == len(off["branches"]) == 8, "branches")
    control = branches[7]["episodes"]
    require(control == off["branches"][7]["episodes"], "control")
    spans = [control[-1]["date"] - control[i]["date"] for i in (0, 180)]
    require(spans[0] >= 1095 and spans[1] >= 365, "span")
    metrics = {}
    for m, branch in enumerate(branches):
        events = branch["episodes"]
        require(len(events) == 365, "length")
        seen = {}
        for i, (e, c) in enumerate(zip(events, control)):
            require(all(e[k] == c[k] for k in ("date", "event", "who", "load", "exposure")), "calendar")
            require(e["phase"] == ("до" if i < 60 else "курс" if i < 180 else "после"), "phase")
            scheduled = m < 7 and 60 <= i < 180 and i % 4 == 0
            visit = (i - 60) // 4 + 1 if scheduled else None
            tech = (trial["combination"][(visit-1) % 3] if m == 6 else m) if scheduled else 7
            require(bool(e["frames"]) == scheduled and e["session"]["visit"] == visit
                    and e["session"]["tech"] == tech, "meeting")
            prev = events[i-1] if i else None
            require(e["before"] == (prev["after"] if prev else control[0]["before"]), "state")
            if prev:
                require(prev["date"] + prev["interval"]["days"] == e["date"], "gap")
            last = seen.get(e["who"])
            require(e["prior"] == last, "prior")
            if last is not None:
                contact = events[last]
                require(e["trust"][0] == contact["trust"][1] and e["memory"] == contact["answer"]
                        and e["counterpart"]["before"] == contact["counterpart"]["after"], "contact")
            seen[e["who"]] = i
            if i < 60 or not trial["transfer"]:
                require(state(e) == state(c), "unexpected divergence")
        def different(pair):
            return pair[0]["action"] != pair[1]["action"]
        pairs = list(zip(events, control))
        changed = [i for i, pair in enumerate(pairs) if different(pair)]
        metrics[branch["name"]] = dict(
            demands_per_100=round(100*sum(e["action"] == model.OPTIONS[1] for e in events)/365, 3),
            different=len(changed), last30=sum(map(different, pairs[-30:])),
            matching_tail=364-changed[-1] if changed else 365)
    return dict(days=spans, results=metrics, sha256=hashlib.sha256(canonical(trial).encode()).hexdigest())


def report():
    records, differences = {}, {}
    keys = list(itertools.product(SEEDS, PROFILES))
    for reverse in (False, True):
        for seed, key in (reversed(keys) if reverse else keys):
            starts = {}
            for transfer in ((False, True) if not reverse else (True, False)):
                starts[transfer] = run(key, seed, transfer)
            for transfer, trial in starts.items():
                label = f"{key}/{seed}/{'on' if transfer else 'off'}"
                result = audit(trial, starts[False])
                if reverse:
                    require(records[label] == result, label)
                else:
                    records[label] = result
            if not reverse:
                episodes = starts[False]["branches"][7]["episodes"][:60]
                differences.setdefault(seed, {})[key] = [e["action"] for e in episodes]
    baseline = {}
    for seed, actions in differences.items():
        for a, b in itertools.combinations(actions, 2):
            n = sum(x != y for x, y in zip(actions[a], actions[b]))
            require(n > 0, "identical baseline")
            baseline[f"{seed}/{a}/{b}"] = n
    return dict(version=model.VERSION, synthetic=True, reverse_verified=True,
                baseline_differences=baseline, records=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--seed", type=int, choices=SEEDS, default=91601)
    parser.add_argument("--off", action="store_true")
    args = parser.parse_args()
    print(canonical(run(args.profile, args.seed, not args.off) if args.profile else report()))
