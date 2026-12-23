// Read-only Chromium QA of the episode prefix, result counts, and replay targets.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
const id='study/7248c29947b44d1386179b0bfdf42657/validation/73011'
const url=base+'?record='+id+'&branch=2&episode=4&observation=responsibility#analytics'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage()
  const errors=[]
  p.setDefaultTimeout(7500)
  p.on('pageerror',e=>errors.push(e.message))
  const run=await (await p.request.get(base+id)).json()
  const e=run.branches[2].episodes[3]
  assert.equal(e.exchange.length,4)
  assert.notEqual(e.action,e.inner.final_action)
  const download=async()=>{
    const wait=p.waitForEvent('download')
    await p.click('[data-go=saveObservations]')
    const d=await wait
    const result=JSON.parse(await fs.readFile(await d.path(),'utf8'))
    await d.delete()
    return result
  }
  for(const width of [1440,390]){
   await p.setViewportSize({width,height:width===390?844:980})
   await p.goto(url)
   await p.waitForSelector('#observations')
   const panel=p.locator('#observations')
   const chart=p.locator('.chart')
   const menu=panel.locator('.obsMenu button')
   assert.equal(await menu.count(),13)
   await p.selectOption('#metric','insight')
   assert.match(await chart.innerText(),/один код/)
   const quotes=await chart.locator('.observationLine p').allTextContents()
   assert.deepEqual(quotes,[e.exchange[0],e.exchange[2]].map(t=>'«'+t.line+'»'))
   if(process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/observations-'+width+'.png'})
   if(width===1440){
     await panel.locator('.codingNote summary').click()
     const href=await panel.locator('.codingNote a').getAttribute('href')
     await p.goto(new URL(href,base).href)
     await p.waitForSelector('#annotation')
     assert.equal(await p.locator('canvas,#observations,.chart').count(),0)
     await p.click('dialog [data-go=close]')
     await p.waitForSelector('canvas')
     await p.goto(url)
   }
   await p.click('[data-go=reviewLast]')
   const unique=new Map()
   for(const b of run.branches)for(const e of b.episodes){
     const x=e.exchange.at(-2)
     unique.set(x.draw,{line:x.line,prior:e.exchange.slice(0,-2).map(t=>t.line)})
   }
   const marks=async()=>JSON.parse(decodeURIComponent((await p.getAttribute('#marks','href')).split(',')[1]))
   const expected=[...unique.keys()].sort()
   assert.equal((await marks()).version,2)
   assert.equal(await p.locator('#annotation [data-label]').count(),11)
   if(width===1440){
     for(const key of expected){
       const entry=unique.get(key)
       assert.equal(await p.textContent('#annotation .detail p'),'«'+entry.line+'»')
       assert.equal(await p.locator('#annotation .detail small').count(),entry.prior.length)
       assert.equal(await p.locator('#annotation [data-go]').count(),0)
       await p.click('#annotation [data-label="0"]')
     }
     assert.deepEqual(Object.keys((await marks()).answers).sort(),expected)
     await p.click('#reviewNext')
     assert.match(await p.innerText('#annotation'),/Каппа Коэна/)
   }else assert.equal(Object.keys((await marks()).answers).length,expected.length)
   await p.click('dialog [data-go=close]')
   await p.click('[data-go=review]')
   assert.equal((await marks()).version,1)
   assert.equal(Object.keys((await marks()).answers).length,0)
   await p.click('dialog [data-go=close]')
   const result=await download()
   assert.equal(result.through,4)
   assert.equal(result.selected.summary.responsibility[0].hits,2)
   assert.ok(!JSON.stringify(result).includes(e.exchange[2].line))
   for(const [i,column] of result.columns.entries()){
    if(width===390)await p.selectOption('#observationPick',column.key)
    else await menu.nth(i).click()
    assert.equal(await menu.nth(i).getAttribute('aria-pressed'),'true')
    assert.equal(await panel.locator('h3').textContent(),column.observation)
    assert.equal(await p.evaluate(()=>document.body.scrollWidth),width)
    for(const [index,part] of [result.selected,result.control].entries()){
      const labels=await panel.locator('.obsTrack:not(.obsLabels)').nth(index).locator('span').allTextContents()
      assert.deepEqual(labels,part.summary[column.key].slice(1).map(c=>c.n?c.hits+' из '+c.n:'Нет случаев'))
    }
   }
   await p.reload()
   await p.waitForSelector('[data-go="observe:risk"][aria-pressed=true]',{state:"attached"})
   await p.selectOption('#day','0')
   const prefix=await download()
   assert.equal(prefix.through,1)
   assert.equal(prefix.selected.rows.length,1)
   assert.deepEqual(prefix.selected.rows[0],result.selected.rows[0])
   assert.equal(prefix.control.rows.length,1)
   await p.selectOption('#method','7')
   assert.equal((await download()).control,null)
   assert.equal(await panel.locator('.obsControl').count(),0)
   await p.goto(url)
   await p.locator('#obsBody article[data-episode="4"] .observationLine button').first().click()
   await p.waitForSelector('#seek')
   assert.equal(+await p.inputValue('#seek'),e.frames.length+2)
   assert.ok((await p.innerText('.quote')).includes(e.exchange[2].line))
   await p.goto(base+'?record=study/87b888312b804fe5a5d99e178610af4d/validation/73101&branch=1&episode=3&observation=rethink#analytics')
   await p.waitForSelector('#observations')
   assert.equal(await panel.locator('.obsTrack:not(.obsLabels) span').first().textContent(),'Нет случаев')
   await p.goto(base+'?record=study/ad50528c03e048f5ae3fbd5a823597da/validation/8701#analytics')
   await chart.waitFor()
   assert.equal(await panel.count(),0)
   console.log('PASS',width,'13 observations, prefix, control, export, final reply, v6–8')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
