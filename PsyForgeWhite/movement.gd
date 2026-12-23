extends "res://stage.gd"

var selected=1
var holding=-1
var phase="idle"
var trail=[]
var item=-1
var facing=0.0
var anim=0.0
var dist_walked=0.0
var notice=""
var activity=[]
var tick=0
var states=["спокойствие","интерес","ожидание"]
const PROP_NAMES=["Куб","Цилиндр"]
const RAD=.61

func reset_lab():
    for k in range(5):
        people[k].root.position=[Vector3(-2.51,0,-.69),Vector3(-.25,0,.46),Vector3(2.42,0,-.92),Vector3(-3.72,0,2.20),Vector3(3.72,0,2.20)][k]
        people[k].root.rotation.y=[1.11,.45,-1.03,2.11,-2.11][k]
    props[0].position=Vector3(.80,.224,.98)
    props[1].position=Vector3(-1.45,.224,-1.61)
    selected=1
    phase="idle"
    holding=-1
    item=-1
    trail=[]
    activity=[]
    tick=0
    notice=""
    states=["спокойствие","интерес","ожидание"]

func blocked(x,skip=-1,carrying=false):
    var margin=.35 if not carrying else .87
    if absf(x.x)>5.27-margin or absf(x.z)>3.96-margin: return true
    for i in range(5):
        if i==selected: continue
        var distance=.805 if i<3 else 1.15
        if carrying: distance+=.43
        if x.distance_to(people[i].root.position)<distance: return true
    for j in range(2):
        if j==skip or j==holding: continue
        if x.distance_to(props[j].position*Vector3(1,0,1))<(.58 if not carrying else 1.14): return true
    return false

func clear_path(a,b,skip=-1,carrying=false):
    var n=maxi(1,ceili(a.distance_to(b)/.06))
    for j in range(n+1):
        if blocked(a.lerp(b,float(j)/n),skip,carrying): return false
    return true

func path_to(a,b,carry):
    if blocked(b,-1,carry): return []
    if clear_path(a,b,-1,carry): return [b]
    # A small grid is rebuilt on demand to include moved actors and objects.
    var graph=AStar3D.new()
    graph.add_point(0,a)
    graph.add_point(1,b)
    for iz in range(-15,16):
        for ix in range(-20,21):
            var q=Vector3(ix*.25,0,iz*.25)
            if blocked(q,-1,carry): continue
            var id=(iz+15)*41+ix+22
            graph.add_point(id,q)
            for prev in [id-1,id-41,id-40,id-42,0,1]:
                if not graph.has_point(prev): continue
                var u=graph.get_point_position(prev)
                if q.distance_to(u)<(.56 if prev<2 else .37) and clear_path(q,u,-1,carry):
                    graph.connect_points(id,prev)
    var route=graph.get_point_path(0,1)
    if route.size()<2: return []
    var result=[]
    var k=0
    while k<route.size()-1:
        var next=route.size()-1
        while next>k+1 and not clear_path(route[k],route[next],-1,carry): next-=1
        result.append(route[next])
        k=next
    return result

func command(point,which=-1):
    if phase!="idle" or selected<0 or selected>=3: return
    notice=""
    var origin=people[selected].root.position
    if which>=0 and holding>=0:
        if which==holding: drop_item()
        else: notice="Сначала поставьте предмет"
        return
    item=which
    if which<0:
        trail=path_to(origin,point,holding>=0)
    else:
        var dest=props[which].position*Vector3(1,0,1)
        var v=(dest-origin).normalized()
        if v.length()<.1: v=Vector3.FORWARD
        for offset in [0,1,-1,2,-2,3,-3,4]:
            var dir=v.rotated(Vector3.UP,PI*offset/4)
            # End at arm's reach. Keep the final approach clear of the object.
            var stop=dest-dir*RAD
            var near=dest-dir*.69
            if blocked(stop,which,true) or not clear_path(near,stop,which): continue
            trail=path_to(origin,near,false)
            if trail.size()>0:
                trail.append(stop)
                facing=atan2(dir.x,dir.z)
                break
    if trail.is_empty():
        notice="Путь закрыт. Выберите другую точку."
        item=-1
        return
    phase="walk"

func drop_item():
    if holding<0 or phase!="idle": return
    anim=0
    phase="lower"

func record_event(verb,object_id):
    tick+=1
    var e=people[selected].root
    activity.append({"step":tick,"actor":selected,"action":verb,"object":object_id,
        "x":e.position.x,"z":e.position.z,"yaw":rad_to_deg(e.rotation.y)})
    notice=verb+(" · "+PROP_NAMES[object_id] if object_id>=0 else "")

func update_motion(delta,clock):
    var gait=0.0
    var bend=0.0
    var grip=1.0 if holding>=0 else 0.0
    var actor=people[clampi(selected,0,2)].root
    if phase=="walk":
        var v=trail[0]-actor.position
        var yaw0=atan2(v.x,v.z) if v.length()>.001 else actor.rotation.y
        actor.rotation.y=rotate_toward(actor.rotation.y,yaw0,delta*5)
        if absf(angle_difference(actor.rotation.y,yaw0))<.32:
            var prev=actor.position
            actor.position=prev.move_toward(trail[0],delta*1.52)
            dist_walked+=prev.distance_to(actor.position)
            gait=sin(dist_walked*7.9)
            if actor.position.distance_to(trail[0])<.001:
                trail.pop_front()
                if trail.is_empty():
                    if item<0:
                        phase="idle"
                        record_event("Переход",holding)
                    else: phase="turn"
    elif phase=="turn":
        actor.rotation.y=rotate_toward(actor.rotation.y,facing,delta*5)
        if absf(angle_difference(actor.rotation.y,facing))<.0001:
            phase="lift"
            anim=0
    elif phase=="lift" or phase=="lower":
        anim=minf(1,anim+delta/.99)
        bend=smoothstep(0,1,1-absf(2*anim-1))
        grip=smoothstep(0,.44,anim if phase=="lift" else 1-anim)
        if anim>=.5 and phase=="lift" and holding<0:
            holding=item
        if anim>=.5 and phase=="lower" and holding>=0:
            props[holding].position=actor.transform*Vector3(0,.224,RAD)
            item=holding
            holding=-1
        if anim>=1:
            record_event("Взять" if phase=="lift" else "Поставить",item)
            phase="idle"
            item=-1
    if holding>=0:
        props[holding].position=actor.transform*Vector3(0,.974-.75*bend,RAD)
        props[holding].rotation.y=actor.rotation.y
    for k in range(5):
        var focus=k==selected
        articulate(k,states[k] if k<3 else "",gait if focus else 0.0,bend if focus else 0.0,grip if focus else 0.0,false,clock)

