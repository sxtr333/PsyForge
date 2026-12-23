// Read-only check of the fixed experiment and links to the original observation.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8738)+'/'
async function main(){
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM,
    args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']})
  try{
    const p=await browser.newPage()
    p.setDefaultTimeout(11000)
    const errors=[]
    p.on('pageerror',err=>errors.push(err.message))
    const json=async path=>{
      const response=await p.request.get(base+path)
      assert.ok(response.ok(),path)
      return response.json()
    }
    const report=await json('empathy-summary.json')
    const {id,part,seed,episode,frame}=report.example
    const study='study/'+id+'/'+part+'/'+seed
    const original=(await json(study)).branches[0].episodes[episode-1].frames[frame-1]
    for(const width of [1440,390]){
      await p.setViewportSize({width,height:width===390?844:1000})
      await p.goto(base+'?study='+id+'#research')
      const toggle=p.locator('[data-go=perception]')
      const block=p.locator('#perceptionResults')
      await toggle.waitFor()
      await p.route('**/empathy-summary.json',route=>route.abort(),{times:1})
      await toggle.click()
      await p.waitForFunction(()=>!document.querySelector('[data-go=perception]').disabled)
      assert.ok((await block.innerText()).length)
      assert.equal(await block.locator('details').count(),0)
      await toggle.click()
      await block.locator('.openObservation').waitFor()
      assert.equal(await toggle.getAttribute('aria-expanded'),'true')
      assert.ok((await block.innerText()).includes(report.key))
      const {blind}=report.experiments
      assert.deepEqual((await block.locator('.mindGrid').first().locator('b').allTextContents()).map(Number),
        [blind.correct,blind.wrong,blind.abstain])
      await toggle.click()
      assert.ok(await block.isHidden())
      await toggle.click()
      const details=block.locator('details')
      assert.equal(await details.count(),4)
      assert.match(await block.innerText(),/Чувствительность оценить нельзя/)
      assert.match(await block.innerText(),/Пропущены все фактические отходы/)
      assert.ok((await block.locator('#forcedChoice').innerText()).includes(report.forced.correct+' из '+report.forced.n))
      for(const d of await details.all())await d.locator('summary').click()
      for(const [i,r] of report.positions.entries()){
        const cells=block.locator('#positionCheck tbody tr').nth(i).locator('td')
        assert.equal(await cells.first().innerText(),r.spatial.correct+' из '+r.spatial.n)
      }
      for(const [index,set] of [report.current,report.archived].entries()){
        const table=details.nth(index+2)
        assert.equal(await table.locator('tbody tr').count(),7)
        assert.equal(await table.locator('tbody td').first().innerText(),
          set.all.brier.toLocaleString('ru-RU',{minimumFractionDigits:4,maximumFractionDigits:4}))
      }
      assert.ok(await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
      if(process.env.PF_OUT)await p.locator('#perception').screenshot({path:process.env.PF_OUT+'/perception-'+width+'.png'})
      for(const a of await block.locator('a[download]').all()){
        const path=(await a.getAttribute('href')).slice(1)
        const data=await json(path)
        if(path==='empathy-roles.json')assert.deepEqual(data.summary,report.experiments)
        if(path==='empathy-new.json')assert.deepEqual(data.summary,report.current)
        if(path==='empathy-archive.json')assert.deepEqual(data.summary,report.archived)
      }
      await block.locator('.openObservation').click()
      await p.locator('aside .empathy').waitFor()
      assert.equal(await p.locator('#seek').inputValue(),String(frame-1))
      assert.ok((await p.locator('aside .empathy').innerText()).includes(original.empathy.alias))
      console.log('PASS perception',width,study,episode,frame)
    }
    assert.deepEqual(errors,[])
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
