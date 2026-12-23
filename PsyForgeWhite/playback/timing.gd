extends RefCounted
## Согласованные границы фаз внутри одного хода (5 с). Опубликовано для pf2-space / Godot.
const BEAT := 5.0
const POSE_BLEND := 1.22
const WALK_START := 1.22
const WALK_END := 3.85
const TURN_END := 4.05
const GRIP_END := 4.95

static func pose_u(local_t: float) -> float:
	return clampf(local_t / POSE_BLEND, 0.0, 1.0)

static func walk_u(local_t: float) -> float:
	if local_t <= WALK_START:
		return 0.0
	if local_t >= WALK_END:
		return 1.0
	return (local_t - WALK_START) / (WALK_END - WALK_START)

static func grip_u(local_t: float) -> float:
	if local_t <= TURN_END:
		return 0.0
	if local_t >= GRIP_END:
		return 1.0
	return (local_t - TURN_END) / (GRIP_END - TURN_END)