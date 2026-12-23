extends "res://stage.gd"
## PF5's graphical room. The inherited floor, chair, mesh and articulation
## builders are reused as resources; no legacy scene or replay is loaded.

const FLOOR_LAYER := 1
const FIXTURE_LAYER := 2
const FLOOR_HALF := Vector2(5.3, 4.0)
const LIMIT := Vector2(3.0, 2.0)
## Keep these stage constants in sync with psyforge/pf5/world.py.
const CHAIR_AT := Vector2(0.0, -1.35)
const CHAIR_CLEARANCE := 0.58
const FIGURE_CLEARANCE := 0.55
const CHAIR_DEGREES := -42.0
const CLIENT_AT := Vector2(-3.37, 0.76)
const TABLE_AT := Vector2(1.47, -2.44)
const NOTICE_AT := Vector2(-.18, -2.38)
const FIGURE_COUNT := 3
const CLIENT := 3
const GUIDE := 4
const GHOST := 5
const FOCUS_COLOR := Color("#39676a")
const GOOD_COLOR := Color("#2f746a")
const BAD_COLOR := Color("#a35436")
const OBJECTS := ["time_card", "request", "receipt", "sheet", "envelope"]

var camera := Camera3D.new()
var empty_chair: Node3D
var table: Node3D
var notice_board: Node3D
var placement_outline: Node3D
var preview_base: Node3D
var object_nodes: Dictionary = {}
var _focus_mat := StandardMaterial3D.new()
var _preview_mat := StandardMaterial3D.new()
var _ghost_mat := StandardMaterial3D.new()


func _ready() -> void:
	build_space()
	_style_room()
	ring.name = "SelectionRing"
	_setup_marker(ring, _focus_mat, FOCUS_COLOR)
	ring.hide()

	add_person(false)
	for idx in range(people.size()):
		people[idx].root.name = ["Figure1", "Figure2", "Figure3", "Client", "Guide", "PreviewFigure"][idx]
		people[idx].root.hide()
		posture(idx)
	people[CLIENT].root.position = Vector3(CLIENT_AT.x, 0.0, CLIENT_AT.y)
	people[CLIENT].root.rotation_degrees.y = 54.0
	people[GUIDE].root.position = Vector3(CHAIR_AT.x, 0.0, CHAIR_AT.y)
	people[GUIDE].root.rotation_degrees.y = CHAIR_DEGREES

	empty_chair = node(self, people[GUIDE].root.position)
	empty_chair.name = "EmptyChair"
	empty_chair.rotation_degrees.y = CHAIR_DEGREES
	for part in people[GUIDE].root.get_children():
		if part is MeshInstance3D and part.material_override == mats.get(CHAIR + "false"):
			empty_chair.add_child(part.duplicate())
	_make_surface("FloorCollider", Vector3(0, -.12, 0), Vector3(FLOOR_HALF.x * 2.0, .24, FLOOR_HALF.y * 2.0), FLOOR_LAYER)
	_make_surface("ChairCollider", Vector3(0, .52, -.08), Vector3(.80, 1.04, .76), FIXTURE_LAYER, empty_chair)

	placement_outline = node(self)
	placement_outline.name = "PlacementBoundary"
	for x in [-LIMIT.x, LIMIT.x]:
		box(placement_outline, x, .005, 0.0, .018, .008, LIMIT.y * 2.0, "738982", true)
	for z in [-LIMIT.y, LIMIT.y]:
		box(placement_outline, 0.0, .005, z, LIMIT.x * 2.0, .008, .018, "738982", true)
	placement_outline.hide()

	preview_base = node(self)
	preview_base.name = "PreviewDirection"
	for i in range(32):
		var a := i * TAU / 32.0
		box(preview_base, sin(a) * .40, .012, cos(a) * .40, .058, .009, .021, "28766c", true).rotation.y = a
	box(preview_base, 0.0, .015, .53, .032, .009, .27, "28766c", true)
	box(preview_base, .058, .015, .65, .025, .009, .16, "28766c", true).rotation_degrees.y = -43.0
	box(preview_base, -.058, .015, .65, .025, .009, .16, "28766c", true).rotation_degrees.y = 43.0
	_setup_marker(preview_base, _preview_mat, GOOD_COLOR)
	preview_base.hide()
	_ghost_mat.albedo_color = Color(GOOD_COLOR, .53)
	_ghost_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_DEPTH_PRE_PASS
	_ghost_mat.roughness = .9
	_apply_ghost(people[GHOST].root)

	_build_objects()
	camera.name = "StageCamera"
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	camera.near = .1
	camera.far = 60.0
	add_child(camera)
	camera.make_current()


func _style_room() -> void:
	for mark in ground.get_children().slice(1):
		mark.hide()
	for wall in walls:
		for mesh in wall.get_children():
			mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for prop in props:
		prop.hide()
	for swatch in [[FLOOR, "bfc8cd"], [WALL, "e4e9e9"], [WALL_TRIM, "a9b5b8"], [WHITE, "f2f4f3"], [LATTE, "d7dede"], [FOOT, "d2dbdc"], [CHAIR, "c6d0d5"]]:
		var material: StandardMaterial3D = mats.get(str(swatch[0]) + "false")
		if material != null:
			material.albedo_color = Color(swatch[1])
	# Part materials may be created after the full room, but all standing and
	# seated legacy figures have already populated these entries.
	var energy := .49
	for child in get_children():
		if child is DirectionalLight3D:
			child.light_energy = energy
			child.shadow_bias = .085
			child.directional_shadow_max_distance = 23.0
			energy = .16
		elif child is WorldEnvironment:
			child.environment.ambient_light_energy = .28
			child.environment.background_color = Color("#d9e3e3")


