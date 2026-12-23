"""PsyForge PF4. Эталон на стандартной библиотеке. См. MATH.md."""
import argparse
import csv
import hashlib
import itertools
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from statistics import fmean, stdev

SKILLS = ("pause", "ask", "plan")
ACTIONS = (*SKILLS, "skip")
LABELS = dict(zip(ACTIONS, ("Дать слово", "Уточнить", "Согласовать шаг", "Пропустить ход")))
LINES = dict(zip(ACTIONS, (
    "Продолжай, я дослушаю.",
    "Что именно изменилось в планах?",
    "Предлагаю через час сверить расписание. Подойдёт?",
    "Давай вернёмся к этому позже.",
)))
EVENTS = {
    "pause": ("Встречу перенесли, и я ещё не всё рассказал.", "Я про ремонт не договорила. Можно продолжить?",
              "С поездкой всё изменилось, дай мне закончить мысль.", "Выходной сдвинулся. Хочу сначала всё объяснить."),
    "ask": ("Доставку сдвинули, время пока непонятно.", "Порядок дежурств изменился, там есть нюанс.",
            "Маршрут поменялся, в письме две версии.", "На праздник пришло новое приглашение. Дата под вопросом."),
    "plan": ("Заказ отложили. Как теперь поступим?", "Наш вечер освободился. Давай договоримся о следующем шаге.",
             "Рейс отложен. Надо решить, когда сверить планы.", "Зал занят. Давай решим, как быть дальше."),
}
ORDERS = {"-".join(p): p for p in itertools.permutations(SKILLS)}
A = "-".join(SKILLS)
CONTROL = "control"
STRATEGIES = {**ORDERS, CONTROL: ()}
WORLDS = {"base": (0.78, 0.65), "fast": (0.50, 0.65), "placebo": (0.78, 0.0), "no_memory": (0.0, 0.65)}
DEV, EVAL = range(100000, 100128), range(200000, 200512)
WEEKS = range(1, 17)
TRAIN = 12


@dataclass(frozen=True)
class Event:
    week: int
    text: str
    cue: str
    need: str
    noise: tuple


def uniform(seed, week, stream):
    key = f"pf4-v1|{seed}|{week}|{stream}".encode("ascii")
    bits = int.from_bytes(hashlib.sha256(key).digest()[:6], "big")
    return (bits + 0.5) / 2**48


@lru_cache(maxsize=1024)
def schedule(seed):
    result = []
    for week in WEEKS:
        def draw(stream):
            return uniform(seed, week, stream)
        index = int(3 * draw("need"))
        offset = 0 if draw("signal") < 0.75 else 1 + int(2 * draw("offset"))
        cue = SKILLS[(index + offset) % 3]
        variant = 2 * int(week > TRAIN) + int(2 * draw("variant"))
        noise = tuple(-math.log(-math.log(draw(action))) for action in ACTIONS)
        result.append(Event(week, EVENTS[cue][variant], cue, SKILLS[index], noise))
    return tuple(result)


def decide(cue, memory, noise):
    """На входе нет цели, номера стратегии, seed, недели и оценки."""
    scores = [1.4 * (s == cue) + 2.6 * memory[s] for s in SKILLS] + [1.0]
    return ACTIONS[max(range(4), key=lambda i: scores[i] + noise[i])]


def simulate(seed, strategy, world="base"):
    order = STRATEGIES[strategy]
    rho, gain = WORLDS[world]
    memory = dict.fromkeys(SKILLS, 0.0)
    rows = []
    for event in schedule(seed):
        ex = order[(event.week - 1) % 3] if event.week <= TRAIN and order else None
        memory = {s: rho * memory[s] for s in SKILLS}
        if ex:
            memory[ex] += gain * (1.0 - memory[ex])
        action = decide(event.cue, memory, event.noise)
        rows.append(dict(exercise=ex, action=action, line=LINES[action],
                         ok=int(action == event.need), memory=memory))
    return rows


def score(rows):
    if len(rows) != len(WEEKS):
        raise ValueError("Неполная траектория")
    return fmean(r["ok"] for r in rows[TRAIN:])


def example(seed, a, b, world="base"):
    left, right = simulate(seed, a, world), simulate(seed, b, world)
    days = [dict(week=e.week, event=e.text, cue=e.cue, need=e.need, A=l, B=r)
            for e, l, r in zip(schedule(seed), left, right, strict=True)]
    return dict(seed=seed, a=score(left), b=score(right), days=days)


