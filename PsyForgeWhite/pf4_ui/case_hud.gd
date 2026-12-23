extends RefCounted
## Dashboard helpers: layout, подписи, сопоставление кликов с `pf4_room/case_room.gd`.
## Сигналы комнаты — см. `ROOM_SIGNALS` и `signal_payload_hint`.

## Эмиттер: Pf4CaseRoom (`pf4_room/case_room.gd`).
const ROOM_SIGNALS := [
	"context_changed", # payload: get_dashboard_state()
	"step_changed", # step: int, frame_from: int, frame_to: int
	"arm_changed", # arm: String
	"divergence_updated", # first_step: int, criterion: String, has_divergence: bool
	"playback_changed", # playing: bool, seconds: float, speed: float
	"figure_focused", # index: int, role_name: String, mood: String
	"together_changed", # enabled: bool, left_arm: String, right_arm: String
	"hud_visibility_changed", # visible: bool
	"load_failed", # reason: String
]

const SCRUB_X0 := 310.0
const SCRUB_WIDTH := 942.0
const HEADER_H := 80.0
const FOOTER_H := 138.0

const INK := "19202b"
const BLUE := "2854ca"
const MID := "556175"
const LINE := "d5dae2"
const PALE := "eef1f6"
const W := "ffffff"


static func signal_payload_hint(signal_name: String) -> String:
	match signal_name:
		"context_changed":
			return "Dictionary from Pf4CaseRoom.get_dashboard_state()"
		"step_changed":
			return "0-based step; frame_from/to via case_contract.frame_span(step+1)"
		"seek_event":
			return "handle_dashboard_command(\"seek_event\", {frame_from}) — sync from index episode"
		_:
			return ""


static func origin_badge(origin: String) -> String:
	var o := origin.strip_edges().to_lower()
	if o == "reference":
		return "REF"
	if o == "ollama":
		return "LOCAL"
	if o == "fixture":
		return "FIXTURE"
	return o.to_upper()


static func divergence_button_label(first_step: int) -> String:
	return "К расхождению" if first_step >= 0 else "Совпадают"


static func scrub_seconds(x: float, beat: float, step_count: int) -> float:
	var n := maxi(1, step_count)
	return clampf((x - SCRUB_X0) / SCRUB_WIDTH, 0.0, 1.0) * float(n) * beat


static func timeline_playhead_x(seconds: float, beat: float, step_count: int) -> float:
	var n := maxi(1, step_count)
	return SCRUB_X0 + SCRUB_WIDTH * seconds / (beat * float(n))


static func divergence_marker_x(first_step: int, step_count: int) -> float:
	var n := maxi(1, step_count)
	if first_step < 0:
		return -1.0
	return SCRUB_X0 + SCRUB_WIDTH * float(first_step) / float(n)


static func fit_line(
	text: String,
	font: Font,
	max_width: float,
	start_size: int = 20,
	min_size: int = 14
) -> Dictionary:
	var s := text.replace("\n", " ")
	var fs := start_size
	while fs > min_size and font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > max_width:
		fs -= 1
	if font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > max_width:
		while s.length() > 1 and font.get_string_size(s + "…", HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > max_width:
			s = s.left(-1)
		s += "…"
	return { "text": s, "size": fs }


## Преобразует id кнопки HUD в вызов handle_dashboard_command(cmd, args).
static func room_command_from_button(key: String, ctx: Dictionary = {}) -> Dictionary:
	if key.begins_with("arm:"):
		return {"cmd": "arm", "args": {"arm": key.trim_prefix("arm:")}}
	var step := int(ctx.get("step", 0))
	var steps := maxi(1, int(ctx.get("steps", 1)))
	match key:
		"prev":
			return {"cmd": "step", "args": {"step": clampi(step - 1, 0, steps - 1)}}
		"next":
			return {"cmd": "step", "args": {"step": clampi(step + 1, 0, steps - 1)}}
		"play", "speed", "first_divergence", "camera", "together":
			return {"cmd": key, "args": {}}
		"divergence:text":
			return {
				"cmd": "divergence",
				"args": {"criterion": "text" if str(ctx.get("divergence_criterion", "action")) != "text" else "action"},
			}
		_:
			return {"cmd": key, "args": {}}


static func apply_room_command(room, key: String) -> bool:
	if room == null:
		return false
	var ctx: Dictionary = room.get_dashboard_state()
	var mapped := room_command_from_button(key, ctx)
	if mapped.cmd == "":
		return false
	room.handle_dashboard_command(mapped.cmd, mapped.args)
	return true


static func scrub_rect(viewport_w: float, viewport_h: float) -> Rect2:
	return Rect2(SCRUB_X0, viewport_h - 67.0, SCRUB_WIDTH, 50.0)


static func header_hit_test(pos: Vector2, viewport_h: float) -> bool:
	return pos.y < HEADER_H or pos.y >= viewport_h - FOOTER_H