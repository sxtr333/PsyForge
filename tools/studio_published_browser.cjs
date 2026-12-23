const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 const errors=[]
 const expected=JSON.parse(await fs.readFile('docs/studio/v7/cases-score.json','utf8'))
 const people=JSON.parse(await fs.readFile('docs/studio/v7/cases-observed.json','utf8'))
 try{
  for(const width of [1440,390]){
   const p=await b.newPage({viewport:{width,height:width===390?844:980}})
   p.setDefaultTimeout(6000)
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(req.method()!=='GET'||(!req.url().startsWith(base)&&!req.url().startsWith('data:'))) errors.push(req.url().slice(0,100))})
   await p.goto(base+'#research')
   const panel=p.locator('#published')
   await panel.waitFor()
   assert.ok(!await p.isVisible('#casePanel'))
   await panel.locator(':scope > summary').click()
   for(let id=1;id<=3;id++){
     const pick=panel.locator('[data-case-id="'+id+'"]')
     await pick.click()
     assert.equal(await pick.getAttribute('aria-pressed'),'true')
     assert.equal(new URL(p.url()).searchParams.get('cases'),String(id))
     assert.equal(await panel.locator('.caseEpisode').count(),2)
     const person=people[id-1]
     assert.equal(await pick.textContent(),person.name)
     for(let j=0;j<2;j++){
       const reveal=panel.locator('.caseReveal').nth(j)
       assert.equal(await reveal.locator('a').getAttribute('href'),person.url)
       assert.ok(!await reveal.locator('a').isVisible())
       await reveal.locator(':scope > summary').click()
       const contents=await reveal.innerText()
       assert.ok(contents.includes(person.episodes[j].observed))
       assert.ok(contents.includes(expected.cases[2*(id-1)+j].choices.own[0]))
       await reveal.locator('details > summary').last().click()
       assert.deepEqual(await reveal.locator('.caseCompare p').allTextContents(),
         Object.values(expected.cases[2*(id-1)+j].choices).map(pair=>pair.join(' → ')))
       assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
       await reveal.locator('details > summary').last().click()
     }
     if(id===2&&process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/published-'+width+'.png'})
   }
   await p.reload()
   await panel.locator('[data-case-id="3"][aria-pressed=true]').waitFor()
   await panel.locator('.caseTotals summary').click()
   const wait=p.waitForEvent('download')
   await panel.locator('a[download]').click()
   const d=await wait
   const data=JSON.parse(await fs.readFile(await d.path(),'utf8'))
   assert.deepEqual(data.report,expected)
   assert.deepEqual(data.people,people)
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   await panel.locator(':scope > summary').click()
   await p.waitForFunction(()=>!location.search.includes('cases='))
   const source=JSON.parse(await fs.readFile('docs/studio/v7/cases-followup.json','utf8'))
   const chart=p.locator('#observedCourse')
   await chart.locator(':scope > summary').click()
   for(const subject of source.people){
     const n=subject.table
     await chart.locator('[data-follow-id="'+n+'"]').click()
     assert.equal(await chart.locator('svg circle').count(),15)
     const ys=await chart.locator('svg g[opacity="1"] circle').evaluateAll(nodes=>nodes.map(el=>Number(el.getAttribute('cy'))))
     assert.deepEqual(ys,subject.values.map(v=>184-(v-50)*1.95))
     assert.ok((await chart.innerText()).includes(subject.behavior))
     assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   }
   await p.reload()
   await chart.locator('[data-follow-id="3"][aria-pressed=true]').waitFor()
   await chart.locator('details > summary').last().click()
   assert.equal(await chart.locator('td').count(),15)
   const result=await chart.locator('td').allTextContents()
   assert.deepEqual(result.map(x=>+x.replace(',','.')),source.time.flatMap((_,i)=>source.people.map(p=>p.values[i])))
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   const dl=p.waitForEvent('download')
   await chart.locator('a[download]').click()
   assert.deepEqual(JSON.parse(await fs.readFile(await (await dl).path(),'utf8')),source)
   if(process.env.PF_OUT)await chart.screenshot({path:process.env.PF_OUT+'/followup-'+width+'.png'})
   await p.close()
   console.log('PASS',width,'all authors, 6 paired episodes, replay links, export')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
