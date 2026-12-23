extends "res://movement.gd"

const MOODS=["ожидание","тревога","напряжение","интерес","удивление","радость","спокойствие"]
const PF2_TIMING=preload("res://playback/timing.gd")
const PF2_SPATIAL=preload("res://playback/spatial.gd")
const MOOD_STYLE=preload("res://visual/mood_style.gd")
const PF3_COMPARE=preload("res://pf3_ui/compare_panel.gd")
var camera=Camera3D.new()
var hud=preload("res://hud.gd").new()
var frames={}
var spatial_frames={}
var spatial_active=false
var spatial_path=""
var session_path=""
var names=[]
var lab=true
var branch="A"
var seconds=0.0
var speed=1.0
var playing=false
var diff=-1
var yaw=.155
var pitch=.54
var zoom=1.0
var orbit_drag=false
var orbit_shift=false
var scrubbing=false
var clock=0.0
var tags=[]
var file_error=""
var compare_mode=false
var compare_bundle={}
var compare_ep:Dictionary={}
var compare_ep_i=0
var compare_day=0
var compare_path=""
var pf4_mode=false
var pf4_index_path=""
var pf4_index:Dictionary={}
var pf4_arm="A"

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
    var force_studio=false
    for arg in OS.get_cmdline_user_args():
        if arg=="--studio":
            force_studio=true
        elif arg.begins_with("--session="):
            path=arg.trim_prefix("--session=")
        elif arg.begins_with("--spatial="):
            spatial_path=arg.trim_prefix("--spatial=")
        elif arg.begins_with("--compare="):
            compare_path=arg.trim_prefix("--compare=")
            compare_mode=true
        elif arg.begins_with("--pf4-index="):
            pf4_index_path=arg.trim_prefix("--pf4-index=")
            pf4_mode=true
    if force_studio:
        lab=true
        path="res://session.json"
    else:
        lab=false if path != "res://session.json" else lab
    session_path=path
    if pf4_mode and FileAccess.file_exists(pf4_index_path):
        pf4_index=JSON.parse_string(FileAccess.get_file_as_string(pf4_index_path))
        if pf4_index is Dictionary:
            lab=false
    if compare_mode and FileAccess.file_exists(compare_path):
        compare_bundle=JSON.parse_string(FileAccess.get_file_as_string(compare_path))
        if compare_bundle is Dictionary:
            var fam=compare_bundle.get("family",[])
            var def_id=compare_bundle.get("default_entry","")
            for i in range(fam.size()):
                if fam[i].get("id","")==def_id:
                    compare_ep_i=i
                    break
            if fam.size()>0:
                compare_ep=fam[compare_ep_i]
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
    _load_spatial(path,data)
    if file_error!="":
        if DisplayServer.get_name()=="headless":
            set_process(false)
            set_process_input(false)
            camera.free()
            hud.free()
            get_tree().quit(2)
            return
    _find_diff()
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
    studio_copy={}
    if lab:
        reset_lab()
    else:
        seconds=0.0
        branch="A"
        playing=false
        selected=-1
    set_mode(lab)
    update_scene(0)

func _spatial_candidate(session_file:String)->String:
    if spatial_path!="":
        return spatial_path
    var p=session_file.get_basename().path_join("spatial.json")
    return p if FileAccess.file_exists(p) else ""

func _load_spatial(session_file:String,data:Dictionary)->void:
    spatial_active=false
    spatial_frames={}
    var cand=_spatial_candidate(session_file)
    if cand=="":
        return
    var raw=JSON.parse_string(FileAccess.get_file_as_string(cand))
    if not PF2_SPATIAL.validate(raw,frames.A.size()):
        file_error="Не удалось открыть spatial.json для этой записи."
        printerr(file_error)
        return
    var want=raw.get("session_sha256","")
    if want is String and want!="" and FileAccess.file_exists(session_file):
        var got=PF2_SPATIAL.sha256_text(FileAccess.get_file_as_string(session_file))
        if want!=got:
            file_error="spatial.json не совпадает с session.json (session_sha256)."
            printerr(file_error)
            return
    spatial_frames=PF2_SPATIAL.normalize_branches(raw.branches,frames.A.size())
    spatial_active=true

func _find_diff()->void:
    diff=-1
    for i in range(frames.A.size()):
        if frames.A[i]!=frames.B[i]:
            diff=i
            return
        if spatial_active and PF2_SPATIAL.frames_differ(spatial_frames.A[i],spatial_frames.B[i]):
            diff=i
            return

