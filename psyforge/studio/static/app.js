import {behaviorPanel,decisionLines,downloadEvidence,indicators} from './observations.js'
const initialSignal=new URL(location.href).searchParams.get('observation')
let observation=indicators.find(([key])=>key===initialSignal)?.[0]||'recovery'
import {coursePanel, outcomeLabel, changeTurn} from './course7.js'
import {inner,archiveOutcomes} from './inner.js'
import {allVisits,expandCurves,episodeRail,review,evidenceSummary,archiveList,origin,mindPanel,evidence,engineSelect,monitor,engine,visitPoints,visitPlot} from './workspace.js'
import {blind} from "./blind.js"
import {studiesPage,calculate,transitions,auditPlans,perceptionReport} from './research.js'
import {mapView} from './map.js'
import {room,stopRoom,colors,fieldPoint} from './room.js'
const $=s=>document.querySelector(s),main=$('main'),modal=$('dialog')
const pages=['Лаборатория','Личность','История','Параллельные жизни','Аналитика','Исследования']
const paths={
 prev:'M6 5v14M19 5L9 12l10 7z', next:'M18 5v14M5 5l10 7-10 7z',
 play:'M6 4l13 8-13 8z',pause:'M8 5v14M16 5v14',reset:'M4 10a8 8 0 1 1 1 7M4 4v6h6',
 full:'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',plus:'M4 12h16M12 4v16',minus:'M4 12h16'
}
const icon=k=>'<svg width="18" height="18" viewBox="0 0 24 24" fill="'+(k==='play'?'currentColor':'none')+'" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="'+paths[k]+'"/></svg>'
const btn=(text,action,cls='',attr='')=>`<button class="${cls}" data-go="${action}" ${attr}>${text}</button>`
const dot=n=>`<i class="dot" style="--color:${colors[n]}"></i>`
const info=(title,value)=>`<div><small>${title}</small><p>${value}</p></div>`
const opts=(arr,i)=>arr.map((x,j)=>`<option value="${j}" ${i===j?'selected':''}>${x}</option>`).join('')
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
async function api(url,body){
  const res=await fetch('/'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})
  if(!res.ok)throw Error((await res.json().catch(()=>({}))).error||'Не удалось загрузить данные')
  return res.json()
}
let catalog=[],available={},pending=null
let data,run,page=0,method=0,day=0,step=0,selected='Видение',cycleFocus=null,playing=false,timer,speed=1,batch,params
const episode=()=>run.branches[method].episodes[day]
const names=()=>run.branches.map(b=>b.name)
const days=()=>run.branches[method].episodes.map((e,i)=>'№ '+(i+1)+(e.date?' · День '+e.date+' · '+e.phase:''))
const pick=(id,arr,i)=>`<select aria-label="${id==='day'?'Эпизод':'Метод'}" id="${id}">${opts(arr,i)}</select>`
const fields=()=>pick('method',names(),method)+pick('day',days(),day)
const header=(title,controls='',sub='Энди · P-01')=>`<div class="heading"><div><div class="eyebrow">${sub}</div><h1>${title}</h1></div><div class="row wrap">${controls}</div></div>`
const displayModel=()=>run.model?(run.autonomous?'Диалог агентов · ':'Ollama · ')+esc(run.model):'Модель на правилах'
function pause(){playing=false;clearTimeout(timer)}
function show(){
  stopRoom()
  const route=['','map','history','lives','analytics','research'][page]
  const u=new URL(location.href)
  u.hash=route
  if(page===4&&byVisit)u.searchParams.set('axis','visits')
  else {
    u.searchParams.delete('axis')
    u.searchParams.delete('curves')
    u.searchParams.delete('turn')
  }
  if(page===4&&metric!=='stress')u.searchParams.set('metric',metric)
  else u.searchParams.delete('metric')
  if(page===4&&run.autonomous&&run.version>=7)u.searchParams.set('observation',observation)
  else u.searchParams.delete('observation')
  if(run.id)u.searchParams.set('record',run.id)
  if(batch&&(page===5||run.study))u.searchParams.set('study',page===5?batch.id:run.study)
  else u.searchParams.delete('study')
  u.searchParams.set('episode',day+1)
  if(step)u.searchParams.set('frame',step+1)
  else u.searchParams.delete('frame')
  if(method)u.searchParams.set('branch',method)
  else u.searchParams.delete('branch')
  if(location.href!==u.href)history.replaceState(null,'',u)
  clearTimeout(timer)
  const nav=$('nav')
  if(!nav.children.length)nav.innerHTML=pages.map((p,i)=>btn(p,'page:'+i,'')).join('')
  Array.from(nav.children).forEach((item,i)=>{
    item.classList.toggle('on',i===page)
    if(i===page)item.setAttribute('aria-current','page')
    else item.removeAttribute('aria-current')
  })
  const expanded=document.fullscreenElement
  if(expanded&&expanded.id==='viewer'&&page===0){
    const temp=document.createElement('div')
    temp.innerHTML=lab()
    expanded.innerHTML=temp.querySelector('#viewer').innerHTML
    $('aside').innerHTML=temp.querySelector('aside').innerHTML
    mount()
    return
  }
  main.innerHTML=[lab,profile,historyPage,lives,analytics,research][page]()+`<div class="row between muted" style="margin-top:16px"><span>${displayModel()} · v${run.version||2} ${run.transfer===false?'· Перенос отключён':''} · Старт №${run.seed} · ${run.date}</span><span>Симуляция · Результаты не доказывают эффективность терапии</span></div>`
  if(page===5)main.lastElementChild.firstElementChild.textContent=batch?('Серия · '+(batch.model||'Правила')+' · старт №'+batch.params.seed):'Новая серия'
  if(page!==5)main.insertAdjacentHTML('afterbegin','<div class="studyBanner">'+origin(run,method,day,page,data.files)+'</div>')
  if(page===0)mount()
  if(page===4){
    const pane=$('.visitPane'),pt=pane?.querySelector('.current')
    if(pane&&pane.scrollWidth>pane.clientWidth)$('#visitScrollHint').hidden=false
    if(pt)pane.scrollLeft=pt.getBoundingClientRect().x-pane.getBoundingClientRect().x-pane.clientWidth/2
  }
  if(page===5)restorePlan()
  if(page===1){
    mapView({data,run,method,day,btn,info},cycleFocus)
    cycleFocus=null
  }
}
function frameData(){
  const e=episode(),life=e.exchange?e.exchange.map(x=>({...x,phase:'Жизнь',life:true})):[
    {role:'Клиент',phase:'Жизнь',line:e.line,voice:e.voice,life:true},
    {role:e.who,phase:'Жизнь',line:e.answer,voice:e.response_voice,life:true}]
  const frames=[...e.frames,...life]
  const f=frames[step],last=frames.slice(0,step+1).reverse().find(x=>x.figures)
  const pos={}
  if(f.life){
    pos.Клиент={x:-1.55,z:0,look:e.who}
    pos[e.who]={x:1.55,z:0,look:'Клиент'}
  }else if(last){
    for(const [name,p] of Object.entries(last.figures))pos[name]=fieldPoint(p)
    pos.Клиент={x:-3.67,z:1.55,look:e.session?.cast?.[0]||Object.keys(last.figures)[0]}
    pos.Ведущая={x:3.70,z:2.44,look:'Клиент'}
  }else{
    const lead=e.session?.tech===0?'Ведущая':'Терапевт'
    pos.Клиент={x:e.frames.length?-1.35:0,z:0,look:lead}
    if(e.frames.length)pos[lead]={x:1.35,z:0,look:'Клиент'}
  }
  if(!pos[selected])selected=pos[f.role]?f.role:Object.keys(pos)[0]
  const state=structuredClone(f.life?(e.exchange?{}:{Клиент:{feel:e.emotion},[e.who]:{feel:e.counterpart?.after||''}}):last?.state||{})
  if(f.life&&e.exchange){
    for(const entry of frames.slice(e.frames.length,step+1))state[entry.role]={feel:entry.feeling}
  }else if(!f.life){
    for(const [role,feel] of Object.entries(f.emotions||{}))state[role]??={feel}
  }
  return {e,frames,f,pos,state,marker:f.life?null:last?.markerPos}
}
const time=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')
const scoreNumber=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2})
const scoreDelta=new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2,signDisplay:'exceptZero'})
function empathyPanel(last){
  if(!last?.wave||!last.figures?.[selected])return ''
  const record=last?.empathy
  if(!record){
    return run.version<8&&last.draw?
      '<small id="roleVisibility">Архив · ИИ-заместители видели названия образов. Отдельного расчёта состояния нет.</small>':''
  }
  const {alias,before,state,signals,contributions,hypothesis}=record
  const n=x=>scoreNumber.format(x)
  const motion=Number(last.wave)===1?'первый раунд':signals.motion===1?'подошёл':signals.motion===-1?'отошёл':'без шага'
  const score=(key,label)=>`<div><small>${label}</small><b data-score="${key}">${n(before[key])} → ${n(state[key])}</b></div>`
  const term=(key,label)=>`<div class="row between"><span>${label}</span><b data-term="${key}">${scoreDelta.format(contributions[key])}</b></div>`
  return `<section class="empathy" aria-label="Расчётное состояние заместителя">
    <div class="row between"><b>${esc(alias)} · раунд ${Number(last.wave)}</b><span class="pill">Роль скрыта</span></div>
    <div class="empathyScores">${score('tension','Напряжение')}${score('contact','Готовность к контакту')}</div>
    <small>Шкалы 0–100 рассчитаны по правилам. Слова и эмоцию в записи выбирает языковая модель.</small>
    <details><summary>Сигналы и гипотеза о движении</summary>
      <p>Заместителю видны позиции и прошлые действия. У него есть своя память. Имена, диалоги и биография скрыты. Клиент и ведущая знают роли.</p>
      <h3>Вклад в напряжение, баллы</h3>
      ${term('distance','Расстояние · '+(signals.distance==null?'скрыто':n(signals.distance)))}
      ${term('gaze','Встречный взгляд · '+(signals.gaze==null?'скрыт':signals.gaze?'да':'нет'))}
      ${term('motion','Прошлый ход · '+(signals.motion==null?'скрыт':motion))}
      ${term('inertia','Инерция')}
      <small>Прошлый ход — действие участника, на которого смотрел заместитель в начале раунда. Вклады округлены.</small>
      <h3>Прогноз на раунд ${Number(last.wave)}</h3>
      <p><b data-probability>${n(100*hypothesis.probability)} %</b> · ${esc(hypothesis.alias)} отойдёт от фигуры, на которую сам смотрит.</p>
      <small>Прогноз относится к цели взгляда в начале раунда. Засчитывается выполненное действие «Отойти». Вероятность условна.</small>
    </details>
  </section>`
}
function lab(){
  const {e,frames,f,pos,state}=frameData(),s=state[selected]
  const control=!e.frames.length
  const tech=control?method:(e.session?.tech??method)
  const camera=(k,v,t)=>`<button data-camera="${v}" title="${t}">${icon(k)}</button>`
  const last=frames.slice(0,step+1).reverse().find(x=>x.role===selected)
  const fieldStep=e.frames.findIndex(x=>x.figures&&x.wave!=null&&x.draw)

  return header(control?'Жизнь без встречи':tech?'Индивидуальная встреча':'Системная расстановка',fields(),'Энди &nbsp; / &nbsp; '+(control?(method===7?'Контроль':'Без встречи'):'Встреча '+(e.session?.visit||day+1))+(e.date?' · День '+e.date:''))+
  `<div class="layout"><div class="box" id="viewer">${phases(frames,f)}<div class="stage">
  <div class="row between overlay"><span class="tag"></span><div class="tools">${camera('minus','-.12','Отдалить')+camera('plus','.12','Приблизить')+camera('reset','reset','Исходный ракурс')+camera('full','full','На весь экран')}</div></div></div>
  <div class="player">${btn(icon('prev'),'step:'+(step-1),'','title="Назад" '+(step?'':'disabled'))}
  ${btn(icon(playing?'pause':'play'),'play','play','title="'+(playing?'Пауза':'Воспроизвести')+'" '+(frames.length===1?'disabled':''))}
  ${btn(icon('next'),'step:'+(step+1),'','title="Вперёд" '+(step===frames.length-1?'disabled':''))}
  <time>${time(step*5)}</time><input aria-label="Перемотка" aria-valuetext="Реплика ${step+1} из ${frames.length}" type="range" min="0" max="${frames.length-1}" value="${step}" id="seek"><time>${time((frames.length-1)*5)}</time>
  <select id="speed" aria-label="Скорость">${[.5,1,2,4].map(v=>`<option ${speed===v?'selected':''} value="${v}">${v}×</option>`).join('')}</select></div>
  <div class="quote"><b>${dot(f.role)} &nbsp;${f.role} &nbsp; <small>Реплика ${step+1} / ${frames.length} ${run.model?' · '+(f.voice||'Сценарий')+(f.intent?' · '+f.intent:''):''}</small></b>${f.line}</div></div>
  <aside class="box pad stack">
  <div><div class="eyebrow">${control||f.life?'Ситуация':'Запрос клиента'}</div><h2>${control||f.life?e.event:run.request}</h2></div><hr>
  <div class="row between wrap">${btn('О методе · '+names()[tech],'guide:'+tech,'link')}<small>${run.version>=3?(f.phase||'Контроль'):'Архив v2'}</small></div>
  ${fieldStep>=0?btn('К движению фигур','step:'+fieldStep,'fieldJump'):''}
  <div class="row between"><h3>Участники · ${Object.keys(pos).length}</h3>${btn('Карта личности','page:1','link')}</div>
  <div class="list">${Object.keys(pos).map(n=>btn(dot(n)+n+'<small>'+(state[n]?.feel||'')+'</small>','actor:'+n,n===selected?'on':'')).join('')}</div>
  ${f.life?'':empathyPanel(last)}
  <div class="detail stack fill">${f.life?info('Ситуация',e.event)+info(selected,last?.line||'Слушает')+(selected==='Клиент'?info('Воспоминание',e.memory):info('Цель в симуляции',e.counterpart?.goal||'Нет данных')):s?.memory?info('Внимание · '+selected,pos[selected].look)+info('Память',s.memory.join(' → ')||'Начало наблюдения')+(s.conflict?info('Конфликт',s.conflict):'')+(last?.intended?info('Намерение → движение',last.intended+' → '+last.action)+info('Эмоция',last.marker):''):info(selected,last?.line||'Слушает')+(selected==='Клиент'?info('Напряжение в начале',e.before.stress+' / 100'):'')}</div>
  </aside></div>
  ${e.session?.autonomous&&(step===e.frames.length-1||step===frames.length-1)?'<div class="box pad protocols"><h3>Итог диалога · '+outcomeLabel(e)+'</h3><small>Код намерения задаёт модель. Проверяйте, совпадает ли он с репликой.</small></div>':''}
  ${e.session?.review?'<div class="box pad row between wrap protocols"><div class="fill">'+info('Задача встречи · '+names()[tech],e.session.review)+'</div>'+(e.session.cast?'<span class="pill">'+e.session.layout+' · '+e.session.cast.join(' / ')+'</span>':'')+btn('Разбор эпизода','trace:'+method+':'+day,'link')+'</div>':''}
  ${episodeRail(run,method,day)}
  ${coursePanel(e,method)}
  ${f.stop_reason?'<p class="caution">Клиент прервал встречу · основание — '+f.stop_reason+'</p>':''}
  <div class="box pad row between wrap" style="margin-top:16px"><div><div class="eyebrow">Общее событие для всех веток</div><h3>${e.event}</h3></div>${btn('Сравнить 8 жизней →','page:3','primary')}</div>`
}
function mount(){
  const {pos,state,frames,marker,f}=frameData()
  room($('.stage'),pos,state,selected,n=>{selected=n;show()},playing,marker,f.role)
  const current=$('.railTrack [aria-current=step]')
  if(current)current.parentElement.scrollLeft=current.offsetLeft-current.parentElement.clientWidth/2
  const phase=$('.phases .on')
  if(phase)phase.parentElement.scrollLeft=phase.offsetLeft-16
  if(playing&&step<frames.length-1)timer=setTimeout(()=>{
    step++
    selected=frames[step].role
    if(step===frames.length-1)pause()
    show()
  },5000/speed)
}
function profile(){
  const doc=data.document
  return header('Карта личности',fields()+btn('К встрече →','page:0','primary'))+
    `<div id="atlas" class="layout"></div>${liveState()}${mindPanel(run,method,day)}${inner(run,method,day)}${archiveOutcomes(run,method,day)}
    <div class="box pad stack protocols"><div class="row between"><h2>Досье · 15 карточек</h2><small>${doc.citation}</small></div>
    ${info('Из дела неизвестно',doc.unknown.join(' · '))}
    <div class="grid">${doc.items.map(c=>`<div class="detail stack">${btn(c.id+' · '+c.kind+' · стр. '+c.page,'source:'+c.id,'link')}<p>${c.text}</p></div>`).join('')}</div></div>`
}
function guide(i){
  const g=data.guides[i]
  return `<div class="stack"><div class="eyebrow">${names()[i]}</div><h2>${g.focus}</h2>
  <div class="detail">${g.stages.join(' → ')}</div>
  ${info('Границы симуляции',i===0&&run.version>=7?'Клиент по очереди выбирает три разных образа из пятнадцати и один из четырёх вариантов размещения. Ведущая обсуждает с ним изменения расстояний. Слова заместителей не подтверждают факты о семье.':i===0&&run.version>=6?'Клиент выбирает один из пяти символических составов и одну из четырёх расстановок. Движение и чувство задаёт агент. Фигуры не сообщают факты о семье.':g.limit)}
  ${g.links.map(([label,url])=>`<a href="${url}" rel="noreferrer" target="_blank">${label} ↗</a>`).join('')}</div>`
}
function phases(frames,f){
  if(!f.phase||frames.some(x=>!x.phase))return ''
  return '<div class="phases">'+[...new Set(frames.map(x=>x.phase))].map((p,i)=>
    btn((i+1)+' · '+p,'step:'+frames.findIndex(x=>x.phase===p),f.phase===p?'on':'')).join('')+'</div>'
}
function transferInfo(e){
  const s=e.session
  if(!s)return ''
  if(s.remembered&&s.tech===7)return info('В памяти остался план встречи',s.remembered.line)
  if(s.tech===7)return ''
  return info('Итог встречи · '+s.outcome,e.experience||'Клиент не ответил.')+
    (s.skill?info('Перенос плана', (s.cue?'Модель активировала план'+(s.remembered?' из эпизода '+(s.remembered.day+1):'')+'. ':'Модель не активировала план. ')+
      (s.aligned===null?'Осознание нельзя проверить по одной реплике.':s.aligned?'Действие совпало с планом. Причина неизвестна.':'Действие разошлось с планом.')):'')
}
const summaries=new Map()
function recordName(k){
  const r=summaries.get(k)
  const date=k.slice(6,8)+'.'+k.slice(4,6)+' · '+k.slice(9,11)+':'+k.slice(11,13)
  return date+' · '+(r||k.slice(-5))
}
function remember(r){
  summaries.set(r.id,engine(r)+' v'+(r.version||2)+' · №'+r.seed+' · '+r.count+' эп.')
}
function historyPage(){
  return header('История встреч',btn('Все записи','archiveList')+`<select id="archive" aria-label="Архив">${run.study?'<option selected disabled>Серия · №'+run.seed+'</option>':''}${opts(data.files.map(recordName),data.files.indexOf(run.id))}</select>`+pick('method',names(),method))+
  `<div class="stack">${run.branches[method].episodes.map((e,i)=>`<div class="box pad stack"><div class="row between wrap"><h2>${i+1}. ${e.event}</h2>${btn('Смотреть запись','open:'+method+':'+i)}</div>
  <details><summary>Реплики · ${e.frames.length+(e.exchange?.length||2)} &nbsp; / &nbsp; Поступок · ${e.action}</summary>${[...e.frames,...(e.exchange||[])].map((f,j)=>btn((j+1)+' · '+f.role+' — '+f.line,'open:'+method+':'+i+':'+j,'link')).join('')}${e.exchange?'':'<p>Энди — '+e.line+'</p><p>'+e.who+' — '+e.answer+'</p>'}</details></div>`).join('')}</div>`
}
function divergence(){
  const branches=run.branches
  const indices=days().flatMap((_,i)=>new Set(branches.map(b=>b.episodes[i].action)).size>1?[i]:[])
  const counts=names().map((_,i)=>branches[i].episodes[day].action)
  const status=new Set(counts).size===1?'Все ветки выбрали одно действие':new Set(counts).size+' варианта действия'
  return `<div class="box pad stack">${scrub()}<div class="row between wrap"><h3>${status}</h3>
  <small>Различия в поступках · ${indices.length} из ${run.count} эп.</small></div>
  ${indices.length?'<div class="tabs"><small>Перейти к различиям</small>'+indices.map(i=>btn('№ '+(i+1),'jump:'+i,day===i?'on':'')).join('')+'</div>':'<small>Одинаковые поступки допустимы. Внутренние реакции и слова могут различаться.</small>'}</div>`
}
function lives(){
  return header('Параллельные жизни',pick('day',days(),day))+
  `<div class="stack"><div class="box pad"><div class="eyebrow">Одинаковое событие · Нагрузка ${episode().load}</div><h2>${episode().event}</h2></div>${divergence()}
  <div class="grid">${run.branches.map((b,i)=>{
    const e=b.episodes[day]
    return `<div class="box pad stack"><div class="row between"><h2>${b.name}</h2><span class="pill">${e.action}</span></div>
    <p class="fill">«${e.line}»</p>${run.model&&e.voice?'<small>'+e.voice+'</small>':''}${info(e.who+(run.model&&e.response_voice?' · '+e.response_voice:''),e.answer)}<hr>
    <div class="row between"><small>Напряжение · ${e.before.stress} → ${e.after.stress}</small>${btn('Почему? →','trace:'+i+':'+day,'link')}</div></div>`
  }).join('')}</div></div>`
}
function trace(i,d){
  const b=run.branches[i],e=b.episodes[d]
  popup(b.name+' · Эпизод '+(d+1),info('Внешнее событие',e.event)+info('Восприятие',e.perception)+info('Воспоминание',e.memory)+
    (e.card?btn('Основание гипотезы · '+e.card,'source:'+e.card,'link'):btn('Предыдущий разговор · '+(e.prior+1),'trace:'+i+':'+e.prior,'link'))+
    (transferInfo(e)||info('Опыт встречи',e.experience||(i===7?'Без терапии':'В этот день встречи не было')))+info('Эмоции',e.emotion)+info('Внутренний конфликт',e.conflict)+info('Решение · '+e.action,e.line)+info('Основание',e.exchange?'Агент дал реплику и отнёс её к одной из десяти категорий. Шкалы обновляются правилами.':run.model?'Выбор локальной модели из четырёх вариантов. Цепочка выше показывает контекст решения.':'Расчёт по правилам. Напряжение в момент решения — '+e.tension+' из 100. На выбор также влияют освоенные навыки и случайный импульс.')+info('Последствие · '+e.who,e.answer)+
    (e.interval?info('Сразу после разговора','Напряжение '+e.interval.immediate+' / 100. До следующей точки '+e.interval.days+' дн. Фоновый уровень '+e.interval.baseline+' / 100.'):'')+
    evidence(e,i)+contextDetails(e,i)+info('Изменение состояния','Напряжение '+e.before.stress+' → '+e.after.stress+' · Доверие собеседника '+e.trust.join(' → '))+btn('Цикл реакции на карте','cycle:'+i+':'+d)+btn(e.frames.length?'К записи встречи':'К разговору','open:'+i+':'+d,'primary'))
}
let metric='stress'
let byVisit=new URL(location.href).searchParams.get('axis')==='visits'
const metrics={stress:'Напряжение',distrust:'Недоверие',autonomy:'Самостоятельность',check:'Проверка фактов',pause:'Пауза',insight:'Осмысление',regulate:'Саморегуляция',empathy:'Поддержка собеседника',accountability:'Признание ошибок',negotiation:'Переговоры',safety:'Потребность в контроле',rejection:'Ожидание отказа',repair:'Возможность примирения'}
function episodePlot(){
  const events=run.branches[method].episodes
  const series=i=>[run.branches[i].episodes[0].before[metric],...run.branches[i].episodes.map(e=>e.after[metric])]
  const X=j=>38+810*j/run.count,Y=n=>210-n*1.86
  const lines=(method===7?[7]:[method,7]).map(i=>`<polyline points="${series(i).map((v,j)=>X(j)+','+Y(v)).join(' ')}" fill="none" stroke="${i===method?'#00796c':'#a35c2e'}" stroke-width="${i===method?3:2.5}" stroke-dasharray="${i===method?'none':'6 5'}"/>`).join('')
  const pts=series(method).slice(1).map((v,j)=>`<circle data-go="jump:${j}" cx="${X(j+1)}" cy="${Y(v)}" r="${day===j?7:4}" fill="${day===j?'#142e47':'#0a8a78'}" stroke="white" stroke-width="1.5"><title>№ ${j+1} · ${v}</title></circle>`).join('')
  const labels=[0,25,50,75,100].map(y=>`<line x1="38" x2="848" y1="${Y(y)}" y2="${Y(y)}" stroke="#dfebef"/><text x="0" y="${Y(y)+5}">${y}</text>`).join('')
  const phase=events.map((event,j)=>`<rect x="${X(j)}" y="221" width="${810/run.count}" height="8" fill="${event.frames.length?'#288777':'#cbd7dc'}"/>`).join('')
  return `<svg viewBox="0 0 865 238" width="100%" aria-label="Сравнение с контрольной веткой">${labels}${phase}
    <line x1="${X(day+1)}" x2="${X(day+1)}" y1="14" y2="215" stroke="#536f81"/>${lines}${pts}</svg>
    <small>Зелёные отметки внизу — встречи. Каждая точка показывает состояние к концу эпизода. Шкала условная, от 0 до 100.</small>
    ${scrub()}`
}
function timeline(){
  const events=run.branches[method].episodes,e=episode()
  if(e.before[metric]==null)metric='stress'
  const points=visitPoints(run,method,metric)
  const sampled=byVisit&&points.length>0,base=run.branches[7].episodes[day].after[metric]
  const delta=e.after[metric]-base
  return `<div class="box pad stack chart">
    <div class="row between wrap"><h2>Состояние ${sampled?'по встречам':'по эпизодам'}</h2>
      <div class="row wrap">
        ${points.length?`<div class="axisPick" role="group" aria-label="Точки графика">
        ${btn('По эпизодам','axis:episodes','','aria-pressed="'+!sampled+'"')}
        ${btn('По встречам','axis:visits','','aria-pressed="'+sampled+'"')}</div>`:''}
        <select id="metric" aria-label="Показатель">${Object.entries(metrics).filter(([k])=>e.before[k]!=null).map(([k,v])=>`<option value="${k}" ${metric===k?'selected':''}>${v}</option>`).join('')}</select>
      </div>
    </div>
    <div class="row wrap"><small>Эпизод ${day+1}</small><span class="pill">${names()[method]} · ${e.after[metric]}</span>
      ${method===7?'':`<span class="controlKey">Без терапии · ${base}</span><small>Разница · ${delta>0?'+':''}${delta}</small>`}</div>
    ${sampled?visitPlot(points,events,day):episodePlot()}
    <div class="detail stack"><div class="row between wrap"><h3>${e.event}</h3>${btn('Разобрать →','trace:'+method+':'+day,'link')}</div>
    ${sampled&&e.frames.length?'<div class="row wrap">'+btn('К записи встречи','open:'+method+':'+day)+
      (e.session?.tech!=null?'<small>'+names()[e.session.tech]+' · '+outcomeLabel(e)+'</small>':'')+'</div>':''}
    <p>${metrics[metric]} · ${e.before[metric]} → ${e.after[metric]}</p>${decisionLines(method,day,e,metric)}</div>
  </div>`
}
function scrub(){
  return `<div class="row scrub">${btn('‹','jump:'+(day-1),'',!day?'disabled':'')}
    <input id="scrub" aria-label="Эпизод жизни" aria-valuetext="Эпизод ${day+1} из ${run.count}" type="range" min="0" max="${run.count-1}" value="${day}" ${run.count===1?'disabled':''}>
    <b>№ ${day+1} / ${run.count}</b>${btn('›','jump:'+(day+1),'',day+1===run.count?'disabled':'')}</div>`
}
function liveState(){
  const e=episode()
  if(!e.counterpart)return ''
  return `<div class="box pad stack patient"><div class="row between wrap"><div><div class="eyebrow">Реконструкция · ${run.profile.label}</div><h2>День ${e.date} · ${e.phase==='курс'?'Курс':e.phase+' курса'}</h2></div>
  ${btn('История изменений','page:4','link')}</div>
  <div class="traits">${Object.entries(metrics).filter(([k])=>e.after[k]!=null).map(([k,v])=>`<div><div class="row between"><small>${v}</small><b>${e.before[k]} → ${e.after[k]}</b></div><div class="bar"><i style="width:${e.after[k]}%"></i></div></div>`).join('')}</div>
  ${scrub()}<small>Оценки модели от 0 до 100. Изменения можно проверить по разговорам. Мотивы и эмоции собеседников придуманы для симуляции.</small></div>`
}
function contextDetails(e,i){
  if(!e.counterpart)return ''
  const c=e.counterpart,m=e.session.remembered
  return `<div class="detail stack"><h3>Собеседник · ${e.who}</h3>
    ${info('Предполагаемая цель',c.goal)+info('Состояние · разговор №'+c.encounters,c.before+' → '+c.after)}
    ${info('Изменение ожиданий Энди','Недоверие '+e.before.distrust+' → '+e.after.distrust+' · Самостоятельность '+e.before.autonomy+' → '+e.after.autonomy)}
    ${m?btn('История плана · эпизод '+(m.day+1),'open:'+i+':'+m.day,'link'):''}
    ${btn('Основание реконструкции · '+e.anchor,'source:'+e.anchor,'link')}</div>`
}
function analytics(){
  return header('Динамика личности',fields())+timeline()+(byVisit?allVisits(run,metric,metrics[metric]):'')+behaviorPanel(run,method,day,observation)+evidenceSummary(run,method,day)+
  `<div class="box pad stack"><h2>Напряжение к концу эпизода</h2><small>Условная шкала от 0 до 100. Выберите строку для разбора поступка.</small>
  ${run.branches[method].episodes.map((e,i)=>btn(`<span>№ ${i+1}</span><div class="bar fill"><i style="width:${e.after.stress}%"></i></div><b>${e.after.stress}</b> · ${e.action} →`,'trace:'+method+':'+i)).join('')}</div>
  <div class="box pad stack" style="margin-top:16px"><h2>Как менялось доверие собеседников</h2><small>Условная модель отношений. У каждого собеседника своя история. Числа открывают соответствующий разговор.</small>
  ${[...new Set(run.branches[method].episodes.map(e=>e.who))].map(who=>'<div class="row wrap"><b>'+who+'</b> '+run.branches[method].episodes.find(e=>e.who===who).trust[0]+' '+run.branches[method].episodes.map((e,i)=>e.who===who?btn('→ '+e.trust[1],'trace:'+method+':'+i):'').join('')+'</div>').join('')}</div>
  <div class="box pad scroll" style="margin-top:16px"><h2>Поступки в каждой ветке</h2><table><tr><th>Метод</th>${days().map(d=>'<th>'+d+'</th>').join('')}</tr>${run.branches.map((b,i)=>'<tr><th>'+b.name+'</th>'+b.episodes.map((e,j)=>'<td>'+btn(e.action,'trace:'+i+':'+j)+'</td>').join('')+'</tr>').join('')}</table></div>`
}
function scheduleFor(visits){
  const outside=({2:1,8:2,30:5})[visits]
  return {count:2*(Number(visits)+outside),baseline:outside,followup:outside,cadence:2}
}
function inputs(mass){
  const count=6
  const n=(label,key,v,lo,hi)=>`<label>${label}<input type="number" name="${key}" min="${lo}" max="${hi}" required value="${v}"></label>`
  return `${n('Начальное число','seed',mass?run.seed:Math.floor(Math.random()*999999),0,1000000000)}
  <label>Реконструкция личности<select name="variant">${[-1,0,1].map((v,i)=>`<option value="${v}" ${run.variant===v?'selected':''}>${['Ожидает поддержки','Смешанные ожидания','Ожидает подвоха'][i]}</option>`).join('')}</select></label>
  <div class="coursePresets"><small>Расписание встреч на ветку</small><div class="row">
    ${[2,8,30].map(v=>btn(v+(v===2?' встречи':' встреч'),'length:'+v,'','type="button"')).join('')}</div></div>
  <div class="schedule">${n('Эпизодов всего','count',count,1,100)}${n('Шаг встреч','cadence',2,1,20)}
  ${n('До курса','baseline',1,0,99)}${n('После курса','followup',1,0,99)}</div>
  <small>Шаг 2 означает одну встречу на каждые два эпизода курса. Вне курса жизнь продолжается без встреч.</small>
  ${engineSelect(available,mass)}
  ${mass?n('Парных стартов на выборку','repeats',1,1,50):`<input type="hidden" name="repeats" value="1">
    <label class="row"><input type="checkbox" name="neutral"> Отключить перенос опыта</label>`}
  <div class="detail forecast"></div>
  <button class="primary" type="submit">${mass?'Сохранить серию':'Создать 8 веток'}</button>
  <output role="status"></output>`
}
function updatePlan(form){
  const f=form.elements
  for(const button of form.querySelectorAll('.coursePresets button')){
    const preset=scheduleFor(button.dataset.go.split(':')[1])
    button.setAttribute('aria-pressed',String(Object.entries(preset).every(([k,v])=>Number(f[k].value)===v)))
    button.disabled=!!f.parent?.value
  }
  const n=+f.count.value, course=n-f.baseline.value-f.followup.value
  const visits=Math.ceil(course/f.cadence.value),mass=form.id==='series'
  const invalid=mass&&f.order.value==='discover'&&visits<2?'Для подбора по этапам нужны две встречи в каждой жизни с курсом.':!Number.isFinite(visits)||visits<=0?'Проверьте длину курса и шаг встреч.':mass&&f.order.value==='adaptive'&&f.local.value!=='agents'?'Для подбора по состоянию выберите диалог агентов.':course<1?'Оставьте хотя бы один эпизод для курса.':
    mass&&f.window.value==='после'&&+f.followup.value===0?'Добавьте эпизоды после курса.':
    f.local.value&&!f.model.value?'Выберите доступную модель.':''
  form.querySelector('.modelChoice').hidden=!f.local.value
  const total=n*8*(mass?3*f.repeats.value:1)
  const calls= (f.local.value==='agents'?32*n+100*visits:16*n+14*visits)*(mass?3*f.repeats.value:1)
  form.querySelector('.forecast').textContent=invalid||(
    'Встреч на ветку с терапией · '+visits+'. Всего событий · '+total.toLocaleString('ru-RU')+(mass?' в трёх выборках':'')+
    (f.local.value?' · до '+calls.toLocaleString('ru-RU')+' решений до повторного использования совпадающих ответов. '+(calls>1200?'Может занять часы или дни.':''):' · только правила'))
  form.querySelector('[type=submit]').disabled=!!invalid
}
function research(){
  return studiesPage(batch,catalog,inputs,names(),header)
}
function restorePlan(){
  const form=$('#series')
  if(!form)return
  form.elements.parent.value=''
  $('#priorNotice').hidden=true
  if(batch&&!batch.model)form.elements.local.value=''
  if(batch)for(const [k,v] of Object.entries(batch.params))if(form.elements[k])form.elements[k].value=v
  updatePlan(form)
}
document.addEventListener('input',ev=>{
  const t=ev.target
  if(t.id==='seek'){
    clearTimeout(timer)
    t.previousElementSibling.textContent=time(+t.value*5)
    t.setAttribute('aria-valuetext','Реплика '+(+t.value+1)+' из '+(+t.max+1))
  }
  if(t.id==='scrub'){
    t.nextElementSibling.textContent='№ '+(+t.value+1)+' / '+run.count
    t.setAttribute('aria-valuetext','Эпизод '+(+t.value+1)+' из '+run.count)
  }
  if(['create','series'].includes(ev.target.form?.id))updatePlan(ev.target.form)
})
document.addEventListener('pointerdown',ev=>{
  if(ev.target.id==='seek'&&playing){
    clearTimeout(timer)
    const resume=()=>{
      window.removeEventListener('pointerup',resume)
      window.removeEventListener('pointercancel',resume)
      requestAnimationFrame(()=>{if(playing&&ev.target.isConnected)show()})
    }
    window.addEventListener('pointerup',resume)
    window.addEventListener('pointercancel',resume)
  }
})
function popup(title,body){
  modal.innerHTML=`<div class="stack"><div class="row between"><h2>${title}</h2>${btn('✕','close','','aria-label="Закрыть"')}</div>${body}</div>`
  if(!modal.open)modal.showModal()
  modal.scrollTop=0
}
$('#new').onclick=()=>{
  pause()
  if(pending)return popup('Расчёт продолжается','Дождитесь сохранения или остановите расчёт вверху страницы.')
  show()
  popup('Новый опыт','<form id="create" class="stack">'+inputs(false)+'</form>')
  updatePlan($('#create'))
}
function reset(){step=0;selected=method?'Клиент':'Видение'}
async function loaded(job){
  catalog=await api('studies')
  if(job.series){batch=await api('study/'+job.result);page=5}
  else{
    data.files=(await api('data')).files
    run=await api('run/'+job.result)
    remember(run)
    page=method=0
    day=Math.max(0,run.branches[0].episodes.findIndex(e=>e.frames.length))
    reset()
  }
  modal.close();show();window.scrollTo(0,0)
}
const tasks=monitor(api,popup,loaded)
document.addEventListener('toggle',event=>{
  if(event.target.matches?.('.turnStudy')&&event.target.isConnected&&!event.target.open){
    const u=new URL(location.href)
    u.searchParams.delete('turn')
    history.replaceState(null,'',u)
  }
  if(!event.target.matches?.('.allVisits')||!event.target.isConnected)return
  const u=new URL(location.href)
  if(event.target.open)u.searchParams.set('curves','1')
  else {u.searchParams.delete('curves');u.searchParams.delete('turn')}
  history.replaceState(null,'',u)
},true)
document.onclick=async ev=>{
  const b=ev.target.closest('[data-go]')
  if(!b)return
  const [action,a,d,f]=b.dataset.go.split(':')
  const active=playing
  pause()
  if(action==='length'){
    for(const [k,v] of Object.entries(scheduleFor(a)))b.form.elements[k].value=v
    return updatePlan(b.form)
  }
  if(action==='allCurves'||action==='oneCurve')return expandCurves(api,run,metric,action==='allCurves')
  if(action==='curvePoint'){
    const u=new URL(location.href)
    u.searchParams.delete('curves')
    u.searchParams.delete('turn')
    history.replaceState(null,'',u)
    method=+a;day=+d;reset();show()
    $('.chart').scrollIntoView({block:'start'})
    return
  }
  if(action==='axis'){
    byVisit=a==='visits'
    page=4
    show()
    if(b.closest('.origin'))window.scrollTo(0,0)
    else $('.axisPick [aria-pressed=true]').focus({preventScroll:true})
    return
  }
  if(action==='saveObservations')return downloadEvidence(run,method,day)
  if(action==='observe'){
    const scroll=$('.obsMenu').scrollTop
    observation=a
    show()
    $('.obsMenu').scrollTop=scroll
    $('.obsMenu [aria-pressed=true]').focus({preventScroll:true})
    if(matchMedia('(max-width:850px)').matches)$('#obsBody').scrollIntoView({block:'start'})
    return
  }
  if(action==='close')return modal.close()
  if(['finished','resumeTask','pauseTask'].includes(action))return tasks.control(action,a)
  if(action==='archiveList'){
    catalog=await api('studies')
    data.files=(await api('data')).files
    return popup('Архив лаборатории',archiveList(catalog,data.files,recordName))
  }
  if(action==='continueStudy'){
    const form=$('#series')
    restorePlan()
    form.elements.parent.value=batch.id
    form.elements.seed.value=batch.first+batch.params.repeats
    $('#priorNotice').hidden=false
    updatePlan(form)
    form.scrollIntoView({block:'start'})
    return
  }
  if(action==='clearPrior'||action==='order'){
    $('#series').elements.parent.value=''
    $('#priorNotice').hidden=true
    if(action==='clearPrior')return updatePlan($('#series'))
  }
  if(action==='order'){
    const form=$('#series')
    if(a==='adaptive')form.elements.local.value='agents'
    form.elements.order.value=a
    updatePlan(form)
    return
  }
  if(action==='file')return loaded({result:data.files[+a]})
  if(action==='report')return loaded({series:true,result:a})
  if(action==='jumpStudy'||action==='firstVisit'){
    if(action==='jumpStudy')batch=await api('study/'+a)
    run=await api('study/'+batch.id+'/validation/'+batch.first)
    method=page=0;day=Math.max(0,run.branches[0].episodes.findIndex(e=>e.frames.length))
    reset()
    step=Math.max(0,episode().frames.findIndex(x=>x.figures&&x.wave!=null&&x.draw))
    modal.close();show();window.scrollTo(0,0);return
  }
  if(action==='review'||action==='reviewLast')return review(run,popup,action==='reviewLast')
  if(action==='compare'){day=+a;page=3;reset();window.scrollTo(0,0)}
  if(action==='blind')return blind(popup,api,available)
  if(action==='abort'){pending?.abort();return}
  if(action==='backStudy'){batch=await api('study/'+run.study);page=5}
  if(action==='perception'){
    const target=$('#perceptionResults')
    if(target.childElementCount){
      target.hidden=!target.hidden
    }else{
      b.disabled=true
      target.textContent='Загружаем результаты…'
      try{target.innerHTML=perceptionReport(await api('empathy-summary.json'))}
      catch(error){target.textContent=error.message;return}
      finally{b.disabled=false}
    }
    b.textContent=target.hidden?'Открыть контрольные пробы':'Свернуть результаты'
    b.setAttribute('aria-expanded',String(!target.hidden))
    return
  }
  if(action==='auditPlans'){
    const target=$('#planResults')
    b.disabled=true
    try{await auditPlans(batch,api,target)}
    catch(error){target.textContent=error.message}
    finally{b.disabled=false}
    return
  }
  if(action==='showPlan'){
    const current=batch
    const record=await api('study/'+current.id+'/validation/'+d)
    if(current!==batch||page!==5)return
    run=record;method=+a;day=+f;page=0;reset()
    step=episode().frames.length-1
    selected='Клиент'
    show()
    $('.course7').open=true
    $('[data-decision]').scrollIntoView({block:'center'})
    return
  }
  if(action==='patterns'){
    const target=$('#transitions'),current=batch
    b.disabled=true
    target.textContent='Сверяем записи и ищем повторные ситуации…'
    try{
      const report=await api('study/'+current.id+'/patterns')
      target.innerHTML=transitions(current,report)
    }catch(error){target.textContent=error.message}
    finally{b.disabled=false}
    return
  }
  if(action==='example'){
    run=await api('study/'+batch.id+'/validation/'+d)
    method=+a;day=Number(f)-1;page=3;reset();window.scrollTo(0,0)
    show()
    return trace(method,day)
  }
  if(action==='check'){
    b.disabled=true
    const out=$('#verified')
    out.textContent='Сверяем таблицу с записями…'
    try{
      const check=await api('study/'+batch.id+'/check')
      out.textContent='Подтверждено записей — '+check.recordings+', событий — '+check.events+'. '+(check.same_code?'Код и досье совпадают.':'Код или досье изменились после расчёта.')
    }catch(error){out.textContent=error.message}
    finally{b.disabled=false}
    return
  }
  if(action==='inspect'){
    const index=Number($('#trial').value)
    const p=$('#part').value
    run=await api('study/'+batch.id+'/'+p+'/'+(p==='training'?batch.params.seed+index:batch.first+index))
    method=0;page=0;day=Math.max(0,run.branches[0].episodes.findIndex(e=>e.frames.length))
    reset();step=Math.max(0,episode().frames.findIndex(x=>x.figures&&x.wave!=null&&x.draw))
    window.scrollTo(0,0)
  }
  if(action==='trial'){
    const part=$('#part').value,sample=batch.sample[+$('#trial').value]
    run=await api('study/'+batch.id+'/'+part+'/'+(part==='training'?batch.params.seed+Number($('#trial').value):sample.seed))
    method=6;day=part==='validation'?(sample.first||1)-1:0;page=3;reset();window.scrollTo(0,0)
  }
  if(action==='page'){
    page=+a;window.scrollTo(0,0)
    if(page===5){
      catalog=await api('studies')
      if(run.study&&batch?.id!==run.study)batch=await api('study/'+run.study)
      else if(!batch&&catalog.find(s=>!s.invalid))batch=await api('study/'+catalog.find(s=>!s.invalid).id)
    }
  }
  if(action==='play'){
    if(step===frameData().frames.length-1)reset()
    playing=!active
  }
  if(action==='jump'){day=+a;reset()}
  if(action==='step'){step=+a;selected=frameData().f.role;if(b.closest('.course7'))$('#viewer').scrollIntoView({block:'start'})}
  if(action==='actor'){selected=a;playing=active}
  if(action==='guide'){
    if(page===0)show()
    const archive=page===0&&run.version<3?'<p>Это архив старой версии. Ниже описана текущая модель.</p>':''
    return popup('Как устроена ветка',archive+guide(+a)+btn('Открыть ветку','open:'+a+':'+day,'primary'))
  }
  if(action==='cycle'){method=+a;day=+d;reset();page=1;cycleFocus=6;modal.close();window.scrollTo(0,0)}
  if(action==='source'){
    const c=data.document.items.find(x=>x.id===a)
    return popup(c.id+' · '+c.kind,info(c.period,c.text)+info('Страница PDF · '+c.page,data.document.citation)+`<a href="${data.document.url}#page=${c.page}" target="_blank" rel="noreferrer">Открыть источник ↗</a>`)
  }
  if(action==='open'){window.scrollTo(0,0);method=+a;day=+d;step=Number(f||0);selected=frameData().f.role;page=0;modal.close()}
  if(action==='trace')return trace(+a,+d)
  if(action==='repeat'||action==='prepare'){
    if(action==='repeat'&&batch.model){
      const form=$('#series')
      restorePlan()
      form.elements.seed.value=batch.first+Number(batch.params.repeats)
      form.scrollIntoView({block:'start'})
      updatePlan(form)
      form.querySelector('output').textContent='Новый диапазон готов. Проверьте объём перед запуском.'
      return
    }
    if(batch.first+batch.params.repeats>1e9)return popup('Начальное число','Для новой серии задайте число меньше миллиарда.')
    const params=batch.params
    restorePlan()
    const form=$('#series')
    for(const [k,v] of Object.entries(params))if(form.elements[k])form.elements[k].value=v
    form.elements.seed.value=batch.first+Number(params.repeats)
    if(action==='prepare'){
      const order=[...batch.candidate]
      if(a==='reverse')order.reverse()
      form.elements.order.value=order.join('')
      updatePlan(form)
      form.elements.order.focus()
      form.scrollIntoView({block:'start'})
      return
    }
    return form.requestSubmit()
  }
  show()
}
document.onchange=async({target:t})=>{
  if(t.id==='visitPoint'){
    day=+t.value;reset();show()
    return $('#visitPoint').focus({preventScroll:true})
  }
  if(t.id==='visit'&&t.value!==''){pause();day=+t.value;reset();return show()}
  if(t.id==='part'){
    $('#trial').innerHTML=batch.sample.map((s,i)=>'<option value="'+i+'">№'+(t.value==='training'?batch.params.seed+i:s.seed)+'</option>').join('')
    return
  }
  if(t.id==='studyPick'){
    batch=t.value?await api('study/'+t.value):null
    return show()
  }
  if(t.id==='observationPick'){
    observation=t.value
    show()
    $('#observationPick').focus({preventScroll:true})
    return
  }
  if(t.id==='turnPick')return changeTurn(run,t)
  if(t.id==='metric'){metric=t.value;return show()}
  if(t.id==='scrub'){
    day=+t.value;reset();show()
    return $('#scrub').focus({preventScroll:true})
  }
  if(!['archive','day','method','speed','seek'].includes(t.id))return
  if(t.id!=='speed')pause()
  if(t.id==='archive'){run=await api('run/'+data.files[t.value]);remember(run);day=0;reset()}
  if(t.id==='day'){day=+t.value;reset()}
  if(t.id==='method'){method=+t.value;reset()}
  if(t.id==='speed')speed=+t.value
  if(t.id==='seek'){step=+t.value;selected=frameData().f.role}
  show()
  if(t.id==='seek')$('#seek').focus({preventScroll:true})
}
async function live(values, form,signal){
  const panel=document.createElement('section')
  panel.className='stack live'
  panel.innerHTML='<button data-go="abort" type="button">Остановить расчёт</button><progress></progress><b>Подключение к локальной модели…</b><div class="stack"></div>'
  form.append(panel)
  const progress=panel.querySelector('progress'),last=panel.querySelector('div')
  progress.max=8*Number(values.count)
  const response=await fetch('/live',{signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)})
  if(!response.ok)throw Error('Не удалось запустить диалог')
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let text=''
  for(;;){
    const {value,done}=await reader.read()
    if(done)throw Error('Диалог прерван до сохранения')
    text+=value
    const rows=text.split('\n')
    text=rows.pop()
    for(const row of rows){
      const event=JSON.parse(row)
      if(event.error)throw Error(event.error)
      if(event.saved)return api('run/'+event.saved)
      $('#jobText').textContent=event.branch+' · Эпизод '+(event.day+1)+' / '+values.count
      progress.value=event.method*Number(values.count)+event.day
      panel.querySelector('b').textContent=event.branch+' · Эпизод '+(event.day+1)+' · '+event.phase
      const div=document.createElement('div')
      div.innerHTML='<small>'+esc(event.role)+' · '+esc(event.voice)+'</small><p>'+esc(event.line)+'</p>'
      last.append(div)
      if(last.children.length>3)last.firstChild.remove()
      if(modal.open&&form.isConnected)modal.scrollTop=modal.scrollHeight
    }
  }
}
document.onsubmit=async ev=>{
  ev.preventDefault()
  const form=ev.target,values=Object.fromEntries(new FormData(form)),out=form.querySelector('output')
  if(pending)return
  if(values.local==='agents'){
    const submit=form.querySelector('[type=submit]')
    submit.disabled=true
    try{
      await api('jobs',{...values,series:form.id==='series'})
      tasks.show()
    }catch(error){out.textContent=error.message}
    finally{submit.disabled=false}
    return
  }
  const controls=form.querySelectorAll('input,select,button')
  controls.forEach(c=>c.disabled=true)
  const task=pending=new AbortController()
  const bar=document.createElement('div')
  bar.id='job'
  bar.innerHTML='<span id="jobText">Идёт расчёт…</span><button>Остановить</button>'
  bar.querySelector('button').onclick=()=>task.abort()
  document.querySelector('header').after(bar)
  out.textContent='Идёт моделирование…'
  try{
    if(form.id==='series'){
      batch=await calculate(values,$('#jobText'),task.signal)
      catalog=await api('studies')
    }else{
      form.querySelector('.live')?.remove()
      const result=values.local?await live(values,form,task.signal):await api('new',values)
      data.files.unshift(result.id)
      remember(result)
      if(!form.isConnected||!modal.open){
        if(page===2)show()
        return
      }
      run=result
      page=method=day=0
      reset()
      modal.close()
    }
    show()
  }catch(err){
    const text=err.name==='AbortError'?'Расчёт остановлен.':err.message
    if(!form.isConnected||form.id==='create'&&!modal.open)popup('Статус опыта',esc(text))
    out.textContent=text
    form.querySelector('.live')?.remove()
  }finally{
    pending=null;bar.remove()
    controls.forEach(c=>c.disabled=false)
    if(form.isConnected)updatePlan(form)
  }
}
try{
  ;[data,catalog,available]=await Promise.all([api('data'),api('studies'),api('models').catch(()=>({}))])
  const url=new URL(location.href)
  const record=url.searchParams.get('record')
  const study=url.hash!=='#research'&&record?.startsWith('study/')?record.split('/')[1]:url.searchParams.get('study')
  const stored=catalog.find(s=>!s.invalid&&s.id===study)||catalog.find(s=>!s.invalid)
  if(stored)batch=await api('study/'+stored.id)
  const isTrial=/^study\/[0-9a-f]{32}\/(validation|training|neutral)\/\d+$/.test(record)
  const recent=catalog.find(s=>!s.invalid&&s.model&&s.version>=6)
  const latest=data.files[0]?.slice(0,15)
  const studyDate=recent?.date.slice(0,19).replaceAll('-','').replaceAll(':','').replace('T','-')
  const defaultTrial=!record&&!study&&recent&&(!latest||studyDate>latest)
  run=await api(defaultTrial?'study/'+recent.id+'/validation/'+(recent.params.seed+recent.params.repeats):isTrial?record:'run/'+(data.files.includes(record)?record:data.files[0]))
  page=['','map','history','lives','analytics','research'].indexOf(url.hash.slice(1))
  if(page<0)page=0
  if(page===4&&Object.hasOwn(metrics,url.searchParams.get('metric')))metric=url.searchParams.get('metric')
  const requested=Number(url.searchParams.get('episode'))-1
  if(Number.isInteger(requested)&&requested>=0&&requested<run.count)day=requested
  const branch=Number(url.searchParams.get('branch'))
  if(Number.isInteger(branch)&&branch>=0&&branch<run.branches.length)method=branch
  if(page===0&&!url.searchParams.has('episode')){
    day=Math.max(0,run.branches[method].episodes.findIndex(e=>e.frames.length))
  }
  reset()
  if(defaultTrial&&page===0&&!url.searchParams.has('episode')){
    step=Math.max(0,episode().frames.findIndex(x=>x.figures&&x.wave!=null&&x.draw))
    if(step)selected=frameData().f.role
  }
  const frame=Number(url.searchParams.get('frame'))-1
  if(Number.isInteger(frame)&&frame>0&&frame<episode().frames.length+(episode().exchange?.length||2)){
    step=frame;selected=frameData().f.role
  }
  window.addEventListener('hashchange',()=>{
    const index=['','map','history','lives','analytics','research'].indexOf(location.hash.slice(1))
    if(index>=0){pause();page=index;show();window.scrollTo(0,0)}
  })
  remember(run)
  // Fetch only the most recent small set of archives for the selector.
  for(const k of data.files.slice(1,5)){
    api('run/'+k).then(r=>{
      remember(r)
      const option=$('#archive')?.querySelector('option[value="'+data.files.indexOf(k)+'"]')
      if(option)option.textContent=recordName(k)
    }).catch(()=>{})
  }
  const requestedReview=url.searchParams.get('review')
  if((requestedReview==='last'||requestedReview==='first')&&record===run.id&&run.autonomous){
    main.textContent='Разметка реплик. После закрытия окна откроется лаборатория с кодами ответов.'
    modal.addEventListener('close',()=>{
      const u=new URL(location.href)
      u.searchParams.delete('review')
      history.replaceState(null,'',u)
      show()
    },{once:true})
    review(run,popup,requestedReview==='last')
  }else{
    show()
    if(page===4&&byVisit&&url.searchParams.get('curves')==='1'){
      const dest=$('.turnStudy[open]')||$('.allVisits')
      dest?.scrollIntoView({block:'start'})
    }
    const symbols=url.searchParams.get('symbols')
    if(page===5&&['early','late','association'].includes(symbols)){
      const panel=$('#symbolStudy')
      panel.open=true
      panel.querySelector('[data-symbols="'+symbols+'"]').click()
      panel.scrollIntoView({block:'start'})
    }
    const job=url.searchParams.get('job')
    if(job&&/^[0-9a-f]{32}$/.test(job)){
      pause()
      tasks.show(job)
      modal.addEventListener('close',()=>{
        const u=new URL(location.href)
        u.searchParams.delete('job')
        history.replaceState(null,'',u)
      },{once:true})
    }
  }
}catch(e){main.textContent=e.message;console.error(e)}
