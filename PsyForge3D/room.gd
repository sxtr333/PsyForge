extends "res://studio.gd"

const SessionValidate = preload("res://session_validate.gd")
const MOODS = {"тревога":"9665ba", "напряжение":"cc5c3e", "интерес":"227a96",
    "спокойствие":"257a72","радость":"278444","ожидание":"977025","удивление":"b65779"}
const BEAT = 5.0
var branch = "A"
var frames = {}
var names = []
var running = true
var seconds = 0.0
var speed = 1.0
var yaw = 0.27
var pitch = 0.51
var zoom = 1.0
var orbiting = false
var camera = Camera3D.new()
var ui = Control.new()
var tags = []
var subtitle = Label.new()
var speaker = Label.new()
var timer = Label.new()
var play_button: Button
var speed_button: Button
var choices = {}
var progress = HSlider.new()
var diff_marker = Panel.new()
var jump_diff_button: Button
var match_banner = Label.new()
var first_diff_tick = -1
var branches_identical = true
var selected = -1
var selected_info = Label.new()

func _ready():
    var file = "res://session.json"
    for arg in OS.get_cmdline_user_args():
        if arg.begins_with("--session="):
            file = arg.trim_prefix("--session=")
    if not FileAccess.file_exists(file):
        reject_session("Нет файла сценария: " + file, 2)
        return
    var data = JSON.parse_string(FileAccess.get_file_as_string(file))
    if data == null:
        reject_session("Файл сценария: неверный JSON", 2)
        return
    var schema_err = SessionValidate.validate(data)
    if schema_err != "":
        reject_session(schema_err, 3)
        return
    frames = data.branches
    names = data.roles + ["Клиент","Психолог"]
    first_diff_tick = SessionValidate.first_difference(frames)
    branches_identical = first_diff_tick < 0
    build_space()
    for i in range(3):
        add_person(false,WHITE)
    add_person(true,AMBER)
    add_person(true,MINT)
    people[3].root.position = Vector3(-3.25,0,2.57)
    people[4].root.position = Vector3(3.32,0,2.53)
    people[3].root.rotation.y = 2.03
    people[4].root.rotation.y = -2.01
    add_child(camera)
    camera.current = true
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    var layer = CanvasLayer.new()
    add_child(layer)
    layer.add_child(ui)
    ui.size = Vector2(1440,900)
    ui.mouse_filter = Control.MOUSE_FILTER_IGNORE
    build_hud()
    update_scene()

func reject_session(msg: String, code: int) -> void:
    push_error(msg)
    if DisplayServer.get_name() == "headless":
        get_tree().quit(code)
        return
    var layer = CanvasLayer.new()
    add_child(layer)
    var card = Panel.new()
    layer.add_child(card)
    card.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    card.add_theme_stylebox_override("panel", style("fff0ed", 0))
    var label = Label.new()
    card.add_child(label)
    label.text = msg
    label.position = Vector2(80, 360)
    label.size = Vector2(1280, 180)
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.add_theme_color_override("font_color", Color("7f1d1d"))
    label.add_theme_font_size_override("font_size", 22)

func last_public_line(role_name: String, through_step: int) -> String:
    for step in range(through_step, -1, -1):
        if frames[branch][step].speaker == role_name:
            return frames[branch][step].line
    return "Пока не говорила"

func jump_to_divergence() -> void:
    if first_diff_tick < 0:
        return
    seek(first_diff_tick * BEAT + 1.3)
    running = false

func style(bg, radius=13):
    var sheet = StyleBoxFlat.new()
    sheet.bg_color = Color(bg)
    sheet.set_corner_radius_all(radius)
    return sheet

func panel(x,y,w,h,color):
    var node = Panel.new()
    ui.add_child(node)
    node.position = Vector2(x,y)
    node.size = Vector2(w,h)
    node.add_theme_stylebox_override("panel",style(color,19))
    return node

func caption(node, value, x, y, w, h, px, color):
    ui.add_child(node)
    node.text = value
    node.size = Vector2(w,h)
    node.position = Vector2(x,y)
    node.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    node.add_theme_color_override("font_color",Color(color))
    node.add_theme_font_size_override("font_size",px)
    return node

func button(value,x,y,w,action):
    var b = Button.new()
    ui.add_child(b)
    b.text = value
    b.size = Vector2(w,44)
    b.position = Vector2(x,y)
    b.add_theme_font_size_override("font_size",17)
    b.add_theme_color_override("font_color",Color(WHITE))
    b.add_theme_stylebox_override("normal",style("314655"))
    b.add_theme_stylebox_override("hover",style("387f80"))
    b.add_theme_stylebox_override("pressed",style("117c72"))
    b.focus_mode = Control.FOCUS_NONE
    b.pressed.connect(action)
    return b

