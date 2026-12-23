extends Control
const MOOD_STYLE = preload("res://visual/mood_style.gd")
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
    var beat=sim.PF2_TIMING.BEAT
    sim.seek(clampf((x-310)/942,0,1)*sim.frames.A.size()*beat)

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
    var subtitle="Случай PF4" if s.pf4_mode else ("Сравнение" if s.compare_mode else ("Синтетическая сцена" if s.lab else "Запись"))
    txt(subtitle,239,40,17,MID,232)
    if s.pf4_mode:
        var tag="REF" if str(s.pf4_index.get("status","")).find("REF")>=0 else "LOCAL"
        btn("A","A",520,18,52,s.branch=="A")
        btn("B","B",580,18,52,s.branch=="B")
        btn("diff","К отличию" if s.diff>=0 else "Совпадают",640,18,134)
        txt(tag+" · "+str(s.pf4_index.get("default_experiment","?")),980,40,16,MID,200)
    elif s.compare_mode:
        btn("cmp_prev","‹ эп.",420,18,72)
        btn("cmp_next","эп. ›",498,18,72)
        btn("day1","День 1",580,18,78,s.compare_day==0)
        btn("day2","День 2",664,18,78,s.compare_day==1)
        btn("day3","День 3",748,18,78,s.compare_day==2)
        btn("cmpA","Ветка A",832,18,78,s.branch=="A")
        btn("cmpB","Ветка B",916,18,78,s.branch=="B")
        btn("cmp_diff_dec","1-е решение",1000,18,116)
        btn("cmp_diff_out","1-й исход",1122,18,100)
        btn("cmp_obj","Куб",1228,18,64)
    else:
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
        panel(r,BLUE if active else W,5)
        if not active:
            rule(r.position+Vector2(1,1),r.position+Vector2(r.size.x,1),LINE,1.2)
            rule(r.position+Vector2(1,r.size.y),r.position+Vector2(r.size.x,r.size.y),LINE,1.2)
            rule(r.position+Vector2(1,1),r.position+Vector2(1,r.size.y),LINE,1.2)
            rule(r.position+Vector2(r.size.x,1),r.position+Vector2(r.size.x,r.size.y),LINE,1.2)
        txt(tag[2],r.position.x,r.get_center().y,16,W if active else INK,r.size.x,true)
        var mood: String = tag[5] if tag.size() > 5 else ""
        if mood != "":
            var mw = clampf(18.0 + mood.length() * 9.0, 52.0, 120.0)
            var mh = 22.0
            var mr = Rect2(r.end.x + 6.0, r.position.y + 2.0, mw, mh)
            panel(mr, MOOD_STYLE.bg(mood), 5)
            txt(mood, mr.position.x, mr.get_center().y, 13, MOOD_STYLE.fg(mood), mw, true)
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
        if idx<3:
            var md=s.states[idx]
            panel(Rect2(211,783,153,42),MOOD_STYLE.bg(md),7)
            txt(md,211,783+21,17,MOOD_STYLE.fg(md),153,true)
            buttons["mood"]=Rect2(211,783,153,42)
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
        txt("ПКМ / колёсико / Shift+ЛКМ — вращение камеры      Q E      Колесо — масштаб",560,867,16,MID,857)
    elif s.compare_mode and s.compare_ep is Dictionary and s.compare_ep.has("days"):
        var mem_lbl="память вкл" if s.compare_ep.get("memory",true) else "память выкл"
        txt("%s · %s" % [s.compare_ep.get("id","?"), mem_lbl],35,801,18,BLUE,520)
        var days=s.compare_ep.days
        var di=clampi(s.compare_day,0,days.size()-1)
        var day=days[di]
        txt(day.get("event",""),35,828,17,INK,1350)
        var side=day.get(s.branch,{})
        txt("Выбор: %s" % side.get("choice","—"),35,852,17,MID,600)
        txt("Исход: %s" % side.get("outcome","—"),650,852,17,INK,730)
        txt(side.get("line",""),35,876,18,INK,1350)
        if not s.lab:
            var line=s.frames[s.branch][s.step_id()]
            txt("3D: "+line.speaker,900,801,16,MID,200)
    else:
        var line=s.frames[s.branch][s.step_id()]
        txt(line.speaker,35,801,21,BLUE,160)
        var si=s.names.find(line.speaker)
        if si >= 0 and si < 3:
            var em=s.states[si]
            panel(Rect2(200,788,118,28),MOOD_STYLE.bg(em),6)
            txt(em,200,802,14,MOOD_STYLE.fg(em),118,true)
        txt(line.line,330,801,20,INK,1070)
        btn("prev","‹",35,833,48)
        btn("play","Пауза" if s.playing else "Пуск",89,833,84,true)
        btn("next","›",179,833,48)
        btn("speed",str(s.speed).trim_suffix(".0")+"×",233,833,59)
        var at=310.0+942.0*s.seconds/(s.PF2_TIMING.BEAT*s.frames.A.size())
        rule(Vector2(310,855),Vector2(1252,855),LINE,4)
        rule(Vector2(310,855),Vector2(at,855),BLUE,4)
        if s.diff>=0:
            var dx=310.0+942.0*s.diff/s.frames.A.size()
            rule(Vector2(dx,844),Vector2(dx,866),INK,2)
        panel(Rect2(at-6,849,12,12),BLUE,6)
        txt("Шаг  %02d / %02d"%[s.step_id()+1,s.frames.A.size()],1278,855,17,MID,148)
        txt("ПКМ / колёсико / Shift+ЛКМ — вращение      Q E — поворот",890,867,16,MID,520)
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
            txt(s.names[index],42,116,17,BLUE,160)
            if index<3:
                var sm=s.states[index]
                panel(Rect2(210,102,120,28),MOOD_STYLE.bg(sm),6)
                txt(sm,210,116,15,MOOD_STYLE.fg(sm),120,true)
            txt("X %.1f   Z %.1f   %d°"%[p.position.x,p.position.z,roundi(p.rotation_degrees.y)],256,116,16,MID,231)
            txt(last,507,116,17,INK,891)
    if s.file_error!="":
        panel(Rect2(20,90,1400,66),W,7)
        txt(s.file_error,43,123,18,"953929",1180)
        btn("close","Закрыть",1240,101,150)

