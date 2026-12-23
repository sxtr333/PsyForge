extends RefCounted
## Local bridge for the story controls. The case retains ownership of layout,
## timeline, comparison views and displayed errors. No model is reachable here.
##
## list_forks() returns {ok, forks, warnings}; commit_fork()/open_fork()
## return {ok, experiment, records, warnings}; explain() returns {ok, changed,
## step, base, fork}. Any failure returns {ok=false, error}.

var python_executable := ""
var store_directory := ""


func list_forks() -> Dictionary:
	return _request(PackedStringArray(["list"]))


func commit_fork(arm: String, step: int, action: String) -> Dictionary:
	return _request(PackedStringArray(["fork", arm, str(step), action]))


func open_fork(fork_id: String) -> Dictionary:
	return _request(PackedStringArray(["open", fork_id]))


func explain(fork_id: String, step: int) -> Dictionary:
	return _request(PackedStringArray(["why", fork_id, str(step)]))


func _request(arguments: PackedStringArray) -> Dictionary:
	var project := ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
	var helper := project.path_join("psyforge/pf4/pf150_story.py")
	var python := python_executable
	if python.is_empty():
		python = OS.get_environment("PF150_PYTHON")
	if python.is_empty():
		var local := project.path_join(".venv/bin/python")
		python = local if FileAccess.file_exists(local) else "python3"
	if not FileAccess.file_exists(helper):
		return {"ok": false, "error": "Локальный сценарий Романа не найден."}
	var args := PackedStringArray(["-I", "-B", helper])
	if not store_directory.is_empty():
		args.append_array(PackedStringArray(["--store", ProjectSettings.globalize_path(store_directory)]))
	args.append_array(arguments)
	var output: Array = []
	var status := OS.execute(python, args, output, true)
	var text := "" if output.is_empty() else str(output[0]).strip_edges()
	if status != 0:
		return {"ok": false, "error": text if not text.is_empty() else "Локальный помощник истории не запустился."}
	var value: Variant = JSON.parse_string(text)
	if not value is Dictionary:
		return {"ok": false, "error": "Не удалось прочитать ответ сценария."}
	value["ok"] = true
	return value
