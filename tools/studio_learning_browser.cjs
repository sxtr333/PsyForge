const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const {execFileSync}=require('node:child_process')
const base='http://127.0.0.1:'+(process.env.PF_PORT||8759)+'/'
const oracle=`import json,sys
from psyforge.studio.choice_model import predict
m=json.load(open('docs/studio/v7/learning-model.json'))
for s,t,a,b in json.load(sys.stdin):
 h=[[s,t,'DC'[i],'DC'[j]] for i,j in zip(a,b)]
 item=dict(S=s,T=t,history=h)
 print(*[v*100 for v in [predict(m['learned'],item),predict(m['situation'],item),sum(a)/9]])`
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  for(const width of [1440,390]){
   const p=await b.newPage({viewport:{width,height:width===390?844:1100}})
   const errors=[],observed=[],cases=[]
   p.on('pageerror',e=>errors.push(e.message))
   p.setDefaultTimeout(6000)
   await p.goto(base+'?learn=score#research')
   const panel=p.locator('#learning')
   async function verify(){
     const {args,actual,over}=await panel.evaluate(el=>{
       const moves=i=>Array.from(el.querySelectorAll('[data-move="'+i+'"]'),x=>+(x.getAttribute('aria-pressed')==='true'))
       const inputs=Array.from(el.querySelectorAll('input'),x=>+x.value)
       return {args:[...(inputs.length?inputs:[10/3,40/3]),moves(0),moves(1)],
        actual:Array.from(el.querySelectorAll('#learnResult b'),x=>parseFloat(x.textContent.replace(',','.'))),
        over:Math.max(document.documentElement.scrollWidth-innerWidth,el.scrollWidth-el.clientWidth)}
     })
     assert.ok(over<=1,'Overflow '+over);assert.equal(actual.length,3)
     cases.push(args);observed.push(actual)
   }
   for(const mode of ['score','transfer']){
    if(mode==='transfer')await p.locator('[data-learn="transfer"]').click()
    await verify()
    assert.match(await panel.innerText(),mode==='score'?/259/:/75 случаев/)
    await panel.screenshot({path:'docs/studio/v7/learning-'+mode+'-'+width+'.png'})
    for(let i=0;i<18;i++){
     await panel.locator('[data-move]').nth(i).click()
     await verify()
    }
    if(mode==='score'){
      for(const id of ['learnS','learnT']){
       const range=p.locator('#'+id)
       await range.press('Home')
       await verify()
       for(let i=0;i<10;i++){await range.press('ArrowRight');await verify()}
      }
    }
    await panel.locator('[data-reset-learn]').click()
    await verify()
    await panel.locator('.caseTotals summary').click()
    assert.match(await panel.innerText(),/При смене решения/)
    for(const id of [mode,'model']){
      const link=await panel.locator('[download="learning-'+id+'.json"]').getAttribute('href')
      assert.deepEqual(JSON.parse(decodeURIComponent(link.split(',')[1])),JSON.parse(fs.readFileSync('docs/studio/v7/learning-'+id+'.json')))
    }
   }
   const expected=execFileSync('python3',['-c',oracle],{input:JSON.stringify(cases)}).toString().trim().split('\n')
   assert.equal(expected.length,observed.length)
   for(let i=0;i<observed.length;i++)expected[i].split(' ').map(Number).forEach((v,j)=>assert.ok(Math.abs(observed[i][j]-v)<0.050001,JSON.stringify({i,j,v,actual:observed[i]})))
   await panel.locator('[data-learn="fixed"]').click()
   const fixed=JSON.parse(fs.readFileSync('docs/studio/v7/learning-fixed.json'))
   assert.match(await panel.innerText(),/98 верных/)
   await panel.screenshot({path:'docs/studio/v7/learning-fixed-'+width+'.png'})
   for(let i=0;i<4;i++)for(let j=0;j<4;j++){
     await panel.locator('select').nth(0).selectOption(String(i))
     await panel.locator('select').nth(1).selectOption(String(j))
     const values=(await panel.locator('#fixedEstimate b').allInnerTexts()).map(x=>parseFloat(x.replace(',','.')))
     const w=fixed.weights
     assert.equal(values.length,4)
     ;[w.matrix[i][j],w.pair[j],w.own[j>>1],w.base].forEach((v,k)=>assert.ok(Math.abs(values[k]-100*v)<.050001))
     assert.ok(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
   }
   const link=await panel.locator('[download="learning-fixed.json"]').getAttribute('href')
   assert.deepEqual(JSON.parse(decodeURIComponent(link.split(',')[1])),fixed)
   await panel.locator('[data-reset-learn]').click()
   await p.reload()
   await panel.locator('#fixedEstimate').waitFor()
   assert.deepEqual(await panel.locator('select').evaluateAll(ss=>ss.map(s=>s.value)),['3','3'])
   console.log(width,'16 fixed scenarios')
   assert.deepEqual(errors,[])
   console.log(width,observed.length,'scenarios checked against Python')
   await p.close()
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
