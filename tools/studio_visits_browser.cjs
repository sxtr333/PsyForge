// Read-only Chromium QA of the visit axis, plan shortcuts and saved URLs.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
const course='study/d83dc5e501784de5819d2d71ee14737f/validation/74010'
const short='study/87b888312b804fe5a5d99e178610af4d/validation/73101'
const url=(record,episode)=>base+'?record='+record+'&branch=2&episode='+episode+'&axis=visits#analytics'
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const p=await b.newPage()
  const errors=[]
  p.setDefaultTimeout(7500)
  p.on('pageerror',e=>errors.push(e.message))
  p.on('request',r=>{if(r.method()!=='GET')errors.push(r.method())})
  const run=await (await p.request.get(base+course)).json()
  async function check(method,key){
    const events=run.branches[method].episodes
    const indices=events.flatMap((e,i)=>e.frames.length?[i]:[])
    indices.unshift(indices[0]-1)
    indices.push(events.length-1)
    const points=await p.locator('.visitPlot .sample').evaluateAll(nodes=>nodes.map(el=>({
      jump:el.dataset.go,
      values:[...el.querySelectorAll('circle')].map(c=>+c.getAttribute('cy'))
    })))
    assert.equal(points.length,14)
    const summary=await p.locator('.visitMilestones>*').evaluateAll(nodes=>nodes.map(el=>
      [...el.querySelectorAll('b,.controlKey')].map(n=>Number(n.textContent))))
    assert.deepEqual(summary,[indices[0],indices.at(-2),indices.at(-1)].map(i=>
      [method,7].map(m=>run.branches[m].episodes[i].after[key])))
    for(const [i,index] of indices.entries()){
      assert.equal(points[i].jump,'jump:'+index)
      for(const [series,branch] of [method,7].entries()){
        const v=run.branches[branch].episodes[index].after[key]
        assert.ok(Math.abs((192-points[i].values[series])/1.8-v)<1e-5)
      }
    }
  }
  for(const width of [1440,390]){
   await p.setViewportSize({width,height:width===390?844:980})
   await p.goto(url(course,60))
   await p.waitForSelector('#visitPoint')
   assert.equal(await p.inputValue('#visitPoint'),'59')
   assert.equal(await p.isVisible('#visitScrollHint'),width===390)
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   if(process.env.PF_OUT)await p.locator('.chart').screenshot({path:process.env.PF_OUT+'/visits-'+width+'.png'})
   for(let method=0;method<7;method++){
     await p.selectOption('#method',String(method))
     await check(method,'stress')
   }
   await p.selectOption('#method','2')
   await p.selectOption('#metric','pause')
   await check(2,'pause')
   await p.selectOption('#metric','stress')
   await p.click('.visitMilestones [data-go="jump:43"]')
   assert.equal(await p.inputValue('#day'),'43')
   await p.locator('.visitPlot [data-go="jump:13"]').click()
   assert.equal(await p.inputValue('#day'),'13')
   assert.equal(await p.inputValue('#visitPoint'),'13')
   await p.reload()
   await p.waitForSelector('#visitPoint')
   assert.equal(await p.inputValue('#visitPoint'),'13')
   await p.click('.chart [data-go="open:2:13"]')
   await p.waitForSelector('#viewer')
   assert.equal(await p.inputValue('#day'),'13')
   await p.click('.origin [data-go="axis:visits"]')
   await p.selectOption('#visitPoint','10')
   assert.equal(await p.inputValue('#day'),'10')
   await p.click('[data-go="axis:episodes"]')
   assert.equal(await p.locator('.chart circle').count(),60)
   assert.equal(await p.inputValue('#scrub'),'10')
   await p.click('[data-go="axis:visits"]')
   await p.selectOption('#day','11')
   assert.equal(await p.locator('.sample.current').count(),0)
   await p.selectOption('#method','7')
   assert.equal(await p.locator('#visitPoint').count(),0)
   await p.goto(url('20261215-105035-cf519a9e',1))
   await p.waitForSelector('#visitPoint')
   assert.deepEqual(await p.locator('.sample text').allTextContents(),['Старт','№1'])
   assert.equal(await p.locator('.visitMilestones>*').count(),2)
   assert.match(await p.innerText('.chart'),/Наблюдения после курса нет/)
   await p.goto(url('study/9cbd4029042c4efba4cfcb67cd9a939b/validation/12050',89))
   await p.waitForSelector('#visitPoint')
   assert.equal(await p.locator('.sample text').count(),29)
   assert.equal(await p.inputValue('#visitPoint'),'88')
   assert.equal(await p.locator('.current text').textContent(),'№27')
   await p.goto(url(short,1))
   await p.waitForSelector('#visitPoint')
   assert.deepEqual(await p.locator('.sample text').allTextContents(),['Старт','№1','№2','После'])
   assert.equal(await p.locator('.sample[data-go]').count(),3)
   assert.equal(await p.locator('.visitHint').count(),1)
   await p.click('#new')
   for(const [number,total] of [[8,20],[30,70],[2,6]]){
     await p.click('#create [data-go="length:'+number+'"]')
     assert.equal(+await p.inputValue('#create [name=count]'),total)
     assert.equal(await p.getAttribute('#create [data-go="length:'+number+'"]','aria-pressed'),'true')
     assert.match(await p.innerText('#create .forecast'),new RegExp('терапией · '+number+'\\.'))
     assert.ok(await p.evaluate(()=>document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth))
   }
   await p.click('dialog [data-go=close]')
   await p.click('[data-go="page:5"]')
   await p.click('#series [data-go="length:30"]')
   assert.equal(+await p.inputValue('#series [name=count]'),70)
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   console.log('PASS',width,'7 methods, control, 12 and 2 visits, jump, URL, 2/8/30 presets')
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
