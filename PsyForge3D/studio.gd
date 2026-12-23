extends Node3D

const INK = "253440"
const OAK = "b0805a"
const MILK = "fffaf1"
const WHITE = "fbfcff"
const MINT = "319684"
const AMBER = "e58a55"
var materials = {}
var people = []
var walls = []

func group(parent, pos = Vector3.ZERO):
    var n = Node3D.new()
    parent.add_child(n)
    n.position = pos
    return n

func piece(parent, mesh, pos, size, color):
    var obj = MeshInstance3D.new()
    obj.mesh = mesh
    if not materials.has(color):
        var mat = StandardMaterial3D.new()
        mat.albedo_color = Color(color)
        mat.roughness = 0.83
        materials[color] = mat
    obj.material_override = materials[color]
    parent.add_child(obj)
    obj.position = pos
    obj.scale = size
    return obj

func box(p, pos, size, color):
    return piece(p, BoxMesh.new(), pos, size, color)

func ball(p, pos, size, color):
    var sphere = SphereMesh.new()
    sphere.radial_segments = 24
    sphere.rings = 14
    return piece(p, sphere, pos, size, color)

func drum(p, pos, size, color):
    var tube = CylinderMesh.new()
    tube.height = 1
    tube.radial_segments = 48
    return piece(p, tube, pos, size, color)

func bar(p, a, b, width, color):
    var delta = b - a
    var obj = drum(p, (a+b)/2, Vector3(width, delta.length(), width), color)
    obj.quaternion = Quaternion(Vector3.UP, delta.normalized())
    return obj

func limb(p, a, b, width, color):
    var obj = bar(p, a, b, width, color)
    for end in [a,b]:
        ball(p, end, Vector3.ONE * width, color)
    return obj

func plant(pos, s):
    var pot = group(self,pos)
    pot.scale = Vector3.ONE * s
    drum(pot, Vector3(0,.35,0), Vector3(.75,.70,.75), "cc7249")
    drum(pot, Vector3(0,.70,0), Vector3(.82,.12,.82), "ec9769")
    drum(pot, Vector3(0,.77,0), Vector3(.71,.025,.71), "513e31")
    for i in range(11):
        var angle = i*2.4
        var axis = Vector3(cos(angle),0,sin(angle))
        var tip = axis*(.55 + .17*sin(i)) + Vector3.UP*(1.2 + i*.108)
        bar(pot, Vector3(0,.76,0), tip,.035,"335849")
        var leaf = ball(pot, tip, Vector3(.36,.83,.14),["397864","5c9e77","8db177"][i%3])
        leaf.quaternion = Quaternion(Vector3.UP, (axis+Vector3.UP).normalized())

