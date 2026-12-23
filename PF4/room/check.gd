extends SceneTree
func _initialize():
    call_deferred("start")
func start():
    var s=load("res://room.tscn").instantiate()
    root.add_child(s)
    s.set_process(false)
    await process_frame
    if s.file_error!="" or s.frames.A.size() not in [16,32] or s.lab:
        quit(2)
        return
    var count=0
    for k in ["A","B"]:
        s.action(k)
        for i in range(s.frames[k].size()):
            s.jump(i)
            s.update_scene(0.0)
            await process_frame
            if s.step_id()!=i or s.hud.draw_ops.is_empty() or s.branch!=k:
                quit(3)
                return
            for n in range(3):
                var p=s.frames[k][i].poses[n]
                if not s.people[n].root.position.is_equal_approx(Vector3(p[0],0,p[1])):
                    quit(4)
                    return
            count+=1
    print("PF4 OK frames=",count,"  first_difference=",s.diff)
    quit(0)
