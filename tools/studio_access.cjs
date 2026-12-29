// Read-only WCAG A/AA scan. Set AXE_PATH to axe-core/axe.min.js.
const playwright=require('playwright')
const assert=require('node:assert/strict')
async function check(name){
 const browser=await playwright[name].launch(name==='chromium'?{executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']}: {})
 try{
  const p=await browser.newPage({viewport:{width:1440,height:960}})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  await p.goto('http://127.0.0.1:'+Number(process.env.PF_PORT||8759)+'/')
  await p.waitForSelector('nav button.on')
  await p.addScriptTag({path:process.env.AXE_PATH})
  const scans=[]
  for(let i=0;i<6;i++){
   const selector='nav [data-go="page:'+i+'"]'
   await p.locator(selector).press('Enter')
   await p.waitForSelector(selector+'.on')
   assert.equal(await p.locator('nav [aria-current="page"]').count(),1)
   assert(await p.locator(selector).evaluate(el=>el===document.activeElement))
   await p.waitForTimeout(400)
   scans.push(await p.evaluate(async()=>{
    const result=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})
    return {page:document.querySelector('nav .on').innerText,axe:axe.version,passes:result.passes.length,
     incomplete:result.incomplete.map(v=>v.id),violations:result.violations.map(v=>[v.id,v.nodes.length,v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])])}
   }))
  }
  console.log(JSON.stringify({name,version:browser.version(),errors,scans}))
  assert.deepEqual(errors,[])
  if(scans.some(s=>s.violations.length))process.exitCode=1
 }finally{await browser.close()}
}
;(async()=>{for(const name of ['chromium','firefox'])await check(name)})().catch(e=>{console.error(e);process.exitCode=1})
