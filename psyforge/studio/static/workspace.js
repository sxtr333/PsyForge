import {outcomeLabel,recordReview} from './course7.js'
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const button=(caption,action,style='')=>`<button type="button" class="${style}" data-go="${action}">${caption}</button>`
const partNames={training:'Подбор',validation:'Проверка',neutral:'Без переноса'}
export const engine=r=>r.model?esc(r.model.replace('qwen2.5:','Qwen 2.5 · ').replace('-instruct','').toUpperCase()):'Правила'
export function origin(run,method,day,page,files=[]){
  const events=run.branches[method].episodes
  const visits=events.flatMap((e,i)=>e.frames.length?[i]:[])
  const last=events.at(-1)
  const title=run.preview?'Предпросмотр подбора · №'+run.seed:run.study?partNames[run.partition]+' · №'+run.seed:'Отдельный опыт · №'+run.seed
  return `<section class="origin row wrap">
    <span class="pill ${run.model?'':'offline'}">${engine(run)}</span>
    <b>${title}</b><span>Эпизод ${day+1} из ${run.count}${last.date?' · до дня '+last.date:''}</span>
    <span class="fill">${run.branches[method].name} · встреч ${visits.length}</span>
    ${page===0&&visits.length?'<select id="visit" aria-label="Перейти ко встрече"><option value="">К встрече…</option>'+visits.map((d,i)=>'<option value="'+d+'">Встреча '+(i+1)+' · эп. '+(d+1)+(events[d].date?' · день '+events[d].date:'')+'</option>').join('')+'</select>':''}
    ${page===0&&visits.length?button('График встреч','axis:visits','link'):''}
    ${page===0&&visits.length<8&&run.id!=='20261222-123932-b8a0c55410aa'&&files.includes('20261222-123932-b8a0c55410aa')?
      '<a class="exampleCourse" href="/?record=20261222-123932-b8a0c55410aa&amp;episode=20&amp;axis=visits&amp;curves=1#analytics">Пример · 8 встреч на ветку</a>':''}
    ${run.study?button('К серии','backStudy','link'):''}${button('Все записи','archiveList','link')}
  </section>`
}
// Sample both branches on the same recorded episodes. Never infer a missing follow-up.
export function visitPoints(run,method,metric){
  const events=run.branches[method].episodes,control=run.branches[7].episodes
  const dates=events.flatMap((e,i)=>e.frames.length?[i]:[])
  if(!dates.length)return []
  function point(index,label,visit=0){
    const key=index<0?'before':'after',i=Math.max(0,index)
    return {index,label,visit,value:events[i][key][metric],base:control[i][key][metric]}
  }
  const points=[point(dates[0]-1,dates[0]?'До':'Старт')]
  dates.forEach((d,i)=>points.push(point(d,'№'+(i+1),i+1)))
  if(events.at(-1).phase==='после')points.push(point(events.length-1,'После'))
  return points
}

