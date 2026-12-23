extends SceneTree
var room

func _initialize():
    call_deferred("test")

func test():
    room = load("res://room.tscn").instantiate()
    root.add_child(room)
    room.set_process(false)
    await process_frame
    room.toggle()
    room.step(1)
    assert(room.current_step()==1)
    room.inspect_role(0)
    room.update_scene()
    assert(room.selected_info.visible)
    room.change_speed()
    assert(room.speed==2.0)
    for key in ["A","B"]:
        room.switch(key)
        for i in range(7):
            room.seek(5*i+1.4)
            room.update_scene()
            assert(room.current_step()==i)
            assert(room.subtitle.text==room.frames[key][i].line)
            for n in range(3):
                assert(room.people[n].root.position.is_equal_approx(Vector3(room.frames[key][i].poses[n][0],0,room.frames[key][i].poses[n][1])))
    room.seek(100)
    room.toggle()
    assert(room.running and room.seconds==0.0)
    print("CHECK OK")
    quit()
