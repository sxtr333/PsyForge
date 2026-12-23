const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 const read=async s=>JSON.parse(await fs.readFile(s,'utf8'))
 const file=k=>read('docs/studio/v7/paired-'+k+'.json')
 const expected=await file('scenarios')
  const transfer=await file('transfer')
 const errors=[]
 const fmt=x=>x.toFixed(5).replace('.',',').replace('-','−')
 try{
  for(const width of [1440,390]){
   const page=await b.newPage({viewport:{width,height:width===390?844:980}})
   page.setDefaultTimeout(7500)
   page.on('pageerror',err=>errors.push(err.message))
   page.on('request',req=>{if(req.method()!=='GET'||(!req.url().startsWith(base)&&!req.url().startsWith('data:'))) errors.push(req.url().slice(0,100))})
   await page.goto(base+'?pair=choice#research')
   const panel=page.locator('#paired[open]')
   await panel.waitFor()
   for(const name of ['choice','repeat']){
    const report=await file(name)
    await panel.locator('[data-pair="'+name+'"]').click()
    assert.equal(new URL(page.url()).searchParams.get('pair'),name)
    await page.reload()
    await panel.locator('[data-pair="'+name+'"][aria-pressed=true]').waitFor()
    assert.equal(await panel.locator("#pairCompare").inputValue(),name==="choice"?"hybrid-joint":"joint-own")
    if(process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/paired-'+name+'-'+width+'.png'})
    const tx=transfer.targets[name]
    await panel.locator('.transfer summary').click()
    if(process.env.PF_OUT)await panel.locator('.transfer').screenshot({path:process.env.PF_OUT+'/paired-transfer-'+name+'-'+width+'.png'})
    for(const entry of expected[name]){
     await panel.locator('[data-choice="0"]').selectOption(String(entry.self))
     await panel.locator('[data-choice="1"]').selectOption(String(entry.partner))
     const values=['personal','joint','qwen','mix'].map(k=>entry[k])
     assert.deepEqual(await panel.locator('.scenario b').allTextContents(),values.map(x=>(100*x).toFixed(1).replace('.',',')+'%'))
     const foreign=expected[tx.source][entry.self*2+entry.partner]
     assert.deepEqual(await panel.locator('.transferScenario b').allTextContents(),[foreign.personal,foreign.joint,entry.joint].map(x=>(100*x).toFixed(1).replace('.',',')+'%'))
     const w=await panel.locator('.pairTrack>div').evaluateAll(nodes=>nodes.map(el=>parseFloat(el.style.width)))
     const probabilities=[...values,foreign.personal,foreign.joint,entry.joint]
     assert.equal(w.length,probabilities.length)
     w.forEach((v,j)=>assert.ok(Math.abs(v-100*probabilities[j])<.001))
    }
    for(const [k,c] of Object.entries(report.comparisons)){
     await panel.locator('#pairCompare').selectOption(k)
     const stats=await panel.locator('#pairedStats').innerText()
     for(const v of [c.delta,...c.interval,...k.split('-').map(x=>report.overall.brier[x])])assert.ok(stats.includes(fmt(v)))
     assert.equal(await panel.locator('.reviewFlag').count(),Number(name==='repeat'&&k==='joint-own'))
     assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    }
    for(const mode of ['partner','local']){
     await panel.locator('[data-transfer]').selectOption(mode)
     const stats=await panel.locator('.transferStats').innerText()
     const c=tx[mode]
     const f=tx.overall.brier
     for(const v of [f.foreign_joint,mode==='partner'?f.foreign_own:f.joint,c.delta,...c.interval,...(c.broader?.interval||[])])assert.ok(stats.includes(fmt(v)))
     assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    }
    await panel.locator('.caseTotals:not(.transfer) summary').click()
    const keys=['base','repeat','own','joint','plain','plain_mix','qwen','hybrid'].filter(k=>k in report.overall.brier)
    assert.deepEqual(await panel.locator('.pairTable span').allTextContents(),keys.flatMap(k=>['overall','stable','changed'].map(g=>fmt(report[g].brier[k]))))
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
    for(const [doc,data] of [['pair-'+name,report],['transfer',transfer]]){
     const [download]=await Promise.all([page.waitForEvent('download'),panel.locator('[download="psyforge-'+doc+'.json"]').click()])
     assert.deepEqual(await read(await download.path()),data)
    }
   }
   await panel.locator(':scope > summary').click()
   await page.waitForFunction(()=>!new URL(location.href).searchParams.has('pair'))
   await page.close()
   console.log(width,'PASS 8 scenarios, 13 contrasts, 42 scores, 4 transfers, export and links')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