export function visitPlot(points,events,day){
  const selected=points.find(p=>p.index===day)
  const meetings=points.filter(p=>p.visit).length
  const x=i=>100*i/(points.length-1)+'%',y=n=>12+(100-n)*1.8
  const grid=[0,25,50,75,100]
  const lines=grid.map(n=>`<line x2="100%" y1="${y(n)}" y2="${y(n)}" stroke="#dee8ed"/>`).join('')
  const paths=['value','base'].map(key=>`<g class="curve-${key}">`+points.slice(1).map((p,i)=>
    `<line x1="${x(i)}" y1="${y(points[i][key])}" x2="${x(i+1)}" y2="${y(p[key])}"/>`).join('')+'</g>').join('')
  const option=p=>`${p.visit?'Встреча '+p.visit:p.label+' курса'} · эп. ${p.index+1}${events[p.index].date?' · день '+events[p.index].date:''}`
  const landmarks=[points[0],points[meetings]]
  if(points.at(-1).label==='После')landmarks.push(points.at(-1))
  const summary=landmarks.map(p=>{
    const name=p.visit?'Встреча №'+p.visit:p.index<0?'Старт':p.label+' курса'
    const content=`<small>${name}</small><span><b>${p.value}</b> <span class="controlKey">${p.base}</span></span>`
    return p.index<0?`<div>${content}</div>`:`<button data-go="jump:${p.index}" aria-pressed="${selected===p}">${content}</button>`
  }).join('')
  const marks=points.map((p,i)=>{
    const active=p===selected,X=x(i)
    const desc=p.index<0?'Начальное состояние':option(p)
    return `<g class="sample${active?' current':''}" ${p.index<0?'':'data-go="jump:'+p.index+'"'}>
      <title>${desc} · ${p.value} · без встреч ${p.base}</title>
      <line x1="${X}" x2="${X}" y1="6" y2="201" stroke="${active?'#536f81':'transparent'}"/>
      <circle cx="${X}" cy="${y(p.value)}" r="${active?7:5}" fill="${active?'#142e47':'#00796c'}" stroke="white" stroke-width="1.5"/>
      <circle cx="${X}" cy="${y(p.base)}" r="3" fill="#ad5927" stroke="white"/>
      <text x="${X}" y="220" text-anchor="middle">${p.label}</text>
      <line x1="${X}" x2="${X}" y1="0" y2="228" stroke="transparent" stroke-width="32"/>
    </g>`
  }).join('')
  return `<div class="visitPlot">
    <svg width="26" height="228" aria-hidden="true">${grid.map(n=>'<text x="0" y="'+(y(n)+4)+'">'+n+'</text>').join('')}</svg>
    <div class="visitPane"><div style="min-width:${(points.length-1)*42+64}px">
      <svg width="100%" height="228" aria-label="Состояние по встречам и контроль, от 0 до 100">${lines}${paths}${marks}</svg>
    </div></div></div>
    <small hidden id="visitScrollHint">Прокрутите график влево или вправо, чтобы увидеть остальные встречи.</small>
    <div class="row wrap between">
      <select id="visitPoint" aria-label="Точка графика встреч">
        ${selected?'':'<option selected disabled value="">Эпизод вне точек графика</option>'}
        ${points.filter(p=>p.index>=0).map(p=>'<option value="'+p.index+'" '+(selected===p?'selected':'')+'>'+option(p)+'</option>').join('')}
      </select>
      <small>Встреч в ветке · ${meetings} · эпизодов после курса · ${events.filter(e=>e.phase==='после').length}</small>
    </div>
    <div class="visitMilestones">${summary}</div>
    <small>Первое число — выбранная ветка, второе — контроль в тот же день.
    ${points[0].index<0?'«Старт» — состояние до первого эпизода.':'«До» — конец последнего эпизода перед курсом.'}
    ${points.at(-1).label==='После'?'«После» — конец последнего эпизода наблюдения.':'Наблюдения после курса нет.'}
    Точки встреч включают последующую бытовую ситуацию в тот же эпизод. Шкала симуляции 0–100. Интервалы по времени могут различаться.</small>
    ${meetings<=2?'<small class="visitHint">Короткий опыт. Для длинной записи в «Новом опыте» выберите 8 или 30 встреч.</small>':''}`
}
export function archiveList(catalog,files,title){
  return `<h3>Серии · ${catalog.length}</h3>
  ${catalog.filter(s=>!s.invalid).map(s=>`<div class="detail stack">
    <div><b>${engine(s)}</b> · старт №${s.params.seed} · ${s.params.count} эпизодов в жизни</div>
    <div class="row wrap">${button('Первая расстановка','jumpStudy:'+s.id,'primary')}${button('Результаты','report:'+s.id)}</div></div>`).join('')}
  <h3>Отдельные опыты · ${files.length}</h3>
  <div class="stack">${files.map((k,i)=>button(esc(title(k)),'file:'+i,'fileLink')).join('')}</div>`
}
export function mindPanel(run,method,day){
  const events=run.branches[method].episodes
  const e=events[day]
  if(!e.memories)return ''
  const past=events.slice(0,day+1)
  return `<section class="box pad stack patient"><div class="row between wrap"><h2>Как менялись ожидания</h2><span class="pill">Гипотезы · 0–100</span></div>
    <div class="mindGrid">${Object.entries(run.profile.beliefs).map(([k,[text,refs]])=>{
      const first=events[0].before[k],current=e.after[k]
      const biggest=past.map((x,i)=>({i,delta:x.after[k]-x.before[k]})).sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta))[0]
      return `<div class="detail stack"><b class="fill">${text}</b>
      <div class="row between"><span>Старт ${first}</span><b>${e.before[k]} → ${current}</b></div>
      <div class="bar"><i style="width:${current}%"></i></div>
      <div class="row wrap">${refs.map(c=>button(c,'source:'+c,'link')).join('')}${button('Сдвиг · №'+(biggest.i+1),'trace:'+method+':'+biggest.i,'link')}</div></div>`
    }).join('')}</div>
    <small>Значения рассчитаны по правилам на основе разговоров. Ссылки ведут к карточкам и эпизоду с самым большим изменением к выбранному дню.</small>
    <h3>Контакты Энди</h3>
    <div class="mindGrid">${Object.entries(run.profile.contacts).map(([who,description])=>{
      const encounters=past.flatMap((x,i)=>x.who===who?[i]:[])
      const last=events[encounters.at(-1)]
      return `<div class="detail stack"><div class="row between"><b>${who}</b><small>${last?'Доверие '+last.trust[1]:'Нет контактов'}</small></div>
      <span class="fill">${description}</span><div class="row wrap">${encounters.slice(-5).map(i=>button('№'+(i+1),'trace:'+method+':'+i)).join('')}</div></div>`
    }).join('')}</div>
    <small>Роли и мотивы собеседников реконструированы. Для каждого показаны последние пять контактов в этой ветке.</small></section>`
}
export function evidence(e,i){
  if(!e.exchange)return ''
  return `<div class="detail stack"><h3>Весь разговор</h3>
    ${e.exchange.map(f=>`<div><small>${f.role} · ${f.feeling} · ${f.intent}</small><p>${esc(f.line)}</p></div>`).join('')}
    <small>Первое действие кодируется отдельно. Последствия относятся к концу диалога. Смысл реплики и код могут расходиться.</small>
    <h3>Что было доступно Энди</h3>
    <p>${e.initial_feeling} → ${e.emotion}</p>
    ${e.memories.map(m=>`<div>${button('Эпизод '+(m.day+1)+' · '+m.age+' дн. назад','trace:'+i+':'+m.day,'link')}${m.event} · ${m.action}</div>`).join('')||'<small>Связанных разговоров ещё нет.</small>'}
    ${(e.reflections||[]).map(m=>'<div>'+button('Слова после встречи №'+(m.day+1),'open:'+i+':'+m.day,'link')+'<p>«'+esc(m.words)+'»</p></div>').join('')}
    ${e.plans.map(p=>button('План из эпизода '+(p.day+1),'open:'+i+':'+p.day)).join('')}
    ${e.session.review?'<b>Задача ведущего</b><p>'+e.session.review+'</p>':''}</div>`
}
export function engineSelect(available,mass){
  const primary='qwen2.5:14b-instruct'
  const known=[primary,'qwen2.5:7b-instruct'].filter(k=>available[k])
  return `<label>Источник диалогов<select name="local"><option value="agents" ${available[primary]?'selected':''}>ИИ · диалог агентов</option>
  <option value="" ${!available[primary]?'selected':''}>Правила · без ИИ</option>
  ${mass?'':'<option value="yes">Сценарий с репликами ИИ · v5</option>'}</select></label>
  <div class="modelChoice"><label>Локальная модель<select name="model">${known.map(k=>'<option>'+k+'</option>').join('')}</select></label>
  <small>${known.length?'Диалог агентов сохраняется в процессе расчёта. Очередь доступна в шапке.':'Нет доступных моделей. Проверьте Ollama.'}</small></div>`
}
// Isolate the live camera and canvas from the archive, even if playback is open.
function livePreview(){
  let module,stamp,context,frame,selected
  function draw(move){
    const {host,positions,state,marker,role}=frame
    module.room(host,positions,state,selected,name=>{
      selected=name
      draw(false)
      Array.from(host.querySelectorAll('.label')).find(b=>b.getAttribute('aria-pressed')==='true')?.focus({preventScroll:true})
    },move,marker,role)
  }
  function clear(){
    module?.stopRoom()
    frame=stamp=context=selected=null
    const preview=document.querySelector('#taskPreview')
    if(preview){preview.hidden=true;preview.replaceChildren()}
  }
  async function show(job){
    const panel=document.querySelector('#taskPreview'),f=job?.live
    if(!f||job.series||!panel||!panel.closest('dialog').open)return clear()
    const group=[job.id,job.method,job.day,f.stage].join(':')
    const key=group+':'+f.seq
    if(stamp===key)return
    module??=await import('./room.js?preview')
    if(!panel.isConnected||!panel.closest('dialog').open)return
    const continuing=group===context&&frame?.host.isConnected
    if(panel.hidden){
      panel.hidden=false
      panel.innerHTML=`<div class="previewTitle"><b></b><small></small></div>
        <div class="stage onAir"><div class="row between overlay"><span class="tag"></span>
        <div class="tools"><button data-camera="-0.15" aria-label="Отдалить">−</button><button data-camera="0.15" aria-label="Приблизить">+</button><button data-camera="reset" aria-label="Исходный вид">↺</button></div></div></div>
        <div class="nowSpeaking" aria-live="polite" aria-atomic="true"><strong></strong><p></p></div>`
      panel.closest('dialog').addEventListener('close',clear,{once:true})
    }
    const host=panel.querySelector('.stage')
    const positions=Object.create(null)
    if(f.stage==='field'){
      for(const [name,p] of Object.entries(f.places))positions[name]=module.fieldPoint(p)
    }else{
      const peer=f.peer
      if(!peer)return clear()
      positions.Клиент={x:-1.55,z:0,look:peer}
      positions[peer]={x:1.55,z:0,look:'Клиент'}
    }
    if(!positions[f.role])return clear()
    const state=continuing?frame.state:{}
    state[f.role]={feel:f.feeling}
    if(!continuing||!positions[selected]||selected===frame.role)selected=f.role
    context=group
    stamp=key
    frame={host,positions,state,marker:f.marker,role:f.role}
    panel.querySelector('.previewTitle b').textContent=job.branch+' · День '+job.date
    panel.querySelector('.previewTitle small').textContent=f.stage==='field'?'Положение в начале раунда':f.stage==='life'?'Жизненное событие':'Встреча'
    panel.querySelector('strong').textContent=f.role+' · '+f.feeling
    panel.querySelector('p').textContent=f.line
    draw(!!continuing)
  }
  return {show,clear}
}
function scalePanel(s){
  if(!s?.state)return ''
  if(s.state==='unavailable')return '<p class="caution">Сводка большой серии временно недоступна. Повторяем чтение.</p>'
  const labels={running:'Идёт расчёт',paused:'На паузе',interrupted:'Процесс остановлен',
    pausing:'Завершаем шаг',between:'Проверяем блок',error:'Ошибка расчёта',done:'Блоки записаны'}
  const num=n=>Number(n).toLocaleString('ru-RU')
  const meter=(title,n,target)=>`<div><div class="row between wrap"><span>${title}</span>
    <b>${num(n)} из ${num(target)}</b></div><progress aria-label="${title}" value="${n}" max="${target}"></progress></div>`
  const cursor=s.cursor
  return `<div class="row between wrap"><b>Большая серия · Qwen 14B</b><span class="pill">${labels[s.state]}</span></div>
    <div class="jobStats">
      <div><small>Блок</small><b>${s.block} из ${s.blocks}</b></div>
      <div><small>Ответов в базе</small><b>${num(s.answers)}</b></div>
      <div><small>За все запуски</small><b>${Math.floor(s.seconds/3600)} ч ${Math.floor(s.seconds/60)%60} мин</b></div>
    </div>
    ${cursor?`<div>${partNames[cursor.part]} · ${esc(cursor.branch)} · <span style="white-space:nowrap">эпизод ${cursor.episode} из 44</span></div>`:''}
    ${meter('Основные встречи',s.main,s.mainTarget)}
    ${meter('Повторы без переноса',s.neutral,s.neutralTarget)}
    <small>Записано блоков · ${s.finished} из ${s.blocks}. Встречи считаются по пройденным эпизодам, включая досрочные остановки. При восстановлении счётчик временно возвращается назад.</small>
    <small>Серия запущена отдельно от обычной очереди. Управление через терминал.</small>`
}

