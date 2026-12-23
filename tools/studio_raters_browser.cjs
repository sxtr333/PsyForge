// End-to-end synthetic check. Never load a custodian's actual files.
const {chromium}=require('playwright')
const {execFileSync}=require('node:child_process')
const fs=require('node:fs/promises')
const os=require('node:os')
const path=require('node:path')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const python=(...args)=>execFileSync('python3',args,{encoding:'utf8'}).trim()
;(async()=>{
 const root=await fs.mkdtemp(path.join(os.tmpdir(),'pf-raters-'))
 python('-c','from tests.test_studio_raters import demo,Path;import sys;demo(Path(sys.argv[1]),"panel")',root)
 const run=(stage,...args)=>python('-m','tools.studio_raters',stage,root,...args)
 const key=run('prepare','--raters','a','b','c')
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM})
 const errors=[]
 async function annotate(role,width,n){
   const ctx=await browser.newContext({offline:true,viewport:{width,height:width===390?844:980}})
   const p=await ctx.newPage()
   p.setDefaultTimeout(5000)
   const source=pathToFileURL(path.join(root,role+'.html')).href
   p.on('request',req=>{if(req.url()!==source)errors.push(req.url())})
   p.on('pageerror',err=>errors.push(err.message))
   await p.goto(source)
   assert.equal(await p.locator('input').count(),11)
   assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
   assert.ok(await p.isDisabled('#save'))
   if(process.env.PF_OUT && n>1)await p.screenshot({path:path.join(process.env.PF_OUT,'raters-'+width+'.png'),fullPage:true})
   if(n>1){
     await p.click('#next')
     await p.click('#next')
     assert.equal(await p.textContent('#counter'),'Случай 1 из 2')
   }
   for(let i=0;i<n;i++){
     const ask=(await p.textContent('#observation')).includes('спросил')
     if(n===1)assert.equal(ask,false)
     await p.getByLabel(ask?'Уточнить':role==='first'?'Уйти':'Настаивать',{exact:true}).check()
     if(i+1<n)await p.click('#next')
   }
   assert.equal(await p.evaluate(()=>[localStorage.length,sessionStorage.length].join()),'0,0')
   const download=p.waitForEvent('download')
   await p.click('#save')
   const file=await download
   await file.saveAs(path.join(root,role+'.json'))
   const saved=JSON.parse(await fs.readFile(await file.path(),'utf8'))
   assert.deepEqual(Object.keys(saved).sort(),['answers','ticket'])
   assert.equal(Object.keys(saved.answers).length,n)
   await ctx.close()
 }
 try{
   await annotate('first',1440,2)
   await annotate('second',390,2)
   const review=run('adjudicate','--key',key)
   await annotate('adjudication',390,1)
   run('finish','--key',key,'--review',review)
   const labels=JSON.parse(await fs.readFile(path.join(root,'labels.json'),'utf8'))
   assert.deepEqual(labels.adjudication.actions,{'3':'Настаивать'})
   const receipt=python('-m','tools.studio_holdout','seal',root)
   assert.match(receipt,/^[a-f0-9]{64}$/)
   assert.deepEqual(errors,[])
   console.log('PASS',browser.version(),'offline 1440 + 390, synthetic panel, 2+2+1 marks, sealed',root)
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
