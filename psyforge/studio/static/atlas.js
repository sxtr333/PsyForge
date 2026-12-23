// The case notes describe the published case, never hidden observations from a simulated future.
// Only the history passed to each panel is sliced at the selected episode.
export const safe=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
const topics=[
  ['Биография','Из дела','До и после клиники','При поступлении Энди было 25 лет. Через три года после лечения авторы сообщают о работе и семье.','Точная последовательность событий внутри каждого периода не установлена.','D01 D03 D04 D15'],
  ['Семья','Из дела','Энди и родители','Энди рассказывал о побоях со стороны отца и попытках матери защитить его.','Нет собственных интервью родителей и полной родословной.','D02 D12'],
  ['Взаимоотношения','Из дела','Договорённость о пробе','Энди и терапевт договорились о пробе упражнения и сигнале остановки. Позже Энди договорился о разговоре с наставником.','Дословные разговоры и взгляд наставника на ситуацию неизвестны.','D09 D13'],
  ['Травматический опыт','Из дела','Воспоминания о детстве','Энди рассказывал о побоях. В терапии обсуждалась возможная связь реакции на опоздание с поведением отца.','Наблюдения не устанавливают причинную связь между этими событиями.','D02 D05 D06'],
  ['Убеждения','Гипотеза','Ожидание обмана','Задержка или неоднозначный ответ могут восприниматься как намеренный обман.','Нет прямой оценки силы такого убеждения. Варианты реконструкции задают разные допущения.','D05 D06 D13'],
  ['Эмоции','Из дела','Гнев и опасения','Энди злился при опозданиях терапевта и опасался потерять контроль во время упражнений.','Частота и интенсивность этих переживаний в повседневной жизни неизвестны.','D05 D07 D11'],
  ['Потребности','Гипотеза','Право выбора','Возможность остановить упражнение могла поддерживать ощущение безопасности и самостоятельности.','Неизвестно, что имело больший вес для Энди при согласии на пробу.','D07 D09 D12'],
  ['Защитные механизмы','Гипотеза','Отрицание','После задержания Энди отрицал ответственность. Возможная защитная функция — интерпретация этого поведения.','Мотив отрицания по одному эпизоду установить нельзя.','D03'],
  ['Внутренние конфликты','Гипотеза','Близость и самостоятельность','В терапии обсуждали близость с матерью. Возможно, желание опереться на неё сталкивалось со стремлением решать самому.','Нет оснований распространять это противоречие на все его отношения.','D12'],
  ['Поведение','Из дела','Отказ и возвращение','После отказа в выходе Энди хотел прекратить лечение, затем продолжил. В другой период мотивация снова снизилась.','Неизвестно, насколько устойчив этот способ реагировать вне клиники.','D07 D08 D09 D10'],
  ['Ценности','Из дела','Безопасный дом','В письме отцу Энди писал о желании безопасного дома для семьи. Позже говорил, что участвует в терапии ради себя.','Это высказывания Энди. Их устойчивость неизвестна.','D11 D14'],
  ['Воспоминания','Из дела','Образ отца','В рассказах Энди фигурировали побои. В терапии рассматривали непредсказуемые возвращения отца.','Нет независимой проверки воспоминания и дословной записи рассказа.','D02 D06']
]
const people=['Энди','Отец','Мать','Терапевт','Наставник','Коллега','Сотрудник']
// [source][target]. Never reflect evidence across a directed edge.
const edges={
  0:{
    1:['Из дела','Энди описал в письме отцу свой гнев и желание безопасного дома для семьи. Неизвестно, читал ли отец письмо.','D11'],
    2:['Гипотеза','В терапии обсуждали близость с матерью. Энди мог воспринимать её заботу и как поддержку, и как ограничение самостоятельности.','D02 D12'],
    3:['Из дела','Энди злился, когда терапевт опаздывала. Вместе они разбирали эту реакцию.','D05'],
    4:['Из дела','Энди сомневался в искренности наставника и договорился с ним о разговоре.','D13']
  },
  1:{0:['Из дела','По воспоминанию Энди, отец бил его. О мотивах отца данных нет.','D02']},
  2:{
    0:['Из дела','По воспоминанию Энди, мать пыталась его защитить.','D02'],
    1:['Гипотеза','Попытка матери защитить сына могла означать несогласие с действиями отца. Её собственное отношение к нему неизвестно.','D02']
  },
  3:{0:['Из дела','Терапевт отложила часть упражнений и позднее договорилась с Энди о сигнале остановки.','D07 D09']}
}
const badge=label=>`<span class="pill atlasTag kind${({'Из дела':0,'Гипотеза':1,'Симуляция':2})[label]??3}">${label}</span>`
const choice=(action,i,text,selected,cls='')=>`<button type="button" class="${cls}${selected?' on':''}" data-atlas="${action}" data-id="${i}" aria-pressed="${selected}">${text}</button>`
function sources(doc,ids){
  return `<div class="stack evidence">${ids.split(' ').map(id=>{
    const c=doc.items.find(c=>c.id===id)
    return c?`<button class="link" data-go="source:${id}">${id} · ${safe(c.kind)} · стр. ${safe(c.page)}</button>`:`<small>Нет карточки ${id}</small>`
  }).join('')}</div>`
}
const title=(label,heading)=>`<div><div class="eyebrow">${label}</div><h2>${heading}</h2></div>`
const panel=(left,right)=>`<section class="atlasPage box pad stack">${left}</section>
  <section class="atlasSide box pad stack" aria-live="polite" tabindex="-1">${right}</section>`