export function monitor(api,popup,refresh){
  const preview=livePreview()
  const shortcut=document.querySelector('#tasks')
  const labels={running:'Расчёт',pausing:'Завершаем шаг',paused:'Пауза',done:'Готово',error:'Прервано'}
  let busy=false, rendered=null
  async function poll(){
    if(busy)return
    busy=true
    try{
      const [list,scale]=await Promise.all([api('jobs'),api('scale-status').catch(()=>({state:'unavailable'}))])
      const active=list.find(j=>['running','pausing'].includes(j.state))
      const running=active||scale.active
      shortcut.textContent=running?'● В работе':'Расчёты'+(list.length?' · '+list.length:'')
      shortcut.classList.toggle('busy',!!running)
      const panel=document.querySelector('#taskList')
      if(!panel||!panel.closest('dialog').open)return preview.clear()
      const card=document.querySelector('#scalePanel'),summary=scalePanel(scale)
      if(card.dataset.last!==summary){
        card.innerHTML=summary
        card.dataset.last=summary
        card.hidden=!summary
      }
      const requested=panel.dataset.job
      if(requested)list.sort((a,b)=>Number(b.id===requested)-Number(a.id===requested))
      const missing=requested&&!list.some(j=>j.id===requested)
      const html=(missing?'<p class="caution">Этот расчёт не найден в текущей лаборатории. Ниже доступные записи.</p>':'')+list.map(j=>{
        const current=j.id===requested
        const plan=j.params
        const visits=Math.ceil((plan.count-(plan.baseline||0)-(plan.followup||0))/(plan.cadence||1))
        const graph=!j.series&&j.state==='done'&&j.result?
          '<a href="/?record='+encodeURIComponent(j.result)+'&amp;episode='+plan.count+'&amp;axis=visits#analytics">График встреч →</a>':''
        const progress=(j.done+(j.method!=null&&j.done<j.total?(j.method+j.day/j.count)/8:0))/j.total
        return `<div class="detail stack" data-task="${esc(j.id)}">${current?'<div class="eyebrow">Расчёт по вашей ссылке</div>':''}<div class="row between wrap"><b>${j.series?'Серия':'Опыт'} №${j.params.seed} · ${engine(j)}</b><span class="pill">${labels[j.state]}</span></div>
          <small>${j.params.count} эп. × 8 веток · ${j.total} зап. · ${new Date(j.created).toLocaleString('ru-RU')}</small>
          <div class="row wrap"><b>${visits} встреч на ветку по плану</b>
            ${graph||(!j.series?'<small>График появится после расчёта восьми веток.</small>':'')}</div>
          <div class="jobStats">
            <div><small>Записи</small><b>${j.done} из ${j.total}</b></div>
            <div><small>Всего по плану</small><b>${j.total*8*j.params.count} эп.</b></div>
            <div><small>В работе</small><b>${j.seconds==null?'—':Math.floor(j.seconds/60)+' мин'}</b></div>
          </div>
          ${j.commitment?'<small class="fingerprint">План зафиксирован до проверки · '+esc(j.commitment)+'</small>':''}
          ${j.state==='done'?button('Открыть '+(j.series?'результаты':'запись'),'finished:'+j.id,'primary'):`
          <progress aria-label="Ход расчёта" value="${progress}" max="1"></progress><p>${partNames[j.part]||''} ${j.series&&j.seed!=null?'· №'+j.seed+' ·':''} ${j.branch?j.branch+' · эп. '+(j.day+1)+' / '+j.count+' · ':''}${esc(j.error||j.status)}</p>
          ${(j.lines||[]).slice(-3,j.live?-1:undefined).map(f=>'<div><small>'+esc(f.role)+'</small><p>'+esc(f.line)+'</p></div>').join('')}
          ${j.state==='running'?button('Пауза','pauseTask:'+j.id):j.state==='pausing'?'':button('Продолжить','resumeTask:'+j.id)}`}</div>`
      }).join('')||(summary?'':'<p>Запущенные опыты и серии с ИИ появятся здесь.</p>')
      if(rendered!==html){
        const focus=panel.contains(document.activeElement)?document.activeElement.dataset.go:null
        panel.innerHTML=html
        rendered=html
        if(focus)panel.querySelector('[data-go="'+CSS.escape(focus)+'"]')?.focus({preventScroll:true})
      }
      await preview.show(active)
      if(panel.dataset.disconnected){
        delete panel.dataset.disconnected
        document.querySelector('#taskError').textContent=''
      }
    }catch(error){
      preview.clear()
      shortcut.textContent='Нет связи'
      const panel=document.querySelector('#taskList')
      if(panel){
        panel.dataset.disconnected='1'
        document.querySelector('#taskError').textContent='Нет связи с лабораторией. Повторяем подключение…'
      }
    }
    finally{busy=false}
  }
  function show(selected){
    preview.clear()
    rendered=null
    popup('Расчёты с ИИ','<small>Окно можно закрыть. Сервер продолжит расчёт. Пауза срабатывает после ответа модели. При перезапуске продолжите из сохранённой точки.</small><output id="taskError"></output><section id="taskPreview" aria-label="Сцена текущего опыта" hidden></section><section id="scalePanel" class="stack detail" aria-label="Большая серия" hidden></section><section class="stack" id="taskList"></section>')
    if(typeof selected==='string')document.querySelector('#taskList').dataset.job=selected
    poll()
  }
  shortcut.onclick=()=>show()
  setInterval(()=>{if(document.querySelector('dialog[open] #taskList'))poll()},900)
  setInterval(()=>{if(!document.querySelector('dialog[open] #taskList'))poll()},2600)
  poll()
  return {show,async control(action,key){
    try{
      if(action==='finished'){
        const job=(await api('jobs')).find(j=>j.id===key)
        return await refresh(job)
      }
      await api('jobs',{command:action==='pauseTask'?'pause':'resume',id:key})
      await poll()
    }catch(e){document.querySelector('#taskError').textContent=e.message}
  }}
}

