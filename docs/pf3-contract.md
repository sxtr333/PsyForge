# PF3 integration contract (coordinator)

## Ownership

| Agent | Paths |
|-------|--------|
| pf3-score | `psyforge/study/objects_run.py`, `tests/pf3_score/` |
| pf3-family | `psyforge/family/`, `tests/pf3_family/` |
| pf3-lab | `psyforge/experiments/`, `tests/pf3_lab/` |
| pf3-model | `psyforge/providers/`, `psyforge/spatial/parse.py`, `psyforge/spatial_align.py` |
| pf3-room | `PsyForgeWhite/room.gd`, `movement.gd`, `playback/`, `verify_pf3.gd` |
| pf3-ui | `PsyForgeWhite/hud.gd`, `PsyForgeWhite/pf3_ui/`, `capture_pf3.gd` |
| Integrator | `psyforge/app.py`, `psyforge/godot.py`, `start-psyforge.sh`, `tools/pf3_accept.py`, `runs/pf3-*` |

## Objects pair result (C1)

Produced by `psyforge.study.objects_run.pair_result_from_directory` and written as `objects_analysis.json` (never overwrites `summary.json` on old runs).

Fields: `case_id`, `seed`, `scenario_version`, `policy_a`, `policy_b`, `a`, `b` (0/1/null), `reason_a`, `reason_b`, `profile`, `assisted`, `replay_path`, `event_hash`, `config_hash`, plus embedded `quiet_hour_summary` for audit only.

Production scorer: `psyforge.lab.objects.score_objects` + branch outcomes from `spatial.json`. **Do not import** `PF3/oracle.py` in production code.

## Family episode (C3)

`psyforge.family.sim.episode(seed, memory=..., reverse=...)` — sole production source. `PF3/pilot.py` remains reference only.

## Compare bundle (C4)

`psyforge.compare.bundle.write_bundle(path)` → `compare.json` + `manifest.json`. Godot: `--compare=<path>`.

## Lab (C2)

```bash
.venv/bin/python -m psyforge lab --scenario objects-study --profile mock --plan <plan.json> --out runs/pf3-<id>/objects-study
```

Seeds: dev `41000–41019`, holdout `61000–61019` (`psyforge.experiments.objects_study`).

## Qwen budget (C5)

Before each Ollama generation: `python3 PF3/drive.py reserve 1`. Natural mode: no boost in `spatial_sim` when `decision_mode=natural`.