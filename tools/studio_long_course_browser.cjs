// Test every charted state against the local 74520 archive, without inference.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const report=JSON.parse(await fs.readFile('docs/studio/v7/long-course.json','utf8'))
 const run=JSON.parse(await fs.readFile('runs/studio/'+report.record+'.json','utf8'))
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 const errors=[]
 const ep=[2,3,5,7,9,11,13,15,17,20]
 try{
  for(const width of [1440,390]){
   const p=await b.newPage({viewport:{width,height:width===390?844:980}})
   p.setDefaultTimeout(7500)
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(req.method()!=='GET'||(!req.url().startsWith(base)&&!req.url().startsWith('data:'))) errors.push(req.url().slice(0,100))})
   await p.goto(base+'?record='+report.record+'&episode=20&axis=visits&curves=1#analytics')
   await p.locator('#curveBody').waitFor()
   assert.equal(await p.locator('[data-go=allCurves]').count(),0)
   const metrics=await p.locator('#metric option').evaluateAll(nodes=>nodes.map(el=>el.value))
   assert.equal(metrics.length,13)
   for(const key of metrics){
     await p.selectOption('#metric',key)
     const link=await p.locator('#curveBody a[download]').getAttribute('href')
     const data=JSON.parse(decodeURIComponent(link.split(',')[1]))
     assert.equal(data.metric,key)
     assert.equal(data.records.length,1)
     assert.equal(data.records[0].seed,74520)
     assert.deepEqual(data.points.map(x=>x.episode),ep)
     if(key==='stress')assert.deepEqual(data.points,report.summary)
     for(const pt of data.points){
       const vals=run.branches.map(b=>b.episodes[pt.episode-1].after[key])
       assert.equal(pt.base,vals.pop())
       assert.deepEqual(pt.arms.map(a=>a.mean),vals)
     }
   }
   await p.selectOption('#metric','stress')
   if(process.env.PF_OUT)await p.locator('.allVisits').screenshot({path:process.env.PF_OUT+'/long-course-'+width+'.png'})
   assert.deepEqual(await p.locator('.recordReview b').allTextContents(),['Начато · 56','Остановлено · 13','План отмечен · 0'])
   await p.click('.stopReview>summary')
   assert.equal(await p.locator('.stopReview .reviewEntry').count(),13)
   assert.equal(await p.locator('.stopReview .reviewFlag').count(),5)
   const extra=JSON.parse(await fs.readFile('docs/studio/v7/stop-reader-score.json','utf8'))
   const checked=p.locator('.stopReview .secondReading')
   assert.equal(await checked.count(),13)
   for(const [j,item] of extra.recorded.entries()){
     const row=p.locator('.stopReview .reviewEntry').nth(j)
     assert.equal(await row.locator('button').getAttribute('data-go'),'open:'+item.branch+':'+(item.episode-1)+':'+(item.frame-1))
     assert.ok((await checked.nth(j).textContent()).endsWith(item.judgments.map(b=>b?'да':'нет').join(' / ')))
   }
   const hit=p.locator('.stopReview .reviewEntry').filter({hasText:'остановимся на третьем образе'})
   assert.ok(await hit.locator('.reviewFlag').isVisible())
   await p.click('.afterReview>summary')
   assert.equal(await p.locator('.afterReview .reviewEntry').count(),16)
   for(const [idx,day] of [18,19].entries()){
     const rows=p.locator('.afterReview details').nth(idx).locator('.reviewEntry')
     for(const [j,i] of [7,0,1,2,3,4,5,6].entries()){
       const event=run.branches[i].episodes[day]
       assert.equal(await rows.nth(j).locator('p').textContent(),'«'+event.exchange.at(-2).line+'»')
       assert.equal(await rows.nth(j).locator('button').getAttribute('data-go'),'open:'+i+':'+day+':'+(event.exchange.length-2))
     }
   }
   await hit.locator('button').click()
   await p.waitForSelector('#viewer')
   assert.equal(await p.inputValue('#day'),'12')
   assert.equal(new URL(p.url()).searchParams.get('frame'),String(run.branches[0].episodes[12].frames.length))
   await p.goto(base+'?record='+report.record+'&episode=20&axis=visits&curves=1#analytics')
   await p.locator('#curveBody').waitFor()
   for(let branch=0;branch<7;branch++){
     await p.selectOption('#method',String(branch))
     assert.equal(await p.locator('.visitPlot .sample').count(),10)
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
     for(const point of ep.slice(1,-1)){
       await p.selectOption('#visitPoint',String(point-1))
       assert.equal(await p.inputValue('#day'),String(point-1))
       assert.ok(await p.isVisible('.chart [data-go="open:'+branch+':'+(point-1)+'"]'))
     }
   }
   await p.selectOption('#method','7')
   assert.equal(await p.locator('.visitPlot').count(),0)
   await p.selectOption('#method','0')
   await p.selectOption('#visitPoint','16')
   await p.click('.chart [data-go="open:0:16"]')
   await p.waitForSelector('#viewer')
   assert.equal(await p.inputValue('#day'),'16')
   assert.equal(await p.inputValue('#method'),'0')
   if(process.env.PF_SHORT){
     await p.goto(base+'?record='+process.env.PF_SHORT+'&episode=3&axis=visits&curves=1#analytics')
     await p.locator('.recordReview').waitFor()
     assert.match(await p.locator('.recordReview').innerText(),/редакция 3/)
     assert.equal(await p.locator('.secondReading').count(),0)
     assert.equal(await p.locator('.visitPlot .sample').count(),4)
     await p.goto(base+'?record='+process.env.PF_SHORT)
     await p.waitForSelector('.exampleCourse')
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
     await p.click('.exampleCourse')
     await p.waitForSelector('#curveBody')
     assert.equal(await p.locator('.visitPlot .sample').count(),10)
     assert.equal(new URL(p.url()).searchParams.get('record'),report.record)
   }
   await p.close()
   console.log(width,'PASS 74520 · 13 measures × 10 stages × 8 lives, 56 links, control, laboratory')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
