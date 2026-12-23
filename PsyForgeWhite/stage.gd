extends Node3D
const INK="202732"
const BLUE="2854ca"
const LATTE="6d7d8f"
const WHITE="e8ecf2"
const JOINT="8f9aa8"
const CHAIR="bcc4cf"
const FOOT="b0bac6"
const WALL="eceff4"
const WALL_TRIM="c4ccd6"
const FLOOR="e2e7ee"
const GRID="b8c2ce"
const SHADOW="9aa6b3"
const PROP_BODY="f0f3f7"
const PROP_CAP="767f8c"
const U_LEG = .22
const L_LEG = .20
const U_ARM = .335
const L_ARM = .285
var people=[]
var props=[]
var walls=[]
var mats={}
var ground
var ring

func node(p,pos=Vector3.ZERO):
    var n=Node3D.new()
    p.add_child(n)
    n.position=pos
    return n

func solid(p,mesh,pos,sz,hex,flat=false):
    var m=MeshInstance3D.new()
    m.mesh=mesh
    var key=hex+str(flat)
    if not mats.has(key):
        var mat=StandardMaterial3D.new()
        mat.albedo_color=Color(hex)
        mat.roughness=.9
        mat.metallic=0.0
        mat.metallic_specular=.18
        if flat:
            mat.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
        mats[key]=mat
    m.material_override=mats[key]
    p.add_child(m)
    m.position=pos
    m.scale=sz
    if flat:
        m.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    else:
        m.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_ON
    return m

func box(p,x,y,z,w,h,d,c,flat=false):
    return solid(p,BoxMesh.new(),Vector3(x,y,z),Vector3(w,h,d),c,flat)

func drum(p,pos,sz,c):
    var cyl=CylinderMesh.new()
    cyl.height=1.0
    return solid(p,cyl,pos,sz,c)

func build_space():
    var sky=WorldEnvironment.new()
    var e=Environment.new()
    sky.environment=e
    e.background_mode=Environment.BG_COLOR
    e.background_color=Color("d5dde8")
    e.ambient_light_source=Environment.AMBIENT_SOURCE_COLOR
    e.ambient_light_color=Color("dfe6f0")
    e.ambient_light_energy=.38
    e.tonemap_mode=Environment.TONE_MAPPER_FILMIC
    e.tonemap_exposure=1.05
    e.ssao_enabled=true
    e.ssao_radius=0.55
    e.ssao_intensity=0.95
    add_child(sky)
    var light=DirectionalLight3D.new()
    add_child(light)
    light.rotation_degrees=Vector3(-52,-38,0)
    light.light_color=Color("fffbf7")
    light.light_energy=1.02
    light.shadow_enabled=true
    light.shadow_blur=2.8
    light.directional_shadow_max_distance=36
    var fill=DirectionalLight3D.new()
    add_child(fill)
    fill.rotation_degrees=Vector3(-18,128,0)
    fill.light_energy=.24
    ground=node(self)
    box(ground,0,-.12,0,10.6,.24,8,FLOOR)
    for x in range(-5,6):
        box(ground,x,.001,0,.009,.0016,8,GRID)
    for z in range(-3,4):
        box(ground,0,.001,z,10.6,.0016,.009,GRID)
    for i in range(4):
        var w=node(self)
        w.rotation.y=PI/2*i
        var span=10.6 if i%2==0 else 8.0
        var dist=4.0 if i%2==0 else 5.3
        box(w,0,1.52,-dist-.05,span+.18,3.04,.1,WALL)
        box(w,0,.038,-dist+.002,span,.076,.022,WALL_TRIM)
        walls.append(w)
    ring=node(self)
    for i in range(64):
        var a=i*TAU/64
        box(ring,sin(a)*.475,.009,cos(a)*.475,.048,.006,.02,BLUE,true).rotation.y=a
    for i in range(5): add_person(i>=3)
    for k in range(2):
        var p=node(self)
        if k==0:
            box(p,0,0,0,.44,.44,.44,PROP_BODY)
            box(p,0,.115,0,.445,.012,.445,PROP_CAP)
        else:
            drum(p,Vector3.ZERO,Vector3(.44,.44,.44),PROP_BODY)
            drum(p,Vector3(0,.115,0),Vector3(.445,.012,.445),PROP_CAP)
        props.append(p)

func form(p,rings,colour,sides=10):
    var builder=SurfaceTool.new()
    builder.begin(Mesh.PRIMITIVE_TRIANGLES)
    var levels=[]
    for r in rings:
        var pts=[]
        for i in range(sides):
            var a=(i+.5)*TAU/sides
            pts.append(Vector3(sin(a)*r[1]*.5,r[0],cos(a)*r[2]*.5+r[3]))
        levels.append(pts)
    for i in range(sides):
        var j=(i+1)%sides
        for h in range(levels.size()-1):
            var a=levels[h]
            var b=levels[h+1]
            for v in [a[i],b[i],a[j],a[j],b[i],b[j]]: builder.add_vertex(v)
        for v in [levels[0][0],levels[0][i],levels[0][j],levels[-1][0],levels[-1][j],levels[-1][i]]:
            builder.add_vertex(v)
    builder.generate_normals()
    return solid(p,builder.commit(),Vector3.ZERO,Vector3.ONE,colour)

func seg(p,w,d):
    return form(p,[[0,w*.8,d*.86,0],[.12,w,d,0],[.87,w*.78,d*.75,0],[1,w*.62,d*.68,0]],LATTE)