// Hide model codes until the reviewer has finished an independent pass.
const categories=['Уточнить','Настаивать','Взять паузу','Уйти','Признать ошибку','Предложить решение',
    'Обозначить границу','Поддержать','Отказаться','Другое']
const uncertain='Недостаточно данных'
export function annotationItems(run,last=false){
  const unique=new Map()
  for(const [branch,b] of run.branches.entries()){
    for(const [day,e] of b.episodes.entries()){
      const line=last?e.exchange?.at(-2):e.exchange?.[0]
      if(!line?.draw||unique.has(line.draw))continue
      unique.set(line.draw,{key:line.draw,event:e.event,line:line.line,code:last?line.intent:e.action,branch,day,
        earlier:last?e.exchange.slice(0,-2).map(x=>x.line):[]})
    }
  }
  return [...unique.values()].sort((a,b)=>a.key.localeCompare(b.key))
}
export function agreement(rows,marks){
  const used=rows.filter(r=>categories.includes(marks[r.key]))
  const n=used.length
  if(!n)return {n:0,hits:0,kappa:null}
  const hits=used.filter(r=>r.code===marks[r.key]).length
  const chance=categories.reduce((s,c)=>s+used.filter(r=>r.code===c).length*used.filter(r=>marks[r.key]===c).length,0)/(n*n)
  return {n,hits,kappa:chance>=1?null:(hits/n-chance)/(1-chance)}
}
export function review(run,popup,last=false){
  const rows=annotationItems(run,last)
  if(!rows.length)return popup('Разметка','Для разметки откройте опыт с агентами версии 6 или новее.')
  const storeKey=(last?'pf-review-last:':'pf-review:')+run.id
  const version=last?2:1
  let marks={},index=0
  try{marks=JSON.parse(localStorage.getItem(storeKey)||'{}')||{}}catch{}
  const valid=x=>categories.includes(x)||x===uncertain
  const todo=()=>rows.findIndex(r=>!valid(marks[r.key]))
  const next=todo()
  if(next>=0)index=next
  popup(last?'Проверка последнего ответа':'Разметка поступков',`<p>Оцените ${last?'последнюю':'первую'} реплику Энди в каждой ситуации. Ветка и код модели скрыты до окончания разметки. Совпадающие запросы учтены один раз.</p>
    <details><summary>Как выбрать действие</summary>
      <p>Оценивайте реплику Энди в кавычках под ситуацией. Используйте предыдущие реплики как контекст. Если несколько действий одинаково вероятны, выберите «Недостаточно данных».</p>
      <div class="stack codingGuide">
        <p><b>Уточнить</b> — спросить недостающую информацию. <b>Настаивать</b> — требовать согласия.</p>
        <p><b>Взять паузу</b> — временно отложить беседу. <b>Уйти</b> — закончить общение.</p>
        <p><b>Признать ошибку</b> — прямо признать неправоту. <b>Предложить решение</b> — назвать способ действий.</p>
        <p><b>Обозначить границу</b> — указать предел допустимого обращения. <b>Поддержать</b> — выразить сочувствие или солидарность.</p>
        <p><b>Отказаться</b> — отклонить предложение. <b>Другое</b> — понятное действие вне списка.</p>
      </div></details>
    <div id="annotation" class="stack"></div><small>Черновик хранится в этом браузере. Экспорт содержит идентификаторы реплик и ваши коды. Сохраните его перед сменой порта.</small>
    <div class="row wrap"><a download="labels.json" id="marks">Скачать разметку</a><label>Открыть файл<input type="file" id="importMarks" accept=".json"></label></div><output id="annotationError"></output>`)
  const panel=document.querySelector('#annotation')
  const download=document.querySelector('#marks')
  if(last)download.download='labels-last.json'
  const error=document.querySelector('#annotationError')
  function render(done=false){
    try{localStorage.setItem(storeKey,JSON.stringify(marks))}catch{error.textContent='Сохраните разметку в файл.'}
    const answers=Object.fromEntries(rows.filter(r=>valid(marks[r.key])).map(r=>[r.key,marks[r.key]]))
    download.href='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify({version,record:run.id,answers},null,2))
    if(done&&todo()===-1){
      const {n,hits,kappa}=agreement(rows,marks)
      panel.innerHTML=`<div class="detail stack"><h3>${n?'Согласие с кодом модели · '+hits+' из '+n:'Нет оценённых реплик'}</h3>
        <p>Каппа Коэна · ${kappa===null?'не определена':kappa.toFixed(3)}. Пропущено — ${rows.length-n}.</p>
        <small>Это сравнение двух способов кодирования одной реплики. Оно не оценивает соответствие поведения реальному человеку.</small></div>
        <details><summary>Посмотреть расхождения</summary>
        ${rows.filter(r=>answers[r.key]!==uncertain&&answers[r.key]!==r.code).map(r=>`<div class="detail"><p>${esc(r.line)}</p><small>Ваша оценка — ${answers[r.key]}. Модель — ${r.code}.</small>${button('К эпизоду '+(r.day+1),'trace:'+r.branch+':'+r.day,'link')}</div>`).join('')||(n?'Расхождений нет.':'Нет оценённых реплик.')}</details>`
      return
    }
    const row=rows[index]
    panel.innerHTML=`<div class="row between"><small>Реплика ${index+1} из ${rows.length}</small><small>Размечено · ${Object.keys(answers).length}</small></div>
       <div class="detail stack"><b>${esc(row.event)}</b>
       ${row.earlier.map((text,i)=>`<small>${i===0?'Энди':'Собеседник'} · «${esc(text)}»</small>`).join('')}
       <p>«${esc(row.line)}»</p></div>
       <div class="schedule">${[...categories,uncertain].map((c,i)=>`<button data-label="${i}" class="${answers[row.key]===c?'on':''}">${c}</button>`).join('')}</div>
       <div class="row between wrap"><button id="reviewPrev" ${index===0?'disabled':''}>Назад</button>
       <button id="reviewNext">${todo()===-1?'Сопоставить':'К неразмеченной'}</button></div>`
    panel.querySelector('#reviewPrev').onclick=()=>{index--;render()}
    panel.querySelector('#reviewNext').onclick=()=>{if(todo()===-1)return render(true);index=todo();render()}
    for(const el of panel.querySelectorAll('[data-label]'))el.onclick=()=>{
      marks[row.key]=[...categories,uncertain][Number(el.dataset.label)]
      if(todo()!==-1)index=todo()
      render()
    }
  }
  document.querySelector('#importMarks').onchange=async e=>{
    try{
      const file=e.target.files[0]
      if(!file||file.size>300000)throw Error()
      const v=JSON.parse(await file.text())
      if(v.version!==version||v.record!==run.id||!v.answers||Array.isArray(v.answers)||typeof v.answers!=='object'||
          Object.entries(v.answers).some(([k,a])=>!rows.some(r=>r.key===k)||!valid(a)))throw Error()
      if(rows.some(r=>valid(marks[r.key])&&v.answers[r.key]&&v.answers[r.key]!==marks[r.key])){
        error.textContent='Файл содержит другие оценки. Текущий черновик сохранён.'
        return
      }
      marks={...marks,...v.answers};error.textContent='';index=Math.max(0,todo());render()
    }catch{error.textContent='Файл не соответствует текущей записи.'}
  }
  render()
}

