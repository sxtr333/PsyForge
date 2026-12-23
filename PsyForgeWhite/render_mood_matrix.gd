extends SceneTree

const MOODS = preload("res://visual/mood_style.gd")

func _initialize() -> void:
    call_deferred("run")


func run() -> void:
    var out_dir := ""
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--out-dir="):
            out_dir = arg.trim_prefix("--out-dir=")
    if out_dir == "":
        push_error("need --out-dir=")
        quit(2)
        return
    var sim = load("res://room.tscn").instantiate()
    root.add_child(sim)
    sim.set_process(false)
    await process_frame
    sim.set_mode(true)
    sim.selected = 1
    sim.yaw = 0.42
    sim.pitch = 0.58
    sim.zoom = 1.05
    for mood in MOODS.ORDER:
        sim.states[1] = mood
        for _t in range(45):
            sim.update_scene(0.033)
        await process_frame
        await RenderingServer.frame_post_draw
        var im = root.get_texture().get_image()
        var path = out_dir.path_join("mood-%s.png" % mood)
        if im.save_png(path) != OK:
            push_error("save failed " + mood)
            quit(3)
            return
        print("saved ", path)
    print("MOOD MATRIX OK ", MOODS.ORDER.size())
    quit(0)