// Read-only UI checks on an existing scale experiment. No inference requests.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await browser.newPage()
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(r.method()!=='GET')errors.push(r.method())})
  p.setDefaultTimeout(8000)
  const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8759)+'/'
  await p.goto(base)
  await p.waitForSelector('nav .on')
  await p.locator('#tasks').click()
  const panel=p.locator('#scalePanel')
  await panel.waitFor()
  await p.waitForSelector('#scalePanel progress')
  assert.equal(await panel.locator('progress').count(),2)
  assert.equal(await panel.locator('progress').first().getAttribute('max'),'16128')
  assert.equal(await panel.locator('progress').last().getAttribute('max'),'8064')
  for(const width of [1440,390]){
   await p.setViewportSize({width,height:900})
   await p.waitForTimeout(350)
   assert(await p.locator('dialog').evaluate(d=>d.scrollWidth<=d.clientWidth+1))
   assert(await panel.evaluate(d=>d.scrollWidth<=d.clientWidth+1))
   if(process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/scale-'+width+'.png'})
  }
  console.log(await panel.innerText())
  await p.route('**/scale-status',route=>route.fulfill({status:503,body:'{}'}))
  await panel.getByText(/временно недоступна/).waitFor()
  assert.equal(await p.locator('#taskError').innerText(),'')
  await p.unroute('**/scale-status')
  await p.waitForSelector('#scalePanel progress')
  await p.keyboard.press('Escape')
  await p.locator('dialog').waitFor({state:'hidden'})
  assert.deepEqual(errors,[])
  console.log('OK')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
