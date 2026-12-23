// Chromium verification against the immutable GET records. No trial is created.
const assert=require('node:assert/strict')
const fs=require('node:fs/promises')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/'
const cases=[
  ['d83dc5e501784de5819d2d71ee14737f',74010,10],
  ['7248c29947b44d1386179b0bfdf42657',73010,10],
  ['87b888312b804fe5a5d99e178610af4d',73101,1]
]
const mean=values=>values.reduce((sum,n)=>sum+n,0)/values.length

// Reconstruct comparison times directly from the experiment calendar.
function expected(run,metric){
  const {baseline,cadence,followup}=run.plan
  const indices=[baseline-1]
  for(let d=baseline;d<run.count-followup;d+=cadence)indices.push(d)
  if(followup)indices.push(run.count-1)
  const points=indices.map((d,i)=>{
    const entries=run.branches.map(b=>b.episodes[Math.max(d,0)])
    const values=entries.map(e=>(d<0?e.before:e.after)[metric])
    const label=!i?(baseline?'До':'Старт'):followup&&d===run.count-1?'После':'№'+i
    assert.ok(entries.every(e=>e.event===entries[0].event&&e.date===entries[0].date))
    if(label.startsWith('№'))assert.ok(entries.slice(0,7).every(e=>e.frames.length))
    assert.equal(entries[7].frames.length,0)
    return {episode:d<0?null:d+1,label,day:d<0?null:entries[0].date,control:values.pop(),values}
  })
  return {seed:run.seed,record:run.id,points}
}
async function verify(p,runs,mode,metric='stress'){
  const source=runs[0]
  const waiting=p.waitForEvent('download')
  await p.click('#curveBody a[download]')
  const download=await waiting
  assert.equal(download.suggestedFilename(),'psyforge-'+mode+'-'+metric+'.json')
  const data=JSON.parse(await fs.readFile(await download.path(),'utf8'))
  await download.delete()
  assert.equal(data.mode,mode)
  assert.equal(data.study,source.study)
  assert.equal(data.engine,source.version)
  assert.equal(data.model,source.model||null)
  assert.equal(data.metric,metric)
  assert.deepEqual([...data.names,data.control],source.branches.map(b=>b.name))
  const records=runs.map(run=>expected(run,metric))
  assert.deepEqual(data.records,records)
  const points=records[0].points.map(({label,episode},j)=>{
    const slice=records.map(r=>r.points[j])
    const base=mean(slice.map(s=>s.control))
    const arms=data.names.map((_,i)=>{
      const values=slice.map(s=>s.values[i]),delta=values.map((v,k)=>v-slice[k].control)
      return {mean:mean(values),delta:mean(delta),min:Math.min(...delta),max:Math.max(...delta),
        lower:delta.filter(x=>x<0).length,equal:delta.filter(x=>x===0).length,higher:delta.filter(x=>x>0).length}
    })
    return {label,episode,base,arms}
  })
  assert.deepEqual(data.points,points)
  const cards=p.locator('#curveBody .miniArm')
  assert.deepEqual(await cards.locator('h3').allTextContents(),data.names)
  const plots=await cards.evaluateAll(els=>els.map(card=>Array.from(card.querySelectorAll('polyline'),line=>
    Array.from(line.points,pt=>(86-pt.y)/.8))))
  for(const [i,lines] of plots.entries()){
    assert.equal(lines.length,2)
    assert.equal(lines[0].length,points.length)
    for(const [j,point] of points.entries()){
      assert.ok(Math.abs(lines[0][j]-point.arms[i].mean)<.0001)
      assert.ok(Math.abs(lines[1][j]-point.base)<.0001)
    }
  }
  assert.equal(await cards.locator('.curvePoint button').count(),mode==='record'?7*points.filter(pt=>pt.episode).length:0)
  assert.ok(await p.locator('.allVisits').evaluate(box=>box.scrollWidth<=box.clientWidth))
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth===innerWidth),true)
  return points
}
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM})
 try{
  const p=await b.newPage()
  const errors=[]
  p.setDefaultTimeout(12000)
  p.on('pageerror',e=>errors.push(e.message))
  await p.route('**/*',route=>{
    const r=route.request()
    if(r.method()==='GET'&&r.url().startsWith(base))return route.continue()
    errors.push(r.method()+' '+r.url().slice(0,60))
    return route.abort()
  })
  const load=async path=>{
    const res=await p.request.get(base+path)
    assert.equal(res.status(),200)
    return res.json()
  }
  for(const [id,first,repeats] of cases){
    const path='study/'+id+'/validation/'
    const runs=[]
    for(let i=0;i<repeats;i++){
      const run=await load(path+(first+i))
      assert.equal(run.seed,first+i)
      assert.equal(run.partition,'validation')
      runs.push(run)
    }
    for(const width of [1440,390]){
      await p.setViewportSize({width,height:width===390?844:980})
      await p.goto(base+'?record='+path+first+'&episode=1&axis=visits#analytics')
      await p.click('.allVisits>summary')
      const points=await verify(p,[runs[0]],'record')
      const picked=points.find(pt=>pt.label==='№2')
      const card=p.locator('.miniArm').nth(4)
      await card.locator('summary').click()
      await card.locator('[data-go="curvePoint:4:'+(picked.episode-1)+'"]').click()
      assert.equal(await p.inputValue('#method'),'4')
      assert.equal(await p.inputValue('#day'),String(picked.episode-1))
      assert.equal(await p.inputValue('#visitPoint'),String(picked.episode-1))
      assert.equal(new URL(p.url()).searchParams.get('episode'),String(picked.episode))
      await p.click('.allVisits>summary')
      if(first===73010){
        await p.route(base+path+(first+5),route=>route.fulfill({status:503,json:{error:'test'}}),{times:1})
        await p.click('[data-go=allCurves]')
        await p.locator('#curveMessage').filter({hasText:'Повторите загрузку'}).waitFor()
        assert.ok(await p.isEnabled('[data-go=allCurves]'))
        await verify(p,[runs[0]],'record')
      }
      await p.click('[data-go=allCurves]')
      await p.waitForSelector('[data-go=oneCurve]')
      assert.match(await p.innerText('#curveMessage'),new RegExp(first+'–'+(first+repeats-1)))
      await verify(p,runs,'series')
      if(first===74010)await p.locator('.allVisits').screenshot({path:'/tmp/curves-'+width+'.png'})
      await p.click('[data-go=oneCurve]')
      await verify(p,[runs[0]],'record')
      await p.selectOption('#metric','pause')
      await p.reload()
      await p.waitForSelector('#curveBody')
      assert.equal(await p.inputValue('#metric'),'pause')
      await p.click('[data-go=allCurves]')
      await p.waitForSelector('[data-go=oneCurve]')
      await verify(p,runs,'series','pause')
      console.log('PASS',width,first,'validation',repeats,'starts, 7 arms and control, point links, JSON, stress + pause',first===73010?'503 retry':'')
    }
  }
  assert.deepEqual(errors,[])
 }finally{await b.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
