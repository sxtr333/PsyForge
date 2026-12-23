// Descriptive evidence on a prefix of one matched simulation. No clinical scores.
const esc = v => String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const phases=['до','курс','после']
const phasesRu=['До курса','Во время','После курса']
const refused=['Сотрудник отклонил просьбу о выходе.','Коллега не готов подменить Энди в выходной.']
const boundary=['Мать просит не звонить ей до вечера.','Отец прерывает трудный разговор.']
const final=e=>e.exchange.at(-2).intent
const support=e=>final(e)==='Поддержать'
const insists=e=>e.action==='Настаивать'
const trust=e=>e.trust[1]-e.trust[0]
const shift=(a,b)=>a+' → '+b
const only=(eligible,hit)=>eligible?hit:null

// A null marks an episode outside the denominator. The order follows the original concept.
export const indicators=[
  ['recovery','Эмоциональная устойчивость','Напряжение снизилось за интервал после разговора',
    'Сравниваем состояние сразу после ответа и к концу интервала. На расчёт влияют фон и время.',
    e=>e.after.stress<e.interval.immediate],
  ['rethink','Саморефлексия','Энди сменил действие во второй реплике',
    'Только разговоры, где Энди отвечал дважды. Смена кода не доказывает осознанности.',
    e=>only(e.exchange.length===4,e.action!==final(e))],
  ['past','Отношение к прошлому','Появилась новая трактовка воспоминания',
    'Только эпизоды с извлечёнными воспоминаниями. Одна или несколько переоценок считаются один раз.',
    e=>only(e.memories.length>0,e.memories.some(m=>!!m.revision))],
  ['parents','Отношения с родителями','Последнее действие — поддержка матери или отца',
    'Только контакты с родителями. Один вид ответа не измеряет близость.',
    e=>only(['Мать','Отец'].includes(e.who),support(e))],
  ['responsibility','Ответственность','Последнее действие — признание ошибки',
    'Код модели во всех разговорах. Проверьте согласие со словами Энди и обстоятельствами.',
    e=>final(e)==='Признать ошибку'],
  ['empathy','Эмпатия','Последнее действие — поддержка собеседника',
    'Все разговоры, включая контакты с родителями. Этот код не измеряет точность распознавания чужих чувств.',support],
  ['refusal','Реакция на отказ','Энди сразу настаивал после отказа',
    'Два события в календаре — отклонение просьбы о выходе и отказ коллеги подменить Энди.',
    e=>only(refused.includes(e.event),insists(e))],
  ['impulse','Контроль импульсов','Энди взял паузу при защитном импульсе',
    'Только ситуации, в которых симулятор предположил защитный импульс до ответа. Проверяем первое действие.',
    e=>only(e.inner.defense!=='явного импульса нет',e.action==='Взять паузу')],
  ['boundaries','Чужие границы','Энди сразу настаивал после просьбы о дистанции',
    'Мать просит не звонить до вечера или отец прерывает разговор. По реплике проверьте, о чём настаивал Энди.',
    e=>only(boundary.includes(e.event),insists(e))],
  ['relations','Выстраивание отношений','При повторном контакте выросло доверие собеседника',
    'Учитываем контакты начиная со второго с каждым собеседником. Доверие другой стороны рассчитывается по правилам.',
    e=>only(e.counterpart.encounters>1,trust(e)>0)],
  ['persist','Устойчивость новой реакции','После смены действия Энди повторил новый выбор',
    'Три контакта с тем же человеком по той же теме. В первых двух коды различаются. Сравниваем первые ответы во втором и третьем.',
    (e,ctx)=>only(ctx.changed,e.action===ctx.previous)],
  ['belief','Возврат убеждения','Ожидание отказа вернулось к исходному уровню или пересекло его',
    'Начало эпизода должно отличаться от старта записи. Пересечение численного уровня не означает возврата прежнего поступка.',
    (e,ctx)=>only(e.before.rejection!==ctx.initial,(e.before.rejection-ctx.initial)*(e.after.rejection-ctx.initial)<=0)],
  ['risk','Неблагоприятная динамика','Напряжение выросло и доверие собеседника снизилось',
    'Оба изменения в одном эпизоде. Признак возможен и без встреч. Причину ухудшения нужно исследовать отдельно.',
    e=>e.after.stress>e.before.stress && trust(e)<0]
]