func build_hud():
    panel(25,21,1390,75,"172833f7")
    caption(Label.new(),"PsyForge",49,27,210,37,25,"93e2cc")
    caption(Label.new(),"Сценарий  /  Час тишины",50,62,320,22,15,"e5edea")
    caption(Label.new(),"Синтетическая симуляция",953,29,402,24,15,"b8c5cc")
    match_banner = caption(match_banner,"Ветки полностью совпадают",953,52,402,24,15,"93e2cc")
    match_banner.visible = branches_identical
    jump_diff_button = button("К расхождению",953,52,200,jump_to_divergence)
    jump_diff_button.visible = first_diff_tick >= 0
    choices.A = button("A   Предложить время",420,36,241,func(): switch("A"))
    choices.B = button("B   Сначала спросить",669,36,241,func(): switch("B"))
    button("Вид сверху",1106,36,136,func(): pitch=1.46; yaw=0.0; zoom=1.0)
    button("Общий вид",1250,36,143,func(): pitch=.51; yaw=.27; zoom=1.0)
    for i in range(5):
        var tag = button("",0,0,166,inspect_role.bind(i))
        tag.add_theme_font_size_override("font_size",16)
        tags.append(tag)
    caption(selected_info,"",42,103,1356,72,17,INK)
    selected_info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    selected_info.add_theme_stylebox_override("normal",style("fffffff2"))
    panel(25,724,1390,153,"172833fa")
    caption(speaker,"",50,737,180,40,20,"99e3c9")
    caption(subtitle,"",230,732,1150,54,21,WHITE)
    subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    button("Назад",49,801,94,func(): step(-1))
    play_button = button("Пауза",151,801,118,toggle)
    button("Дальше",277,801,105,func(): step(1))
    speed_button = button("1×",390,801,70,change_speed)
    ui.add_child(progress)
    progress.position = Vector2(490,809)
    progress.size = Vector2(710,28)
    progress.step = .025
    progress.focus_mode = Control.FOCUS_NONE
    progress.value_changed.connect(seek)
    diff_marker.mouse_filter = Control.MOUSE_FILTER_IGNORE
    diff_marker.visible = false
    ui.add_child(diff_marker)
    diff_marker.add_theme_stylebox_override("panel", style("e58a55", 3))
    caption(timer,"",1222,800,188,44,17,WHITE)
    caption(Label.new(),"Вращение — мышь     •     Масштаб — колесо     •     Выбор — имя фигуры     •     Эмоции заданы сценарием",490,842,912,22,14,"c1cdd4")

func inspect_role(i):
    selected = -1 if selected == i else i
    running = false

func end_time():
    return frames[branch].size()*BEAT

func current_step():
    return mini(floori(seconds/BEAT),frames[branch].size()-1)

func toggle():
    if seconds >= end_time():
        seconds = 0
    running = not running

func seek(t):
    running = false
    seconds = clampf(t,0,end_time())

func step(amount):
    seek(clampi(current_step()+amount,0,frames[branch].size()-1)*BEAT+1.3)

func change_speed():
    speed = {1.0:2.0,2.0:0.5,0.5:1.0}[speed]
    speed_button.text = str(speed).trim_suffix(".0")+"×"

func switch(key):
    branch = key
    seconds = minf(seconds,end_time())

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_SPACE: toggle()
            KEY_LEFT: step(-1)
            KEY_RIGHT: step(1)
            KEY_A: switch("A")
            KEY_B: switch("B")
            KEY_R: seconds=0; running=true
            KEY_ESCAPE: selected=-1
    if event is InputEventMouseButton and event.pressed:
        match event.button_index:
            MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT: orbiting=true
            MOUSE_BUTTON_WHEEL_UP: zoom=minf(1.85,zoom*1.09)
            MOUSE_BUTTON_WHEEL_DOWN: zoom=maxf(.68,zoom/1.09)
    if event is InputEventMouseMotion and orbiting:
        yaw -= event.relative.x*.007
        pitch = clampf(pitch+event.relative.y*.006, .21,1.49)

func _input(event):
    if event is InputEventMouseButton and not event.pressed:
        orbiting = false

func _process(delta):
    if running:
        seconds = minf(seconds+delta*speed,end_time())
        if seconds >= end_time():
            running=false
    update_scene()

