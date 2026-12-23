// Проверка обработчиков в Node без имитации рендера.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert");
const html=fs.readFileSync(__dirname+"/demo/PsyForge_Lab.html","utf8");
const store={};
const doc={getElementById(id){assert(html.includes('id="'+id+'"')); return store[id]??={setPointerCapture(){}}}};
const context={document:doc,setInterval,clearInterval};
vm.runInNewContext(html.split("<script>")[1].split("</script>")[0],context);
const click=id=>store[id].onclick();
for(let i=0;i<4;i++){
 store.seed.onchange({target:{value:i}});
 for(let k=1;k<=16;k++){
  store.time.oninput({target:{value:k}});
  for(let button of ["left","right"]){
    click(button);
    for(let id of ["stage","chart","quotes"])assert(!/NaN|undefined|Infinity/.test(store[id].innerHTML));
    assert(store.wk.textContent.includes(" "+k+" /"));
  }
 }
 click("diff");click("angle");
}
click("cs");
assert(store.labview.hidden);
for(let i=0;i<5;i++){store.scale.onchange({target:{value:i}});assert(store.dots.innerHTML.includes("circle"))}
click("ls");assert(store.caseview.hidden);
console.log("128 states + 5 measures OK (Node, no pixel test)");