export function observations(events,day){
  const prefix=events.slice(0,day+1)
  if(!prefix.length||prefix.some(e=>!e.inner||!e.interval||!e.exchange||!e.counterpart))return null
  const initial=prefix[0].before.rejection
  const history=new Map()
  const rows=prefix.map((e,i)=>{
    const topic=JSON.stringify([e.who,e.anchor])
    const prior=history.get(topic)||[]
    const previous=prefix[prior.at(-1)]?.action
    const changed=prior.length>=2&&previous!==prefix[prior.at(-2)].action
    const signals=Object.fromEntries(indicators.map(([key,,,,test])=>[key,test(e,{previous,changed,initial})]))
    const references=changed?prior.slice(-2):[]
    prior.push(i)
    history.set(topic,prior)
    return {index:i,phase:e.phase,signals,references}
  })
  const summary=Object.fromEntries(indicators.map(([key])=>[key,['all',...phases].map(phase=>{
    const eligible=rows.filter(r=>(phase==='all'||r.phase===phase)&&r.signals[key]!==null)
    return {phase,n:eligible.length,hits:eligible.filter(r=>r.signals[key]).length}
  })]))
  return {rows,summary,initial}
}

export function evidence(run,method,day){
  if(!Number.isInteger(day)||day<0||day>=run.count||!run.autonomous||run.version<7)return null
  const selected=observations(run.branches[method].episodes,day)
  const control=method===7?null:observations(run.branches[7].episodes,day)
  if(!selected||method!==7&&!control)return null
  return {schema:1,record:run.id,seed:run.seed,engine:run.version,method,through:day+1,
    columns:indicators.map(([key,label,observation,rule])=>({key,label,observation,rule})),selected,control}
}

function jump(method,index,label){
  return `<button type="button" class="link" data-go="trace:${method}:${index}">${esc(label)}</button>`
}
function line(method,index,e,position,label){
  const turn=e.exchange[position]
  return `<div class="observationLine">
    <button type="button" class="link" data-go="open:${method}:${index}:${e.frames.length+position}">${label} · ${esc(turn.intent)} ↗</button>
    <p>«${esc(turn.line)}»</p></div>`
}

export function decisionLines(method,index,e,metric){
  if(!e.inner||!e.exchange)return `<p>Энди — «${esc(e.line)}»</p>`
  const finalTurn=e.exchange.length-2
  const shared=['insight','accountability'].includes(metric)
  const skill=Object.hasOwn({pause:1,check:1,insight:1,regulate:1,empathy:1,accountability:1,negotiation:1},metric)
  return `<div class="mindGrid">${line(method,index,e,0,finalTurn?'Первый ответ':'Ответ Энди')}
    ${finalTurn?line(method,index,e,finalTurn,'Последний ответ'):''}</div>
    ${skill?'<small>Для этой шкалы учитывается последнее действие Энди. '+(shared?'Обе шкалы «Осмысление» и «Признание ошибок» используют один код «Признать ошибку». Они не дают двух независимых свидетельств.':'Проверяйте код по тексту реплики.')+'</small>':''}`
}

function basis(key,row,events,method,initial){
  const e=events[row.index]
  const link=i=>Number.isInteger(i)&&i>=0&&i<row.index?jump(method,i,'№ '+(i+1)):''
  if(key==='past')return e.memories.map(m=>`<div class="row wrap"><small>Воспоминание</small>${link(m.day)}
    ${m.revision?'Повод пересмотра '+link(m.evidence):'Без переоценки'}</div>`).join('')
  if(key==='persist')return `<div class="row wrap">Предыдущие действия ${row.references.map(i=>
    link(i)+' '+esc(events[i].action)).join(' → ')} → ${esc(e.action)}</div>`
  if(key==='belief')return 'Ожидание отказа · '+esc(shift(e.before.rejection,e.after.rejection))+' · На старте '+esc(initial)
  if(key==='impulse')return 'Защитный импульс · '+esc(e.inner.defense)
  if(key==='recovery')return 'Напряжение · '+esc(shift(e.interval.immediate,e.after.stress))+' за '+esc(e.interval.days)+' дн.'
  if(key==='relations'||key==='risk')return 'Доверие собеседника · '+esc(shift(...e.trust))+
    (key==='risk'?' · Напряжение Энди · '+esc(shift(e.before.stress,e.after.stress)):'')
  return ''
}

