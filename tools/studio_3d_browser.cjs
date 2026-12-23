// Read-only inspection of actual Three.js draws in Chromium. No calls to /new or /live.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const base = 'http://127.0.0.1:'+Number(process.env.PF_PORT || 8738)+'/'
const trial = 'study/ad50528c03e048f5ae3fbd5a823597da/training/8700'
const walk = '20261215-105035-cf519a9e'
const near = (x,y) => assert.ok(Math.abs(x-y)<1e-5, x+' differs from '+y)

async function audit(){
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM,
    args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']})
  try {
    const p = await browser.newPage({viewport:{width:1440,height:1000}})
    p.setDefaultTimeout(10000)
    const errors=[]
    p.on('pageerror', e=>errors.push(e.message))
    const click = selector => p.locator(selector).click()
    const command = title => click('[title="'+title+'"]')
    const snap = async name => {
      if(process.env.PF_OUT) await p.locator('#viewer').screenshot({path:process.env.PF_OUT+'/'+name+'.png'})
    }
    const seek = i => p.locator('#seek').evaluate((slider,i)=>{
      slider.value=String(i)
      slider.dispatchEvent(new Event('change',{bubbles:true}))
    },i)
    async function watch(){
      await p.waitForSelector('canvas')
      assert.match(await p.innerText('.stage .tag:not(.direction)'),/^3D/)
      // Hook the render callback of the existing Three.js module in this disposable tab.
      // No source or saved positions are modified.
      await p.evaluate(async()=>{
        const T=await import('/three.js')
        const before=T.Mesh.prototype.onBeforeRender
        T.Mesh.prototype.onBeforeRender=function(renderer,scene,camera,...args){
          if (scene.isScene && camera.isOrthographicCamera) {
            window.drawn = {renderer,scene,camera}
          }
          return before.call(this,renderer,scene,camera,...args)
        }
      })
      await command('Исходный ракурс')
      await p.waitForFunction(()=>window.drawn?.renderer.isWebGLRenderer)
    }
    const get = async () => p.evaluate(()=>{
      const {renderer,scene,camera} = window.drawn
      const bodies = scene.children.filter(g=>g.isGroup && g.visible)
      const marker=scene.getObjectByName('Метка'), gaze=scene.getObjectByName('Направление взгляда')
      return {
        gl:!renderer.getContext().isContextLost() && renderer.info.render.triangles>100,
        angle:camera.position.x, half:camera.top,
        bodies:Object.fromEntries(bodies.map(g=>[g.name,[g.position.x,g.position.z,g.children[0].rotation.y]])),
        token:marker.visible?[marker.position.x,marker.position.z]:null, gaze:gaze.visible,
        quote:document.querySelector('.quote').innerText,
        speaking:document.querySelector('.label.speaking')?.firstChild.nextSibling.textContent.trim(),
        selected:document.querySelector('.label.selected')?.firstChild.nextSibling.textContent.trim(),
        focus:document.querySelector('.direction')?.textContent,
        detail:document.querySelector('aside .detail').innerText,
        frame:Number(document.querySelector('#seek').value)
      }
    })
    async function labels(){
      const labels=await p.locator('.stage .label').evaluateAll(items=>items.map(a=>{
        const rect=a.getBoundingClientRect()
        const box=a.parentElement.getBoundingClientRect()
        const hit=document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2)
        return {name:a.textContent,inside:rect.x>=box.x && rect.right<=box.right && rect.y>=box.y && rect.bottom<=box.bottom,
          reachable:hit?.closest('.label')===a}
      }))
      assert.ok(labels.every(a=>a.inside&&a.reachable),JSON.stringify(labels))
    }
    const geometry = (draw,frame) => {
      assert.ok(draw.gl)
      assert.equal(draw.speaking,frame.role)
      assert.ok(draw.quote.includes(frame.line))
      const names=Object.keys(frame.figures)
      assert.deepEqual(Object.keys(draw.bodies).sort(),[...names,'Клиент','Ведущая'].sort())
      for(const [name,q] of Object.entries(frame.figures)){
        const [x,z,rot]=draw.bodies[name], target=frame.figures[q.look]
        near(x,(q.x-1)*2.36); near(z,(q.z-1)*2.36)
        if(target) near(rot,Math.atan2(target.x-q.x,target.z-q.z))
      }
      if(frame.markerPos){
        near(draw.token[0],(frame.markerPos.x-1)*2.36)
        near(draw.token[1],(frame.markerPos.z-1)*2.36)
      }
    }
    const data=await (await p.request.get(base+trial)).json()
    const e=data.branches[0].episodes[1]
    await p.goto(base+'?record='+trial+'&episode=2&frame=7')
    await watch()
    const renderer=await p.evaluate(()=>{
      const gl=window.drawn.renderer.getContext()
      return gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)
    })
    assert.match(renderer,/SwiftShader/)
    console.log(browser.version(),renderer)
    const initial=await get()
    geometry(initial,e.frames[6])
    assert.equal(initial.selected,e.frames[6].role)
    await labels()
    const stage = await p.locator('.stage').boundingBox()
    const start=stage.x+50,y=stage.y+stage.height-70
    await p.mouse.move(start,y)
    await p.mouse.down()
    await p.mouse.move(start+155,y,{steps:4})
    await p.mouse.up()
    assert.ok(Math.abs((await get()).angle)>10)
    await command('Приблизить')
    assert.ok((await get()).half<initial.half)
    await command('Отдалить')
    near((await get()).half,initial.half)
    await command('Исходный ракурс')
    near((await get()).angle,0)
    await seek(5)
    geometry(await get(),e.frames[5])
    const old=(await get()).bodies['Страх'][2]
    await command('Вперёд')
    assert.notEqual((await get()).bodies['Страх'][2],old)
    await command('Вперёд')
    const moved=await get()
    geometry(moved,e.frames[7])
    assert.notDeepEqual(initial.token,moved.token)
    await command('Вперёд')
    const blocked=await get()
    geometry(blocked,e.frames[8])
    assert.deepEqual(blocked.token,moved.token)
    assert.match(blocked.detail,/Метка уже перемещена/)
    assert.match(blocked.detail,/Сдвинуть метку → Стоять/)
    await snap('blocked')
    for(const name of Object.keys(blocked.bodies)){
      await click('[data-go="actor:'+name+'"]')
      const a=await get()
      assert.equal(a.selected,name)
      assert.equal(a.speaking,blocked.speaking)
      assert.ok(a.gaze)
      if(name==='Клиент') assert.ok(a.focus.endsWith(e.session.cast[0]))
      const f=e.frames[8]
      const mood=f.state[name]?.feel || f.emotions[name] || ''
      assert.equal(await p.locator('.label.selected small').textContent(),mood)
      if(f.state[name]){
        assert.ok(a.focus.includes(f.figures[name].look))
        assert.ok(a.detail.includes(f.state[name].memory.join(' → ')))
      }
    }
    await p.locator('.label.speaking').click()
    assert.equal((await get()).selected,blocked.speaking)
    await command('На весь экран')
    await p.waitForFunction(()=>document.fullscreenElement?.id==='viewer')
    await command('Назад')
    geometry(await get(),e.frames[7])
    await command('Вперёд')
    assert.deepEqual((await get()).token,blocked.token)
    await command('На весь экран')
    await p.waitForFunction(()=>!document.fullscreenElement)
    await p.reload()
    await watch()
    assert.equal((await get()).frame,8)
    geometry(await get(),e.frames[8])
    for(const speed of ['0.5','1','2','4']){
      await p.selectOption('#speed',speed)
      assert.equal(await p.inputValue('#speed'),speed)
      const target=5000/Number(speed)
      await p.evaluate(()=>{window.t0=performance.now()})
      await command('Воспроизвести')
      await p.waitForFunction(()=>Number(document.querySelector('#seek').value)>8,null,{timeout:target+4000})
      const dt=await p.evaluate(()=>performance.now()-window.t0)
      await command('Пауза')
      assert.ok(dt>=target-50 && dt<target+1800,'unexpected playback duration '+dt)
      console.log('speed',speed,'elapsed ms',Math.round(dt))
      await seek(8)
    }
    await command('Воспроизвести')
    await p.waitForFunction(()=>Number(document.querySelector('#seek').value)>8)
    await command('Пауза')
    const paused=await get()
    await p.waitForTimeout(1400)
    assert.equal((await get()).frame,paused.frame)
    await p.selectOption('#day','2')
    await seek(9)
    const edge=await get()
    geometry(edge,data.branches[0].episodes[2].frames[9])
    assert.match(edge.detail,/Недостаточно места/)
    assert.match(edge.detail,/Отойти → Стоять/)
    await p.setViewportSize({width:390,height:844})
    await p.waitForTimeout(350)
    await snap('phone')
    await labels()
    for (const width of [390,1440]){
      await p.setViewportSize({width,height:900})
      await p.waitForTimeout(140)
      const box = await p.locator('.stage').boundingBox()
      const x = box.x+20, y = box.y+box.height-45
      await p.mouse.move(x,y)
      await p.mouse.down()
      for (let i=1;i<=8;i++){
        await p.mouse.move(x+350*i/8,y)
        await labels()
      }
      await p.mouse.up()
      await command('Исходный ракурс')
    }
    await p.setViewportSize({width:1440,height:1000})
    await p.selectOption('#day','1')
    await seek(8)
    await click('.phases button:last-child')
    const life=await get()
    assert.equal(life.frame,e.frames.length)
    assert.deepEqual(Object.keys(life.bodies).sort(),[e.who,'Клиент'].sort())
    assert.equal(life.token,null)
    assert.ok(life.quote.includes(e.exchange[0].line))
    assert.ok(life.focus.includes(e.who))
    await command('Вперёд')
    const contact=await get()
    assert.equal(contact.speaking,e.who)
    assert.ok(contact.quote.includes(e.exchange[1].line))
    assert.equal(await p.locator('.label.speaking small').textContent(),e.exchange[1].feeling)
    await snap('contact')
    await p.reload()
    await watch()
    assert.deepEqual((await get()).bodies,contact.bodies)
    assert.equal((await get()).frame,contact.frame)
    await command('Назад')
    await command('Воспроизвести')
    await p.waitForFunction(i=>Number(document.querySelector('#seek').value)===i,contact.frame)
    if(await p.locator('[title="Пауза"]').count())await command('Пауза')
    assert.ok((await get()).quote.includes(e.exchange[1].line))
    await seek(6)
    geometry(await get(),e.frames[6])
    await snap('view')
    const archive=await (await p.request.get(base+'run/'+walk)).json()
    await p.goto(base+'?record='+walk+'&episode=1&frame=6')
    await watch()
    const frames=archive.branches[0].episodes[0].frames
    geometry(await get(),frames[5])
    await seek(4)
    const previous=await get()
    await seek(5)
    assert.notDeepEqual((await get()).bodies[frames[5].role].slice(0,2),previous.bodies[frames[5].role].slice(0,2))
    assert.deepEqual(errors,[])
    console.log('PASS WebGL · rotation zoom reset fullscreen · 5 roles · focus and speech · movement gaze marker conflicts · seek phases speeds pause reload · 2-person life · 390px')
  }finally{await browser.close()}
}
audit().catch(error=>{console.error(error);process.exitCode=1})
