extends SceneTree
var s

func _initialize():
    call_deferred("test")

func finish_action():
    for i in range(900):
        s.update_scene(.033)
        if s.phase=="idle": return
    assert(false,"Motion did not finish")

func test():
    s=load("res://room.tscn").instantiate()
    root.add_child(s)
    s.set_process(false)
    await process_frame
    await process_frame
    if s.file_error!="": quit(2); return
    print("UI commands ",s.hud.draw_ops.size())
    assert(not s.validate({"roles":[],"branches":{}}))
    assert(s.validate({"roles":s.names.slice(0,3),"branches":s.frames}))
    s.set_mode(true)
    s.update_scene(0)
    var initial=s.props[0].position
    s.pick(s.screen(initial))
    finish_action()
    assert(s.holding==0)
    var pose=s.people[1].root.transform
    s.set_mode(false)
    s.jump(3)
    s.update_scene(.01)
    assert(not s.props[0].visible)
    s.set_mode(true)
    assert(s.people[1].root.transform==pose and s.holding==0)
    s.update_scene(0)
    assert(s.props[0].position.y>.9)
    s.focus(2)
    assert(s.selected==1)
    var goal=Vector3(1,0,-1.34)
    s.pick(s.screen(goal))
    finish_action()
    assert(s.people[1].root.position.distance_to(goal)<.01)
    s.drop_item()
    finish_action()
    var end=s.props[0].position
    assert(s.holding<0 and end.distance_to(initial)>1 and s.tick==3)
    s.command(Vector3(-.25,0,.46))
    finish_action()
    assert(s.tick==4 and s.props[0].position==end)
    s.focus(2)
    s.command(Vector3.ZERO,0)
    finish_action()
    assert(s.holding==0 and s.tick==5)
    s.action("reset")
    s.focus(0)
    s.command(Vector3.ZERO,1)
    finish_action()
    assert(s.holding==1)
    s.drop_item()
    finish_action()
    assert(s.holding==-1)
    s.command(Vector3(5.3,0,4))
    assert(s.phase=="idle")
    s.action("reset")
    s.command(Vector3(-.25,0,-2.35))
    finish_action()
    assert(s.tick==1)
    s.action("reset")
    s.command(Vector3(-.25,0,3.0))
    finish_action()
    s.command(Vector3(-.25,0,-2))
    finish_action()
    assert(s.tick==2)
    print("OBJECTS OK")
    s.set_mode(false)
    s.action("diff")
    if s.diff>=0: assert(s.step_id()==s.diff)
    for branch in ["A","B"]:
        s.action(branch)
        for i in range(s.frames.A.size()):
            s.jump(i)
            s.update_scene(0)
            assert(s.step_id()==i)
            for k in range(3):
                var p=s.frames[branch][i].poses[k]
                assert(s.people[k].root.position.distance_to(Vector3(p[0],0,p[1]))<.001)
                assert(s.states[k]==p[3])
                assert(absf(angle_difference(s.people[k].root.rotation.y,deg_to_rad(p[2])))<.001)
    s.focus(1)
    var before=s.seconds
    s.action("A")
    assert(s.seconds==before and s.selected==1)
    s.action("camera")
    s.action("speed")
    assert(s.speed==2.0 and s.pitch>1.3)
    s.seek(s.frames.A.size()*5)
    s.toggle()
    assert(s.playing and s.seconds==0)
    s.set_mode(true)
    s.update_scene(.03)
    assert(s.lab and s.props[0].visible)
    print("REPLAY OK ",s.frames.A.size()*2)
    quit()