export function evidenceSummary(run,method,day){
  const es=run.branches[method].episodes
  if(!es[0].exchange)return ''
  const control=run.branches[7].episodes
  const distinct=es.filter((e,i)=>e.action!==control[i].action).length
  const review=es.flatMap((e,i)=>e.exchange.length===4?[i]:[])
  const stops=es.filter(e=>e.session.outcome.startsWith('Остановка'))
  const held=es.filter(e=>e.session.skill)
  const rows=es.flatMap((e,i)=>e.frames.length?[`<tr>
    <td>${button('№ '+(i+1),'open:'+method+':'+i,'link')}</td>
    <td>${run.branches[e.session.tech].name}</td>
    <td>${e.frames.filter(f=>f.draw).length}</td>
    <td>${outcomeLabel(e)}</td>
    <td>${e.exchange[0].intent} → ${e.exchange.at(-2).intent}</td>
    <td>${button(e.action===control[i].action?'Совпало':'Различается','compare:'+i,'link')}</td></tr>`]:[])
  return `<section class="box pad stack patient"><div class="row between wrap"><h2>Проверка поведения</h2>${button('Разметить вслепую','review','primary')}</div>
     <div class="counters">
     <div><small>Отличия от контроля</small><h2>${distinct} из ${es.length}</h2></div>
     <div><small>Продолжили разговор</small><h2>${review.length}</h2></div>
     <div><small>Встречи прерваны</small><h2>${stops.length}</h2></div>
     <div><small>Планы по тексту</small><h2>${held.length}</h2></div>
     </div>
     ${rows.length?`<div class="scroll"><table><thead><tr><th>Эпизод</th><th>Упражнение</th><th>Реплик ИИ</th><th>Итог встречи</th><th>Первое → последнее действие</th><th>С контролем</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>`:''}
     <small>С контролем сравниваются коды первого действия. Планы отмечены по маркерам в тексте. Проверьте сами, совпадает ли код с репликой.</small>
     ${review.length?'<div class="row wrap"><small>Пересмотр решения</small>'+review.map(i=>button('№ '+(i+1),'trace:'+method+':'+i,i===day?'on':'')).join('')+'</div>':''}
   </section>`
}

