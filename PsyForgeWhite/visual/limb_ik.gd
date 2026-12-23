extends RefCounted

static func mid(hip: Vector3, goal: Vector3, upper: float, lower: float, pole: Vector3) -> Vector3:
	var to_goal = goal - hip
	var dist = to_goal.length()
	if dist < 1e-5:
		return hip + Vector3.UP * upper
	var lim = clampf(dist, absf(upper - lower) + 1e-4, upper + lower - 1e-4)
	var dir = to_goal / dist
	var along = (upper * upper - lower * lower + lim * lim) / (2.0 * lim)
	var raise = sqrt(maxf(upper * upper - along * along, 0.0))
	var on_line = hip + dir * along
	var plane = pole - on_line
	plane -= dir * plane.dot(dir)
	if plane.length_squared() < 1e-8:
		plane = Vector3(dir.z, 0.0, -dir.x)
		if plane.length_squared() < 1e-8:
			plane = Vector3.UP
	plane = plane.normalized()
	return on_line + plane * raise