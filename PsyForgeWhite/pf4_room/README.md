# PF4 case room (`PsyForgeWhite/pf4_room`)

Reusable **white matte** 3D viewport for PF4 §2.3: three standing figures (roles from session JSON), two seated observers, orbit camera, **isolated** branches `C` / `A` / `B`. Studio mode stays in `room.gd`; this package is replay-only.

**RUN:** `./runs/pf4-20261213-182300`  
**Entry scene:** unchanged — still `res://room.tscn` → `room.gd`.

## Files

| File | Role |
|------|------|
| `case_room.gd` | Case viewport node (`Node3D` + `stage.gd` room build) |
| `case_hud.gd` | Top/bottom chrome matching `hud.gd` palette |
| `../pf4_ui/case_hud.gd` | Shared dashboard helpers (`ROOM_SIGNALS`, scrub geometry, button→command) |
| `case_contract.gd` | Session + `index.json` validation, `frame_from`/`frame_to` |
| `case_divergence.gd` | First divergence (`action` default, `text`, `frame`) |
| `test_pf4_room.gd` | Headless regression (no Ollama / network) |
| `capture_pf4_room.gd` | PNG + JSON metadata line on stdout |
| `fixtures/triple_step.json` | Minimal C/A/B session |

## Coordinator wiring (minimal)

Add a child next to the existing sim **without** replacing `room.gd`:

```gdscript
const Pf4CaseRoom = preload("res://pf4_room/case_room.gd")

var pf4_view

func _mount_pf4_case(session_path: String) -> void:
    pf4_view = Pf4CaseRoom.new()
    add_child(pf4_view)
    pf4_view.load_session(session_path)
    pf4_view.context_changed.connect(_on_pf4_context)
    pf4_view.step_changed.connect(_on_pf4_step)
    pf4_view.arm_changed.connect(_on_pf4_arm)
    pf4_view.divergence_updated.connect(_on_pf4_divergence)
    pf4_view.together_changed.connect(_on_pf4_together)
```

Toggle visibility vs legacy replay: hide the main `room` canvas/3D when `python -m psyforge case` is active, show `pf4_view` only.

### Load paths

1. **Scene JSON** (REF / export): `pf4_view.load_session(path)`  
   - Absolute path or `res://…`  
   - If `branches.C` missing, `C` is cloned from `A` (`control_synthetic` in dashboard state).

2. **RUN index** (when `index.json` exists):  
   `pf4_view.load_from_index(run_root, run_root.path_join("index.json"), experiment_id, seed_optional)`

3. **Context only** (dashboard header):  
   `pf4_view.set_experiment_context(exp_id, origin_label, seed)`

Reference scenes from PF4 package:  
`./PF4/demo/scene-200000.json` (32 steps, A/B only → synthetic C).

## Dashboard integration points

### Signals (Godot → dashboard / HTML shell)

Canonical list also in `PsyForgeWhite/pf4_ui/case_hud.gd` → `ROOM_SIGNALS`.

| Signal | Payload | Use |
|--------|---------|-----|
| `context_changed` | `get_dashboard_state()` | Sync experiment/seed/arm/step/line/action |
| `step_changed` | `step`, `frame_from`, `frame_to` | Timeline, graph click-back, episode index |
| `arm_changed` | `arm: String` | A/B/C tabs; **never** merge poses across arms |
| `divergence_updated` | `first_step`, `criterion`, `has_divergence` | “К расхождению” / honest “Совпадают” |
| `playback_changed` | `playing`, `seconds`, `speed` | Transport bar |
| `figure_focused` | `index`, `name`, `mood` | Selected-figure card (pose ≠ diagnosis) |
| `together_changed` | `enabled`, `left_arm`, `right_arm` | Split view: mount **two** viewports |
| `hud_visibility_changed` | `visible` | Mirror `H` key |
| `load_failed` | `reason` | Show error; do not fall back to another run silently |

### Commands (dashboard → Godot)

Call `handle_dashboard_command(cmd, args)`:

| `cmd` | `args` / notes |
|-------|----------------|
| `arm` | `{ "arm": "A" }` or HUD `arm:A` |
| `step` | `{ "step": 0 }` (0-based) |
| `seek_event` | `{ "frame_from": N }` from `index.json` episode row |
| `divergence` | `{ "criterion": "action" \| "text" \| "frame" }` |
| `first_divergence` | jump to first diff |
| `together` | `{ "enabled": true, "left": "A", "right": "B" }` — dashboard creates two case room instances with **same** `step`, different `set_arm` |
| `play` / `prev` / `next` / `speed` / `camera` / `hud` | transport & chrome |

`get_dashboard_state()` fields for tabs §2.3:

- **Tab 1 (scene):** `line`, `speaker`, `action`, `arms`, `divergence_*`, `control_synthetic`
- **Tab 2 (series):** not computed here — dashboard reads `RUN/index.json` `metrics` / `series`; use `step_changed.frame_*` only to seek
- **Tab 3 (published):** static `PF4/case/entry.json` + `research/observed.json` in dashboard; map sidebar can call `seek_event` from `memory_refs` / step

**Scores / metrics:** camera, arm, and pose changes must not write back to index; this node is read-only for experiment data.

### Keyboard (in-tree)

`H` HUD · `Space` play · `←/→` step · `A`/`B`/`C` arm · `D` first divergence · `T` camera · RMB orbit

### PNG / K4 preview

```bash
godot --path PsyForgeWhite --headless -s res://pf4_room/capture_pf4_room.gd -- \
  --session=/path/to/scene.json --out="$RUN/preview/view.png" \
  --arm=B --step=5 --width=1152 --height=720
```

Stdout: `PF4_CAPTURE {"view":"capture","seed":…,"frame_from":…,…}` for `frame_map.json`.

Sizes **1152×720** and **1920×1080**: run twice with `--width/--height`. Headless capture is **not** a substitute for on-display FPS checks (§2.3).

## Tests

```bash
godot --path PsyForgeWhite --headless -s res://pf4_room/test_pf4_room.gd
```

Exit `0` prints `PF4_ROOM_OK …`.

Optional REF smoke (longer):

```bash
godot --path PsyForgeWhite --headless -s res://pf4_room/capture_pf4_room.gd -- \
  --session=./PF4/demo/scene-200000.json \
  --out=/tmp/pf4-ref.png --step=10 --arm=B
```

## Limits (pf4-room agent)

- Does not modify `room.gd`, `room.tscn`, RUN artifacts, or PF4 immutable tree.
- No Ollama / network / model calls.
- “Вместе” needs dashboard-side dual viewport; this node only emits `together_changed`.
- Full HTML tabs (week chart, blind review, P-01 map) belong to **pf4-dashboard**; hooks above are the contract.