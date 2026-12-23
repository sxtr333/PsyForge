// Read-only Chromium QA. PF_RECORD may be a local run id or a study/.../partition/seed.
// Optional PF_LEGACY_RECORD checks the visibility notice for v6/7 AI movements.
const assert=require('node:assert/strict')
const {chromium}=require('playwright')
const base='http://127.0.0.1:'+Number(process.env.PF_PORT||8738)+'/'
const n=x=>Number(x).toLocaleString('ru-RU',{maximumFractionDigits:2})
const signed=x=>Number(x).toLocaleString('ru-RU',{maximumFractionDigits:2,signDisplay:'exceptZero'})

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
    const seek=i=>p.locator('#seek').evaluate((el,i)=>{
      el.value=String(i)
      el.dispatchEvent(new Event('change',{bubbles:true}))
    },i)
    const record=async(id,legacy=false)=>{
      const run=await json(id.startsWith('study/')?id:'run/'+id)
      assert.ok(legacy?run.version<8:run.version>=8,'version '+run.version)
      const found=f=>legacy?f.draw&&f.wave&&f.figures&&!f.empathy:f.empathy
      for(const [branch,b] of run.branches.entries()){
        for(const [day,e] of b.episodes.entries()){
          const i=e.frames.findIndex(found)
          if(i<0)continue
          const url=new URL(base)
          url.search=new URLSearchParams({record:id,branch,episode:day+1,frame:i+1})
          await p.goto(url.href)
          await p.waitForSelector('canvas')
          return {e,i}
        }
      }
      throw Error('Нет подходящей записи движения в '+id)
    }
    const panel=p.locator('aside .empathy')
    async function verify(f){
      const x=f.empathy
      assert.equal(await panel.count(),1)
      assert.match(await panel.innerText(),/Роль скрыта/)
      assert.ok((await panel.innerText()).includes(x.alias+' · раунд '+f.wave))
      for(const key of ['contact','tension']){
        assert.equal(await panel.locator('[data-score='+key+']').textContent(),n(x.before[key])+' → '+n(x.state[key]))
      }
      await panel.locator('summary').click()
      for(const key of ['distance','gaze','motion','inertia']){
        assert.equal(await panel.locator('[data-term='+key+']').textContent(),signed(x.contributions[key]))
      }
      assert.equal(await panel.locator('[data-probability]').textContent(),n(x.hypothesis.probability*100)+' %')
      const detail=await panel.innerText()
      assert.ok(detail.includes(x.hypothesis.alias+' отойдёт от фигуры'))
      assert.ok(detail.includes('Расстояние · '+n(x.signals.distance)))
      assert.ok(detail.includes('Встречный взгляд · '+(x.signals.gaze?'да':'нет')))
      assert.ok(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth&&document.body.scrollWidth<=innerWidth))
    }
    const id=process.env.PF_RECORD||(await json('data')).files[0]
    for(const width of [1440,390]){
      await p.setViewportSize({width,height:width===390?844:1000})
      const {e,i}=await record(id)
      const actor=name=>p.locator('[data-go="actor:'+name+'"]').click()
      await verify(e.frames[i])
      if(process.env.PF_OUT)await panel.screenshot({path:process.env.PF_OUT+'/empathy-'+width+'.png'})
      // An unplayed role has no visible state before its first draw.
      const other=e.frames.slice(i+1).find(f=>f.empathy&&f.role!==e.frames[i].role)
      assert.ok(other)
      await actor(other.role)
      assert.equal(await panel.count(),0)
      for(const [j,f] of e.frames.entries()){
        if(!f.empathy||j===i)continue
        await seek(j)
        await verify(f)
      }
      const j=e.frames.indexOf(other)
      await seek(j)
      await actor(e.frames[i].role)
      await verify(e.frames[i])
      await actor('Клиент')
      assert.equal(await panel.count(),0)
      await actor('Ведущая')
      assert.equal(await panel.count(),0)
      await seek(i-1)
      assert.equal(await panel.count(),0)
      await seek(e.frames.length)
      assert.equal(await panel.count(),0)
      console.log('PASS',id,width,e.frames.filter(f=>f.empathy).length,'movements')
    }
    if(process.env.PF_LEGACY_RECORD){
      await record(process.env.PF_LEGACY_RECORD,true)
      assert.equal(await panel.count(),0)
      assert.match(await p.innerText('#roleVisibility'),/видели названия образов/)
      console.log('PASS legacy visibility')
    }
    assert.deepEqual(errors,[])
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
