const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const cycle=Number(process.env.PF_CYCLE||1)
  const audit=JSON.parse(fs.readFileSync('docs/studio/v7/course-audit-'+cycle+'.json'))
  const expected=audit.all_partitions.filter(x=>x.part==='validation'&&x.disputed)
  for(const width of [1440,390]){
   const p=await b.newPage({viewport:{width,height:900}})
   const errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.setDefaultTimeout(7500)
   await p.goto('http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/?study='+audit.study+'#research')
   await p.locator('[data-go=auditPlans]').click()
   await p.locator('#planResults b').waitFor()
   const found=await p.locator('#planResults button').evaluateAll(bs=>bs.map(x=>x.dataset.go))
   assert.deepEqual(found,expected.map(x=>['showPlan',x.branch,x.seed,x.day].join(':')))
   await p.locator('#planAudit').screenshot({path:'/tmp/pf7-plans-'+cycle+'-'+width+'.png'})
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   if(found.length){
    await p.locator('#planResults button').first().click()
    await p.locator('[data-decision]').waitFor()
    assert.match(await p.innerText('[data-decision]'),/План под вопросом/)
    const line=await p.innerText('[data-decision] p')
    assert.ok((await p.innerText('.quote')).includes(line.slice(1,-1)))
   }
   assert.deepEqual(errors,[])
   console.log(width,found)
   await p.close()
  }
 }finally{await b.close()}
})()
