"""Семейный договор. Независимый пример на вымышленных правилах, без LLM.

Оба участника свободны по два часа из четырёх. Сначала выбирают час
на завтра, на второй день его пробуют, на третий меняется расписание.
Первичная метрика — удалось ли выделить полный час на третий день.
Возраст, эмоции, здоровье и реальное поведение из этих правил не следуют.
"""
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations, product

HOURS = (18, 19, 20, 21)
NAMES = ("Мама", "Брат")
_FREE = tuple(combinations(HOURS, 2))
_PAIRS = tuple((m, b) for m, b in product(_FREE, repeat=2) if set(m) & set(b))
Schedule = tuple[tuple[int, int], tuple[int, int]]


@dataclass(frozen=True)
class _Calendar:
    free: Schedule
    preferred: tuple[int, int]
    first: int
    # Какое занятие перенесли. Модель узнаёт об этом только на третий день.
    change: tuple[int, int, int]  # участник, прежний час занятия, новый час

    def later(self) -> Schedule:
        who, old, new = self.change
        updated = list(self.free)
        updated[who] = tuple(sorted((set(updated[who]) - {new}) | {old}))
        return tuple(updated)


def _calendar(seed):
    def draw(label, options):
        key = f"family-v1/{seed}/{label}".encode()
        return options[int.from_bytes(sha256(key).digest(), "big") % len(options)]

    free = draw("schedule", _PAIRS)
    # Можно подобрать общее окно в каждый день. Будущее не зависит от хода.
    shifts = [(who, old, new) for who in (0, 1)
              for old in HOURS if old not in free[who]
              for new in free[who]
              if ((set(free[who]) - {new}) | {old}) & set(free[1-who])]
    return _Calendar(free, tuple(draw(f"pref-{i}", h) for i, h in enumerate(free)),
                     draw("first", HOURS), draw("shift", shifts))


def _choose(notes, first):
    """Только открытые сведения. При равенстве — исходное пожелание, затем раньше."""
    def rank(hour):
        evidence = [person.get(hour) for person in notes]
        return (False in evidence, -evidence.count(True), hour != first, hour)
    return min(HOURS, key=rank)


def _check(free, hour, notes):
    """Обе роли сообщают, подходит ли итоговый час. Название стратегии недоступно."""
    yes = [hour in slots for slots in free]
    for person, answer in zip(notes, yes):
        person[hour] = answer
    if all(yes):
        return 1, ""
    if not any(yes):
        return 0, "Оба заняты"
    return 0, "Брат занят" if yes[0] else "Мама занята"


def _entry(line, hour, ok, reason, success):
    return dict(line=line, choice=f"{hour}:00–{hour+1}:00",
                outcome=success if ok else reason, ok=ok)


def _run(c, strategy, memory):
    notes = [{}, {}]
    if strategy == "A":
        answers = [c.first in slots for slots in c.free]
        for person, answer in zip(notes, answers):
            person[c.first] = answer
        words = ["да" if x else "нет" for x in answers]
        text = f"В {c.first}:00 удобно? Мама — {words[0]}, брат — {words[1]}."
    elif strategy == "B":
        for person, hour in zip(notes, c.preferred):
            person[hour] = True
        text = f"Когда удобно? Мама — в {c.preferred[0]}:00, брат — в {c.preferred[1]}:00."
    else:
        raise ValueError("Неизвестная стратегия")
    slot = _choose(notes, c.first)
    agreed, reason = _check(c.free, slot, notes)
    day1 = _entry(text, slot, agreed, reason, "Договорились на завтра")
    # Даже без личных заметок успешная бронь видна в общем календаре.
    if not memory:
        notes = [{}, {}]
    slot = slot if agreed else _choose(notes, c.first)
    ok, reason = _check(c.free, slot, notes)
    day2 = _entry("Проверим запись в календаре." if agreed else "Попробуем договориться ещё раз.",
                  slot, ok, reason, "Час тишины состоялся")
    # Новая запись. Старый выбор не является действующей бронью.
    if not memory:
        notes = [{}, {}]
    who, old, new = c.change
    notes[who].update({old: True, new: False})
    slot = _choose(notes, c.first)
    ok, reason = _check(c.later(), slot, notes)
    day3 = _entry("Выбираю час с учётом переноса.", slot, ok, reason, "Нашли свободный час")
    return day1, day2, day3


def episode(seed: int, *, memory: bool = True, reverse: bool = False) -> dict:
    """Один и тот же case_id для сопоставления режимов. Сводить их отдельно."""
    if type(seed) is not int or seed < 0:
        raise ValueError("seed должен быть целым неотрицательным числом")
    if type(memory) is not bool or type(reverse) is not bool:
        raise ValueError("memory и reverse должны быть логическими")
    c = _calendar(seed)
    paths = {key: _run(c, key, memory) for key in ("BA" if reverse else "AB")}
    who, old, new = c.change
    events = ("Завтра нужен час тишины для учёбы.",
              "Наступил следующий вечер. Планы семьи прежние.",
              f"{NAMES[who]} переносит занятие с {old}:00 на {new}:00.")
    days = [dict(day=i+1, event=event, A=paths["A"][i], B=paths["B"][i])
            for i, event in enumerate(events)]
    return dict(case_id=f"family-v1-{seed}", a=days[2]["A"]["ok"],
                b=days[2]["B"]["ok"], days=days)


if __name__ == "__main__":
    import json
    print(json.dumps(episode(42), ensure_ascii=False, indent=2))
