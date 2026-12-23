const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 const errors=[]
 try{
   const p=await b.newPage({viewport:{width:390,height:844}})
   p.setDefaultTimeout(7500)
   p.on('pageerror',e=>errors.push(e.message))
   p.on('request',req=>{if(req.method()!=='GET')errors.push(req.method())})
   if(process.env.PF_JOB){
     await p.goto(base+'?job='+process.env.PF_JOB)
     await p.waitForSelector('#taskList [data-task]')
     const first=p.locator('#taskList [data-task]').first()
     assert.equal(await first.getAttribute('data-task'),process.env.PF_JOB)
     assert.match(await first.innerText(),/8 встреч на ветку/)
     assert.equal(await p.evaluate(()=>document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth),true)
   }
   const id='b'.repeat(32)
   const job={id,model:'qwen2.5:14b-instruct',state:'running',created:'2026-12-22T10:00:00',
    params:{count:6,baseline:1,followup:1,cadence:2,seed:42},done:0,total:1,status:'Расчёт'}
   await p.route('**/jobs',r=>r.fulfill({json:[{...job,id:'a'.repeat(32)},job]}))
   await p.goto(base+'?job='+id)
   const first=p.locator('#taskList [data-task]').first()
   await first.waitFor()
   assert.equal(await first.getAttribute('data-task'),id)
   assert.equal(await first.locator('a').count(),0)
   Object.assign(job,{state:'done',done:1,result:'20261215-122752-b02cfd93'})
   await first.locator('a').click()
   await p.waitForSelector('#visitPoint')
   assert.equal(await p.inputValue('#day'),'5')
   assert.equal(new URL(p.url()).searchParams.get('record'),job.result)
   await p.goto(base+'?job='+'d'.repeat(32))
   await p.waitForSelector('#taskList .caution')
   await p.click('dialog [data-go=close]')
   await p.waitForFunction(()=>!location.search.includes('job='))
   assert.deepEqual(errors,[])
   console.log('PASS job deep link, status to graph, missing task, no POST')
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