func _object_dict(objs:Array)->Dictionary:
    var out={}
    for o in objs:
        out[o.id]=o
    return out

func _apply_object_snapshot(objs:Array,bend:float,grip_actor:int,grip:float,op:String):
    var by_id=_object_dict(objs)
    for id in PF2_SPATIAL.OBJ_IDS:
        if not by_id.has(id):
            continue
        var o=by_id[id]
        var idx=PF2_SPATIAL.OBJ_IDS[id]
        var prop=props[idx]
        prop.visible=spatial_active and not lab
        var hb=o.held_by
        if hb!=null and grip_actor==hb and grip>=0.0:
            var actor=people[hb].root
            prop.position=actor.transform*Vector3(0,.974-.75*bend,.59).lerp(
                Vector3(o.xyz[0],o.xyz[1],o.xyz[2]),1.0-grip if op=="put" else 0.0)
            prop.rotation.y=actor.rotation.y
        elif hb!=null:
            var actor=people[hb].root
            prop.position=actor.transform*Vector3(0,.974,.59)
            prop.rotation.y=actor.rotation.y
        else:
            prop.position=Vector3(o.xyz[0],o.xyz[1],o.xyz[2])
            prop.rotation.y=deg_to_rad(o.yaw_deg)

func _spatial_step_local()->float:
    return seconds-step_id()*PF2_TIMING.BEAT

var studio_copy={}
func set_mode(is_lab):
    if is_lab==lab:
        return
    if lab and not is_lab:
        studio_copy={
            "selected":selected,
            "states":states.duplicate(),
            "actors":people.map(func(p): return p.root.transform),
            "props":props.map(func(p): return p.position),
            "yaw":yaw,
            "pitch":pitch,
            "zoom":zoom,
        }
        selected=-1
        playing=false
    elif is_lab:
        if studio_copy.is_empty():
            reset_lab()
        else:
            selected=studio_copy.selected
            states=studio_copy.states.duplicate()
            for i in range(5): people[i].root.transform=studio_copy.actors[i]
            for i in range(2): props[i].position=studio_copy.props[i]
            yaw=studio_copy.get("yaw",yaw)
            pitch=studio_copy.get("pitch",pitch)
            zoom=studio_copy.get("zoom",zoom)
    lab=is_lab
    for p in props: p.visible=lab or spatial_active
    if not lab:
        update_scene(0)

func seek(t):
    playing=false
    seconds=clampf(t,0,frames.A.size()*PF2_TIMING.BEAT)

func step_id():
    return mini(floori(seconds/PF2_TIMING.BEAT),frames.A.size()-1)

func jump(n):
    seek(clampi(n,0,frames.A.size()-1)*5+1.3)

func toggle():
    if lab: drop_item()
    else:
        if seconds>=frames.A.size()*PF2_TIMING.BEAT: seconds=0
        playing=not playing

func focus(i):
    if lab and (phase!="idle" or holding>=0): return
    selected=i
    notice=""
    if not lab: playing=false

func replay(delta):
    if playing:
        seconds=minf(frames.A.size()*PF2_TIMING.BEAT,seconds+delta*speed)
        if seconds>=frames.A.size()*PF2_TIMING.BEAT: playing=false
    var n=step_id()
    var f=frames[branch][n]
    var local_t=_spatial_step_local()
    var u=PF2_TIMING.pose_u(local_t)
    var t=smoothstep(0,1,u)
    var spat=null
    var path_actor=-1
    var path: Array=[]
    var action: Dictionary={}
    if spatial_active:
        spat=spatial_frames[branch][n]
        path_actor=spat.actor
        path=spat.path
        action=spat.action
    var grip_info=PF2_SPATIAL.grip_phase(action,local_t)
    for i in range(5):
        var gait=0.0
        var bend=0.0
        var grip=0.0
        if i<3:
            var a=frames[branch][maxi(0,n-1)].poses[i]
            var b=f.poses[i]
            var p=people[i].root
            if spatial_active and i==path_actor and not path.is_empty() and local_t>=PF2_TIMING.WALK_START:
                var pos=PF2_SPATIAL.actor_xz(n,local_t,i,path_actor,path,a,b)
                p.position=pos
                var start=Vector3(a[0],0,a[1])
                gait=sin(PF2_TIMING.walk_u(local_t)*TAU*6)*minf(1,start.distance_to(Vector3(b[0],0,b[1]))*2.0)
            else:
                var start=Vector3(a[0],0,a[1])
                var finish=Vector3(b[0],0,b[1])
                p.position=start.lerp(finish,t)
                gait=sin(u*4*PI)*minf(1,start.distance_to(finish)*2)
            p.rotation.y=lerp_angle(deg_to_rad(a[2]),deg_to_rad(b[2]),t)
            states[i]=b[3]
            if spatial_active and i==path_actor:
                bend=grip_info.bend
                grip=grip_info.grip if grip_info.grip>=0 else 0.0
        articulate(i,states[i] if i<3 else "",gait,bend,grip,names[i]==f.speaker,seconds)
    if spatial_active and spat!=null:
        var prev=spatial_frames[branch][maxi(0,n-1)].objects
        var settle=local_t>=PF2_TIMING.GRIP_END
        _apply_object_snapshot(spat.objects if settle else prev,grip_info.bend,path_actor,grip_info.grip,grip_info.op)
    elif not lab:
        for p in props: p.visible=false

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
    if active>=0:
        ring.position=people[active].root.position
        var mood_ring: String = states[active] if active < 3 else "ожидание"
        _apply_ring_mood(mood_ring)
    update_labels(active)
    hud.queue_redraw()

