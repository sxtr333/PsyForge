// Run against a disposable PF_STUDIO_HOME. The --model branch creates one local job and pauses it.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8764)+'/'
const out=process.env.PF_OUT
const model=process.argv.includes('--model')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']})
 let job
 const post=async body=>{
   const response=await fetch(base+'jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
   const result=await response.json()
   if(!response.ok)throw Error(result.error)
   return result
 }
 try{
  const p=await b.newPage({viewport:{width:1440,height:1000}})
  p.setDefaultTimeout(20000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  const snapshot=async file=>{if(out)await p.locator('dialog').screenshot({path:out+'/'+file+'.png'})}
  const places={'Участник 1':{x:.3,z:1},'Участник 2':{x:1.5,z:1.7},'Участник 3':{x:2,z:.3}}
  const fake={id:'c'.repeat(32),state:'running',model:'qwen2.5:14b-instruct',total:1,done:0,series:false,
    created:new Date().toISOString(),params:{count:4,seed:91601},day:1,count:4,date:6,branch:'Расстановка',method:0,
    status:'Отвечает · Участник 2',live:{seq:1,stage:'field',places,marker:{x:1,z:.2},role:'Участник 1',feeling:'интерес',line:'Мне хочется подойти ближе.'}}
  if(!model)await p.route('**/jobs',route=>route.fulfill({json:[fake]}))
  await p.goto(base)
  await p.waitForSelector('#viewer canvas')
  await p.evaluate(async()=>{
   const T=await import('/three.js')
   const orig=T.Mesh.prototype.onBeforeRender
   window.draws=[]
   T.Mesh.prototype.onBeforeRender=function(renderer,scene,camera,...args){
    if(renderer.domElement.closest('.onAir')&&camera.isOrthographicCamera&&scene.isScene){
     window.last=renderer.domElement
     const x=scene.getObjectByName('Участник 1')?.position.x
     if(window.draws.at(-1)!==x)window.draws.push(x)
    }
    return orig.call(this,renderer,scene,camera,...args)
   }
  })
  if(model){
   assert(process.env.PF_STUDIO_HOME?.includes('/runs/studio/live/'))
   job=await post({seed:91601,count:3,variant:0,repeats:1,baseline:0,followup:1,cadence:1,model:'qwen2.5:14b-instruct'})
  }
  await p.click('#tasks')
  await p.waitForSelector('.onAir canvas',{timeout:100000})
  await p.waitForFunction(()=>window.last===document.querySelector('.onAir canvas'))
  assert.match(await p.innerText('.onAir .overlay .tag'),/3D/)
  assert.equal(await p.locator('#viewer canvas').count(),1)
  const first=await p.innerText('.nowSpeaking')
  if(model){
   await p.waitForFunction(t=>document.querySelector('.nowSpeaking')?.innerText!==t,first,{timeout:80000})
   const active=(await (await fetch(base+'jobs')).json()).find(j=>j.id===job.id)
   assert.equal(active.state,'running')
   assert(active.live?.seq>=2)
   await snapshot('live-model')
   console.log(JSON.stringify({model:active.model,seq:active.live.seq,state:active.state,stage:active.live.stage,errors}))
  }else{
   await p.evaluate(()=>window.initial=window.last)
   places['Участник 1'].x=.95
   Object.assign(fake.live,{seq:2,role:'Участник 2',feeling:'спокойствие',line:'Я остаюсь здесь.'})
   await p.waitForFunction(()=>Math.abs(window.draws.at(-1)+.118)<1e-5)
   const steps=await p.evaluate(()=>window.draws)
   assert(steps.length>=3&&steps.every((n,i)=>!i||n>=steps[i-1]),String(steps))
   assert(await p.evaluate(()=>window.initial===window.last))
   assert.match(await p.innerText('.onAir .speaking'),/Участник 2/)
   await p.click('.onAir [data-camera="reset"]')
   await snapshot('live-field')
   await p.setViewportSize({width:390,height:844})
   await p.emulateMedia({reducedMotion:'reduce'})
   await p.evaluate(()=>window.draws=[])
   places['Участник 1'].x=.3
   fake.live.seq++
   await p.waitForFunction(()=>Math.abs(window.draws.at(-1)+1.652)<1e-5)
   assert(await p.evaluate(()=>window.draws.length<=2))
   assert(await p.locator('dialog').evaluate(d=>d.scrollWidth<=d.clientWidth+1))
   await snapshot('live-phone')
   fake.live={seq:4,stage:'life',peer:'Отец',role:'Клиент',line:'Мы можем это обсудить?',feeling:'интерес'}
   await p.waitForFunction(()=>document.querySelectorAll('.onAir .label').length===2)
   assert.equal(await p.locator('.onAir .direction').count(),1)
   await p.keyboard.press('Escape')
   await p.waitForFunction(()=>!document.querySelector('.onAir'))
   console.log(JSON.stringify({simulated:true,positions:steps.length,first:steps[0],last:steps.at(-1),errors}))
  }
  assert.deepEqual(errors,[])
 }finally{
  if(job)await post({id:job.id,command:'pause'})
  await b.close()
 }
})().catch(e=>{console.error(e);process.exitCode=1})
