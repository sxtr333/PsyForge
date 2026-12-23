const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fs=require('node:fs')
;(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--enable-unsafe-swiftshader']})
 try{
  const result=JSON.parse(fs.readFileSync('docs/studio/v7/cooperation-score.json'))
  for(const width of [1440,390]){
   const page=await b.newPage({viewport:{width,height:940}})
   const errors=[]
   page.on('pageerror',e=>errors.push(e.message))
   page.setDefaultTimeout(7500)
   await page.goto('http://127.0.0.1:'+Number(process.env.PF_PORT||8734)+'/?study=7248c29947b44d1386179b0bfdf42657#research')
   const panel=page.locator('#cooperation')
   await panel.locator('summary').click()
   assert.match(await panel.innerText(),/Преимущество над общей частотой не подтверждено/)
   assert.match(await panel.innerText(),/0,2523/)
   assert.equal(await panel.locator('tbody tr').count(),5)
   const href=await panel.locator('[download]').getAttribute('href')
   assert.deepEqual(JSON.parse(decodeURIComponent(href.split(',')[1])),result)
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   await panel.screenshot({path:'/tmp/pf7-cooperation-'+width+'.png'})
   assert.deepEqual(errors,[])
   console.log(width,'PASS')
   await page.close()
  }
 }finally{await b.close()}
})()
