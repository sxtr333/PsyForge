import {reports} from "./fielddata.js"

const studies={
  confidence:{name:'Уверенность'},
  norbury:{
    name:'Выбор усилия', title:'Когда человек выберет более трудное задание?',
    sample:'102 участника · 4 488 решений', unit:'участникам',
    intro:'По 44 прошлым решениям человека и условиям нового предложения мы оценили, согласится ли он на большее усилие ради награды. Для обучения взяли 100 человек из другого эксперимента.',
    note:'В группе постановки цели доля трудных выборов выросла на 5,45 п. п. Модель ожидала рост лишь на 2,01 п. п. По обеим группам вместе модель даже ошиблась в направлении изменения.',
    positive:'Трудный выбор', main:'full', base:'personal',
    names:{full:'История и условия',personal:'Личная частота',similar:'Похожие условия',no_history:'Без истории',no_group:'Без группы'},
    cite:'Norbury и соавт., 2024', doi:'10.1126/sciadv.adk3222', data:'https://zenodo.org/records/10651659'
  },
  helping:{
    name:'Помощь другим',title:'Сообщит ли человек о помощи при следующем опросе?',
    sample:'241 участник · 7-й день', unit:'участникам',
    intro:'В течение недели люди отмечали, помогали ли они кому-нибудь. К истории ответов добавили стресс, настроение, спокойствие, энергию, общение и свободное время. Qwen 2.5 14B получила те же числовые признаки.',
    note:'При пороге 50 % Qwen пропустила 9 из 14 сообщений о помощи и дала 33 ложные тревоги. Из 803 человек у 322 отсутствовал один или оба нужных ответа. На 240 обучили регрессии. В проверке у каждого человека один самоотчёт за период ограничений COVID-19.',
    positive:'Отметка о помощи', main:'learned',base:'history',
    names:{learned:'История и состояние',history:'Только история',context:'История и обстановка',qwen:'Qwen 14B',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Pronizius и соавт., 2024',doi:'10.1038/s41598-024-75261-z',data:'https://openesmdata.org/datasets/0049_pronizius/'
  },
  recal:{
    name:'Калибровка Qwen',title:'Можно ли скорректировать вероятность помощи?',
    sample:'167 участников · 6-й день',unit:'участникам',
    intro:'На 327 участниках четвёртого дня мы сопоставили прогнозы Qwen 14B с ответами людей. Полученную поправку проверили на других людях на шестой день. Их объединил пропуск хотя бы одного из двух ответов на седьмой день.',
    note:'Проверяется самоотчёт о помощи в одном интервале. Для этой задачи поправка меняет вероятность после ответа Qwen. Даже при исходном прогнозе 100 % результат ниже 50 %. При этом пороге модель пропустила все сообщения о помощи (31 из 31).',
    positive:'Отметка о помощи',main:'learned',base:'qwen',
    names:{learned:'С поправкой',qwen:'Исходная Qwen',history:'Только история',combined:'История и Qwen',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Pronizius и соавт., 2024',doi:'10.1038/s41598-024-75261-z',data:'https://openesmdata.org/datasets/0049_pronizius/'
  },
  voice:{
    name:'Личная история',title:'Когда прошлые решения меняют прогноз?',
    sample:'92 аккаунта · 44 кандидатуры · 2008 год',unit:'кандидатам',
    intro:'Участник уже голосовал от двух до шести раз в разные дни. Учитываем, насколько часто он поддерживал кандидатов по сравнению с ожиданием по голосам остальных. Проверяем один следующий голос.',
    note:'Личная поправка исправила три ошибки и добавила две. Получилось 74 верных прогноза вместо 73. Если всегда ожидать поддержку, верных прогнозов будет 72. Интервал разницы ошибок включает ноль.',
    positive:'Голоса за',main:'learned',base:'context',
    names:{learned:'Личная поправка',context:'Только обстановка',previous:'Прежняя модель',history:'Только история',qwen:'Qwen 14B',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Stanford SNAP · голоса',url:'https://snap.stanford.edu/data/wiki-RfA.html',data:'https://snap.stanford.edu/data/wiki-Elec.html'
  },
  ballots:{
    name:'Голосование',title:'Поддержит ли участник нового администратора Wikipedia?',
    sample:'346 аккаунтов · 126 кандидатов',unit:'кандидатам',
    intro:'Обучение на 217 аккаунтах в 2006 году, проверка на других в 2007-м. К истории участника добавили только более ранние голоса отдельной группы в этом обсуждении. Нейтральный голос отнесён к отсутствию поддержки.',
    note:'С учётом голосов сообщества модель распознала 29 из 81 случая без поддержки вместо 3. При этом она пропустила 26 голосов за вместо одного. В итоге выиграла всего одно верное решение.',
    positive:'Голоса за',main:'learned',base:'history',
    names:{learned:'История и голоса',history:'Только история',context:'Только голоса',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Stanford SNAP · основной архив',url:'https://snap.stanford.edu/data/wiki-Elec.html',data:'https://snap.stanford.edu/data/wiki-RfA.html'
  },
  transfer:{
    name:'Перенос на другие годы',title:'Сохранился ли результат через четыре года?',
    sample:'2010–2012 · 301 аккаунт · 119 кандидатов',unit:'кандидатам',
    intro:'Мы сохранили веса модели 2006 года и проверили её на других аккаунтах. Предсказываем поддержку кандидата в администраторы Wikipedia. История содержит от двух до шести дней. Голоса окружающих взяты до решения участника.',
    note:'С учётом сообщества удалось распознать 44 из 76 случаев без поддержки вместо двух. Число пропущенных голосов за выросло с нуля до 20. Общий выигрыш составил 22 верных прогноза.',
    positive:'Голоса за',main:'learned',base:'history',
    names:{learned:'История и голоса',history:'Только история',context:'Только голоса',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Stanford SNAP · проверка',url:'https://snap.stanford.edu/data/wiki-RfA.html',data:'https://snap.stanford.edu/data/wiki-Elec.html'
  },
  diary:{
    name:'Дневники пар',title:'Помогает ли история партнёра предсказать отметку о конфликте?',
    sample:'34 пары · 68 ответов', unit:'парам',
    intro:'Участники заполняли дневник 21 день. Мы сравнили прогноз по личной истории с прогнозом, который учитывает и прошлые ответы партнёра. Пары целиком попадали в обучение или в проверку.',
    note:'При точности 86,8 % обе модели пропустили все 9 отметок Conflict = 1. Такой же результат дал бы постоянный ответ «нет». Из-за пропусков анализ разведочный. Точная формулировка вопроса неизвестна.',
    positive:'Отметка Conflict = 1',main:'joint',base:'memory',
    names:{joint:'Оба партнёра',memory:'Своя история',personal:'Личная частота',base:'Частота в обучении',last:'Последний ответ'},
    cite:'Szachter и соавт., 2025',doi:'10.1016/j.paid.2024.112914',data:'https://doi.org/10.17632/fkg7tz8tnc.1'
  },
  goods:{name:'Общий фонд'},
  dpg:{name:'Другая игра'},
  leaders:{name:'Влияние группы'},
  bc3:{name:'Рабочая переписка'},
  meeting:{name:'Вопрос и ответ'}
}
const fmt=(x,d=5)=>x.toFixed(d).replace('.',',').replace('-','−')
const tab=(key)=>Object.entries(studies).map(([id,s])=>
  `<button data-field="${id}" class="${key===id?'on':''}" aria-pressed="${key===id}">${s.name}</button>`).join('')
function view(key){
  if(key==='meeting')return meetingView(reports.meeting)
  if(key==='bc3')return correspondence(reports.bc3)
  if(['goods','dpg','leaders'].includes(key))return goodsView(key)
  if(key==='confidence')return confidenceView(reports.confidence)
  const s=studies[key], r=reports[key], c=r.comparisons[s.base].person??r.comparisons[s.base].candidate??r.comparisons[s.base]
  const rows=Object.entries(s.names).map(([id,name])=>{
    const [[tn,fp],[fn,tp]]=r.confusion?.[id]??r.models[id].matrix
    return {name,tn,fp,fn,tp,brier:r.overall?.brier[id]??r.models[id].brier}
  })
  const good=r.advantage??c.advantage
  return `<div class="stack">
    <div class="tabs row wrap">${tab(key)}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <div class="eyebrow">${s.sample}</div><h3>${s.title}</h3><p>${s.intro}</p>
        <div class="fieldResult">
          <strong>${good?'Ошибка прогноза снизилась':c.interval[0]>0?'Ошибка прогноза выросла':'Преимущество не подтверждено'}</strong>
          <p>«${s.names[s.main]}» по сравнению с «${s.names[s.base]}»</p>
          <b>${fmt(c.delta,6)}</b> · разница ошибок<br>
          <small>95 % интервал по ${s.unit} от ${fmt(c.interval[0],6)} до ${fmt(c.interval[1],6)}</small>
        </div>
        <p>${s.note}</p>
        ${key==='recal'?calibration(r):''}
        ${key==='voice'?voiceDemo(r):''}
        ${key==='transfer'?`<div class="fieldResult"><b>Ошибка Брайера по годам</b>
          <table><thead><tr><th>Год</th><th>Голосов</th><th>История</th><th>История и голоса</th></tr></thead>
          <tbody>${Object.entries(r.years).map(([year,row])=>`<tr><th scope="row">${year}</th><td>${row.n}</td><td>${fmt(row.brier.history,4)}</td><td>${fmt(row.brier.learned,4)}</td></tr>`).join('')}</tbody></table>
          <p>При пороге 50 % одни голоса сообщества дали 253 верных ответа против 249 у объединённого прогноза. По ошибке вероятностей убедительного выигрыша от добавления личной истории нет.</p>
          <small>У каждого аккаунта одно решение. По сравнению годов нельзя судить об изменении одного человека.</small></div>`:''}
        ${key==='ballots'?`<div class="fieldResult"><b>Сверка двух архивов</b>
          <p>При точном сравнении совпадений не нашлось. После приведения регистра имён совпали 223 из 346 записей. Ещё 5 неоднозначны, 118 не найдены. Это два извлечения одних и тех же публичных голосов.</p>
          <small>Связь между голосами может объясняться свойствами кандидата. Причинное влияние группы здесь не установлено.</small></div>`:''}
      </section>
      <section class="miniArm stack">
        <div class="eyebrow">${['ballots','transfer','voice'].includes(key)?'Проверка на других аккаунтах':'Проверка на новых людях'}</div>
        <h3>${s.positive} · ${rows[0].tp+rows[0].fn} из ${r.overall?.choices??r.n}</h3>
        <table><thead><tr><th>Прогноз</th><th>Ошибка</th><th>Верно</th><th>Пропуски</th></tr></thead>
        <tbody>${rows.map(x=>`<tr><th scope="row">${x.name}</th><td>${fmt(x.brier)}</td><td>${x.tp+x.tn}</td><td>${x.fn}</td></tr>`).join('')}</tbody></table>
        <small>Чем меньше ошибка Брайера, тем точнее вероятности. «Верно» учитывает оба ответа. Пропуски — случаи, когда событие произошло, а прогноз был ниже 50 %.</small>
        <details class="caseTotals"><summary>Ложные тревоги и совпадения</summary>
        <table><thead><tr><th>Прогноз</th><th>Ложные «да»</th><th>Верные «да»</th><th>Верные «нет»</th></tr></thead>
        <tbody>${rows.map(x=>`<tr><th scope="row">${x.name}</th><td>${x.fp}</td><td>${x.tp}</td><td>${x.tn}</td></tr>`).join('')}</tbody></table></details>
      </section>
    </div>
    <div class="row wrap"><a target="_blank" rel="noopener noreferrer" href="${s.url??'https://doi.org/'+s.doi}">${s.cite}</a>
    <a target="_blank" rel="noopener noreferrer" href="${s.data}">${key==='ballots'?'Архив для сверки':key==='transfer'?'Данные обучения':'Источник данных'}</a>
    <a download="${key}.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a></div>
    <small>Расчёты PsyForge по открытым данным. Каждый опыт проверяет один вид выбора или ответа. По ним нельзя оценить всю личность или эффективность терапии.</small>
  </div>`
}
export function fieldPanel(){
  const id=new URL(location.href).searchParams.get('field')
  const known=Object.hasOwn(studies,id)
  return `<details id="fieldStudies" class="box pad" ${known?'open':''}>
    <summary>Что удалось предсказать? <small> &nbsp; Тринадцать проверок на открытых данных</small></summary>
    <div id="fieldBody">${view(known?id:'norbury')}</div></details>`
}
document.addEventListener('click',e=>{
  const btn=e.target.closest('#fieldStudies button[data-field]')
  if(!btn)return
  const id=btn.dataset.field, root=document.getElementById('fieldBody')
  root.innerHTML=view(id)
  root.querySelector('[aria-pressed="true"]').focus({preventScroll:true})
})


function voteChance(percent){
  const p=percent/100
  let lo=-6,hi=6
  for(let i=0;i<55;i++){
    const b=(lo+hi)/2
    if(b<4-6*p/(p+(1-p)*Math.exp(-b)))lo=b
    else hi=b
  }
  return fmt(100/(1+Math.exp(-(lo+hi)/2)),1)+' %'
}
function voiceDemo(r){
  return `<section class="fieldResult stack">
    <b>Пример · четыре голоса за из шести</b>
    <p>Сейчас по голосам остальных шанс поддержки равен 50 %. Измените ожидание для прошлых шести голосований, оставив решения участника прежними.</p>
    <label for="pastSupport">Прежний шанс по обстановке · <b id="pastChance">50 %</b></label>
    <input id="pastSupport" type="range" min="5" max="95" step="1" value="50">
    <div>С личной поправкой сейчас <strong><output for="pastSupport" id="voiceForecast">${voteChance(50)}</output></strong></div>
    <small>Это вымышленный пример. Таблица справа или ниже показывает результаты на реальных голосах.</small>
  </section>
  <p>Ошибка со своей историей ${fmt(r.placebo.own)}, с чужой той же длины ${fmt(r.placebo.other)}. Сравнение описательное. По нему нельзя установить причины выбора.</p>`
}
document.addEventListener('input',e=>{
  if(e.target.id!=='pastSupport')return
  const value=e.target.valueAsNumber
  document.getElementById('pastChance').textContent=value+' %'
  document.getElementById('voiceForecast').textContent=voteChance(value)
})

function adjusted(percent){
  const m=reports.recal.weights.learned
  return fmt(100/(1+Math.exp(-(m.bias+m.coefficients.qwen*percent/100))),1)+' %'
}

function calibration(r){
  const pct=v=>fmt(v*100,1)+' %'
  const d=r.combined_vs_history
  return `<section class="fieldResult stack">
    <label for="rawQwen">Пример · исходная вероятность Qwen <b id="rawPercent">50 %</b></label>
    <input id="rawQwen" type="range" min="0" max="100" step="1" value="50">
    <div>После поправки <strong><output for="rawQwen" id="newPercent">${adjusted(50)}</output></strong></div>
    <small>Ползунок меняет только пример. Диапазон от 0 до 100 % включает и гипотетические значения.</small>
  </section>
  <p>Средний прогноз изменился с ${pct(r.models.qwen.predicted)} до ${pct(r.models.learned.predicted)}. О помощи сообщили ${pct(r.observed)} участников.</p>
  <small>Добавление Qwen к истории · разница ошибок ${fmt(d.delta,6)}. 95 % интервал от ${fmt(d.interval[0],6)} до ${fmt(d.interval[1],6)}. Это дополнительное сравнение.</small>`
}
document.addEventListener('input',e=>{
  if(e.target.id!=='rawQwen')return
  const value=e.target.valueAsNumber
  document.getElementById('rawPercent').textContent=value+' %'
  document.getElementById('newPercent').textContent=adjusted(value)
})

function exampleConfidence(peer){
  const {bias,coef:c}=reports.confidence.weights.full
  return fmt(Math.min(6,Math.max(1,bias+3.5*c.own+.75*(c.accuracy+c.peer_accuracy)+2*c.order+peer*c.peer)),2)
}
function confidenceView(r){
  const c=r.comparisons.personal
  const names={full:'С партнёром',personal:'Только участник',early:'Первые 20',base:'Среднее по обучению'}
  return `<div class="stack">
    <div class="tabs row wrap">${tab('confidence')}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <div class="eyebrow">19 человек в обучении · 19 в проверке</div>
        <h3>Помогают ли ответы партнёра предсказать уверенность человека?</h3>
        <p>Участники решали зрительную задачу с виртуальным партнёром. По первым 20 попыткам мы прогнозировали среднюю уверенность человека в попытках 121–240 по шкале от 1 до 6.</p>
        <div class="fieldResult"><strong>Снижение MSE на ${fmt(-100*c.delta/r.models.personal.mse,1)} %</strong>
        <p>Разница ${fmt(c.delta,4)}. 95 % интервал по людям от ${fmt(c.interval[0],4)} до ${fmt(c.interval[1],4)}.</p></div>
        <label for="peerConfidence">Партнёр в начале · <output id="peerLevel" for="peerConfidence">3,5</output></label>
        <input id="peerConfidence" type="range" min="1" max="6" step="0.1" value="3.5">
        <strong>Прогноз <span style="white-space:nowrap"><output id="peerForecast" for="peerConfidence">${exampleConfidence(3.5)}</output> из 6</span></strong>
        <small>Условный пример для второго блока. У человека исходно 3,5 балла, точность обоих 75 %. Ползунок меняет только пример.</small>
      </section>
      <section class="miniArm stack">
        <div class="eyebrow">76 прогнозов · по четыре на человека</div>
        <h3>Насколько ошиблись модели</h3>
        <table><thead><tr><th>Прогноз</th><th>MSE</th><th>MAE</th></tr></thead><tbody>
        ${Object.entries(names).map(([id,name])=>`<tr><th scope="row">${name}</th><td>${fmt(r.models[id].mse,4)}</td><td>${fmt(r.models[id].mae,4)}</td></tr>`).join('')}</tbody></table>
        <small>MSE усредняет квадраты ошибок. MAE показывает среднюю величину промаха в баллах. Чем меньше, тем лучше.</small>
        <details class="caseTotals"><summary>Где модель недооценила разницу</summary>
        <p>При более уверенном партнёре люди в проверочной группе давали в среднем на ${fmt(r.observed.delta,2)} балла больше. Модель предсказала разницу ${fmt(r.models.full.contrast,2)}. Сравнивали условия при одинаковой заданной точности партнёра.</p>
        <p>Из 36 480 попыток исключили ${r.missing} без оценки. Все 38 участников сохранены.</p></details>
      </section>
    </div>
    <div class="row wrap"><a target="_blank" rel="noopener noreferrer" href="https://www.gatsby.ucl.ac.uk/~pel/papers/confidence_group_2017.pdf#page=5">Bang и соавт., 2017</a>
    <a target="_blank" rel="noopener noreferrer" href="https://github.com/danbang/article-confidence-matching">Данные · MIT</a>
    <a download="confidence.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a></div>
    <small>Проверена регрессия для одной зрительной задачи. Результат не доказывает эмпатию или эффективность терапии.</small>
  </div>`
}
document.addEventListener('input',e=>{
  if(e.target.id!=='peerConfidence')return
  const peer=e.target.valueAsNumber
  document.getElementById('peerLevel').textContent=fmt(peer,1)
  document.getElementById('peerForecast').textContent=exampleConfidence(peer)
})

const goodsModels={
  social:'С учётом группы',own:'Свои решения',masked:'Смесь с границами',
  full:'Обученная смесь',old:'Прежние 50/50',without_qwen:'Смесь без Qwen',
  context_only:'Только ситуация',history_only:'Только история',qwen:'Только Qwen 14B',
  base:'Частоты в обучении',personal:'Личные частоты',stay:'Вклад не изменится'
}
const goodsFactors={
  base:'Частоты в обучении',personal:'Личные частоты',last:'Последнее изменение',
  transition:'Переходы между действиями',memory:'Сходный личный опыт',
  context:'Похожие ситуации в обучении',interaction:'Ситуация и личные частоты',qwen:'Qwen 2.5 14B'
}
const goodsLabels=['Меньше','Столько же','Больше']
const goodsInterval=(c,unit)=>`95 % интервал по ${unit} от ${fmt(c.interval[0],5)} до ${fmt(c.interval[1],5)}`
const goodsPercent=v=>fmt(100*v,1)+' %'
const goodsCorrect=model=>model.matrix.reduce((sum,row,i)=>sum+row[i],0)
function fewer(model){
  const row=model.matrix[0]
  return `${row[0]} из ${row.reduce((a,b)=>a+b,0)}`
}
function goodsMatrix(r,id){
  const {matrix,accuracy}=r.models[id]
  return `<b>Верно ${goodsCorrect(r.models[id])} из ${r.n} · ${goodsPercent(accuracy)}</b>
    <table aria-label="Фактическое изменение вклада и прогноз · ${goodsModels[id]}">
      <thead><tr><th scope="col">Факт ↓</th>${goodsLabels.map(label=>`<th scope="col">${label}</th>`).join('')}</tr></thead>
      <tbody>${matrix.map((row,i)=>`<tr style="background:none;color:inherit"><th scope="row">${goodsLabels[i]}</th>
        ${row.map((n,j)=>i===j?`<td style="background:var(--light);color:var(--green)"><b>${n}</b></td>`:`<td>${n}</td>`).join('')}</tr>`).join('')}
      </tbody>
    </table>`
}

function goodsFindings(r){
  const prev=r.comparisons.old, ai=r.comparisons.without_qwen
  const inside=r.segments.interior
  const contribution=ai.interval[1]<0?'С Qwen ошибка ниже.':ai.interval[0]>0?'С Qwen ошибка выше.':'Явного выигрыша от Qwen нет.'
  return `<div class="eyebrow">Обучение · ${r.train} человек из 8 городов</div>
        <h3>Как изменится вклад в общий фонд?</h3>
        <p>В каждой группе четыре человека. По их взносам и штрафам за шесть раундов прогнозируем, внесёт ли участник в седьмом раунде меньше, столько же или больше.</p>
        <div class="fieldResult">
          <b>Обученная смесь и прежние 50/50</b>
          <strong>${r.advantage?'Ошибка снизилась':prev.interval[0]>0?'Ошибка выросла':'Преимущество не подтверждено'}</strong>
          <p>Разница ошибок ${fmt(prev.delta,5)}. ${goodsInterval(prev,'городам')}.</p>
          <small>Раньше ответ Qwen и частоты в обучении имели равный вес. Теперь веса восьми источников подбираются на обучающих городах.</small>
        </div>
        <div class="fieldResult">
          <b>Что даёт сама Qwen 2.5 14B?</b>
          <p>${contribution} Разница со смесью, обученной без Qwen, ${fmt(ai.delta,5)}. ${goodsInterval(ai,'городам')}.</p>
          <small>Дополнительное сравнение. Вес Qwen в обученной смеси · ${fmt(100*r.weights.full.qwen,2)} %.</small>
        </div>
        <p><b>Где смесь ошибалась.</b> Она распознала ${fewer(r.models.full)} уменьшений вклада. Для взносов от 1 до 19 жетонов в шестом раунде точность составила ${goodsPercent(inside.models.full.accuracy)} (${goodsCorrect(inside.models.full)} из ${inside.n}), ошибка Брайера — ${fmt(inside.models.full.brier,5)}.</p>
        <details class="caseTotals"><summary>Веса восьми источников прогноза</summary>
          <table><thead><tr><th>Источник</th><th>Вес</th></tr></thead><tbody>
          ${Object.entries(goodsFactors).map(([key,name])=>`<tr style="background:none;color:inherit"><th scope="row">${name}</th><td>${fmt(100*r.weights.full[key],2)}&nbsp;%</td></tr>`).join('')}
          </tbody></table>
        </details>`
}

function transferFindings(r){
  const personal=r.comparisons.personal, history=r.comparisons.history_only
  const model=r.models.without_qwen, other=r.models.history_only
  return `<div class="eyebrow">Перенос без дообучения · ${r.train} человек в исходной игре</div>
    <h3>Сохранилась ли точность в другой игре?</h3>
    <p>В новой игре участники вносили от 0 до 10 жетонов. Для прогноза на седьмой раунд взяли личные взносы и общие суммы за шесть раундов. Веса смеси без Qwen оставили прежними.</p>
    <div class="fieldResult">
      <b>Смесь без Qwen и личные частоты</b>
      <strong>${r.advantage?'Ошибка снизилась':'Преимущество не подтверждено'}</strong>
      <p>Разница ошибок ${fmt(personal.delta,5)}. ${goodsInterval(personal,'сессиям')}.</p>
      <small>По пяти предыдущим изменениям вклада личные частоты дали ${goodsCorrect(r.models.personal)} верных прогнозов из ${r.n} (${goodsPercent(r.models.personal.accuracy)}).</small>
    </div>
    <div class="fieldResult">
      <b>Что меняется при сравнении с моделью «Только история»?</b>
      <p>Разница ошибок ${fmt(history.delta,5)}. ${goodsInterval(history,'сессиям')}. Интервал включает ноль.</p>
      <small>По доле угаданных решений смесь уступила модели истории. Верно ${goodsCorrect(model)} из ${r.n} (${goodsPercent(model.accuracy)}) против ${goodsCorrect(other)} из ${r.n} (${goodsPercent(other.accuracy)}).</small>
    </div>
    <p><b>Уменьшения вклада недооценены.</b> Средняя вероятность уменьшения составила ${goodsPercent(r.estimated[0])}, фактическая доля — ${goodsPercent(r.observed[0])}. По наиболее вероятному исходу смесь распознала ${fewer(model)} уменьшений.</p>
    <details class="caseTotals"><summary>Прогноз и факт по каждому исходу</summary>
      <table><thead><tr><th>Вклад</th><th>Прогноз</th><th>Факт</th></tr></thead><tbody>
      ${goodsLabels.map((name,i)=>`<tr style="background:none;color:inherit"><th scope="row">${name}</th><td>${goodsPercent(r.estimated[i])}</td><td>${goodsPercent(r.observed[i])}</td></tr>`).join('')}
      </tbody></table>
      <small>Прогноз усредняет вероятности смеси по всем людям. Факт показывает долю людей, выбравших этот исход.</small>
    </details>`
}

const leaderGroups={
  fixed:'Постоянные группы',random:'Смена партнёров',
  simultaneous:'Одновременный ход',leader:'С лидерством',
  edge:'Вклад 0 или 20',interior:'Вклад от 1 до 19'
}
function leaderFindings(r){
  const prev=r.comparisons.without_qwen, own=r.comparisons.own
  const falseAlarms=m=>m.matrix[1][0]+m.matrix[2][0]
  return `<div class="eyebrow">Новый эксперимент · 16 сессий</div>
    <h3>Помогает ли знать, как поступили другие?</h3>
    <p>По первым шести взносам участника и его группы прогнозируем следующий взнос. Модель обучалась на ${r.train} игроках из другого исследования. После нулевого взноса исключаем снижение, после максимального — рост.</p>
    <div class="fieldResult">
      <b>Сравнение с прежней смесью без Qwen</b>
      <strong>На ${goodsCorrect(r.models.social)-goodsCorrect(r.models.without_qwen)} верных прогнозов больше из ${r.n}</strong>
      <p>Разница ошибок ${fmt(prev.delta,5)}. ${goodsInterval(prev,'сессиям')}.</p>
    </div>
    <div class="fieldResult">
      <b>Что добавляет история группы?</b>
      <p>По сравнению с той же моделью, знающей только личные решения, разница ошибок ${fmt(own.delta,5)}. ${goodsInterval(own,'сессиям')}.</p>
    </div>
    <p>Модель распознала ${fewer(r.models.social)} снижений вклада. Прежняя смесь заметила ${fewer(r.models.without_qwen)}. Ложных сигналов стало больше, с ${falseAlarms(r.models.without_qwen)} до ${falseAlarms(r.models.social)}.</p>
    <details class="caseTotals"><summary>Где прогноз оказался сложнее?</summary>
      <table><thead><tr><th>Условия</th><th>Людей</th><th>Ошибка</th></tr></thead><tbody>
      ${Object.entries(leaderGroups).map(([key,name])=>`<tr><th scope="row">${name}</th><td>${r.segments[key].n}</td><td>${fmt(r.segments[key].models.social.brier)}</td></tr>`).join('')}
      </tbody></table>
      <small>В каждой паре строк те же 256 человек разделены по одному признаку. Вклад указан за шестой раунд.</small>
    </details>`
}
function goodsRows(r,models){
  return models.map(([id,name])=>`<tr><th scope="row">${name}</th><td>${fmt(r.models[id].brier,5)}</td><td>${fmt(100*r.models[id].accuracy,1)}&nbsp;%</td></tr>`).join('')
}
function goodsView(key){
  const r=reports[key], transfer=key==='dpg', leaders=key==='leaders'
  const models=Object.entries(goodsModels).filter(([id])=>Object.hasOwn(r.models,id))
  const source=leaders?['https://www.mdpi.com/2076-328X/16/8/1333','Chen и соавт., 2026','https://doi.org/10.17632/jcjtsc8fcg.1','CC BY 4.0']
    :transfer?['https://digitalcommons.chapman.edu/esi_working_papers/436/','Camera и соавт.','https://zenodo.org/records/20841177','CC BY 4.0']
    :['https://doi.org/10.1126/science.1153808','Herrmann и соавт., 2008','https://doi.org/10.5061/dryad.87301','CC0']
  return `<div class="stack">
    <div class="tabs row wrap">${tab(key)}</div>
    <div class="armGrid">
      <section class="miniArm stack">${leaders?leaderFindings(r):transfer?transferFindings(r):goodsFindings(r)}
        <small>Отрицательная разница означает, что ошибка ${leaders?'модели с учётом группы':'смеси'} меньше, чем у второго варианта.</small>
      </section>
      <section class="miniArm stack">
        <div class="eyebrow">Проверка · ${r.n} человек ${leaders?'в 16 сессиях':transfer?'в 9 сессиях':'из 8 других городов'}</div>
        <h3>Ошибка вероятностей и точность выбора</h3>
        ${leaders?`<label for="goodsGroup">Участники для таблицы и матрицы</label>
          <select id="goodsGroup" aria-controls="goodsScores goodsMatrix">
            <option value="">Все участники · ${r.n}</option>
            ${Object.entries(leaderGroups).map(([k,v])=>`<option value="${k}">${v} · ${r.segments[k].n}</option>`).join('')}
          </select>`:''}
        <table id="goodsScores">
          <thead><tr><th>Модель</th><th>Ошибка</th><th>Точность</th></tr></thead>
          <tbody>${goodsRows(r,models)}</tbody>
        </table>
        <small>Чем ниже ошибка Брайера, тем точнее вероятности трёх исходов. Точность показывает долю совпадений самого вероятного исхода с выбором участника.</small>
        <label for="goodsModel">Разобрать ошибки модели</label>
        <select id="goodsModel" data-study="${key}" aria-controls="goodsMatrix">${models.map(([id,name])=>`<option value="${id}">${name}</option>`).join('')}</select>
        <div id="goodsMatrix" aria-live="polite" aria-atomic="true">${goodsMatrix(r,models[0][0])}</div>
        <small>Строки показывают реальный выбор, столбцы — прогноз. На диагонали выделены совпадения.</small>
      </section>
    </div>
    <div class="row wrap">
      <a target="_blank" rel="noopener noreferrer" href="${source[0]}">${source[1]}</a>
      <a target="_blank" rel="noopener noreferrer" href="${source[2]}">Данные · ${source[3]}</a>
      <a download="${key}.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a>
    </div>
    <small>Проверена одна игровая ситуация. По ней нельзя судить о поступках в повседневной жизни или эффективности терапии.</small>
  </div>`
}
document.addEventListener('change',e=>{
  if(!['goodsModel','goodsGroup'].includes(e.target.id))return
  const model=document.getElementById('goodsModel'), group=document.getElementById('goodsGroup')?.value
  const report=reports[model.dataset.study], r=group?report.segments[group]:report
  if(e.target.id==='goodsGroup'){
    const models=Object.entries(goodsModels).filter(([id])=>Object.hasOwn(r.models,id))
    document.querySelector('#goodsScores tbody').innerHTML=goodsRows(r,models)
  }
  document.getElementById('goodsMatrix').innerHTML=goodsMatrix(r,model.value)
})

const letterActions={req:'Просьба',prop:'Предложение',cmt:'Обязательство'}
function letterResult(r,day,threshold){
  const group=r.chronology[day]
  return `<div class="fieldResult">
    <strong>Подходят ${group.eligible} из ${group.senders} отправителей</strong>
    <p>Минимум три дня писем есть у ${group.three_days}. После проверки дат и контекста осталось ${group.eligible} историй. Целевых обсуждений — ${group.target_threads}.</p>
    </div>
    <table aria-label="Ошибка Брайера по типам действий">
      <thead><tr><th>Действие</th><th>База</th><th>С историей</th></tr></thead>
      <tbody>${Object.entries(letterActions).map(([code,label])=>{
        const row=group.scores[code][threshold]
        return `<tr><th scope="row">${label}</th>${row?`<td>${fmt(row.base)}</td><td>${fmt(row.personal)}</td>`:'<td colspan="2">Один исход</td>'}</tr>`
      }).join('')}</tbody>
    </table>
    <small>Чем ниже ошибка Брайера, тем точнее вероятности. База рассчитана по более ранним письмам других отправителей в других обсуждениях.</small>
    ${threshold==='3'?'<small>При единогласии все случаи обязательства имеют один исход. Сравнение по этой строке пропущено.</small>':''}`
}
function correspondence(r){
  return `<div class="stack">
    <div class="tabs row wrap">${tab('bc3')}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <div class="eyebrow">BC3 · ${r.quality.documents} письмо · ${r.quality.threads} обсуждений</div>
        <h3>Будет ли в следующем письме просьба?</h3>
        <p>Три разметчика отмечали действия в предложениях. Мы проверили, помогает ли история писем одного отправителя предсказать, что встретится в его следующем ответе.</p>
        <div class="fieldResult"><strong>История помогла только для просьб</strong>
          <p>В основной проверке по большинству голосов ошибка прогноза просьбы снизилась. Для предложений и обязательств она выросла. Выборка мала.</p>
        </div>
        <details class="caseTotals"><summary>Сколько человек отметили действие?</summary>
          <table><thead><tr><th>В письме</th><th>0</th><th>1</th><th>2</th><th>3</th></tr></thead>
          <tbody>${Object.entries(letterActions).map(([k,label])=>`<tr><th scope="row">${label}</th>${r.ratings[k].counts.map(n=>`<td>${n}</td>`).join('')}</tr>`).join('')}</tbody></table>
          <small>Числа в таблице — письма. В одном письме могли встретиться разные действия. Отсутствие отметки само по себе не устанавливает намерения автора.</small>
        </details>
      </section>
      <section class="miniArm stack">
        <div class="eyebrow">Проверка устойчивости</div>
        <h3>Как меняется результат?</h3>
        <label for="letterVotes">Сколько оценок нужно для метки</label>
        <select id="letterVotes"><option value="1">Хотя бы одна</option><option value="2" selected>Две из трёх или больше</option><option value="3">Все три</option></select>
        <label for="letterDay">Как считать разные дни</label>
        <select id="letterDay"><option value="utc">По всемирному времени (UTC)</option><option value="local">По времени в записи</option></select>
        <div id="letterResult" class="stack" aria-live="polite">${letterResult(r,'utc','2')}</div>
      </section>
    </div>
    <div class="row wrap">
      <a target="_blank" rel="noopener noreferrer" href="https://www.cs.ubc.ca/~carenini/PAPERS/icwsm09.pdf#page=2">Ulrich, Murray и Carenini</a>
      <a target="_blank" rel="noopener noreferrer" href="https://www.cs.ubc.ca/labs/lci/bc3/download.html">BC3 · CC BY-SA 3.0</a>
      <a download="bc3.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a>
    </div>
    <small>Сводный расчёт PsyForge. Совпадение отправителя не подтверждает личность. Разметка текста не даёт оценки эффективности терапии или прогноза поведения в целом.</small>
  </div>`
}
document.addEventListener('change',e=>{
  if(!['letterVotes','letterDay'].includes(e.target.id))return
  document.getElementById('letterResult').innerHTML=letterResult(reports.bc3,
    document.getElementById('letterDay').value,document.getElementById('letterVotes').value)
})

const meetingMethods={full:'Вопрос и история',personal:'История без типа вопроса',context:'Тип вопроса без истории',base:'Частота у других'}
const meetingGroups={all:'Все вопросы',closed:'Закрытые вопросы',open:'Открытые и специальные'}
function meetingScores(r,group,method){
  const sample=group==='all'?r.overall:r.by_kind[group]
  const selected=sample.models[method]
  const [[tn,fp],[fn,tp]]=selected.matrix
  return `<div class="fieldResult">
    <b>${meetingMethods[method]} · ${sample.n} ответов</b>
    <strong>Найдено ${tp} из ${tp+fn} согласий</strong>
    <p>Пропущено ${fn}. Ложных срабатываний — ${fp}.</p>
    <p>Верно ${tn+tp} из ${sample.n} · ${goodsPercent((tn+tp)/sample.n)}. Если всегда ожидать отсутствие метки, верно ${tn+fp}.</p>
    <small>Средний прогноз ${goodsPercent(selected.predicted)}. В разметке ${goodsPercent(sample.observed)}.</small>
  </div>
  <table aria-label="Ошибка вероятностей и число найденных согласий">
    <thead><tr><th>Прогноз</th><th>Ошибка</th><th>Найдено</th></tr></thead>
    <tbody>${Object.entries(meetingMethods).map(([id,label])=>{
      const v=sample.models[id]
      return `<tr style="background:${id===method?'var(--light)':'none'};color:inherit"><th scope="row">${label}</th><td>${fmt(v.brier)}</td><td>${v.matrix[1][1]}</td></tr>`
    }).join('')}</tbody>
  </table>`
}
function meetingView(r){
  const c=r.comparisons['full-personal']
  return `<div class="stack">
    <div class="tabs row wrap">${tab('meeting')}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <div class="eyebrow">ICSI · ${r.meetings} встречи · ${r.respondents} участника · ${r.n} ответов</div>
        <h3>Начнётся ли ответ с явного согласия?</h3>
        <p>На рабочих встречах мы проверяли первые реплики других участников после вопроса. К моменту прогноза известно, кто начинает говорить. История берётся только из первых 20 минут этой встречи.</p>
        <div class="fieldResult">
          <strong>Тип вопроса снизил ошибку на ${goodsPercent(-c.delta/r.overall.models.personal.brier)}</strong>
          <p>Сравниваем два прогноза с личной историей по всем вопросам. Разница ошибок Брайера ${fmt(c.delta)}. Меньше — лучше.</p>
          <small>При исключении по одной встрече разница от ${fmt(c.without_one_meeting[0])} до ${fmt(c.without_one_meeting[1])}. Это проверка устойчивости, не доверительный интервал.</small>
        </div>
        <p>При пороге 50 % объединённая модель пропустила 24 из 26 согласий. Отсутствие метки согласия не означает отказ.</p>
        <details class="caseTotals"><summary>Как различаются вопросы?</summary>
          <table><thead><tr><th>Тип</th><th>Ответов</th><th>Согласий</th></tr></thead>
          <tbody>${Object.entries(r.by_kind).map(([key,g])=>`<tr><th scope="row">${meetingGroups[key]}</th><td>${g.n}</td><td>${g.models.full.matrix[1].reduce((a,b)=>a+b,0)}</td></tr>`).join('')}</tbody></table>
          <small>Закрытые допускают ответ «да» или «нет». Остальные здесь включают открытые вопросы и вопросы с вопросительным словом.</small>
        </details>
      </section>
      <section class="miniArm stack">
        <div class="eyebrow">Разбор ошибок · порог 50 %</div>
        <h3>Что модель пропускает?</h3>
        <label for="meetingGroup">Тип вопроса</label>
        <select id="meetingGroup">${Object.entries(meetingGroups).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select>
        <label for="meetingMethod">Прогноз</label>
        <select id="meetingMethod">${Object.entries(meetingMethods).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select>
        <div class="stack" id="meetingScores" aria-live="polite">${meetingScores(r,'all','full')}</div>
        <small>Ошибка учитывает вероятность каждого ответа. Для подсчёта совпадений вероятность от 50 % считается прогнозом согласия.</small>
      </section>
    </div>
    <div class="row wrap">
      <a target="_blank" rel="noopener noreferrer" href="https://www.sri.com/wp-content/uploads/2021/12/the_icsi_meeting_recorder_dialog_act_mrda_corpus.pdf#page=2">Разметка MRDA</a>
      <a target="_blank" rel="noopener noreferrer" href="https://groups.inf.ed.ac.uk/ami/icsi/download/">ICSI · CC BY 4.0</a>
      <a download="meeting.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a>
    </div>
    <small>Сводный расчёт PsyForge по разметке реплик. Одни и те же участники встречаются несколько раз. Здесь нет независимой проверки повседневных поступков в разные дни.</small>
  </div>`
}
document.addEventListener('change',e=>{
  if(!['meetingGroup','meetingMethod'].includes(e.target.id))return
  document.getElementById('meetingScores').innerHTML=meetingScores(reports.meeting,
    document.getElementById('meetingGroup').value,document.getElementById('meetingMethod').value)
})
