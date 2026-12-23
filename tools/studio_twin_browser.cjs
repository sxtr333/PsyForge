const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 const errors=[]
 const load=async file=>JSON.parse(await fs.readFile(file,'utf8'))
 const data=await load('docs/studio/v7/twin.json')
 const fmt=x=>x.toFixed(5).replace('.',',').replace('-','−')
 const keys=['group','repeat','memory','emotion','shuffled']
 try{
  for(const width of [1440,390]){
   const page=await b.newPage({viewport:{width,height:width===390?844:980}})
   page.setDefaultTimeout(7500)
   page.on('pageerror',err=>errors.push(err.message))
   page.on('request',req=>{if(req.method()!=='GET'||(!req.url().startsWith(base)&&!req.url().startsWith('data:'))) errors.push(req.url().slice(0,100))})
   await page.goto(base+'?twin=1#research')
   const panel=page.locator('#twin[open]')
   await panel.waitFor()
   for(const [i,name] of ['emotion-memory','memory-group','memory-repeat'].entries()){
    const pick=panel.locator('[data-twin="'+(i+1)+'"]')
    await pick.click()
    assert.equal(await pick.getAttribute('aria-pressed'),'true')
    assert.equal(new URL(page.url()).searchParams.get('twin'),String(i+1))
    assert.deepEqual(await panel.locator('.scoreLine b').allTextContents(),keys.map(k=>fmt(data.brier[k])))
    assert.deepEqual(await panel.locator('.chosen b').allTextContents(),keys.filter(k=>name.split('-').includes(k)).map(k=>fmt(data.brier[k])))
    const bars=await panel.locator('.twinTrack>div').evaluateAll(nodes=>nodes.map(el=>parseFloat(el.style.width)))
    bars.forEach((v,j)=>assert.ok(Math.abs(v-400*data.brier[keys[j]])<.001))
    const metric=data.comparisons[name]
    const note=await panel.locator('.caseHistory').innerText()
    for(const n of [metric.mean,...metric.interval])assert.ok(note.includes(fmt(n)))
    for(const n of [metric.improved,metric.worse])assert.ok(note.includes(String(n)))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    if(i===0&&process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/twin-'+width+'.png'})
   }
   await page.reload()
   await panel.locator('[data-twin="3"][aria-pressed=true]').waitFor()
   await panel.locator('.caseTotals summary').click()
   assert.match(await panel.locator('.caseTotals').innerText(),/831 из 1029/)
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
   const [file]=await Promise.all([page.waitForEvent('download'),panel.locator('[download]').click()])
   assert.deepEqual(await load(await file.path()),data)
   await panel.locator(':scope > summary').click()
   await page.waitForFunction(()=>!new URL(location.href).searchParams.has('twin'))
   await page.close()
  }
  assert.deepEqual(errors,[])
  console.log('Twin · 390/1440 · 3 tabs, 5 scores, 3 comparisons, bars, URL, JSON OK')
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
