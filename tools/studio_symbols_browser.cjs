const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8759)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage()
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(8000)
  await p.goto(base+'#research')
  const panel=p.locator('#symbolStudy')
  await panel.locator('summary').first().click()
  for(const arm of (process.argv.includes('--early-only')?['early']:['early','late'])){
   const data=JSON.parse(fs.readFileSync('docs/studio/v7/symbols-'+arm+'.json'))
   if(arm!=='early'){
    await Promise.all([p.waitForResponse(r=>r.url().endsWith('/symbols-'+arm+'.json')),
     panel.locator('[data-symbols="'+arm+'"]').press('Enter')])
   }
   await panel.locator('.symbolGrid').waitFor()
   assert.equal(await panel.locator('[aria-pressed=true]').getAttribute('data-symbols'),arm)
   await panel.locator('[data-selection-course]').getByText(/В исходной ветке было 36 встреч/).waitFor()
   if(arm==='early')await panel.locator('[data-order-audit]').getByText(/Порядок списка/).waitFor()
   const values=await panel.locator('progress').evaluateAll(els=>els.map(x=>[x.value,x.max]))
   assert.deepEqual(values,['previous','previous_with_end','named_choice','stopped'].flatMap(key=>
     ['original','list'].map(side=>[data.totals[side][key],Math.max(1,data.pairs)])))
   await panel.locator('details summary').click()
   assert.equal(await panel.locator('.symbolCase').count(),data.pairs)
   for(const width of [1440,390,320]){
    await p.setViewportSize({width,height:900})
    assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   }
   await panel.locator('details summary').click()
   if(process.env.PF_OUT){
    await p.setViewportSize({width:arm==='early'?1440:390,height:900})
    await panel.screenshot({path:process.env.PF_OUT+'/symbols-'+arm+'.png'})
   }
  }
  await p.route('**/symbols-early.json',route=>route.fulfill({status:503,body:'{}'}))
  await panel.locator('[data-symbols=early]').click()
  await panel.getByText(/Нет отчёта/).waitFor()
  await p.unroute('**/symbols-early.json')
  await panel.locator('[data-symbols=early]').click()
  await panel.locator('.symbolGrid').waitFor()
  if(!process.argv.includes('--early-only')){
   await p.goto(base+'?symbols=late#research')
   await p.waitForSelector('#symbolStudy[open] .symbolGrid')
   assert.equal(await panel.locator('[aria-pressed=true]').getAttribute('data-symbols'),'late')
  }
  if(!process.argv.includes('--early-only')){
   const d=JSON.parse(fs.readFileSync('docs/studio/v7/symbols-association.json'))
   await panel.locator('[data-symbols=association]').press('Enter')
   await panel.locator('.associationArm').first().waitFor()
   assert.equal(await panel.locator('.associationArm').count(),2)
   for(const [i,arm] of ['menu','association'].entries()){
    const block=panel.locator('.associationArm').nth(i)
    assert.equal(await block.locator('progress').getAttribute('value'),String(d[arm].match))
    assert.equal(await block.locator('progress').getAttribute('max'),String(d.contexts))
    assert.deepEqual(await block.locator('dd').allTextContents(),
     [d[arm].explicit,d[arm].diversity,d[arm].code_changes+' из '+d[arm].presented,d[arm].stop,d[arm].refusal,d[arm].requests].map(String))
   }
   await panel.locator('details summary').click()
   assert.equal(await panel.locator('.symbolCase').count(),d.contexts)
   for(const width of [1440,390,320]){
    await p.setViewportSize({width,height:920})
    assert(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
    if(process.env.PF_OUT&&width>320){
     await panel.locator('details summary').click()
     await panel.screenshot({path:process.env.PF_OUT+'/association-'+width+'.png'})
     await panel.locator('details summary').click()
    }
   }
   await p.reload()
   await p.waitForSelector('#symbolStudy[open] .associationArm')
   assert.equal(await panel.locator('[aria-pressed=true]').getAttribute('data-symbols'),'association')
  }
  assert.deepEqual(errors,[])
  console.log('OK · metrics, pairs, keyboard, recovery, 1440/390/320')
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
