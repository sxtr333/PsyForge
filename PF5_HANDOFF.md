# PsyForge PF5 · передача владельцу

Фактический итог автономной сессии PF5 (Энди / пустое кресло). **Не** клинический вывод и **не** оценка эффективности терапии реальных людей.

## 1. Сеанс

| Поле | Значение |
|---|---|
| Старт | 2026-12-14T00:26:36+03:00 |
| Дедлайн часов | 2026-12-14T02:56:36+03:00 |
| Сдача | досрочно по запросу владельца (остановка простоя) |
| OUT | `runs/pf5-s01` |
| Приёмка | G1–G5 **PASS** · 97 unit OK · require-local PASS |

## 2. Как открыть

```bash
./start-psyforge.sh case
./start-psyforge.sh case --case-id P-01-LAB --chapter S01
.venv/bin/python -B tools/pf5_accept.py --offline
.venv/bin/python -B tools/pf5_accept.py --offline --require-local
```

Вкладки: **Личность · Семейная карта · Психотерапия · Жизненные события · Динамика · Память · Сравнение · Исследовательские выводы**.

## 3. Что закрывает жалобу на PF150

| Было плохо | Что сделано в PF5 |
|---|---|
| Не видно изменения личности | T0 с provenance + снимки T0…Tn |
| Нет промежуточных выводов | `chapter_report` 13 секций со ссылками на event id |
| Нет динамики поведения | 14 мер **n/N** + вкладка «Динамика» + клик → 3D |
| Нет связи встреча↔жизнь | маркеры цикла + word_action gaps |
| Мелкие различия веток | честный null LOCAL Δ + rule-based различия последствий |

## 4. Метрики (сводка)

Полная таблица: `EXPERIMENT_RESULTS.json`.

- **Baseline provenance:** DOCUMENTED 13 · INTERPRETATION 4 · SYNTHETIC 5 · OBSERVED 16 · UNKNOWN 18
- **14 мер:** frustration, refusal, agreement_break, listen, responsibility, error, boundaries, uncertainty, conflict, help, avoidance, follow_through, transfer, unprompted
- **LOCAL:** 4/4 pause · eligible_pairs=0 · **delta_pp=null** · 7 кандидатов проверки в UI
- **Главы:** S01–S06 native PASS
- **Скриншоты:** `runs/pf5-s01/coordinator-*/`

## 5. Документы сдачи

| Файл | Содержание |
|---|---|
| `runs/pf5-s01/RESULT.md` | CORE/UI/LOCAL/CHAPTERS/AUDIT |
| `RESEARCH_REPORT.md` | исследование + метрики + null Δ |
| `EXPERIMENT_RESULTS.json` | машиночитаемый полный пакет (~50 KB) |
| `runs/pf5-s01/BOARD.md` | журнал сессии |
| `runs/pf5-s01/accept/` | gates + логи финальной приёмки |

## 6. Ограничения

- Симуляция ≠ лечение людей.
- Пауза Qwen ≠ отказ участника в клиническом смысле.
- Квитанция доставки — правило симулятора.
- Малый N по многим мерам после одной главы.

## 7. Что смотреть вручную

1. Окно case или `./start-psyforge.sh case`
2. «Личность» / «Семейная карта» — provenance
3. Прогон главы → «Динамика» → клик по точке графика
4. «Сравнение» / Запись Qwen — null Δ и кандидаты проверки
5. «Исследовательские выводы» — конкретика, не «положительная динамика»