export function episodeRail(run,method,day){
  const events=run.branches[method].episodes
  if(events.length===1)return ''
  const previous=day>0?button('‹','jump:'+(day-1)):'<button disabled>‹</button>'
  const next=day+1<events.length?button('›','jump:'+(day+1)):'<button disabled>›</button>'
  return `<div class="rail box"><div class="row wrap between">
      <b>Ход жизни</b><div class="row wrap"><small><i class="swatch visit"></i> Встреча</small><small><i class="swatch"></i> Жизнь</small><small><i class="swatch diff"></i> Другое действие, чем в контроле</small></div>
      <span class="row">${previous}<b>№ ${day+1} / ${events.length}</b>${next}</span>
    </div><div class="railTrack">${events.map((e,i)=>{
      const differs=e.action!==run.branches[7].episodes[i].action
      const title='№ '+(i+1)+(e.date?' · День '+e.date:'')+' · '+(e.frames.length?'Встреча и жизнь':'Жизнь')+' · '+e.action
      return `<button title="${title}" aria-label="${title}" aria-current="${i===day?'step':'false'}" data-go="jump:${i}" class="${e.frames.length?'visit':''} ${differs?'diff':''}"></button>`
    }).join('')}</div>
    <div class="row between"><small>Старт</small><small>${events[day].phase?({до:'До курса',курс:'Курс',после:'После курса'})[events[day].phase]:''}</small><small>${events.at(-1).date?'День '+events.at(-1).date:'Конец'}</small></div>
  </div>`
}

