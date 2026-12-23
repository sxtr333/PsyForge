# PF2 — карта путей и контракт (черновик M0)

| Владелец | Путь | Назначение |
|----------|------|------------|
| v1 | `psyforge/world`, `archive`, `roles`, … | «Час тишины» |
| pf2-space | `psyforge/spatial/` | reducer v2: noop, move, take, put |
| pf2-storage | `psyforge/spatial_io/`, `archive.save(..., spatial=)` | `spatial.json`, связь с session |
| pf2-play | `PsyForgeWhite/room.gd` | replay + spatial |
| pf2-visual | `PsyForgeWhite/stage.gd`, `room.gd` | белая комната |
| pf2-local | `psyforge/providers`, prompts spatial | Ollama |
| координатор | `psyforge/godot.py`, `psyforge/app.py`, `psyforge/spatial_export.py`, `start-psyforge.sh` | viewers, CLI, `--scenario objects` → `spatial.json` |
| pf2-lab | `psyforge/lab/`, `python -m psyforge.lab mock-quiet` | mock series, objects scoring |

## spatial command (payload)

```json
{"op": "take", "object_id": "cube", "target": null}
```

Поля `actor`, `branch`, `tick` назначает движок Python.

## Запуск

- `./start-psyforge.sh` → `psyforge show` (white, последний run)
- `python -m psyforge replay DIR --viewer white|classic --view`
- `python3 PF2/pf.py doctor | check --base | view runs/demo42`