const count=c=>c.n?c.hits+' из '+c.n:'Нет случаев'
const abbrev=c=>c.n?c.hits+' / '+c.n:'—'
function phaseRow(label,counts,control){
  return `<div class="obsTrack ${control?'obsControl':''}"><b>${esc(label)}</b>
    ${counts.slice(1).map(c=>`<div><span>${count(c)}</span><div class="bar"><i style="width:${c.n?100*c.hits/c.n:0}%"></i></div></div>`).join('')}</div>`
}
function examples(key,events,summary,method,name){
  const rows=summary.rows.filter(r=>r.signals[key]!==null)
  if(!rows.length)return `<div class="detail"><b>${esc(name)}</b> · До выбранного эпизода подходящих случаев нет.</div>`
  return `<details class="obsCases" ${method===7?'':'open'}>
    <summary>${esc(name)} · ${count(summary.summary[key][0])} · Проверить реплики</summary>
    ${rows.map(row=>{
      const i=row.index,e=events[i],hit=row.signals[key]
      const reason=basis(key,row,events,method,summary.initial)
      const position=['parents','empathy','responsibility','relations','risk','recovery','belief'].includes(key)?e.exchange.length-2:0
      return `<article class="detail stack" data-episode="${i+1}" data-hit="${hit}">
        <div class="row wrap">${jump(method,i,'№ '+(i+1)+' · День '+e.date)}<small>${esc(phasesRu[phases.indexOf(e.phase)])}</small>
          <span class="obsMark">${hit?'Условие выполнено':'Условие не выполнено'}</span></div>
        <b>${esc(e.event)}</b>${reason?'<div>'+reason+'</div>':''}
        ${key==='rethink'?decisionLines(method,i,e):line(method,i,e,position,e.exchange.length===2?'Ответ Энди':position?'Последний ответ':'Первый ответ')}
      </article>`
    }).join('')}
  </details>`
}

export function behaviorPanel(run,method,day,chosen){
  const report=evidence(run,method,day)
  if(!report)return ''
  const {selected,control}=report
  const [key,label,observation,rule]=indicators.find(([k])=>k===chosen)||indicators[0]
  const branch=run.branches[method],base=run.branches[7]
  return `<section class="box pad stack patient" id="observations">
    <div class="row between wrap">
      <div><div class="eyebrow">До эпизода № ${day+1} включительно · Старт ${esc(run.seed)}</div>
       <h2>Как менялось поведение</h2></div>
      <div class="row wrap">${day===run.count-1?'<button type="button" data-go="reviewLast">Разметить последние ответы</button>':'<small>Разметка доступна на последнем эпизоде.</small>'}
       <button type="button" data-go="saveObservations">Скачать наблюдения JSON</button></div>
    </div>
    <p>Выберите показатель. В каждой строке видно, сколько раз появился признак и сколько было подходящих ситуаций. Прочерк означает, что таких ситуаций пока не было. Коды присваивает модель, их стоит сверить с репликами.</p>
    <details class="codingNote"><summary>Почему стоит проверить коды вручную?</summary>
      <p>В отдельной проверке трёх записей вторая модель согласилась с первой в 9 из 69 оценённых последних ответов. Ещё в двух случаях она воздержалась. Мы не знаем, какая из моделей права.</p>
      ${day===run.count-1&&run.id?`<a href="/?record=${encodeURIComponent(run.id)}&review=last" target="_blank" rel="noopener">Открыть разметку без предварительного показа записи ↗</a>
      <small>Для независимой проверки откройте ссылку в отдельном профиле браузера. Черновики хранятся локально.</small>`:''}
    </details>
    <div class="obsLayout">
      <label class="obsPick">Показатель · ветка до выбранного эпизода
        <select id="observationPick">${indicators.map(([k,title])=>`<option value="${k}" ${k===key?'selected':''}>${title} · ${abbrev(selected.summary[k][0])}</option>`).join('')}</select>
      </label>
      <div class="obsMenu" role="group" aria-label="Показатели поведения">
        <div class="row between"><small>Показатель</small><small>Ветка · всего</small></div>
        ${indicators.map(([k,title])=>`<button type="button" data-go="observe:${k}" aria-pressed="${key===k}">
          <span>${title}</span><b>${abbrev(selected.summary[k][0])}</b></button>`).join('')}
      </div>
      <div class="stack obsBody" id="obsBody" tabindex="-1">
        <div class="eyebrow">${label}</div><h3>${observation}</h3>
        <p>${rule}</p>
        <div class="obsTable">
          <div class="obsTrack obsLabels"><small>Ветка</small>${phasesRu.map(x=>'<small>'+x+'</small>').join('')}</div>
          ${phaseRow(branch.name,selected.summary[key],false)}
          ${control?phaseRow(base.name,control.summary[key],true):''}
        </div>
        <small>Наблюдения в симуляции. Число подходящих случаев может различаться. Разница долей сама по себе не доказывает влияния терапии.</small>
        ${examples(key,branch.episodes,selected,method,branch.name)}
        ${control?examples(key,base.episodes,control,7,base.name):''}
      </div>
    </div>
  </section>`
}

export function downloadEvidence(run,method,day){
  const data=evidence(run,method,day)
  if(!data)return
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}))
  const a=document.createElement('a')
  a.href=url
  a.download='observations-'+run.seed+'-'+method+'-'+(day+1)+'.json'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