def select(means):
    rank = sorted(ORDERS, key=lambda s: (-means[s], s))
    return dict(winner=rank[0], b=next(s for s in rank if s != A), rank=rank,
                tied_top=[s for s in rank if means[s] == means[rank[0]]])


def paired(right, left):
    d = [100 * (y - x) for y, x in zip(right, left, strict=True)]
    mean = fmean(d)
    radius = 1.96 * stdev(d) / math.sqrt(len(d))
    return dict(delta_pp=mean, ci_pp=[mean - radius, mean + radius],
                wins_a=sum(x < 0 for x in d), wins_b=sum(x > 0 for x in d), ties=d.count(0))


def compare(world, scores, b, winner):
    control, left, right = scores[CONTROL], scores[A], scores[b]
    item = dict(id=world, a=fmean(left), b=fmean(right), control=fmean(control), **paired(right, left))
    for label, x, y in (("b_vs_control", right, control), ("winner_vs_a", scores[winner], left),
                        ("winner_vs_control", scores[winner], control)):
        p = paired(x, y)
        item[label + "_pp"], item[label + "_ci_pp"] = p["delta_pp"], p["ci_pp"]
    item["rates"] = {s: fmean(col) for s, col in scores.items()}
    return item


def evaluate(world, seeds, split, writer):
    scores = {s: [] for s in STRATEGIES}
    counts = {s: [0] * len(WEEKS) for s in STRATEGIES}
    for seed in seeds:
        values = []
        check = None
        for s in STRATEGIES:
            rows = simulate(seed, s, world)
            val = score(rows)
            scores[s].append(val)
            values.append(val)
            for j, row in enumerate(rows):
                counts[s][j] += row["ok"]
            if world in ("placebo", "no_memory"):
                actions = [row["action"] for row in rows[(TRAIN if world == "no_memory" else 0):]]
                if check is not None and check != actions:
                    raise RuntimeError(f"Контроль симметрии нарушен {world} {seed} {s}")
                check = actions
        writer.writerow([split, world, seed, *values])
    return scores, {s: [c / len(seeds) for c in col] for s, col in counts.items()}


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def run(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    plan = dict(version="pf4-v1", dev=[DEV.start, DEV.stop], eval=[EVAL.start, EVAL.stop],
                seeds="start inclusive, stop exclusive", strategies=STRATEGIES, worlds_rho_gain=WORLDS,
                train=TRAIN, test=[13, 14, 15, 16], a=A,
                criterion="mean test hit rate, DEV base descending then id ascending, exclude control",
                b="first ranked non-A", primary="EVAL base winner minus A",
                secondary="winner minus control and B minus A", interval="paired normal 95% MC",
                engine_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    write_json(out / "plan.json", plan)
    examples, worlds = [], []
    with (out / "pairs.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["split", "world", "seed", *STRATEGIES])
        dev, _ = evaluate("base", DEV, "DEV", writer)
        means = {s: fmean(col) for s, col in dev.items()}
        picked = select(means)
        b, winner = picked["b"], picked["winner"]
        stream.flush()
        write_json(out / "selection.json", dict(**picked, dev=means))
        for world in WORLDS:
            scores, weekly = evaluate(world, EVAL, "EVAL", writer)
            worlds.append(compare(world, scores, b, winner))
            if world == "base":
                strategies = [dict(id=s, order=order, dev=means[s], eval=fmean(scores[s]), weekly=weekly[s])
                              for s, order in STRATEGIES.items()]
                for sign in (1, -1):
                    seeds = [seed for seed, x, y in zip(EVAL, scores[A], scores[b], strict=True)
                             if sign * (y - x) > 0]
                    examples.extend(example(seed, A, b) for seed in seeds[:2])
                if not examples:
                    examples.append(example(EVAL.start, A, b))
    result = dict(dev_n=len(DEV), eval_n=len(EVAL), runs=(len(DEV)+len(WORLDS)*len(EVAL))*len(STRATEGIES),
                  a=A, b=b, winner=winner, b_is_winner=(b == winner), tied_top=picked["tied_top"],
                  strategies=strategies, worlds=worlds, examples=examples, labels=LABELS)
    write_json(out / "examples.json", examples)
    write_json(out / "summary.json", result)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Сравнить порядок упражнений в синтетической модели PF4.")
    cli.add_argument("out", type=Path, help="Новый каталог результатов")
    args = cli.parse_args()
    result = run(args.out)
    print(f'{result["runs"]} траекторий. Итоги в {args.out / "summary.json"}')
