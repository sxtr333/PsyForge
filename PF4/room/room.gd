extends "res://movement.gd"

const MOODS=["ожидание","тревога","напряжение","интерес","удивление","радость","спокойствие"]
var camera=Camera3D.new()
var hud=preload("res://hud.gd").new()
var frames={}
var names=[]
var lab=false
var branch="A"
var seconds=0.0
var speed=1.0
var playing=false
var diff=-1
var yaw=.155
var pitch=.54
var zoom=1.0
var dragging=false
var scrubbing=false
var clock=0.0
var tags=[]
var file_error=""

func validate(data):
    if not data is Dictionary or not data.get("roles") is Array or not data.get("branches") is Dictionary: return false
    if data.roles.size()!=3: return false
    var speakers=["Клиент","Психолог"]
    for s in data.roles:
        if not s is String or s.strip_edges()=="" or s.length()>24 or "\n" in s or s in speakers: return false
        speakers.append(s)
    for b in ["A","B"]:
        var f=data.branches.get(b)
        if not f is Array or f.is_empty() or f.size()>5000: return false
        for line in f:
            if not line is Dictionary or not line.get("speaker") in speakers or not line.get("line") is String: return false
            if line.line.length()>300 or not line.get("poses") is Array or line.poses.size()!=3: return false
            for p in line.poses:
                if not p is Array or p.size()!=4 or not p[3] in MOODS: return false
                for j in range(3):
                    if typeof(p[j]) not in [TYPE_INT,TYPE_FLOAT] or not is_finite(p[j]): return false
                if absf(p[0])>4.8 or absf(p[1])>3.5 or absf(p[2])>360: return false
    return data.branches.A.size()==data.branches.B.size()

func _ready():
    var path="res://session.json"
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--session="):
            path=arg.trim_prefix("--session=")
            lab=false
    var data=JSON.parse_string(FileAccess.get_file_as_string(path)) if FileAccess.file_exists(path) else null
    if not validate(data):
        file_error="Не удалось открыть запись. Проверьте роли, реплики и позы в session.json."
        printerr(file_error)
        if DisplayServer.get_name()=="headless":
            set_process(false)
            set_process_input(false)
            camera.free()
            hud.free()
            get_tree().quit(2)
            return
        data=JSON.parse_string(FileAccess.get_file_as_string("res://session.json"))
        if not validate(data):
            set_process(false)
            set_process_input(false)
            camera.free()
            hud.free()
            get_tree().quit(2)
            return
        lab=true
    names=data.roles+["Клиент","Психолог"]
    frames=data.branches
    for i in range(frames.A.size()):
        if frames.A[i]!=frames.B[i]:
            diff=i
            break
    build_space()
    add_child(camera)
    camera.current=true
    camera.projection=Camera3D.PROJECTION_ORTHOGONAL
    var layer=CanvasLayer.new()
    add_child(layer)
    layer.add_child(hud)
    hud.size=Vector2(1440,900)
    hud.mouse_filter=Control.MOUSE_FILTER_IGNORE
    hud.sim=self
    reset_lab()
    var start_lab=lab
    lab=true
    set_mode(start_lab)
    update_scene(0)

var studio_copy={}
func set_mode(is_lab):
    if is_lab==lab and (lab or not props[0].visible): return
    if not is_lab:
        studio_copy={"selected":selected,"states":states.duplicate(),"actors":people.map(func(p): return p.root.transform)}
        selected=-1
        playing=false
    elif studio_copy.is_empty():
        reset_lab()
    else:
        selected=studio_copy.selected
        states=studio_copy.states.duplicate()
        for i in range(5): people[i].root.transform=studio_copy.actors[i]
    lab=is_lab
    for p in props: p.visible=lab

func seek(t):
    playing=false
    seconds=clampf(t,0,frames.A.size()*5.0)

func step_id():
    return mini(floori(seconds/5),frames.A.size()-1)

func jump(n):
    seek(clampi(n,0,frames.A.size()-1)*5+1.3)

func toggle():
    if lab: drop_item()
    else:
        if seconds>=frames.A.size()*5: seconds=0
        playing=not playing

func focus(i):
    if lab and (phase!="idle" or holding>=0): return
    selected=i
    notice=""
    if not lab: playing=false

func replay(delta):
    if playing:
        seconds=minf(frames.A.size()*5,seconds+delta*speed)
        if seconds>=frames.A.size()*5: playing=false
    var n=step_id()
    var f=frames[branch][n]
    var u=clampf((seconds-n*5)/1.22,0,1)
    var t=smoothstep(0,1,u)
    for i in range(5):
        var gait=0.0
        if i<3:
            var a=frames[branch][maxi(0,n-1)].poses[i]
            var b=f.poses[i]
            var p=people[i].root
            var start=Vector3(a[0],0,a[1])
            var finish=Vector3(b[0],0,b[1])
            p.position=start.lerp(finish,t)
            p.rotation.y=lerp_angle(deg_to_rad(a[2]),deg_to_rad(b[2]),t)
            gait=sin(u*4*PI)*minf(1,start.distance_to(finish)*2)
            states[i]=b[3]
        articulate(i,states[i] if i<3 else "",gait,0,0,names[i]==f.speaker,seconds)

