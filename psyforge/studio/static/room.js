import * as T from './three.js'
// Preserve bearings and distances in the recorded floor plane for figures and props.
export const fieldPoint = p => ({x:(p.x-1)*2.36,z:(p.z-1)*2.36,look:p.look})
export const colors={'Я в детстве':'#468787','Страх':'#725699','Вина':'#b55741','Ответственность':'#278061','Я сегодня':'#465e82','Близость':'#a55d79','Граница':'#00796c','Гнев':'#b64f30','Забота':'#38778c','Выбор':'#815691','Мать':'#8c5792','Отец':'#41738c','Сотрудник':'#287d72','Коллега':'#a96a21','Наставник':'#466bc4','Видение':'#16877e','Изначальный запрос':'#506fb1','Выздоровление':'#cf7142','Клиент':'#485467','Ведущая':'#9876a6','Терапевт':'#9876a6'}
Object.assign(colors,{'Участник 1':'#4370ad','Участник 2':'#9a5f93','Участник 3':'#217e70'})
const scene=new T.Scene(),camera=new T.OrthographicCamera(-6,6,4,-4,.1,80)
scene.background=new T.Color(0xf1f5f6)
let renderer
try{
  renderer=new T.WebGLRenderer({antialias:true})
  renderer.setPixelRatio(Math.min(2,devicePixelRatio))
  renderer.shadowMap.enabled=true
  renderer.shadowMap.type=T.PCFSoftShadowMap
}catch{renderer=null}
const canvas=renderer?.domElement||document.createElement('canvas')
const sun=new T.DirectionalLight(0xfffaf1,2.1)
sun.position.set(-5,9,4)
sun.castShadow=true
Object.assign(sun.shadow.camera,{left:-8,right:8,top:8,bottom:-8})
sun.shadow.mapSize.set(2048,2048)
sun.shadow.normalBias=.018
sun.shadow.radius=4
scene.add(sun,new T.HemisphereLight(0xf6fcff,0xd7e2ee,1.8))
const floor=new T.Mesh(new T.PlaneGeometry(80,80),new T.MeshStandardMaterial({color:0xe4ebee,roughness:.92}))
floor.rotation.x=-Math.PI/2
floor.receiveShadow=true
scene.add(floor)
const grid=new T.GridHelper(40,40,0xb0c3c9,0xb0c3c9)
grid.material.transparent=true
grid.material.opacity=.35
grid.position.y=.006
scene.add(grid)
function ring(parent,r,w,color,opacity){
  const mesh=new T.Mesh(new T.RingGeometry(r-w,r,128),new T.MeshBasicMaterial({color,transparent:true,opacity}))
  mesh.rotation.x=-Math.PI/2
  mesh.position.y=.013
  parent.add(mesh)
  return mesh
}
ring(scene,4.35,.025,0x9cafb9,.65)
ring(scene,4.24,.009,0x9cafb9,.6)
const marker=new T.Mesh(new T.CylinderGeometry(.23,.27,.12,48),new T.MeshStandardMaterial({color:0xe1a13d}))
marker.castShadow=true
marker.name='Метка'
const edge=ring(marker,.33,.044,0xb86a08,1)
edge.position.y=.068
scene.add(marker)
const gaze=new T.ArrowHelper(new T.Vector3(1,0,0),new T.Vector3(),1,0x087d70,.26,.18)
gaze.name='Направление взгляда'
scene.add(gaze)
const actors={}
function actor(name){
  const group=new T.Group(),body=new T.Group(),color=colors[name]
  group.name=name
  group.add(body)
  scene.add(group)
  const mat=new T.MeshStandardMaterial({color,roughness:.72})
  function part(x,y,z,rx,ry,rz,tilt=0,parent=body){
    const p=new T.Mesh(new T.SphereGeometry(1,28,20),mat)
    p.position.set(x,y,z)
    p.scale.set(rx,ry,rz)
    p.rotation.z=tilt
    p.castShadow=true
    parent.add(p)
    return p
  }
  const head=part(0,1.68,.02,.135,.178,.147)
  part(0,1.5,0,.084,.135,.085)
  part(0,1.29,0,.236,.253,.148)
  part(0,1.1,0,.18,.246,.13)
  part(0,.935,0,.202,.155,.145)
  const legs=[]
  for(const s of [-1,1]){
    part(.238*s,1.26,0,.076,.212,.08,.165*s)
    part(.287*s,1,.028,.058,.164,.066,.085*s)
    part(.298*s,.806,.06,.044,.096,.06)
    const leg=new T.Group()
    body.add(leg)
    legs.push(leg)
    leg.position.set(.103*s,.9,0)
    part(.015*s,-.202,0,.097,.285,.106,.064*s,leg)
    part(.032*s,-.59,0,.073,.261,.078,0,leg)
    part(.032*s,-.84,.045,.077,.061,.14,0,leg)
  }
  const halo=ring(group,.53,.032,color,1)
  const facing=new T.Mesh(new T.ConeGeometry(.085,.15,3),new T.MeshStandardMaterial({color}))
  facing.rotation.x=Math.PI/2
  facing.position.set(0,.04,.62)
  body.add(facing)
  ring(group,.47,.47,color,.13)
  const label=document.createElement('button')
  label.className='label'
  return {group,body,head,legs,halo,label}
}
let angle=0,zoom=1,host,animation,drag,previous={},update
canvas.onpointerdown=e=>{drag=[e.clientX,angle];canvas.setPointerCapture(e.pointerId)}
canvas.onpointermove=e=>{if(drag){angle=drag[1]+(e.clientX-drag[0])*.009;update?.()}}
canvas.onlostpointercapture=()=>drag=null
const observer=new ResizeObserver(()=>update?.())
export function stopRoom(){
  observer.disconnect()
  cancelAnimationFrame(animation)
  update=null
  drag=null
}
export function room(el,positions,state,selected,choose,move,token,speaker){
  const live=el.classList.contains('onAir')
  const priorMarker=marker.visible?marker.position.clone():null
  if(live){
    el.querySelectorAll('.label,.direction').forEach(n=>n.remove())
    if(matchMedia('(prefers-reduced-motion: reduce)').matches)move=false
  }
  marker.visible=!!token
  if(token){
    const p=fieldPoint(token)
    marker.position.set(p.x,.06,p.z)
  }
  stopRoom()
  host=el
  host.prepend(canvas)
  for(const [name,a] of Object.entries(actors))a.group.visible=!!positions[name]
  const entries=Object.entries(positions)
  const continuous=move&&entries.length===Object.keys(previous).length&&entries.every(([name])=>previous[name])
  const endMarker=token?marker.position.clone():null
  const caption=document.createElement('span')
  caption.className='tag direction'
  caption.style.cssText='position:absolute;bottom:8px;left:8px;max-width:calc(100% - 16px);pointer-events:none;white-space:normal'
  const focus=positions[selected]
  caption.textContent=focus?.look?selected+' → '+focus.look:selected
  if(state[selected]?.conflict)caption.textContent+=' · '+state[selected].conflict
  el.append(caption)
  canvas.setAttribute('aria-label',(renderer?'3D':'2D')+' · '+caption.textContent+(token?' · метка на поле':''))
  for(const [name,p] of entries){
    const a=actors[name]??=actor(name)
    a.group.visible=true
    a.halo.visible=selected===name
    a.label.classList.toggle('selected',selected===name)
    a.label.classList.toggle('speaking',speaker===name)
    const dot=document.createElement('i'),mood=document.createElement('small')
    dot.className='dot'
    dot.style.setProperty('--color',colors[name])
    mood.textContent=state[name]?.feel||''
    a.label.replaceChildren(dot,' '+name,mood)
    a.label.setAttribute('aria-pressed',String(selected===name))
    a.label.title=[name,p.look?'Взгляд → '+p.look:'',mood.textContent,speaker===name?'Говорит':''].filter(Boolean).join(' · ')
    a.label.onclick=()=>choose(name)
    el.append(a.label)
    a.head.rotation.x=state[name]?.conflict ? .29 : .04
    a.start=continuous?(live?{x:a.group.position.x,z:a.group.position.z}:previous[name]):p
    a.angle=a.body.rotation.y
  }
  previous=positions
  const start=performance.now()
  update=()=>{
    cancelAnimationFrame(animation)
    const w=host.clientWidth,h=host.clientHeight
    if(!w||!h)return
    const t=Math.min(1,(performance.now()-start)/1150),u=t*t*(3-2*t)
    const half=Math.max(3.8,5.6*h/w)/zoom
    Object.assign(camera,{left:-half*w/h,right:half*w/h,top:half,bottom:-half})
    camera.position.set(13*Math.sin(angle),9.7,13*Math.cos(angle))
    camera.lookAt(0,1,0)
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
    const ctx=renderer?null:canvas.getContext('2d')
    if(renderer)renderer.setSize(w,h,false)
    else {canvas.width=w;canvas.height=h}
    if(live&&continuous&&priorMarker&&endMarker)marker.position.lerpVectors(priorMarker,endMarker,u)
    if(ctx&&token){
      const xy=marker.position.clone().project(camera)
      ctx.fillStyle='#cc8721';ctx.beginPath()
      ctx.arc((1+xy.x)*w/2,(1-xy.y)*h/2,8,0,Math.PI*2);ctx.fill()
    }
    const occupied=[]
    for(const [name,p] of entries){
      const a=actors[name],from=a.start,target=positions[p.look]||{x:0,z:0}
      const x=from.x+(p.x-from.x)*u,z=from.z+(p.z-from.z)*u
      a.group.position.set(x,0,z)
      const origin=positions[p.look]?actors[p.look].start:target
      const dx=origin.x+(target.x-origin.x)*u-x,dz=origin.z+(target.z-origin.z)*u-z
      const goal=Math.atan2(dx,dz)
      const delta=goal-a.angle
      a.body.rotation.y=live&&continuous?a.angle+Math.atan2(Math.sin(delta),Math.cos(delta))*u:goal
      if(name===selected){
        const distance=Math.hypot(dx,dz)
        gaze.visible=!!positions[p.look]&&distance>1.3
        if(gaze.visible){
          const direction=new T.Vector3(dx,0,dz).normalize()
          gaze.position.set(x,.045,z).addScaledVector(direction,.68)
          gaze.setDirection(direction)
          gaze.setLength(distance-1.17,.23,.18)
          gaze.setColor(new T.Color(colors[name]))
        }
      }
      if(speaker===name&&move)a.head.rotation.x=.06+.075*Math.sin(t*4*Math.PI)
      const stride=Math.hypot(p.x-from.x,p.z-from.z)>.02?Math.sin(4*Math.PI*t)*.34:0
      a.legs[0].rotation.x=stride
      a.legs[1].rotation.x=-stride
      const pos=new T.Vector3(x,2.04,z).project(camera)
      const px=(1+pos.x)*w/2,py=(1-pos.y)*h/2
      if(ctx){
        ctx.fillStyle=colors[name]
        ctx.beginPath();ctx.arc(px,py+20,10,0,7);ctx.fill()
        ctx.beginPath();ctx.roundRect(px-14,py+32,28,56,10);ctx.fill()
      }
      const lw=a.label.offsetWidth,lh=a.label.offsetHeight
      let left=Math.max(lw/2+3,Math.min(w-lw/2-3,px)),top=Math.max(lh+55,py)
      for(const b of occupied.sort((a,b)=>b.top-a.top)){
        if(Math.abs(left-b.left)<(lw+b.lw)/2+4 && Math.abs(top-b.top)<Math.max(lh,b.lh)+4){
          const drift=(lw+b.lw)/2+4
          const aligned=b.left+(left<b.left?-drift:drift)
          if(aligned>=lw/2 && aligned<=w-lw/2 && Math.abs(aligned-left)<lw*.65){
            left=aligned
            continue
          }
          top=b.top-b.lh-4
          if(top<lh+50){top=b.top+lh+5;left=Math.max(lw/2+3,Math.min(w-lw/2-3,px+lw*.6))}
        }
      }
      occupied.push({left,top,lw,lh})
      a.label.style.left=left+'px'
      a.label.style.top=top+'px'
    }
    renderer?.render(scene,camera)
    if(move&&t<1)animation=requestAnimationFrame(update)
  }
  observer.observe(el)
  update()
  el.querySelector('.tag').textContent=renderer?(live?'3D  ·  В процессе':'3D  ·  Запись'):'2D  ·  WebGL недоступен'
  el.querySelectorAll('[data-camera]').forEach(b=>b.onclick=()=>{
    const k=b.dataset.camera
    if(k==='reset'){angle=0;zoom=1}
    else if(k==='full'){if(document.fullscreenElement)document.exitFullscreen();else el.parentElement.requestFullscreen()}
    else zoom=Math.max(.65,Math.min(1.45,zoom+Number(k)))
    update()
  })
}