func build_space():
    var env = WorldEnvironment.new()
    env.environment = Environment.new()
    env.environment.background_mode = Environment.BG_COLOR
    env.environment.background_color = Color("d9e3e6")
    env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.environment.ambient_light_color = Color("f0f6ff")
    env.environment.ambient_light_energy = 0.75
    add_child(env)
    var sun = DirectionalLight3D.new()
    add_child(sun)
    sun.rotation_degrees = Vector3(-57, -34, 0)
    sun.light_energy = 1.08
    sun.light_color = Color("ffe9cc")
    sun.shadow_enabled = true
    sun.shadow_blur = 2.5
    sun.directional_shadow_max_distance = 30
    box(self, Vector3(0,-.21,0), Vector3(12.2,.37,9.6), "996c51")
    for i in range(24):
        box(self, Vector3(0,-.045,-4.6+i*.40), Vector3(12.18,.09,.394),
            ["edceaa","e8c8a4","e7c39c","efd0ac","e9caa8"][i%5])
    for level in [[.012,7.85,"42736c"],[.025,7.6,"f2dfbb"],[.038,7.48,"83b6aa"],[.051,7.14,"93c2b5"]]:
        drum(self,Vector3(0,level[0],0),Vector3(level[1],.018,level[1]*.79),level[2])
    var rear = group(self,Vector3(0,0,-4.76))
    var side = group(self,Vector3(-6,0,0))
    walls = [rear, side]
    box(rear, Vector3(0,1.73,0),Vector3(12.17,3.46,.16),"e8e0d0")
    box(rear, Vector3(0,.12,.08), Vector3(12,.24,.12),OAK)
    box(side, Vector3(0,1.73,0),Vector3(.16,3.46,9.48),"bbcfc7")
    box(side, Vector3(.08,.12,0),Vector3(.12,.24,9.48),OAK)
    for i in range(15):
        box(rear,Vector3(2.9+i*.209,1.73,.13),Vector3(.129,3.46,.16), "bc8f6b")
    for i in range(3):
        var window = group(rear,Vector3(-4.76+1.89*i,1.97,.11))
        box(window,Vector3.ZERO,Vector3(1.91,2.53,.09), MILK)
        box(window,Vector3(0,0,.06),Vector3(1.79,2.35,.06), "a0cede")
        box(window,Vector3(0,-.75,.102),Vector3(1.79,.86,.035),"7ba29a")
        for j in range(3):
            ball(window,Vector3(-.52+j*.47,-.4+.2*sin(i+j),.135),Vector3(.73,.85,.085),"8eb4a2")
        box(window,Vector3(0,.14,.18),Vector3(1.81,.045,.045),MILK)
    box(rear,Vector3(-2.87,.7,.28),Vector3(6,.1,.52),OAK)
    for i in range(2):
        var art = group(side,Vector3(.12,2.0,1.1-i*1.73))
        box(art,Vector3.ZERO,Vector3(.13,1.93,1.32),OAK)
        box(art,Vector3(.075,0,0),Vector3(.04,1.8,1.2),MILK)
        ball(art,Vector3(.103,.24,-.12),Vector3(.04,.71,.71),[AMBER,MINT][i])
        box(art,Vector3(.13,-.36,.17),Vector3(.03,.29,.66),["376b65","e0ac79"][i])
    var shelf = group(self,Vector3(1.35,0,-4.17))
    for i in range(3):
        box(shelf,Vector3(0,.15+.55*i,0),Vector3(3.5,.09,.68),OAK)
    for x in [-1.66,0,1.66]:
        box(shelf,Vector3(x,.71,0),Vector3(.09,1.11,.65),OAK)
    for i in range(16):
        var x = -1.51+(i%4)*.19+1.73*(int(i/4)%2)
        var tall = .3+.14*abs(sin(i))
        box(shelf,Vector3(x,.2+.55*int(i/8)+tall/2,0),Vector3(.16,tall,.49),[MINT,AMBER,MILK,"425269"][i%4])
    plant(Vector3(2.4,1.3,-4.15),.47)
    plant(Vector3(-5.1,0,-3.63),1.14)
    plant(Vector3(5.03,0,-3.48),1.26)
    plant(Vector3(-5,0,3.56),.79)
    drum(self,Vector3(4.98,.05,2.45),Vector3(.71,.1,.71),INK)
    bar(self,Vector3(4.98,.1,2.45),Vector3(4.98,2.26,2.45),.056,INK)
    drum(self,Vector3(4.98,2.26,2.45),Vector3(1,.67,1),"ffe8ab")

func chair(p, color):
    for x in [-.52,.52]:
        for z in [-.45,.45]:
            bar(p,Vector3(x,.35,z),Vector3(x*1.13,.02,z*1.13),.09,OAK)
        box(p,Vector3(x*1.21,.69,0),Vector3(.21,.7,1.25),color)
    box(p, Vector3(0,.45,0),Vector3(1.37,.37,1.26),color)
    box(p, Vector3(0,1,-.57),Vector3(1.47,1.33,.31),color).rotation.x = -.12
    ball(p, Vector3(0,.62,.05),Vector3(1.23,.24,1.31),color)