function dossier({document:doc},{topic}){
  const [name,kind,heading,summary,gap,refs]=topics[topic]
  return panel(title('Досье · P-01','12 сторон личности')+
    `<div class="atlasTopics">${topics.map(([label,origin,detail],i)=>choice('topic',i,`
      <span class="row between"><small>${String(i+1).padStart(2,'0')}</small>${badge(origin)}</span>
      <b>${label}</b><small>${detail}</small>`,i===topic)).join('')}</div>
    <small>Досье собрано по 15 карточкам опубликованного случая. Метка «Из дела» указывает на источник сведений, включая воспоминания и интерпретации авторов.</small>`,
    `<div class="row between">${badge(kind)}<small>${topic+1} / 12</small></div>
    ${title(name,heading)}<p>${summary}</p>
    <div class="detail"><small>Пробелы в данных</small>${gap}</div>
    ${sources(doc,refs)}
    ${[1,2].includes(topic)?'<button data-map="layer" data-id="4">Направления отношений →</button>':''}
    ${[4,6,8].includes(topic)?'<button data-map="layer" data-id="5">Сравнить реконструкции →</button>':''}`)
}

const trace=(method,i,label)=>`<button class="atlasStep" data-go="trace:${method}:${i}"><small>№ ${i+1}</small>${label}<span aria-hidden="true">→</span></button>`
function relations({document:doc,events,method},{from,to}){
  const contacts=(a,b)=>a&&b?[]:events.flatMap((e,i)=>e.who===people[a||b]?[{e,i}]:[])
  const pair=edges[from]?.[to]
  const history=contacts(from,to)
  return panel(title('Отношения · 7 участников','Чья перспектива')+
    `<div class="tabs">${people.map((p,i)=>choice('from',i,p,i===from)).join('')}</div>
    <hr><h3>К кому направлено действие</h3>
    <div class="stack atlasPairs">${people.map((p,i)=>{
      if(i===from)return ''
      const n=contacts(from,i).length
      return choice('to',i,`<b>${people[from]} → ${p}</b>${badge(edges[from]?.[i]?.[0]||'Нет данных')}${n?badge('Симуляция'):''}`,i===to)
    }).join('')}</div><small>Показаны все направления для выбранного участника. Коллега и сотрудник добавлены в симуляцию. Отсутствие сведений в досье не исключает связи.</small>`,
    `<div class="row between">${badge(pair?.[0]||'Нет данных')}<button class="link" data-atlas="swap">Поменять местами ⇄</button></div>
    <h2>${people[from]} → ${people[to]}</h2>
    ${pair?`<p>${pair[1]}</p>${sources(doc,pair[2])}`:'<p>В досье нет сведений об отношении в этом направлении.</p>'}
    <hr><div class="row between">${badge('Симуляция')}<small>По эпизод № ${events.length}</small></div>
    ${history.length?`<h3>${from?'Реплики собеседника':'Поступки Энди'}</h3>
      ${from?'<small>По каждой встрече показано доверие собеседника к Энди до и после разговора.</small>':'<small>Название поступка — код симуляции. Проверьте, совпадает ли он со словами Энди.</small>'}
      <div class="atlasHistory">${history.map(({e,i})=>trace(method,i,from?
        `<span>${safe(e.answer)}<small>Доверие ${safe(e.trust.join(' → '))}</small></span>`:
        `<span>${safe(e.action)}<small>${safe(e.line)}</small></span>`)).join('')}</div>`:
      `<small>${from&&to?'В этой симуляции записываются только разговоры с Энди.':'В выбранной ветке пока нет бытовых разговоров с этим участником.'}</small>`}`)
}

