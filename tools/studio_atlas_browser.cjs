// Read-only exercise against the packaged Studio 5/6 records. PF_ATLAS_RECORD adds a Studio 7 run.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8737)+'/'
const records=['20261215-105035-cf519a9e','20261215-122752-b02cfd93',process.env.PF_ATLAS_RECORD].filter(Boolean)
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage({viewport:{width:1440,height:1000}})
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.on('response',r=>{if(r.status()>=400)errors.push([r.status(),r.url()])})
  p.on('request',r=>{if(r.method()!=='GET')errors.push('Unexpected request '+r.method())})
  p.setDefaultTimeout(7500)
  const click=s=>p.locator(s).first().click()
  const layer=i=>click('[data-map="layer"][data-id="'+i+'"]')
  const pick=(key,id)=>click('[data-atlas="'+key+'"][data-id="'+id+'"]')
  const side=p.locator('.atlasSide')
  const snap=async name=>{
   if(process.env.PF_ATLAS_SHOTS){
    await p.locator('#atlas').screenshot({path:process.env.PF_ATLAS_SHOTS+'/'+name+'.png'})
   }
  }
  const checkFit=async width=>{
    const over=await p.evaluate(()=>[document.body,...document.querySelectorAll('#atlas,#atlas .box,#atlas button,#atlas .atlasCols>*')].filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>[el.className,el.scrollWidth,el.clientWidth]))
    assert.deepEqual(over,[],width+'px '+JSON.stringify(over))
  }
  for(const record of records){
   const run=await (await p.request.get(base+(record.startsWith('study/')?'':'run/')+record)).json()
   const branch=run.branches[0].episodes
   const day=branch.length-1
   const v=run.version
   await p.setViewportSize({width:1440,height:1000})
   await p.goto(base+'?record='+record+'&episode='+(day+1)+'#map')
   await p.waitForSelector('#atlas .point')
   assert.equal(new URL(p.url()).searchParams.get('record'),record)
   await p.press('.point[data-id="1"]','Enter')
   assert.match(await p.innerText('.inspector h2'),/Отец/)
   await click('.inspector [data-go="source:D02"]')
   await click('dialog [data-go="close"]')
   await click('.inspector [data-from]')
   assert.equal(await side.locator('h2').innerText(),'Отец → Энди')
   await layer(0)
   await click('.point[data-id="7"]')
   await click('.inspector [data-topic]')
   assert.match(await side.innerText(),/Право выбора/)
   await layer(0)
   await click('[data-map=plus]');await click('[data-map=fit]')
   await layer(1); await click('[data-map=next]');await layer(2)
   assert.equal(await p.locator('.point').count(),5)
   await layer(3)
   const references=new Set()
   assert.equal(await p.locator('[data-atlas=topic]').count(),12)
   for(let id=0;id<12;id++){
    await pick('topic',id)
    assert.match(await side.innerText(),/Пробелы в данных/)
    const refs=await side.locator('[data-go^="source:"]').evaluateAll(els=>els.map(el=>el.dataset.go.slice(7)))
    assert.ok(refs.length>0)
    for(const ref of refs){
      if(references.has(ref))continue
      references.add(ref)
      await click('.atlasSide [data-go="source:'+ref+'"]')
      assert.match(await p.innerText('dialog[open] h2'),new RegExp(ref))
      await click('dialog [data-go="close"]')
      assert.equal(await p.locator('[data-atlas=topic][aria-pressed=true]').getAttribute('data-id'),String(id))
    }
   }
   assert.equal(references.size,15)
   await checkFit(1440)
   await snap('v'+v+'-dossier')
   await layer(4)
   const people=await p.locator('[data-atlas=from]').allInnerTexts()
   assert.equal(people.length,7)
   let pairs=0
   for(let i=0;i<people.length;i++){
    await pick('from',i)
    for(let j=0;j<people.length;j++){
     if(i===j)continue
     await pick('to',j)
     assert.equal(await side.locator('h2').innerText(),people[i]+' → '+people[j])
     const expected=i&&j?[]:branch.flatMap((e,d)=>e.who===people[i||j]?['trace:0:'+d]:[])
     assert.deepEqual(await side.locator('[data-go^="trace:"]').evaluateAll(els=>els.map(el=>el.dataset.go)),expected)
     pairs++
    }
   }
   await pick('from',2);await pick('to',1)
   assert.match(await side.innerText(),/Гипотеза/)
   await click('[data-atlas=swap]')
   assert.match(await side.innerText(),/Нет данных/)
   const who=people.indexOf(branch[0].who)
   await pick('from',0);await pick('to',who);await snap('v'+v+'-relation')
   await p.selectOption('#day','0')
   assert.equal(await side.locator('.atlasStep').count(),1)
   await click('[data-atlas=swap]')
   assert.ok((await side.innerText()).includes(branch[0].answer))
   await click('.atlasSide .atlasStep')
   assert.match(await p.innerText('dialog[open] h2'),/Эпизод 1$/)
   await click('dialog [data-go="close"]')
   await layer(5)
   const metrics=await p.locator('[data-atlas=metric]').evaluateAll(els=>els.map(el=>el.dataset.id))
   assert.equal(metrics.length,v>=6?5:2)
   for(const k of metrics){
     await pick('metric',k)
     const numbers=await p.locator('[data-atlas=metric].on .atlasScore b').allInnerTexts()
     assert.equal(new Set(numbers).size,3)
     assert.equal(Number(numbers[run.variant+1]),branch[0].before[k])
     assert.equal(await side.locator('.atlasStep').count(),1)
   }
   await p.selectOption('#day',String(day))
   assert.equal(await side.locator('.atlasStep').count(),day+1)
   await snap('v'+v+'-variants')
   await p.selectOption('#method','7')
   assert.equal(await side.locator('.atlasStep').last().getAttribute('data-go'),'trace:7:'+day)
   await side.locator('.atlasStep').last().click()
   await click('dialog [data-go^="cycle:"]')
   await p.waitForSelector('.point.chosen[data-id="6"]')
   assert.equal(await p.inputValue('#day'),String(day))
   assert.equal(await p.inputValue('#method'),'7')
   for(const width of [1440,960,760,390]){
    await p.setViewportSize({width,height:900})
    for(let i=0;i<6;i++){
      await layer(i)
      await checkFit(width)
      if(width===390&&i>=3)await snap('v'+v+'-mobile-'+i)
    }
   }
   console.log('PASS',record,'v'+v,references.size,'references',pairs,'pairs',metrics.length,'scales',day+1,'episodes')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})()