func update_scene():
    var index = current_step()
    var scene = frames[branch][index]
    var origin = frames[branch][maxi(0,index-1)]
    var t = clampf((seconds-BEAT*index)/1.22,0,1)
    var blend = smoothstep(0,1,t)
    var center = Vector3(0,1.12,0)
    camera.size = (9.35+2.9*(pitch-.51))/zoom
    camera.position = center+Vector3(sin(yaw)*cos(pitch),sin(pitch),cos(yaw)*cos(pitch))*18
    camera.look_at(center)
    walls[0].visible = camera.position.z > -3
    walls[1].visible = camera.position.x > -4
    var rects = []
    for actor in people:
        var face = camera.unproject_position(actor.head.global_position)
        var radius = 40*zoom
        rects.append(Rect2(face-Vector2.ONE*radius,Vector2.ONE*2*radius))
    for i in range(5):
        var actor = people[i]
        var mood = "спокойствие" if i==4 else "интерес"
        var gait = 0.0
        if i < 3:
            var last = origin.poses[i]
            var pose = scene.poses[i]
            var p0 = Vector3(last[0],0,last[1])
            var p1 = Vector3(pose[0],0,pose[1])
            actor.root.position = p0.lerp(p1,blend)
            actor.root.rotation.y = lerp_angle(deg_to_rad(last[2]),deg_to_rad(pose[2]),blend)
            gait = sin(4*PI*t)*minf(1,p0.distance_to(p1)*2)
            mood = pose[3]
            actor.ring.material_override.albedo_color = Color(MOODS[mood])
        var active = names[i]==scene.speaker
        expression(i,mood,active and seconds-BEAT*index<3.7,gait,seconds)
        var tag = tags[i]
        var c = MOODS[mood] if i<3 else INK
        var label_text = names[i] + (" · "+mood if i<3 else "")
        if tag.text != label_text or tag.get_meta("active",false)!=active:
            tag.text = label_text
            tag.set_meta("active",active)
            var card = style(c,17)
            if active:
                card.border_color=Color(WHITE)
                card.set_border_width_all(3)
            tag.add_theme_stylebox_override("normal",card)
        var anchor = camera.unproject_position(actor.head.global_position+Vector3.UP*.58)
        if pitch>1.15:
            anchor.y -= 30
        var point = anchor-Vector2(83,46)
        if i>=3:
            point = camera.unproject_position(actor.root.position)+Vector2(-83,-13)
        point.x=clampf(point.x,12,1260)
        point.y=clampf(point.y,150,673)
        var preferred=point
        for attempt in range(24):
            var overlap = false
            for used in rects:
                if Rect2(point,Vector2(166,45)).grow(2).intersects(used):
                    overlap=true
            if not overlap:
                break
            var dir_x = [0,-1,1,0][attempt%4]
            var dir_y = [-1,0,0,1][attempt%4]
            var shift = Vector2(dir_x*73,dir_y*51)*(1+int(attempt/4))
            point = (preferred+shift).clamp(Vector2(12,150),Vector2(1260,673))
        tag.position=point
        rects.append(Rect2(point,Vector2(166,45)))
    selected_info.visible=selected>=0
    if selected>=0:
        var focus = people[selected].root
        var last_line = last_public_line(names[selected], index)
        selected_info.text = "%s    /    x %.1f     z %.1f    /    поворот %d°    /    %s\nПоследняя реплика: %s" % [
            names[selected],focus.position.x,focus.position.z,roundi(focus.rotation_degrees.y),
            "говорит" if names[selected]==scene.speaker else "слушает", last_line]
    for key in choices:
        if choices[key].get_meta("chosen",-1)!=int(branch==key):
            choices[key].set_meta("chosen",int(branch==key))
            choices[key].add_theme_stylebox_override("normal",style("147e70" if key==branch else "314655"))
    subtitle.text = scene.line
    speaker.text = scene.speaker
    timer.text = "Шаг %d / %d     %02d с" % [index+1,frames[branch].size(),int(seconds)]
    progress.max_value = end_time()
    progress.set_value_no_signal(seconds)
    if first_diff_tick >= 0 and end_time() > 0.0:
        var mark_x = progress.position.x + progress.size.x * ((first_diff_tick + 0.5) * BEAT / end_time())
        diff_marker.visible = true
        diff_marker.position = Vector2(mark_x - 2, progress.position.y - 5)
        diff_marker.size = Vector2(4, progress.size.y + 10)
    else:
        diff_marker.visible = false
    play_button.text = "Сначала" if seconds>=end_time() else ("Пауза" if running else "Пуск")
