import {safe,inspect,pageState,updatePanel,graphLink} from './atlas.js'
const selected=pageState()
// The case graph, replay cycle and learning path share the same evidence inspector.
let layer=0, focus=0, zoom=1, dx=0, dy=0
let current
const groups=['Карта связей','Цикл реакции','Освоение','Досье','Отношения','Варианты']
const types=['Дело','Гипотеза','Симуляция','Энди']
const tools=(name,action)=>`<button data-map="${action}" title="${name}" aria-label="${name}">${{plus:'＋',minus:'−',fit:'⤢'}[action]}</button>`
const node=(x,y,title,category,detail,cards=[],kind=0,extra={})=>({x,y,title,category,detail,cards,kind,...extra})
const caseNodes=(doc,e)=>[
  node(460,251,'Энди','P-01 · 25 лет',doc.items[0].text,['D01','D04'],3),
  node(124,71,'Отец','Семья','Энди вспоминал непредсказуемые возвращения отца и побои. Мотивы отца по этим данным установить нельзя.',['D02','D06'],0,{who:'Отец'}),
  node(124,188,'Мать','Семья','Мать пыталась защитить сына. В терапии обсуждалась связь близости и самостоятельности.',['D02','D12'],0,{who:'Мать'}),
  node(124,305,'Терапевт','Отношения','Опоздания вызывали гнев. Когда Энди опасался потерять контроль, часть упражнений отложили.',['D05','D07','D09']),
  node(124,422,'Наставник','Отношения','Энди сомневался в искренности наставника и договорился о разговоре.',['D13'],0,{who:'Наставник'}),
  node(460,71,'Опыт детства','Воспоминание','В терапии реакцию на задержку связывали с детским опытом. Это интерпретация из дела.',['D02','D06']),
  node(796,71,'Ожидание обмана','Убеждение','Нарушение договорённости может восприниматься как намеренный обман. Есть и другие возможные объяснения.',['D05','D13'],1),
  node(796,188,'Контроль','Потребность','Возможность остановить упражнение может иметь значение для ощущения безопасности.',['D07','D09'],1),
  node(796,305,'Отрицание','Защита','Отрицание ответственности зафиксировано в деле. Его защитная функция остаётся предположением.',['D03'],1),
  node(796,422,'Близость и свобода','Конфликт','Возможное противоречие между потребностью в поддержке и желанием самостоятельности.',['D12'],1),
  node(460,422,'Безопасный дом','Ценность','В письме отцу Энди писал о гневе и желании безопасного дома для семьи.',['D11']),
  node(276,548,e.who,'Разговор',e.event,[],2,{trace:true}),
  node(644,548,e.action,'Поступок',e.line,[],2,{trace:true})
]
const relations=[[1,5],[2,5],[5,0],[5,6],[1,0],[2,0],[3,0],[4,0],[0,6],[0,7],[0,8],[0,9],[0,10],[0,11],[11,12]]
function cycle(e){
  const values=[
    ['Событие',e.event],['Восприятие',e.perception],['Память',e.memory],
    ['Эмоции',e.emotion],['Конфликт',e.conflict],['Решение',e.action],
    ['Поступок',e.line],['Ответ',e.answer],['Состояние','Напряжение '+e.before.stress+' → '+(e.interval?e.interval.immediate+' сразу после разговора → через '+e.interval.days+' дн. ':'')+e.after.stress+'. Доверие собеседника '+e.trust.join(' → ')+'.']
  ]
  return values.map(([title,text],i)=>node([146,460,774,774,460,146,146,460,774][i],112+178*Math.floor(i/3),title,'0'+(i+1)+' · '+(i===7?e.who:'Эпизод'),text,i===2&&e.card?[e.card]:[],2,{trace:true,previous:i===2?e.prior:null}))
}
function learning(profile){
  return profile.nodes.filter(n=>n.branch==='mastery'&&!n.opens_field).map((n,i)=>
    node([166,460,754,604,310][i],[126,126,126,365,365][i],
      ['Замечать гнев','Ставить границу','Переживать отказ','Проверять догадку','Назвать ценность'][i],
      '0'+(i+1)+' · Опыт',n.does,n.cards.map(c=>c.id),0,{learn:n.learns,how:n.how}))
}
function drawGraph(nodes,edges){
  const narrow=window.matchMedia('(max-width:620px)').matches
  if(narrow){
    // Use a paired sequence on small displays, keeping the detail pane below the map.
    const groups = [[1,5],[2,6],[3,7],[4,8],[9,10],[11,12]]
    nodes=nodes.map((n,i)=>{
      if(layer===0){
        if(!i)return {...n,x:240,y:83}
        const row=groups.findIndex(pair=>pair.includes(i))
        return {...n,x:groups[row][0]===i?122:358,y:215+row*94}
      }
      const row=Math.floor(i/2)
      return {...n,x:(i+row)%2?358:122,y:62+row*116}
    })
    if(!layer){
      edges=edges.filter(([a,b])=>a===focus||b===focus||a===11)
    }
  }
  const paths=edges.map(([a,b])=>{
    const p=nodes[a],q=nodes[b],x=q.x-p.x,y=q.y-p.y
    const ratio=layer?Math.min(112/Math.abs(x),42/Math.abs(y)):0
    return `<path class="${a===focus||b===focus?'active':''} ${!layer&&q.kind===1?'dash':''}" d="M${p.x} ${p.y}L${q.x-x*ratio} ${q.y-y*ratio}" ${layer?'marker-end="url(#arr)"':''}/>`
  }).join('')
  return `<svg viewBox="${narrow?'0 0 480 '+[746,592,348][layer]:'0 0 920 610'}" role="group" aria-label="${groups[layer]}">
    <defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path fill="#679b99" d="M0 0L6 3L0 6Z"/></marker></defs>
    <g class="links">${paths}</g>
    ${nodes.map((n,i)=>`<g transform="translate(${n.x} ${n.y})" data-map="pick" data-id="${i}" tabindex="0" role="button" aria-label="${safe(n.title)}" aria-pressed="${i===focus}" class="point kind${n.kind} ${i===focus?'chosen':''}">
      ${n.kind===3?'<circle r="77" class="halo"/><circle r="64"/>':'<rect width="212" height="78" x="-106" y="-39" rx="15"/>'}
      <text y="-8" class="sub">${safe(n.category)}</text><text y="19">${safe(n.title)}</text>
    </g>`).join('')}
    ${!narrow&&layer===2?'<text x="460" y="506" class="caption">Тематическая последовательность, без оценки прогресса</text>':''}
    ${!narrow&&layer===1?'<text x="460" y="576" class="caption">Итоговое состояние переходит в следующий эпизод</text>':''}
  </svg>`
}
function render(){
  const {data,run,method,day,btn,info}=current
  const branch=run.branches[method],e=branch.episodes[day]
  const el=document.querySelector('#atlas')
  const toolbar=`<div class="atlasTools">
    <div class="atlasNav" role="group" aria-label="Разделы карты">${groups.map((label,i)=>`<button class="${i===layer?'on':''}" data-map="layer" data-id="${i}" aria-pressed="${i===layer}">${label}</button>`).join('')}</div>
    ${layer<3?'<div class="tools">'+tools('Отдалить','minus')+tools('Приблизить','plus')+tools('Вся карта','fit')+'</div>':''}
  </div>`
  el.onclick=ev=>{
    const target=ev.target.closest('[data-map],[data-atlas]')
    if(!target)return
    if(['layer','more'].includes(target.dataset.map)){
      layer=Number(target.dataset.id);focus=0;zoom=1;dx=dy=0
      if(target.hasAttribute('data-topic'))selected.topic=Number(target.dataset.topic)
      if(target.hasAttribute('data-from')){selected.from=Number(target.dataset.from);selected.to=0}
    }else if(target.dataset.atlas)updatePanel(selected,target.dataset)
    else return
    render()
    const {map,atlas,id}=target.dataset
    const key=map?'map':'atlas'
    const selector=`[data-${key}="${map||atlas}"]${id==null?'':'[data-id="'+id+'"]'}`
    if(target.hasAttribute('data-from')||target.hasAttribute('data-topic')||window.innerWidth<=950&&['topic','to','metric'].includes(atlas)){
      el.querySelector('.atlasSide').focus({preventScroll:true})
      el.querySelector('.atlasSide').scrollIntoView({block:'start'})
    }else if(ev.detail===0)el.querySelector(selector)?.focus({preventScroll:true})
  }
  if(layer>=3){
    el.onkeydown=null
    el.innerHTML=toolbar+inspect(layer,current,selected)
    return
  }
  const onPanel=el.onclick
  const nodes=layer===0?caseNodes(data.document,e):layer===1?cycle(e):learning(data.profile)
  const edges=layer?nodes.slice(1).map((_,i)=>[i,i+1]):relations
  const n=nodes[focus]
  const history=branch.episodes.slice(0,day+1).flatMap((a,i)=>n.who===a.who?[btn('№ '+(i+1)+' · '+safe(a.action),'trace:'+method+':'+i,'link')]:[])
  const related=edges.filter(pair=>pair.includes(focus)).map(pair=>pair.find(i=>i!==focus))
  el.innerHTML=toolbar+`<div class="box atlasBox">
    <div class="paper">${drawGraph(nodes,edges)}</div>
    <div class="row wrap legend">${types.slice(0,3).map((k,i)=>`<span class="kind${i}"><i></i>${k}</span>`).join('')}<small>Тяните карту или выберите узел</small></div>
  </div>
  <div class="box pad stack inspector">
    <div class="row between"><span class="pill kind${n.kind}">${n.kind===3?'Дело':types[n.kind]}</span><small>${focus+1} / ${nodes.length}</small></div>
    <div><div class="eyebrow">${safe(n.category)}</div><h2>${safe(n.title)}</h2></div>
    <p>${safe(n.detail)}</p>
    ${n.learn?info('Возможный навык',safe(n.learn))+info('Наблюдение',safe(n.how)):''}
    ${n.cards.length?'<div class="stack evidence">'+n.cards.map(id=>{
      const c=data.document.items.find(o=>o.id===id)
      return btn(id+' · '+safe(c.kind)+' · стр. '+safe(c.page),'source:'+id,'link')
    }).join('')+'</div>':''}
    ${layer===0?graphLink(focus):''}
    ${history.length?'<hr><small>Разговоры в симуляции до эпизода '+(day+1)+'</small><div class="tabs">'+history.join('')+'</div>':''}
    ${n.previous!=null?btn('Вспомнить эпизод '+(n.previous+1),'trace:'+method+':'+n.previous,'link'):''}
    ${n.trace?btn('Разобрать поступок','trace:'+method+':'+day,'primary'):''}
    ${layer===0?'<hr><small>Связи на карте</small><div class="tabs">'+related.map(i=>`<button data-map="pick" data-id="${i}">${safe(nodes[i].title)}</button>`).join('')+'</div>':''}
    <div class="fill"></div>
    <div class="row between"><button data-map="back" ${focus?'':'disabled'}>← Назад</button><button data-map="next" ${focus<nodes.length-1?'':'disabled'}>Дальше →</button></div>
  </div>`
  const paper=el.querySelector('.paper'), svg=paper.querySelector('svg')
  const transform=()=>{
    dx=Math.max(-paper.clientWidth*zoom*.65,Math.min(paper.clientWidth*zoom*.65,dx))
    dy=Math.max(-paper.clientHeight*zoom*.65,Math.min(paper.clientHeight*zoom*.65,dy))
    svg.style.transform=`translate(${dx}px,${dy}px) scale(${zoom})`
  }
  transform()
  let drag=null, moved=false
  paper.onpointerdown=ev=>{
    moved=false
    drag=[ev.clientX,ev.clientY,dx,dy]
  }
  paper.onpointermove=ev=>{
    if(!drag||!ev.buttons)return
    if(Math.hypot(ev.clientX-drag[0],ev.clientY-drag[1])<5&&!moved)return
    moved=true
    paper.setPointerCapture(ev.pointerId)
    dx=drag[2]+ev.clientX-drag[0]
    dy=drag[3]+ev.clientY-drag[1]
    transform()
  }
  paper.onpointerup=paper.onpointercancel=()=>{drag=null}
  el.onkeydown=ev=>{
    if(ev.target.matches('g.point')&&['Enter',' '].includes(ev.key)){
      ev.preventDefault()
      ev.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))
    }
  }
  el.onclick=ev=>{
    const target=ev.target.closest('[data-map]')
    if(!target||ev.detail>0&&moved&&paper.contains(target))return
    const a=target.dataset.map
    if(['fit','plus','minus'].includes(a)){
      if(a==='fit'){zoom=1;dx=dy=0}
      else zoom=Math.max(.65,Math.min(3,zoom+(a==='plus'?.25:-.25)))
      transform()
      return
    }
    if(a==='layer'||a==='more')return onPanel(ev)
    focus=a==='pick'?Number(target.dataset.id):focus+(a==='back'?-1:1)
    render()
    if(window.innerWidth<=620 && a==='pick')el.querySelector('.inspector').scrollIntoView({block:'nearest'})
    if(ev.detail===0)el.querySelector('.chosen').focus({preventScroll:true})
  }
}
export function mapView(context,cycleFocus){
  current=context
  if(cycleFocus!=null){layer=1;focus=cycleFocus;zoom=1;dx=dy=0}
  render()
}

window.matchMedia('(max-width:620px)').addEventListener('change',()=>{
  if(current&&layer<3&&document.querySelector('#atlas')){zoom=1;dx=dy=0;render()}
})