func place_seg(s,a,b):
    var d=b-a
    var len=d.length()
    s.position=a
    if len<1e-5:
        s.scale=Vector3(.001,.001,.001)
        return
    s.quaternion=Quaternion(Vector3.UP,d/len)
    s.scale=Vector3(1,len,1)

func add_person(seated):
    var root=node(self)
    if seated:
        box(root,0,.435,-.055,.79,.095,.72,CHAIR)
        box(root,0,.79,-.385,.79,.775,.074,CHAIR)
        for i in [-1,1]:
            box(root,.36*i,.207,-.05,.062,.41,.69,CHAIR)
    var pelvis=node(root)
    form(pelvis,[[-.08,.31,.215,0],[.025,.39,.255,0],[.125,.325,.215,0]],LATTE)
    var torso=node(pelvis,Vector3(0,.09,0))
    form(torso,[[.012,.32,.217,0],[.155,.347,.24,0],[.37,.492,.285,.008],[.45,.475,.25,0],[.512,.213,.174,0]],WHITE)
    drum(torso,Vector3(0,.548,0),Vector3(.12,.09,.12),WHITE)
    var head=node(torso,Vector3(0,.58,0))
    form(head,[[0,.121,.136,.045],[.061,.204,.221,.023],[.162,.237,.246,.01],[.246,.21,.21,0],[.286,.117,.127,0]],WHITE,12)
    box(root,0,.005,.05,.28 if seated else .24,.003,.34 if seated else .28,SHADOW,true)
    var limbs=[]
    for sign_x in [-1,1]:
        var foot=form(root,[[0,.144,.264,.063],[.064,.14,.262,.064],[.125,.114,.137,.004]],FOOT,8)
        var hand=form(root,[[-.125,.072,.089,.018],[-.038,.092,.128,0],[.041,.079,.095,0]],WHITE,8)
        limbs.append([seg(root,.181,.194),seg(root,.141,.15),foot,seg(root,.129,.15),seg(root,.104,.112),hand])
    people.append({"root":root,"pelvis":pelvis,"torso":torso,"head":head,"limbs":limbs,"seated":seated})

func articulate(index,mood,stride,bend,grip,speaking,clock):
    var p=people[index]
    var sit=p.seated
    mood = mood if mood is String and mood != "" else "ожидание"
    var lean := -0.02
    var head_x := 0.0
    var head_y := 0.0
    var slump := 0.0
    var arm_tense := 0.0
    match mood:
        "тревога":
            lean = 0.26
            head_x = 0.28
            slump = 0.06
            arm_tense = 1.0
        "напряжение":
            lean = 0.17
            head_x = 0.12
            arm_tense = 0.85
        "интерес":
            lean = 0.11
            head_x = -0.06
            head_y = 0.07 if index == 2 else -0.05
        "удивление":
            lean = -0.04
            head_x = -0.14
            head_y = 0.06 if index == 2 else -0.04
        "радость":
            lean = -0.08
            head_x = -0.1
        "спокойствие":
            lean = -0.05
            head_x = -0.02
        _:
            lean = 0.03
            head_x = 0.04
    p.pelvis.position=Vector3(0,.565 if sit else .907-.435*bend-slump,-.03 if sit else -.14*bend)
    p.torso.rotation.x=lerpf(lean,.72,bend)
    p.head.rotation.x=head_x+.2*bend
    p.head.rotation.y=head_y
    if speaking:
        p.head.rotation.x+=.06*sin(clock*5)
        p.head.rotation.y+=.08*sin(clock*4.1)
    for i in range(2):
        var k=i*2-1
        var L=p.limbs[i]
        var hip=p.pelvis.position+Vector3(k*.103,.01,0)
        var ankle=Vector3(k*.135,.099+.08*maxf(0,k*stride),k*stride*.205+.035)
        if sit: ankle=Vector3(k*.14,.095,.49)
        if mood=="тревога" and not sit:
            ankle+=Vector3(k*.04,-.02,.02)
        var knee=(ankle+hip)*.5
        var axis=(ankle-hip).normalized()
        var offset=Vector3(axis.x*.0,axis.z,-axis.y).normalized()
        knee+=offset*sqrt(maxf(.0004,.422*.422-hip.distance_squared_to(ankle)*.25))
        place_seg(L[0],hip,knee)
        place_seg(L[1],knee,ankle)
        L[2].position=ankle-Vector3.UP*.096
        var shoulder=p.pelvis.position+p.torso.transform*Vector3(k*.247,.394,0)
        var wrist=shoulder+Vector3(k*.036,-.616,.09-k*stride*.152)
        if arm_tense > 0.01:
            wrist=shoulder+Vector3(-k*.12*arm_tense,-.42-.06*arm_tense,.22+.08*arm_tense)
        if mood=="удивление" and not sit:
            wrist=shoulder+Vector3(k*.22,-.38,.28)
        if mood=="радость" and not sit:
            wrist=shoulder+Vector3(k*.18,-.46,.18)
        if sit: wrist=Vector3(k*.173,.7,.35)
        if speaking and i==1 and grip<.01: wrist=shoulder+Vector3(.038,-.32,.42)
        var target=Vector3(k*.243,1.025-.75*bend,.59)
        wrist=wrist.lerp(target,smoothstep(0,.85,grip))
        var arm=(wrist-shoulder).normalized()
        var side=Vector3(k*.32,-.83,-.42)
        var elbow=(shoulder+wrist)*.5+(side-arm*side.dot(arm)).normalized()*sqrt(maxf(.0001,.339*.339-shoulder.distance_squared_to(wrist)*.25))
        place_seg(L[3],shoulder,elbow)
        place_seg(L[4],elbow,wrist)
        L[5].position=wrist