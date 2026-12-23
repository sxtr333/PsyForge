// Run against a local test instance. This creates one offline experience and one small study.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 const errors=[]
 try{
  const p=await b.newPage({viewport:{width:1440,height:960}})
  p.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
  p.setDefaultTimeout(7500)
  const click=s=>p.locator(s).first().click(),go=s=>click('[data-go="'+s+'"]')
  const snap=async n=>{await p.waitForTimeout(300);await p.screenshot({path:'/tmp/pf5-'+n+'.png'})}
  const fill=(k,v)=>p.locator('form:visible [name="'+k+'"]').last().fill(String(v))
  const select=(k,v)=>p.selectOption(k,String(v))
  const range=async id=>{
    const slider=p.locator('#'+id)
    await slider.focus()
    const max=Number(await slider.getAttribute('max'))
    assert.ok(max>=1)
    for(const [key,expected] of [['Home',0],['ArrowRight',1],['End',max],['ArrowLeft',max-1],['Home',0]]){
      await p.keyboard.press(key)
      assert.equal(Number(await slider.inputValue()),expected)
      assert.equal(await p.evaluate(()=>document.activeElement.id),id)
    }
    const rect=await slider.boundingBox()
    await p.mouse.move(rect.x+7,rect.y+rect.height/2)
    await p.mouse.down()
    await p.mouse.move(rect.x+rect.width-3,rect.y+rect.height/2,{steps:10})
    await p.mouse.up()
    assert.equal(Number(await slider.inputValue()),max)
    await p.reload()
    await slider.waitFor()
    assert.equal(Number(await slider.inputValue()),max)
    if(id==='scrub')assert.equal(Number(await p.inputValue('#day')),max)
    await slider.press('Home')
  }
  await p.goto(base+(process.env.PF_RECORD?'?record='+process.env.PF_RECORD:''))
  await p.waitForSelector('canvas')
  await snap('lab')
  await click('[title="Вперёд"]')
  await click('[title="Воспроизвести"]')
  await click('[title="Пауза"]')
  await click('[data-camera=full]')
  await click('[title="Назад"]')
  await click('[data-camera=full]')
  await click('[title="Приблизить"]')
  await click('[title="Отдалить"]')
  await click('[title="Исходный ракурс"]')
  for(const speed of [.5,2,4,1]){
    await select('#speed',speed)
    assert.equal(await p.inputValue('#speed'),String(speed))
  }
  await range('seek')
  await p.focus('#seek');await p.keyboard.press('End')
  await p.waitForSelector('.quote')
  await snap('life')
  for(let i=0;i<8;i++){
   await select('#method',i)
   await click('[data-go^="guide:"]');await go('close')
   await click('.phases button:last-child')
   await p.focus('#seek');await p.keyboard.press('Home')
  }
  console.log('player passed')
  await go('page:1')
  await click('[data-map="pick"][data-id="1"]')
  await go('source:D02');await go('close')
  await click('[data-map=plus]');await click('[data-map=fit]')
  await click('[data-map=layer][data-id="1"]')
  await click('[data-map=next]');await snap('map')
  await click('[data-map=layer][data-id="2"]')
  await go('page:2')
  await select('#archive','0');await p.waitForTimeout(400)
  await click('[data-go^="open:"]')
  await go('page:3');await click('[data-go^="trace:"]')
  await click('[data-go^="cycle:"]')
  await p.waitForSelector('.point.chosen[data-id="6"]')
  await go('page:4')
  await select('#metric','stress');await click('.chart circle')
  await snap('analytics')
  await go('page:5')
  await go('blind')
  await select('#provider','')
  for (const [id,path] of [['stimuli','example-input'],['answers','example-labels']]){
    const response=await p.request.get(base+path)
    await p.setInputFiles('#'+id,{name:path+'.json',mimeType:'application/json',buffer:await response.body()})
  }
  await click('#seal')
  await p.waitForFunction(()=>document.querySelector('#key').value.length===64)
  await click('#reveal')
  await p.waitForSelector('#score h3')
  await go('close')
  if(await p.locator('#verified').count()){
   await snap('series')
   await go('check')
   await p.waitForFunction(()=>document.querySelector('#verified').textContent.includes('Подтверждено'),null,{timeout:45000})
   if(Number(await p.inputValue('#series [name=count]'))>=36){
    await go('patterns')
    await p.locator('#transitions details').first().waitFor({state:'attached',timeout:45000})
    await click('#transitions summary')
    await click('#transitions button')
    await p.waitForSelector('dialog[open]')
    await go('close')
    await go('backStudy')
    await go('prepare:direct')
    const direct=await p.inputValue('[name=order]')
    if(await p.locator('[data-go="prepare:reverse"]').count()){
      await go('prepare:reverse')
      assert.equal(await p.inputValue('[name=order]'),[...direct].reverse().join(''))
    }
   }
   for(const part of ['validation','training','neutral']){
    await select('#part',part);await go('trial')
    await p.waitForSelector('.studyBanner')
    assert.ok(p.url().includes(part))
    await p.reload();await p.waitForSelector('.studyBanner')
    await go('backStudy');await p.waitForSelector('#verified',{state:'attached'})
   }
  }
  console.log('archive passed')
  await select('#series [name=local]','')
  await fill('count',8);await fill('baseline',2);await fill('followup',2);await fill('repeats',2)
  await fill('order','25')
  await select('[name=window]','после')
  await select('[name=endpoint]','strain')
  const oldId=new URL(p.url()).searchParams.get('study');await click('#series button[type=submit]');await p.waitForFunction(old=>new URL(location.href).searchParams.get('study')!==old,oldId)
  await p.waitForFunction(()=>document.body.innerText.includes('384')&&document.querySelector('.fingerprint'))
  for(const a of await p.locator('.downloads a').all()){
    const response=await p.request.get(new URL(await a.getAttribute('href'),base).href)
    assert.equal(response.status(),200)
    const lines=(await response.text()).trim().split('\n')
    assert.equal(lines.length,response.url().endsWith("csv")?129:2)
  }
  await click('#new')
  await select('#create [name=local]','')
  await fill('count',6);await fill('baseline',2);await fill('followup',1)
  await fill('seed',15)
  await click('#create button[type=submit]')
  await p.waitForSelector('canvas')
  await select('#day',2)
  await snap('field')
  for(const i of [1,3,4]){
    await go('page:'+i)
    await range('scrub')
  }
  for(const key of ['stress','autonomy','distrust','check','pause','insight','regulate']){
    await select('#metric',key)
    assert.equal(await p.inputValue('#metric'),key)
    assert.equal(await p.locator('.chart circle').count(),6)
  }
  console.log('sliders and metrics passed')
  await p.setViewportSize({width:390,height:850})
  for(let i=0;i<6;i++){
   await go('page:'+i)
   await snap('m'+i)
   const w=await p.evaluate(()=>document.body.scrollWidth)
   console.log(i,w)
   assert.ok(w<=390,'overflow page '+i)
  }
  assert.deepEqual(errors,[])
  console.log('PASS')
 }finally{await b.close()}
})()
