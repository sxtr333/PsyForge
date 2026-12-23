const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const study=require('../docs/studio/v7/series-8.json')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage({viewport:{width:1440,height:940}})
  const errors=[]
  p.on('pageerror',err=>errors.push(err.message))
  p.setDefaultTimeout(7500)
  let total=0
  for(const [part,seed] of study.indices){
   const id='study/'+study.id+'/'+part+'/'+seed
   const run=await (await p.request.get(base+id)).json()
   await p.setViewportSize({width:part==='validation'?390:1440,height:940})
   await p.goto(base+'?record='+id)
   for(const [i,branch] of run.branches.entries()){
    await p.selectOption('#method',String(i))
    for(const [day,event] of branch.episodes.entries()){
     await p.selectOption('#day',String(day))
     const panel=p.locator('.course7')
     if(!event.frames.length){
       assert.equal(await panel.count(),0)
       continue
     }
     await panel.locator('summary').click()
     const final=panel.locator('[data-decision]')
     assert.equal(await final.locator('p').textContent(),'«'+event.frames.at(-1).line+'»')
     const assessment=event.session.assessment
     if(assessment){
       assert.equal(await final.locator('h3').textContent(),assessment.evidence?'План отмечен':'План не перенесён')
       if(assessment.evidence)assert.ok((await final.innerText()).includes(assessment.evidence))
     }
     assert.ok(await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
     await final.locator('button').click()
     assert.equal(await p.inputValue('#seek'),String(event.frames.length-1))
     total++
    }
   }
  }
  assert.equal(total,42)
  assert.deepEqual(errors,[])
  console.log('PASS',total,'meeting decisions, all branches and controls')
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
