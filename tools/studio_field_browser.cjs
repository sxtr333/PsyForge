const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const base='http://127.0.0.1:'+(process.env.PF_PORT||8759)+'/'
;(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  for(const width of [1440,390,320]){
   const p=await browser.newPage({viewport:{width,height:width>400?1000:844}})
   const errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.setDefaultTimeout(6000)
   await p.goto(base+'?field=meeting#research')
   const panel=p.locator('#fieldStudies')
   await panel.waitFor()
   assert.equal(await panel.locator('[data-field]').count(),13)
   for(const id of ['meeting','bc3','voice','leaders','dpg','goods','helping','recal','diary','norbury','ballots','transfer','confidence']){
    if(id!=='meeting')await panel.locator('[data-field="'+id+'"]').click()
    assert.equal(await panel.locator('[aria-pressed=true]').getAttribute('data-field'),id)
    const report=JSON.parse(fs.readFileSync('docs/studio/v7/'+id+'.json'))
    const link=await panel.locator('[download="'+id+'.json"]').getAttribute('href')
    assert.deepEqual(JSON.parse(decodeURIComponent(link.split(',')[1])),report)
    assert.equal(await panel.locator('a[target=_blank]').count(),2)
    if(id==='transfer'){
      assert.match(await panel.innerText(),/Ошибка прогноза снизилась/)
      assert.match(await panel.innerText(),/0,024584/)
      assert.equal(await panel.locator('.fieldResult tbody tr').count(),3)
    }
    if(id==='meeting'){
      const score=panel.locator('#meetingScores')
      for(const group of ['closed','open','all']){
        await panel.locator('#meetingGroup').selectOption(group)
        const sample=group==='all'?report.overall:report.by_kind[group]
        for(const method of ['context','personal','base','full']){
          await panel.locator('#meetingMethod').selectOption(method)
          const [[tn,fp],[fn,tp]]=sample.models[method].matrix
          const caption=await score.innerText()
          assert.ok(caption.includes('Найдено '+tp+' из '+(tp+fn)))
          assert.ok(caption.includes('Пропущено '+fn+'. Ложных срабатываний — '+fp))
          assert.ok(caption.includes('Верно '+(tn+tp)+' из '+sample.n))
          for(const [i,key] of ['full','personal','context','base'].entries()){
            const v=sample.models[key]
            const values=await score.locator('tbody tr').nth(i).locator('td').allTextContents()
            assert.deepEqual(values,[v.brier.toFixed(5).replace('.',','),String(v.matrix[1][1])])
          }
          assert.ok((await panel.evaluate(el=>el.scrollWidth-el.clientWidth))<=1)
        }
      }
    }else if(id==='bc3'){
      const keys=['req','prop','cmt']
      const reportPanel=panel.locator('#letterResult')
      const actual=(await panel.locator('.caseTotals tbody td').allTextContents()).map(Number)
      assert.deepEqual(actual,keys.flatMap(k=>report.ratings[k].counts))
      for(const day of ['local','utc']){
        await panel.locator('#letterDay').selectOption(day)
        const c=report.chronology[day]
        for(const threshold of ['1','3','2']){
          await panel.locator('#letterVotes').selectOption(threshold)
          assert.ok((await reportPanel.innerText()).includes(c.eligible+' из '+c.senders))
          for(const [i,k] of keys.entries()){
            const cells=await reportPanel.locator('tbody tr').nth(i).locator('td').allTextContents()
            const s=c.scores[k][threshold]
            assert.deepEqual(cells,s?[s.base,s.personal].map(v=>v.toFixed(5).replace('.',',')):['Один исход'])
          }
          assert.ok((await panel.evaluate(el=>el.scrollWidth-el.clientWidth))<=1)
        }
      }
    }else if(['goods','dpg','leaders'].includes(id)){
      const transfer=id==='dpg', leaders=id==='leaders'
      const primary=leaders?'social':transfer?'without_qwen':'full'
      const options=panel.locator('#goodsModel')
      const ids=await options.locator('option').evaluateAll(nodes=>nodes.map(node=>node.value))
      assert.deepEqual([...ids].sort(),Object.keys(report.models).sort())
      assert.equal(await options.inputValue(),primary)
      const fixed=(n,d)=>n.toFixed(d).replace('.',',').replace('-','−')
      const controls=leaders?['without_qwen','own']:transfer?['personal','history_only']:['old','without_qwen']
      for(const [i,key] of controls.entries()){
        const line=await panel.locator('.fieldResult').nth(i).innerText()
        const c=report.comparisons[key]
        for(const n of [c.delta,...c.interval])assert.ok(line.includes(fixed(n,5)))
      }
      const findings=await panel.locator('.miniArm').first().innerText()
      const lower=report.models[primary].matrix[0]
      assert.ok(findings.includes(lower[0]+' из '+lower.reduce((a,b)=>a+b,0)))
      if(leaders){
        const group=panel.locator('#goodsGroup')
        for(const [key,segment] of Object.entries(report.segments)){
          await group.selectOption(key)
          for(const [index,method] of ids.entries()){
            await options.selectOption(method)
            const model=segment.models[method]
            const row=await panel.locator('#goodsScores tbody tr').nth(index).locator('td').allTextContents()
            assert.equal(row[0],fixed(model.brier,5))
            assert.equal(row[1].replace(/\s/g,''),fixed(model.accuracy*100,1)+'%')
            assert.deepEqual((await panel.locator('#goodsMatrix td').allTextContents()).map(Number),model.matrix.flat())
          }
        }
        await group.selectOption('')
        await options.selectOption(primary)
      }else if(transfer){
        for(const x of [report.estimated[0],report.observed[0],report.models.personal.accuracy,report.models.history_only.accuracy]){
          assert.ok(findings.includes(fixed(100*x,1)+' %'))
        }
      }else{
        assert.ok(findings.includes(fixed(report.segments.interior.models.full.brier,5)))
      }
      for(const [i,key] of ids.entries()){
        await options.selectOption(key)
        const model=report.models[key]
        const scores=await panel.locator('#goodsScores tbody tr').nth(i).locator('td').allTextContents()
        assert.equal(scores[0],fixed(model.brier,5))
        assert.equal(scores[1].replace(/\s/g,''),fixed(100*model.accuracy,1)+'%')
        const matrix=panel.locator('#goodsMatrix')
        assert.deepEqual((await matrix.locator('td').allTextContents()).map(Number),model.matrix.flat())
        const diagonal=model.matrix.map((row,j)=>row[j])
        assert.deepEqual((await matrix.locator('td b').allTextContents()).map(Number),diagonal)
        assert.ok((await matrix.innerText()).includes('Верно '+diagonal.reduce((a,b)=>a+b,0)+' из '+report.n))
      }
      await options.selectOption(primary)
      assert.equal(await panel.locator('.caseTotals tbody tr').count(),leaders?6:transfer?3:8)
    }else if(id==='confidence'){
      const expected=JSON.parse(require('node:child_process').execFileSync('python3',['-c',
        "import json;from tools.studio_confidence import predict;m=json.load(open('docs/studio/v7/confidence.json'))['weights'];print(json.dumps([predict(m,dict(own=3.5,accuracy=.75,order=2,peer=i/10,peer_accuracy=.75))['full'] for i in range(10,61)]))"
      ]).toString())
      const values=await panel.locator('#peerConfidence').evaluate(el=>Array.from({length:51},(_,i)=>{
        el.value=1+i/10
        el.dispatchEvent(new Event('input',{bubbles:true}))
        return parseFloat(document.getElementById('peerForecast').textContent.replace(',','.'))
      }))
      values.forEach((v,i)=>assert.ok(Math.abs(v-expected[i])<.005001))
      assert.match(await panel.innerText(),/16,3 %/)
    }else{
      const cells=await panel.locator('.miniArm').last().locator('tbody').first().locator('tr').first().locator('td').allTextContents()
      const [[tn,fp],[fn,tp]]=report.confusion?.learned??report.confusion?.full??report.models.joint.matrix
      assert.equal(+cells[1],tn+tp)
      assert.equal(+cells[2],fn)
    }
    if(id==='voice'){
      const expected=JSON.parse(require('node:child_process').execFileSync('python3',['-c',
        "import json;from tools.studio_voice import adjust,offset;print(json.dumps([100*adjust(.5,offset([i/100]*6,[1]*4+[0]*2)) for i in range(5,96)]))"
      ]).toString())
      const actual=await panel.locator('#pastSupport').evaluate(el=>{
        function move(n){
          el.value=n
          el.dispatchEvent(new Event('input',{bubbles:true}))
          return parseFloat(document.querySelector('#voiceForecast').textContent.replace(',','.'))
        }
        const results=Array.from({length:91},(_,i)=>move(i+5))
        move(50)
        return results
      })
      actual.forEach((v,i)=>assert.ok(Math.abs(v-expected[i])<.05001))
      assert.match(await panel.innerText(),/Преимущество не подтверждено/)
      assert.match(await panel.innerText(),/0,16863/)
      assert.equal(await panel.locator('.miniArm').last().locator('tbody').first().locator('tr').count(),8)
    }
    if(id==='ballots'){
      assert.match(await panel.innerText(),/223 из 346/)
      assert.match(await panel.innerText(),/0,000251/)
    }
    if(id==='recal'){
      const slider=panel.locator('#rawQwen')
      const expected=JSON.parse(require('node:child_process').execFileSync('python3',['-c',
        "import json;from tools.studio_helping import predict;m=json.load(open('docs/studio/v7/recal.json'))['weights']['learned'];print(json.dumps([100*predict(m,dict(qwen=i/100)) for i in range(101)]))"
      ]).toString())
      const calculated=await slider.evaluate(el=>Array.from({length:101},(_,i)=>{
        el.value=i
        el.dispatchEvent(new Event('input',{bubbles:true}))
        return parseFloat(document.getElementById('newPercent').textContent.replace(',','.'))
      }))
      calculated.forEach((v,i)=>assert.ok(Math.abs(v-expected[i])<=.050001))
      await slider.press('Home')
      assert.equal(await panel.locator('#rawPercent').innerText(),'0 %')
      await slider.press('End')
      assert.equal(await panel.locator('#rawPercent').innerText(),'100 %')
      await slider.evaluate(el=>{el.value=50;el.dispatchEvent(new Event('input',{bubbles:true}))})
    }
    await panel.locator('.caseTotals summary').click()
    const over=await panel.evaluate(el=>Math.max(el.scrollWidth-el.clientWidth,...Array.from(el.querySelectorAll('.miniArm,.caseTotals'),v=>v.scrollWidth-v.clientWidth)))
    assert.ok(over<=1,id+' overflow '+over+' at '+width)
    if(width!==320)await panel.screenshot({path:'docs/studio/v7/field-'+id+'-'+width+'.png'})
   }
   assert.deepEqual(errors,[])
   await p.close()
   console.log(width,'passed')
  }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
