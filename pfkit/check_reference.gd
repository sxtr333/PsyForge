extends SceneTree

func _initialize():
    call_deferred("check")

func check():
    var room = load("res://room.tscn").instantiate()
    root.add_child(room)
    room.set_process(false)
    await process_frame
    for branch in ["A","B"]:
        room.switch(branch)
        assert(room.frames[branch].size()==10)
        for tick in range(10):
            room.seek(tick*5+1.4)
            room.update_scene()
            assert(room.current_step()==tick)
            var frame = room.frames[branch][tick]
            assert(room.subtitle.text == frame.line and room.speaker.text == frame.speaker)
            for i in range(3):
                var p = frame.poses[i]
                assert(room.people[i].root.position.is_equal_approx(Vector3(p[0],0,p[1])))
                assert(is_equal_approx(room.people[i].root.rotation.y,deg_to_rad(float(p[2]))))
                assert(room.tags[i].text.contains(p[3]))
    print("REFERENCE OK 20/20")
    quit()