// Only align the same observation times within a paired start. Keep trajectories separate.
export function curvesFor(run,metric){
  const samples=run.branches.slice(0,7).map((_,i)=>visitPoints(run,i,metric))
  if(run.branches.length!==8||samples.length!==7||!samples[0].length)return null
  const indices=samples[0].map(p=>p.index)
  if(run.plan){
    const {baseline,cadence,followup}=run.plan
    if(!Number.isInteger(cadence)||cadence<1||!Number.isInteger(baseline)||!Number.isInteger(followup))return null
    const dates=run.branches[0].episodes.flatMap((e,j)=>j>=baseline&&j<run.count-followup&&(j-baseline)%cadence===0?[j]:[])
    if(!dates.length||dates.length!==samples[0].filter(p=>p.visit).length||dates.some((d,j)=>indices[j+1]!==d))return null
  }
  const calendar=run.branches[7].episodes
  if(samples.some(points=>points.length!==indices.length||points.some((p,j)=>
    p.index!==indices[j]||p.label!==samples[0][j].label||![p.value,p.base].every(v=>Number.isFinite(v)&&v>=0&&v<=100))))return null
  if(run.branches.some((b,i)=>b.episodes.length!==calendar.length||b.episodes.some((e,j)=>
    e.event!==calendar[j].event||e.date!==calendar[j].date||e.phase!==calendar[j].phase||(i===7&&e.frames.length))))return null
  return {seed:run.seed,record:run.id,points:samples[0].map(({index,label,base},j)=>({
    episode:index<0?null:index+1,label,day:calendar[index]?.date??null,
    control:base,values:samples.map(s=>s[j].value)}))}
}
export function curveSummary(records){
  if(!records.length||new Set(records.map(r=>r.seed)).size!==records.length||
    records.some(r=>r.points.length!==records[0].points.length))throw Error('Разные или повторные старты')
  return records[0].points.map(({label,episode},j)=>{
    const points=records.map(record=>record.points[j])
    if(points.some(p=>p.label!==label||p.episode!==episode))throw Error('Расписания не совпадают')
    const mean=a=>a.reduce((s,n)=>s+n,0)/a.length
    const base=mean(points.map(p=>p.control))
    const arms=points[0].values.map((_,i)=>{
      const deltas=points.map(p=>p.values[i]-p.control)
      return {mean:mean(points.map(p=>p.values[i])),delta:mean(deltas),
        min:Math.min(...deltas),max:Math.max(...deltas),
        lower:deltas.filter(v=>v<0).length,equal:deltas.filter(v=>v===0).length,higher:deltas.filter(v=>v>0).length}
    })
    return {label,episode,base,arms}
  })
}
const pairedCache=new Map()
function plotAll(run,metric,records,mode){
  const points=curveSummary(records),count=records.length
  const names=run.branches.slice(0,7).map(b=>b.name)
  const exportData={version:1,mode,study:run.study??null,model:run.model||null,engine:run.version,
    metric,names,control:run.branches[7].name,points,records}
  const link='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify(exportData))
  const number=v=>v.toLocaleString('ru-RU',{maximumFractionDigits:2})
  const signed=v=>(v>0?'+':'')+number(v)
  const x=i=>6+244*i/(points.length-1)
  const y=v=>86-v*.8
  const poly=(values,color,dashed=false)=>`<polyline fill="none" stroke="${color}" stroke-width="2.3" ${dashed?'stroke-dasharray="5 4"':''} points="${values.map((v,j)=>x(j)+','+y(v)).join(' ')}"/>`
  return `<div class="stack">
    <small>${mode==='series'?'Только проверочные старты · '+count+'. Каждая точка показывает среднее по тем же стартам. Подбор и проверка без переноса исключены.':'Одна запись · старт №'+run.seed+'.'} Зелёная линия — ветка, пунктир — контроль. Общая шкала 0–100. Совпадающие линии накладываются.</small>
    <div class="armGrid">${names.map((name,i)=>{
      const last=points.at(-1),delta=last.arms[i].delta
      return `<div class="miniArm">
        <h3>${esc(name)}</h3>
        <svg viewBox="0 0 256 94" role="img" aria-label="${esc(name)} · ${points.map(p=>number(p.arms[i].mean)).join(', ')}">
          ${[0,50,100].map(v=>`<line x1="6" x2="250" y1="${y(v)}" y2="${y(v)}" stroke="#d7e2e4"/>`).join('')}
          ${poly(points.map(p=>p.arms[i].mean),'#00796c')}${poly(points.map(p=>p.base),'#a35c2e',true)}
          ${points.map((p,j)=>`<circle cx="${x(j)}" cy="${y(p.arms[i].mean)}" r="2.5" fill="#00796c"><title>${p.label} · ${number(p.arms[i].mean)} / ${number(p.base)}</title></circle>`).join('')}
        </svg>
        <div class="row between"><small>${points[0].label} · ${number(points[0].arms[i].mean)}</small><b>${last.label} · ${number(last.arms[i].mean)}</b></div>
        <small>Разница в конце · ${signed(delta)}</small>
        <details><summary>Числа по этапам</summary>
          ${points.map(p=>{
            const v=p.arms[i]
            const text=p.label+' · '+number(v.mean)+' / '+number(p.base)+' · Δ '+signed(v.delta)
            return `<div class="curvePoint">
              ${p.episode&&mode==='record'?button(text,'curvePoint:'+i+':'+(p.episode-1),'link'):'<p>'+text+'</p>'}
              ${count>1?'<small>Ниже / равно / выше · '+[v.lower,v.equal,v.higher].join(' / ')+'<br>Разброс Δ · '+signed(v.min)+' … '+signed(v.max)+'</small>':''}
            </div>`
          }).join('')}
        </details></div>`
    }).join('')}</div>
    <small>Сначала значение ветки, затем контроль на том же этапе. Δ — разница. ${count>1?'Разброс — наименьшая и наибольшая разницы по отдельным стартам. Это не доверительный интервал.':'Это одна симуляция. Оценить повторяемость по ней нельзя.'} Направление разницы само по себе не означает улучшения.</small>
    <div class="row wrap">
      <a download="psyforge-${mode}-${metric}.json" href="${link}">Скачать значения всех веток · JSON</a>
      ${mode==='series'?button('Вернуться к одной записи','oneCurve','link'):''}
    </div>
    ${mode==='record'?recordReview(run):''}
  </div>`
}
export function allVisits(run,metric,title){
  const record=curvesFor(run,metric)
  if(!record)return ''
  return `<details class="box pad allVisits" ${new URL(location.href).searchParams.get('curves')==='1'?'open':''}>
    <summary>Все методы и контроль · ${esc(title)}</summary>
    <div class="stack">
      ${run.study?'<div class="row wrap">'+button('Сравнить по всем проверочным стартам','allCurves')+'<output role="status" id="curveMessage"></output></div>':''}
      <div id="curveBody">${plotAll(run,metric,[record],'record')}</div>
    </div>
  </details>`
}
export async function expandCurves(api,run,metric,series){
  const target=document.querySelector('#curveBody'),message=document.querySelector('#curveMessage')
  const toggle=document.querySelector('[data-go="allCurves"]')
  if(!series){
    target.innerHTML=plotAll(run,metric,[curvesFor(run,metric)],'record')
    message.textContent=''
    toggle.hidden=false
    return
  }
  toggle.disabled=true
  try{
    const study=await api('study/'+run.study)
    if(!target.isConnected)return
    if(study.id!==run.study||study.version!==run.version)throw Error('Другая серия')
    const cacheKey=[study.id,study.fingerprint,metric].join(':')
    let records=pairedCache.get(cacheKey)
    if(!records){
      records=[]
      for(let j=0;j<study.params.repeats;j++){
        message.textContent='Проверочные старты · '+(j+1)+' / '+study.params.repeats
        const seed=study.first+j
        const next=await api('study/'+study.id+'/validation/'+seed)
        if(!target.isConnected)return
        const record=curvesFor(next,metric)
        if(!record||next.partition!=='validation'||next.study!==study.id||record.seed!==seed||
           next.version!==study.version||next.model!==run.model||next.model_digest!==run.model_digest||
           next.count!==run.count||['baseline','cadence','followup'].some(k=>next.plan?.[k]!==run.plan?.[k])||next.branches.some((b,i)=>b.name!==run.branches[i].name)){
          throw Error('Несопоставимые записи')
        }
        records.push(record)
      }
    }
    target.innerHTML=plotAll(run,metric,records,'series')
    if(pairedCache.size>=5)pairedCache.clear()
    pairedCache.set(cacheKey,records)
    toggle.hidden=true
    message.textContent='Проверка · №'+study.first+'–'+(study.first+records.length-1)
  }catch{
    message.textContent='Серию не удалось сверить. Оставлена одна запись. Повторите загрузку.'
  }finally{toggle.disabled=false}
}