// Parameters in life.reconstruct and mind.matched_lives. Suppress comparisons on
// historical runs with different initial conditions rather than guessing values.
const variants=['Ожидает поддержки','Смешанные ожидания','Ожидает подвоха']
const scales=[
  ['distrust','Недоверие',48,16,'D05 D13','Сомнение в искренности наставника допускает ожидание подвоха. Договорённость о разговоре допускает и готовность проверять сомнение.'],
  ['autonomy','Самостоятельность',56,9,'D07 D09 D12','Отказ от упражнения и договорённость об остановке допускают разную степень стремления решать самому. Связь со склонностью к недоверию задана в модели.'],
  ['safety','Контроль ради безопасности',56,10,'D02 D07','Опыт детства и опасение потерять контроль могли повлиять на чувство безопасности.'],
  ['rejection','Ожидание отвержения',54,13,'D05 D06','Реакция на задержку могла отражать страх отвержения. Досье не устанавливает именно такую причину.'],
  ['repair','Вера в восстановление контакта',48,-12,'D03 D07','В симуляции отрицание ответственности и отказ от упражнений интерпретируются по-разному. Прямых данных о вере в восстановление контакта нет.']
]
function alternatives({document:doc,events,run,method},state){
  const start=events[0].before
  const fields=scales.filter(([k])=>Number.isFinite(start[k]))
  if(!fields.length)return panel(title('Архив','В записи нет шкал реконструкции'),'<p>Откройте запись Studio 5 или новее.</p>')
  const field=fields.find(([k])=>k===state.metric)||fields[0]
  const [key,name,base,step,refs,note]=field
  const selected=run.variant
  const matches=[-1,0,1].includes(selected)&&fields.every(([k,,m,d])=>start[k]===m+selected*d)
  const score=(n,current)=>`<span class="atlasScore${current?' current':''}"><b>${n}</b><span class="bar"><i style="width:${n}%"></i></span></span>`
  return panel(title('Одна биография · три гипотезы','Стартовые значения')+
    (matches?`<div class="atlasCompare">
      <div class="atlasCols">${variants.map((v,i)=>`<div class="${i-1===selected?'current':''}">${v}${i-1===selected?'<small>Эта запись</small>':''}</div>`).join('')}</div>
      ${fields.map(([k,label,m,d])=>choice('metric',k,`<b>${label}</b>
        <span class="atlasCols">${[-1,0,1].map(i=>score(m+d*i,i===selected)).join('')}</span>`,k===key)).join('')}</div>
      <small>Выберите шкалу, чтобы увидеть её историю. Числа от 0 до 100 заданы разработчиками. Для двух других вариантов показаны только стартовые допущения.</small>`:
      '<p>Начальные условия этой записи отличаются от текущих. Сравнение недоступно.</p>'),
    `${title('Основание гипотезы',name)}<p>${note}</p>
    ${matches?`<div class="detail"><small>Расчёт старта</small>Средний вариант — ${base}. При ожидании подвоха ${step>0?'+':''}${step}, при ожидании поддержки ${step<0?'+':''}${-step}.</div>`:''}
    ${sources(doc,refs)}
    <div class="row between">${badge('Симуляция')}<small>По эпизод № ${events.length}</small></div>
    <h3>${safe(run.profile?.label||'История шкалы')}</h3>
    <div class="atlasHistory">${events.map((e,i)=>trace(method,i,`<span>${safe(e.before[key])} → ${safe(e.after[key])}<small>${safe(e.who)} · ${safe(e.action)}</small></span>`)).join('')}</div>`)
}
// Deep links from the graph select a documented topic or the direction of a relationship.
export function graphLink(index){
  if(index>=1&&index<=4)return `<button data-map="more" data-id="4" data-from="${index}">Отношения →</button>`
  const topic=[0,1,1,2,2,3,4,6,7,8,10][index]
  return topic===undefined?'':`<button data-map="more" data-id="3" data-topic="${topic}">В досье →</button>`
}
export const pageState=()=>({topic:0,from:0,to:1,metric:'distrust'})
export function inspect(layer,{run,method,day,data},state){
  const events=run.branches[method].episodes.slice(0,day+1)
  return [dossier,relations,alternatives][layer-3]({run,method,events,document:data.document},state)
}
export function updatePanel(state,{atlas,id}){
  if(atlas==='swap')[state.from,state.to]=[state.to,state.from]
  else if(atlas==='metric')state.metric=id
  else{
    if(atlas==='from'&&Number(id)===state.to)state.to=state.from
    state[atlas]=Number(id)
  }
}
