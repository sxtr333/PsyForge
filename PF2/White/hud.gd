extends Control
var sim
var buttons={}
const INK="19202b"
const BLUE="2854ca"
const MID="556175"
const LINE="d5dae2"
const PALE="eef1f6"
const W="ffffff"
var face=ThemeDB.fallback_font
var draw_ops=[]

func panel(r,c,radius=0):
    draw_ops.append(["panel",r.position.x,r.position.y,r.size.x,r.size.y,c,radius])
    if radius==0: draw_rect(r,Color(c))
    else:
        var style=StyleBoxFlat.new()
        style.set_corner_radius_all(radius)
        style.bg_color=Color(c)
        draw_style_box(style,r)

func rule(a,b,c,width=1):
    draw_ops.append(["line",a.x,a.y,b.x,b.y,c,width])
    draw_line(a,b,Color(c),width,true)

func txt(t,x,y,size,c=INK,width=400,center=false):
    var s=str(t).replace("\n"," ")
    var fs=size
    while fs>14 and face.get_string_size(s,HORIZONTAL_ALIGNMENT_LEFT,-1,fs).x>width: fs-=1
    if face.get_string_size(s,HORIZONTAL_ALIGNMENT_LEFT,-1,fs).x>width:
        while s.length()>1 and face.get_string_size(s+"…",HORIZONTAL_ALIGNMENT_LEFT,-1,fs).x>width: s=s.left(-1)
        s+="…"
    var a=HORIZONTAL_ALIGNMENT_CENTER if center else HORIZONTAL_ALIGNMENT_LEFT
    draw_ops.append(["text",s,x,y,fs,c,width,center])
    draw_string(face,Vector2(x,y+fs*.35),s,a,width,fs,Color(c))

func btn(key,t,x,y,w,active=false,h=42):
    var r=Rect2(x,y,w,h)
    var hover=r.has_point(get_local_mouse_position())
    buttons[key]=r
    panel(r,INK if active else ("dce3f0" if hover else PALE),7)
    txt(t,x,y+h*.5,17,W if active else INK,w,true)

func scrub(x):
    sim.seek(clampf((x-310)/942,0,1)*sim.frames.A.size()*5)

func click(pos):
    if not sim.lab and Rect2(300,831,962,50).has_point(pos):
        sim.scrubbing=true
        scrub(pos.x)
        return true
    for key in buttons:
        if buttons[key].has_point(pos):
            sim.action(key)
            return true
    return pos.y<80 or pos.y>=762

func _draw():
    if sim==null: return
    buttons.clear()
    draw_ops.clear()
    var s=sim
    var lab=s.lab
    panel(Rect2(0,0,1440,80),W)
    rule(Vector2(0,79),Vector2(1440,79),LINE)
    for k in range(3): panel(Rect2(34+k*8,28-k*3,5,25),BLUE)
    txt("PsyForge",71,39,26)
    rule(Vector2(214,24),Vector2(214,56),LINE)
    txt("Синтетическая сцена",239,40,17,MID,232)
    btn("lab","Студия",520,18,119,lab)
    btn("replay","Запись A/B",645,18,146,not lab)
    if lab:
        txt("Сетка  1 м",1090,40,16,MID,122)
        btn("reset","Сброс",1210,18,80)
    else:
        btn("A","A",938,18,52,s.branch=="A")
        btn("B","B",995,18,52,s.branch=="B")
        btn("diff","К отличию" if s.diff>=0 else "Совпадают",1057,18,134)
    btn("camera","Общий вид" if s.pitch>1.3 else "Сверху",1298,18,111)
    for tag in s.tags:
        var r=tag[0]
        var active=tag[3]
        rule(r.get_center(),tag[1]-Vector2(0,16),BLUE if active else "8a95a4",1.3)
        panel(r,BLUE if active else W,5)
        txt(tag[2],r.position.x,r.get_center().y,16,W if active else INK,r.size.x,true)
        if tag[4] and not active: rule(r.position+Vector2(3,30),r.end-Vector2(3,0),BLUE,2)
    if lab and s.phase=="walk":
        var loc=s.screen(s.people[s.selected].root.position)
        for q in s.trail:
            var dst=s.screen(q)
            rule(loc,dst,BLUE,1.5)
            loc=dst
        panel(Rect2(loc.x-4,loc.y-4,8,8),BLUE,4)
    panel(Rect2(0,762,1440,138),W)
    rule(Vector2(0,762),Vector2(1440,762),LINE)
    if lab:
        var idx=s.selected
        var root=s.people[idx].root
        txt(s.names[idx],35,804,25,INK,167)
        if idx<3: btn("mood",s.states[idx],211,783,153)
        else: txt("Наблюдатель",211,804,18,MID,153)
        txt("X   %.2f м      Z   %.2f м      Поворот   %d°" % [root.position.x,root.position.z,roundi(wrapf(root.rotation_degrees.y,-180,180))],401,804,18,INK,466)
        var status=s.notice
        if s.phase!="idle": status={"walk":"Идёт к цели","turn":"Поворот","lift":"Берёт предмет","lower":"Ставит предмет"}[s.phase]
        elif s.holding>=0: status="В руках  /  "+s.PROP_NAMES[s.holding]
        elif status=="": status="Выбрана фигура"
        txt(status,892,804,17,BLUE,318)
        if s.holding>=0: btn("play","Поставить",1240,783,163,true)
        else: txt("Шаг   %02d"%s.tick,1250,804,17,MID,160,true)
        rule(Vector2(34,836),Vector2(1406,836),LINE)
        txt("Нажмите на фигуру, затем на предмет или на пол." if s.holding<0 else "Выберите место на полу. Пробел — поставить предмет.",35,867,18,MID,770)
        txt("Правая кнопка — вращение      /      Колесо — масштаб",890,867,16,MID,527)
    else:
        var line=s.frames[s.branch][s.step_id()]
        txt(line.speaker,35,801,21,BLUE,199)
        txt(line.line,245,801,20,INK,1155)
        btn("prev","‹",35,833,48)
        btn("play","Пауза" if s.playing else "Пуск",89,833,84,true)
        btn("next","›",179,833,48)
        btn("speed",str(s.speed).trim_suffix(".0")+"×",233,833,59)
        var at=310.0+942.0*s.seconds/(5*s.frames.A.size())
        rule(Vector2(310,855),Vector2(1252,855),LINE,4)
        rule(Vector2(310,855),Vector2(at,855),BLUE,4)
        if s.diff>=0:
            var dx=310.0+942.0*s.diff/s.frames.A.size()
            rule(Vector2(dx,844),Vector2(dx,866),INK,2)
        panel(Rect2(at-6,849,12,12),BLUE,6)
        txt("Шаг  %02d / %02d"%[s.step_id()+1,s.frames.A.size()],1278,855,17,MID,148)
        if s.selected>=0:
            var index=s.selected
            var last="Пока нет реплик"
            for j in range(s.step_id(),-1,-1):
                var f=s.frames[s.branch][j]
                if f.speaker==s.names[index]:
                    last=f.line
                    break
            var p=s.people[index].root
            panel(Rect2(25,94,1390,46),W,6)
            txt(s.names[index]+("  ·  "+s.states[index] if index<3 else ""),42,116,17,BLUE,202)
            txt("X %.1f   Z %.1f   %d°"%[p.position.x,p.position.z,roundi(p.rotation_degrees.y)],256,116,16,MID,231)
            txt(last,507,116,17,INK,891)
    if s.file_error!="":
        panel(Rect2(20,90,1400,66),W,7)
        txt(s.file_error,43,123,18,"953929",1180)
        btn("close","Закрыть",1240,101,150)

