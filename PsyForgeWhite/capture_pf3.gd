extends SceneTree
## Headless PNG capture for PF3 compare / replay.
## Usage: godot --path PsyForgeWhite --headless -s res://capture_pf3.gd -- --out=/tmp/pf3.png --session=...

func _initialize() -> void:
    var out_path := ""
    var session := ""
    var spatial := ""
    var compare := ""
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--out="):
            out_path = arg.trim_prefix("--out=")
        elif arg.begins_with("--session="):
            session = arg.trim_prefix("--session=")
        elif arg.begins_with("--spatial="):
            spatial = arg.trim_prefix("--spatial=")
        elif arg.begins_with("--compare="):
            compare = arg.trim_prefix("--compare=")
    var args: PackedStringArray = []
    if session != "":
        args.append("--session=" + session)
    if spatial != "":
        args.append("--spatial=" + spatial)
    if compare != "":
        args.append("--compare=" + compare)
    OS.set_cmdline_user_args(args)
    var scene := load("res://room.tscn").instantiate()
    root.add_child(scene)
    await create_timer(1.2).timeout
    if out_path == "":
        out_path = "user://pf3_capture.png"
    var img := root.get_viewport().get_texture().get_image()
    var err := img.save_png(out_path)
    if err != OK:
        push_error("save_png failed %s" % err)
        quit(3)
    print("PF3_CAPTURE ", out_path)
    quit(0)