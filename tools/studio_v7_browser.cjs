const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage({viewport:{width:1440,height:1000}})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(7500)
  const go=k=>p.locator('[data-go="'+k+'"]').first().click()
  const url='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/?record='+process.env.PF_RECORD+'&episode=2'
  await p.goto(url)
  await p.click('.fieldJump')
  assert.equal(await p.locator('.stage .label').count(),5)
  await go('guide:0')
  assert.match(await p.innerText('dialog'),/пятнадцати/)
  await go('close')
  await p.screenshot({path:'/tmp/pf7-v7.png'})
  for(let i=0;i<7;i++){
    await p.selectOption('#method',String(i))
    await p.selectOption('#day','2')
    const panel=p.locator('.course7')
    await panel.locator('summary').click()
    assert.match(await panel.innerText(),/После предыдущей встречи/)
    const final=panel.locator('[data-decision]')
    const line=await final.locator('p').textContent()
    await final.locator('button').click()
    assert.ok((await p.innerText('.quote')).includes(line.slice(1,-1)))
    await panel.locator('summary').click()
    await panel.locator('[data-go^="step:"]').last().click()
    assert.equal(await p.locator('.stage .label').count(),2)
  }
  await go('page:1')
  await p.locator('#inner').scrollIntoViewIfNeeded()
  await p.screenshot({path:'/tmp/pf7-inner.png'})
  await p.setViewportSize({width:390,height:844})
  for(const key of ['recalled','recurrence','slips']){
    const el=p.locator('#'+key+' summary')
    if(await el.count())await el.first().click()
  }
  assert.equal(await p.evaluate(()=>document.body.scrollWidth),390)
  assert.deepEqual(errors,[])
  console.log('PASS 7 courses, 3D, life, memory')
 }finally{await b.close()}
})()