func _process(delta):
    update_scene(minf(delta,.05))

func update_scene(delta):
    clock+=delta
    var center=Vector3(0,.82,0)
    camera.size=(8.25+3.2*(pitch-.54))/zoom
    camera.position=center+Vector3(sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch))*18
    camera.look_at(center)
    for i in range(4):
        walls[i].visible=cos(yaw-i*PI/2)>.12 and pitch<1.38
    if lab: update_motion(delta,clock)
    else: replay(delta)
    var active=selected if lab else names.find(frames[branch][step_id()].speaker)
    ring.visible=active>=0
    if active>=0: ring.position=people[active].root.position
    update_labels(active)
    hud.queue_redraw()

func screen(p): return camera.unproject_position(p)

func update_labels(active):
    tags.clear()
    var used=[]
    for p in people:
        var anchor=screen(p.head.global_position+Vector3.UP*.15)
        var foot=screen(p.root.global_position)
        used.append(Rect2(anchor-Vector2(24,27),Vector2(48,54)).expand(foot+Vector2(24,5)).expand(foot-Vector2(24,5)))
    for i in range(5):
        var xy=screen(people[i].head.global_position+Vector3.UP*.15)
        var w=clampf(24+names[i].length()*11,52,224)
        var at=xy-Vector2(w*.5,66)
        var r=Rect2(at,Vector2(w,30))
        for j in range(26):
            var offset=Vector2(0,-j*34) if j<4 else Vector2((1 if j%2==0 else -1)*(w+5)*(1+floori((j-4)/8.0)),((j-4)%8)*17-34)
            r.position=(at+offset).clamp(Vector2(15,100),Vector2(1424-w,718))
            var free=true
            for other in used:
                if other.intersects(r.grow(3)):
                    free=false
                    break
            if free: break
        used.append(r)
        tags.append([r,xy,names[i],i==active,i==selected])

func pick(pos):
    if hud.click(pos): return
    if lab and phase!="idle": return
    for i in range(tags.size()):
        if tags[i][0].has_point(pos):
            focus(i)
            return
    if lab:
        for i in range(props.size()):
            if screen(props[i].position).distance_to(pos)<maxf(21,39*zoom):
                command(Vector3.ZERO,i)
                return
    var hit=-1
    var best=36*zoom
    for i in range(5):
        var p=people[i]
        var foot=screen(p.root.global_position)
        var head=screen(p.head.global_position+Vector3.UP*.1)
        var distance=Geometry2D.get_closest_point_to_segment(pos,foot,head).distance_to(pos)
        if distance<best:
            best=distance
            hit=i
    if hit>=0:
        focus(hit)
        return
    if lab:
        if selected>=3: notice="Для движения выберите стоящую фигуру"
        else:
            var target=Plane(Vector3.UP,0).intersects_ray(camera.project_ray_origin(pos),camera.project_ray_normal(pos))
            if target!=null: command(target)
    else: selected=-1

func action(key):
    match key:
        "lab":
            if not lab: set_mode(true)
        "replay":
            if lab: set_mode(false)
        "camera":
            if pitch>1.3:
                pitch=.54
                yaw=.155
            else:
                pitch=1.535
                yaw=0
            zoom=1
        "reset": reset_lab()
        "A","B": branch=key
        "diff":
            if diff>=0: jump(diff)
        "play": toggle()
        "prev": jump(step_id()-1)
        "next": jump(step_id()+1)
        "speed": speed={1.0:2.0,2.0:.5,.5:1.0}[speed]
        "mood":
            if selected in [0,1,2]: states[selected]=MOODS[(MOODS.find(states[selected])+1)%MOODS.size()]
        "close": file_error=""
    update_scene(0)

func _input(e):
    if e is InputEventKey and e.pressed and not e.echo:
        match e.keycode:
            KEY_SPACE: toggle()
            KEY_TAB: set_mode(not lab)
            KEY_T: action("camera")
            KEY_R:
                if lab: reset_lab()
                else: seek(0)
            KEY_LEFT:
                if not lab: action("prev")
            KEY_RIGHT:
                if not lab: action("next")
            KEY_A,KEY_B:
                if not lab: action("A" if e.keycode==KEY_A else "B")
            KEY_1,KEY_2,KEY_3: focus(e.keycode-KEY_1)
            KEY_ESCAPE:
                file_error=""
                if not lab: selected=-1
    if e is InputEventMouseButton:
        if e.button_index==MOUSE_BUTTON_RIGHT: dragging=e.pressed
        if e.button_index==MOUSE_BUTTON_LEFT:
            scrubbing=false
            if e.pressed: pick(e.position)
        if e.pressed and e.button_index==MOUSE_BUTTON_WHEEL_UP: zoom=minf(1.7,zoom*1.08)
        if e.pressed and e.button_index==MOUSE_BUTTON_WHEEL_DOWN: zoom=maxf(.72,zoom/1.08)
    if e is InputEventMouseMotion:
        if dragging:
            yaw-=e.relative.x*.006
            pitch=clampf(pitch+e.relative.y*.005,.23,1.535)
        if scrubbing and not lab: hud.scrub(e.position.x)

