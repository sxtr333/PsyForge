const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 const errors=[]
 const load=async file=>JSON.parse(await fs.readFile(file,'utf8'))
 const primary=await load('docs/studio/v7/dyads.json')
 const transitions=await load('docs/studio/v7/dyads-switch.json')
 const time=await load('docs/studio/v7/dyads-time.json')
 try{
  for(const width of [1440,390]){
   const p=await b.newPage({viewport:{width,height:width===390?844:980}})
   p.setDefaultTimeout(7500)
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(req.method()!=='GET'||(!req.url().startsWith(base)&&!req.url().startsWith('data:'))) errors.push(req.url().slice(0,100))})
   await p.goto(base+'?dyads=1#research')
   const panel=p.locator('#dyads')
   await p.locator('#dyadPanel').waitFor()
   const ids=['base','no_stress_history','history']
   const rows=[ids.map(k=>primary.models[k].brier),[...ids,'rotations'].map(k=>time.brier[k]),
     [time.stable.history,time.change.history]]
   for(const [i,values] of rows.entries()){
     const pick=p.locator('[data-dyad="'+(i+1)+'"]')
     await pick.click()
     assert.equal(await pick.getAttribute('aria-pressed'),'true')
     assert.equal(new URL(p.url()).searchParams.get('dyads'),String(i+1))
     assert.deepEqual(await p.locator('.dyadRow b').allTextContents(),values.map(v=>v.toFixed(5).replace('.',',')))
     const bars=await p.locator('.dyadTrack>div').evaluateAll(nodes=>nodes.map(el=>parseFloat(el.style.width)))
     bars.forEach((v,j)=>assert.ok(Math.abs(v-100*values[j]/(i===2?.6:.2))<.001))
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
     if(!i&&process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/dyads-'+width+'.png'})
   }
   await p.reload()
   await p.locator('[data-dyad="3"][aria-pressed=true]').waitFor()
   await panel.locator('#transitionStudy summary').click()
   assert.match(await panel.locator('#transitionStudy').innerText(),/4 из 8/)
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   const [file]=await Promise.all([p.waitForEvent('download'),panel.locator('[download]').click()])
   assert.deepEqual(await load(await file.path()),{primary,time,transitions})
   await panel.locator(':scope > summary').click()
   await p.waitForFunction(()=>!new URL(location.href).searchParams.has('dyads'))
   await p.close()
  }
  assert.deepEqual(errors,[])
  console.log('Dyads · 390/1440 · 3 tabs, 9 numbers, charts, URL, JSON OK')
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
