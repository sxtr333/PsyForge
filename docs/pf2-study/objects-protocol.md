# Objects mock series — protocol (offline)

Record **before** opening the holdout seed calendar.

1. Copy `psyforge.lab.default_hypothesis()` into the series folder as `hypothesis.json`.
2. Development calendar: `SYNTH_DEV_SEEDS` (20 seeds). Holdout: `HOLDOUT_SEEDS` (20 seeds, disjoint).
3. Run quiet mock batches via `psyforge.lab.run_mock_quiet_series` only when needed; prefer unit tests and synthetic objects pairs for objects scoring until `scenario=objects` is wired in the coordinator CLI.
4. Primary report: `n_valid`, `n_excluded`, `missing_a` / `missing_b`, `delta_pp`, per-episode `exclusion_reasons`, `reject_rate_*`, `replicas_*`.
5. Controls (descriptions): `psyforge.lab.control_experiments()` — AB order, no-spatial prompt, alternate scorer `score_objects_alternate_rules`.
6. Open one episode: `psyforge.lab.episode_view_command("objects-<seed>")` after a run exists under `runs/`.

Text archive `reference/PsyForge_Case_001.json` is **not** loaded into agents or viewers; use only for a future provenance audit checklist.