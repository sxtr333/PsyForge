const {chromium}=require('playwright')
const fs=require('node:fs/promises')
const assert=require('node:assert/strict')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 const read=async f=>JSON.parse(await fs.readFile(f,'utf8'))
 const fixed=await read('docs/studio/v7/intentions-fixed.json')
 const references=await read('docs/studio/v7/intentions-blind.json')
 const crypto=require('node:crypto')
 const byArm=['A','B','C']
 const sha=s=>crypto.createHash('sha256').update(s).digest('hex')
 const errors=[]
 try{
   for(const width of [1440,390]){
    const p=await b.newPage({viewport:{width,height:width===390?844:980}})
    p.setDefaultTimeout(7500)
    p.on('pageerror',err=>errors.push(err.message))
    p.on('request',req=>{if(req.method()!=='GET'||!req.url().startsWith(base))errors.push(req.url().slice(0,100))})
    let count=0,flags=0,checked=0,disputed=0
    const echo=await read("docs/studio/v7/intention-echo-fixed.json")
    for(const id of Object.keys(fixed.identity.records)){
     const run=await read('runs/studio/'+id+'.json')
     await p.goto(base+'?record='+id+'&episode='+run.count+'&axis=visits&curves=1#analytics')
     const study=p.locator('.turnStudy')
     await study.locator(':scope > summary').click()
     let index=0,last
     for(const [m,branch] of run.branches.entries()){
       for(const [j,event] of branch.episodes.entries()){
         if(!event.frames.length||event.session.outcome.startsWith('Остановка'))continue
         const key=sha([run.seed,m,j].join(':')).slice(0,10)
         const pair=fixed.answers[key]
         await study.locator('#turnPick').selectOption(String(index))
         const text=await study.locator('#turnBody .miniArm p').allTextContents()
         assert.deepEqual(text,[event.frames.at(-1),pair.B,pair.C].map(o=>'«'+o.line+'»'))
         for(const [k,arm] of byArm.entries()){
           const sample=sha(JSON.stringify([key,arm,fixed.identity.inputs])).slice(0,12)
           assert.equal('«'+references.find(r=>r.id===sample).line+'»',text[k])
         }
         const jump=study.locator('button')
         assert.equal(await jump.getAttribute('data-go'),'curvePoint:'+m+':'+j)
         assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
         flags+=await study.locator('.miniArm .reviewFlag').count()
         const extra=study.locator('.echoStudy')
         const expected=run.seed===74520&&m===2?[5,17].includes(j+1):false
         assert.equal(await extra.count(),Number(expected))
         if(expected){
           await extra.locator(':scope > summary').click()
           const rows=echo.results.filter(r=>r.episode===j+1)
           for(const [i,row] of rows.entries()){
             const sample=extra.locator('.echoSample').nth(i)
             if(i)await sample.locator('summary').click()
             for(const [arm,r] of Object.entries(row.answers)){
               const tile=sample.locator('[data-arm="'+arm+'"]')
               assert.equal(await tile.locator('p').textContent(),'«'+r.line+'»')
               assert((await tile.locator('small').textContent()).startsWith('Код · '+r.intent))
               checked++
             }
             assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
           }
           disputed+=await extra.locator('.reviewFlag').count()
         }
         last=[m,j]
         index++
       }
     }
     count+=index
     assert.equal(await study.locator('option').count(),index)
     await study.locator('button').click()
     assert.equal(await p.inputValue('#method'),String(last[0]))
     assert.equal(await p.inputValue('#day'),String(last[1]))
    }
    assert.equal(count,57)
    assert.equal(flags,2)
    assert.equal(checked,40)
    assert.equal(disputed,18)
    const target=base+'?record=20261222-123932-b8a0c55410aa&episode=17&axis=visits&curves=1&turn=2-17#analytics'
    await p.goto(target)
    const direct=p.locator('.turnStudy[open]')
    await direct.locator('#turnBody').waitFor({state:'visible'})
    assert.equal(await direct.locator('button').getAttribute('data-go'),'curvePoint:2:16')
    if(process.env.PF_OUT)await direct.screenshot({path:process.env.PF_OUT+'/intentions-'+width+'.png'})
    await direct.locator('.echoStudy > summary').click()
    if(process.env.PF_OUT)await direct.locator('.echoStudy').screenshot({path:process.env.PF_OUT+'/echo-'+width+'.png'})
    await direct.locator(':scope > summary').click()
    await p.waitForFunction(()=>!new URL(location.href).searchParams.has('turn'))
    console.log('PASS',width,'57 paired situations, 171 responses, 40 first actions, 2 and 18 discrepancies, original jumps, deep link')
    await p.close()
   }
   assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