func _make_surface(label: String, local_at: Vector3, dimensions: Vector3, layer: int, parent: Node3D = null) -> void:
	var body := StaticBody3D.new()
	body.name = label
	body.collision_layer = layer
	body.collision_mask = 0
	var collider := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = dimensions
	collider.shape = shape
	body.add_child(collider)
	(parent if parent != null else self).add_child(body)
	body.position = local_at


func _setup_marker(marker: Node3D, mat: StandardMaterial3D, color: Color) -> void:
	mat.albedo_color = color
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	for mesh in marker.get_children():
		if mesh is MeshInstance3D:
			mesh.material_override = mat


func _apply_ghost(part: Node3D) -> void:
	if part is MeshInstance3D:
		# The inherited unlit contact patch is not part of the silhouette.
		if part.material_override.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED:
			part.hide()
		else:
			part.material_override = _ghost_mat
			part.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for child in part.get_children():
		_apply_ghost(child)


func posture(idx: int, speaking := false, holding := false) -> void:
	# "спокойствие" selects a quiet geometric preset in the inherited system;
	# PF5 never interprets it as the participant's reported mood.
	articulate(idx, "спокойствие", 0.0, 0.0, .9 if holding else 0.0, speaking and not holding, 0.0)


func arrange_camera(yaw: float, pitch: float, zoom: float, dimensions: Vector2i, look := Vector3(-.25, .9, -.23), view_size := -1.0) -> void:
	var center := look
	var aspect := float(dimensions.x) / maxf(float(dimensions.y), 1.0)
	var span := 7.6 if view_size < 0.0 else view_size
	# Width stays large enough to keep both seating positions in a narrow pane.
	camera.size = maxf(span, (span * 0.62 + 1.1 * (pitch - .56)) * aspect) / zoom
	var distance := 18.0 if view_size < 0.0 else 11.0
	camera.position = center + Vector3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)) * distance
	camera.look_at(center)
	for i in range(walls.size()):
		walls[i].visible = cos(yaw - i * PI / 2.0) > .12 and pitch < 1.38


func floor_at(screen: Vector2) -> Variant:
	var origin := camera.project_ray_origin(screen)
	var direction := camera.project_ray_normal(screen)
	var end := origin + direction * camera.far
	var query := PhysicsRayQueryParameters3D.create(origin, end, FLOOR_LAYER)
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	if not hit.is_empty():
		var at: Vector3 = to_local(hit.position)
		return Vector2(at.x, at.z)
	# Still show an invalid candidate beyond the finite rendered room instead
	# of clamping a click on the wall/outside to a valid floor position.
	var floor_plane := Plane(global_basis.y.normalized(), global_position)
	var intersection: Variant = floor_plane.intersects_ray(origin, direction)
	if intersection == null:
		return null
	var at := to_local(intersection)
	return Vector2(at.x, at.z)


func show_preview(at: Vector2, degrees: float, valid: bool) -> void:
	var ghost: Node3D = people[GHOST].root
	ghost.position = Vector3(at.x, 0.0, at.y)
	ghost.rotation_degrees.y = degrees
	preview_base.position = ghost.position
	preview_base.rotation_degrees.y = degrees
	var color := GOOD_COLOR if valid else BAD_COLOR
	_ghost_mat.albedo_color = Color(color, .53)
	_preview_mat.albedo_color = color
	ghost.show()
	preview_base.show()


func hide_preview() -> void:
	people[GHOST].root.hide()
	preview_base.hide()


func hand(idx: int) -> Vector3:
	return to_local(people[idx].limbs[1][5].global_position) + Vector3.UP * .047


func object_support(id: String, holder := "table") -> Vector3:
	if holder == "notice_board":
		return Vector3(NOTICE_AT.x, .93, NOTICE_AT.y + .05)
	var i := OBJECTS.find(id)
	var positions := [Vector2(-.18, -.07), Vector2(-.28, .10), Vector2(.18, .07), Vector2(.14, -.13), Vector2(.1, .24)]
	var offset: Vector2 = positions[i]
	return Vector3(TABLE_AT.x + offset.x, .60 + .015 * i, TABLE_AT.y + offset.y)


func _build_objects() -> void:
	table = node(self, Vector3(TABLE_AT.x, 0.0, TABLE_AT.y))
	table.name = "CardTable"
	box(table, 0, .265, 0, .32, .53, .32, "bfc9cc")
	box(table, 0, .571, 0, 1.14, .054, .72, "e3e8e9")
	notice_board = node(self, Vector3(NOTICE_AT.x, 0.0, NOTICE_AT.y))
	notice_board.name = "NoticeStand"
	box(notice_board, 0, .453, 0, .17, .906, .18, "bfc9cc")
	box(notice_board, 0, .018, 0, .58, .036, .44, "c4cdd0")
	box(notice_board, 0, .907, 0, .71, .044, .50, "e3e8e9")
	notice_board.hide()
	for id in OBJECTS:
		var prop: Node3D = node(self)
		prop.name = id
		var color: String = {"time_card": "e5eee9", "request": "e4e9e6", "receipt": "d1e2d9", "sheet": "f8f8f3", "envelope": "e8e4d8"}[id]
		var w := .39 if id == "time_card" else .28
		var d := .28 if id in ["time_card", "envelope"] else .18
		var thickness := .035 if id in ["time_card", "envelope"] else .018
		box(prop, 0, thickness * .5, 0, w, thickness, d, color)
		if id == "envelope":
			box(prop, 0, thickness + .002, .04, w * .8, .006, .012, "b7a99a", true)
		elif id != "sheet":
			for i in range(3 if id == "time_card" else 2):
				box(prop, .028, thickness + .002, -.055 + i * .041, w * (.57 if i == 0 else .44), .006, .01, "627875", true)
		prop.hide()
		object_nodes[id] = prop