func add_person(seated, color):
    var root = group(self)
    if seated:
        chair(root,color)
    else:
        drum(root,Vector3(0,.081,0),Vector3(1.17,.03,1.17), MILK)
    var ring = drum(root,Vector3(0,.108,0),Vector3(1.03,.025,1.03),color)
    ring.material_override = ring.material_override.duplicate()
    ring.visible = not seated
    var body = group(root,Vector3(0,.83 if seated else .89,0))
    ball(body, Vector3(0,.30,0),Vector3(.74,.92,.56),color)
    var head = group(body,Vector3(0,1.03,0))
    ball(head, Vector3.ZERO,Vector3(.9,.86,.85),WHITE)
    var eyebrows = []
    var arms = []
    var legs = []
    for sign_x in [-1,1]:
        ball(head,Vector3(.16*sign_x,.024,.399),Vector3(.083,.117,.05),INK)
        var brow = ball(head,Vector3(.16*sign_x,.163,.365),Vector3(.155,.038,.047),INK)
        eyebrows.append(brow)
        var arm = group(body, Vector3(sign_x*.35,.53,.01))
        limb(arm,Vector3.ZERO,Vector3(sign_x*.084,-.45,.096),.19,color)
        ball(arm,Vector3(sign_x*.084,-.54,.11),Vector3(.22,.245,.235),WHITE)
        arms.append(arm)
        var leg = group(root,Vector3(sign_x*.2,.81,0))
        legs.append(leg)
        var knee = Vector3(0,-.061,.63) if seated else Vector3(0,-.32,0)
        var foot = Vector3(0,-.637,.7) if seated else Vector3(0,-.57,.035)
        var pants = INK if seated else WHITE
        limb(leg,Vector3.ZERO,knee,.28,pants)
        limb(leg,knee,foot,.26,pants)
        ball(leg,foot+Vector3(0,0,.065),Vector3(.34,.259,.51),pants)
    var mouth = []
    for j in range(-3,4):
        mouth.append(ball(head,Vector3(j*.038,-.134,.402),Vector3(.052,.04,.04),INK))
    people.append({"root":root,"head":head,"body":body,"mouth":mouth,"eyebrows":eyebrows,
        "arms":arms,"legs":legs,"ring":ring,"seated":seated})

func expression(index, mood, talking, walk, clock):
    var p = people[index]
    var happy = mood == "радость"
    var worried = mood in ["напряжение","тревога"]
    var curious = mood in ["интерес","удивление"]
    var curve = .06 if happy else (-.042 if worried else .012)
    var speech = abs(sin(clock*10.0)) if talking else 0.0
    for i in range(7):
        var fraction = pow((i-3)/3.0,2)
        p.mouth[i].position.y = -.14+curve*fraction
        p.mouth[i].scale.y = .04+(1-fraction)*(.08*speech+(.065 if mood=="удивление" else 0.0))
    p.body.rotation.x = (.17 if worried else 0.0)+.016*sin(clock*2+index)
    p.head.rotation.z = .145 if curious else 0
    p.head.rotation.x = (0.09 if worried else 0.0)+.055*speech
    p.body.position.y = (.83 if p.seated else .89)+.015*sin(clock*2+index)+.04*abs(walk)
    for i in range(2):
        var sign_x = 2*i-1
        p.eyebrows[i].rotation.z = sign_x*(-.38 if mood=="тревога" else (.38 if mood=="напряжение" else 0.0))
        p.eyebrows[i].position.y = .196 if curious else .152
        p.legs[i].rotation.x = .41*sign_x*walk
        p.arms[i].rotation.x = (-.83 if p.seated else -.09)+.34*sign_x*walk
        if talking and i==1:
            p.arms[i].rotation.x = -1.09-.38*speech
        if worried and not p.seated:
            p.arms[i].rotation.x = -.65
        p.arms[i].rotation.z = sign_x*(-.5 if worried and not p.seated else (.35 if happy else .07))