func _apply_ring_mood(mood: String) -> void:
    var hex := MOOD_STYLE.ring(MOOD_STYLE.normalize(mood))
    var col := Color(hex)
    for c in ring.get_children():
        var mesh := c as MeshInstance3D
        if mesh == null or mesh.material_override == null:
            continue
        var mat := mesh.material_override.duplicate() as StandardMaterial3D
        mat.albedo_color = col
        mesh.material_override = mat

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
        var mood_label: String = states[i] if i < 3 else ""
        tags.append([r,xy,names[i],i==active,i==selected,mood_label])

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
        "cmpA","cmpB": branch=key.trim_prefix("cmp")
        "day1","day2","day3": compare_day=int(key.trim_prefix("day"))-1
        "mem": compare_ep=compare_bundle.family[compare_ep_i] if compare_bundle.has("family") else compare_ep
        "cmp_prev":
            if compare_bundle.has("family"):
                compare_ep_i=max(0,compare_ep_i-1)
                compare_ep=compare_bundle.family[compare_ep_i]
        "cmp_next":
            if compare_bundle.has("family"):
                compare_ep_i=min(compare_bundle.family.size()-1,compare_ep_i+1)
                compare_ep=compare_bundle.family[compare_ep_i]
        "cmp_diff_dec":
            var dd=PF3_COMPARE.first_decision_diff(compare_ep)
            if dd>=0: compare_day=dd
        "cmp_diff_out":
            var od=PF3_COMPARE.first_outcome_diff(compare_ep)
            if od>=0: compare_day=od
        "cmp_obj":
            if compare_bundle.has("objects") and compare_bundle.objects.size()>0:
                var ref=compare_bundle.objects[0]
                if ref.has("session") and FileAccess.file_exists(ref.session):
                    _reload_session(ref.session)
    update_scene(0)

func _reload_session(p:String)->void:
    session_path=p
    var data=JSON.parse_string(FileAccess.get_file_as_string(p))
    if not validate(data):
        file_error="Не удалось открыть запись сравнения."
        return
    names=data.roles+["Клиент","Психолог"]
    frames=data.branches
    _load_spatial(p,data)
    _find_diff()
    seconds=0.0
    branch="A"
    playing=false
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
            KEY_Q: yaw+=.11
            KEY_E: yaw-=.11
            KEY_ESCAPE:
                file_error=""
                if not lab: selected=-1
    if e is InputEventMouseButton:
        if e.button_index in [MOUSE_BUTTON_RIGHT,MOUSE_BUTTON_MIDDLE]:
            orbit_drag=e.pressed
        if e.button_index==MOUSE_BUTTON_LEFT:
            scrubbing=false
            if e.pressed:
                if Input.is_key_pressed(KEY_SHIFT):
                    orbit_shift=true
                    orbit_drag=true
                else:
                    pick(e.position)
            else:
                if orbit_shift:
                    orbit_shift=false
                    orbit_drag=false
        if e.pressed and e.button_index==MOUSE_BUTTON_WHEEL_UP: zoom=minf(1.85,zoom*1.09)
        if e.pressed and e.button_index==MOUSE_BUTTON_WHEEL_DOWN: zoom=maxf(.65,zoom/1.09)
    if e is InputEventMouseMotion:
        if orbit_drag:
            yaw-=e.relative.x*.008
            pitch=clampf(pitch+e.relative.y*.006,.22,1.55)
        if scrubbing and not lab: hud.scrub(e.position.x)

