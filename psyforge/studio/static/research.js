import {fieldPanel} from "./fieldstudies.js"
import {learningPanel} from "./learning.js"
import {discovery} from './discovery.js'
import {engine} from './workspace.js'
import {disputed} from './course7.js'
const labels={demands:'Требования',withdrawals:'Уходы',strain:'Напряжение',ruptures:'Прерванные разговоры'}
const partitions={training:'Подбор',validation:'Проверка',neutral:'Без переноса'}
const value=(n)=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2})
const plural=new Intl.PluralRules('ru')
const quantity=(n,one,few,many)=>value(n)+' '+({one,few,many}[plural.select(n)]||many)
const date=d=>new Date(d).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'})
const action=(text,target,kind='')=>`<button type="button" class="${kind}" data-go="${target}">${text}</button>`
const partName=(i,r)=>i===6?'Последовательность':r.methods[i]
const parts=['до','курс','после']
const source=(key,kind)=>'/study/'+key+'/'+kind
function rate(r,i,part){
  const cell=r.phases[i][part]
  if(!cell)return '—'
  return value(cell[r.params.endpoint]/cell.n*(r.params.endpoint==='strain'?1:100))
}
export function transitions(r,report){
  if(!report.branches[0].triples)return '<p>Здесь нет трёх повторений одной ситуации. Для всех ситуаций задайте не меньше трёх полных циклов событий.</p>'
  const frac=(a,b)=>b?value(100*a/b)+'% · '+a+' / '+b:'—'
  return `<small>Три последовательных появления одной ситуации в одной жизни. Если во второй раз поступок изменился, что произошло в третий? Нагрузка и предыдущий опыт могут отличаться.</small>
    <div class="scroll"><table><thead><tr><th>Ветка</th><th>Возврат к первому</th><th>Повтор второго</th><th>Иной</th><th>Возврат после курса</th></tr></thead><tbody>
    ${report.branches.map((b,i)=>`<tr><th>${partName(i,r)}</th><td>${frac(b.returned,b.changed)}</td><td>${b.retained}</td><td>${b.other}</td><td>${frac(b.after_returns,b.after)}</td></tr>`).join('')}
    </tbody></table></div>
    <small>Проверочные старты · по ${report.branches[0].triples} троек на ветку. Окна пересекаются. Последний столбец учитывает только тройки с третьим событием после курса. Возврат к прежнему действию сам по себе не означает ухудшения.</small>
    ${report.branches.map((b,i)=>b.example?`<details><summary>${partName(i,r)} · первый возврат · №${b.example.seed}</summary>
    <div class="row wrap">${b.example.sequence.map(e=>action('№ '+e.episode+' · '+e.action+' · нагрузка '+e.load,'example:'+i+':'+b.example.seed+':'+e.episode)).join('')}</div></details>`:'').join('')}`
}
function summary(r){
  const {params:p}=r
  const factor=p.endpoint==='strain'?1:100
  const units=factor===1?'баллов':'на 100 событий'
  const diff=r.estimates[6].mean*factor
  const smart=p.order==='adaptive'
  const plan=smart?'По напряжению перед встречей':r.candidate.map(i=>r.methods[i]).join(' → ')
  const visits=Math.ceil((p.count-p.baseline-p.followup)/p.cadence)
  const combos=Array.from({length:visits},(_,j)=>r.candidate[j%r.candidate.length]).filter(v=>v===0).length
  const fields=r.techniques?.['0']??(visits*3+combos*2)*p.repeats
  const codes=[...new Set([...r.training,...r.validation].flatMap(c=>Object.keys(c)))]
  const largest=Math.max(...r.estimates.map(e=>Math.abs(e.mean)),.01)
  return `<div class="stack">
    <div class="row between wrap"><div><div class="eyebrow">Проверка на новых стартах · ${date(r.date)}</div><h2>${plan}</h2></div><span class="pill">v${r.version} · ${engine(r)}</span></div>
    <div class="counters">
     <div><small>Событий всего</small><h2>${value(r.totals.episodes)}</h2></div>
     <div><small>Все встречи</small><h2>${value(r.totals.meetings)}</h2></div>
     <div><small>Из них расстановок</small><h2>${value(fields)}</h2></div>
     <div><small>Стартов в группе</small><h2>${p.repeats}</h2></div>
     <div><small>Без переноса</small><h2>${r.neutral_checked} / ${p.repeats}</h2></div>
    </div>
    <div class="sourceNote stack">
    <div class="row wrap between"><b>${r.model?'Серия с ИИ · '+engine(r):'Серия на правилах · без вызовов ИИ'}</b>${action('Открыть первую расстановку →','firstVisit','primary')}</div>
    <p>${quantity(p.repeats,'старт','старта','стартов')} × 3 расчёта × 8 веток × ${quantity(p.count,'эпизод','эпизода','эпизодов')}. В каждой жизни с курсом — ${quantity(visits,'встреча','встречи','встреч')}. Контроль без переноса повторяет проверочные старты.</p>
    <small>${r.model?'Различных ответов модели по ключам запросов — '+value(r.unique_draws)+'. Использований в записях — '+value(r.totals.agent_lines)+'. Одинаковые входы и начальные числа используют один ответ.':'Это отдельный архив с 12 повторяющимися типами событий. Количество встреч включает все методы и контрольные повторы.'}</small>
    </div>
    ${discovery(r)}
    ${smart?`<div class="detail stack"><h3>Гипотеза · изменять упражнение в зависимости от состояния</h3>
      ${r.strata.map((g,j)=>`<div><b>${j?'От 50':'Ниже 50'} · ${r.methods[r.candidate[j]]}</b><p>${g[r.candidate[j]].count?'На подборе у этой ветки встреч в группе — '+g[r.candidate[j]].count+'.':'Для этой группы нет наблюдений. Взято первое упражнение общего рейтинга.'}</p></div>`).join('')}
      <small>Подбор учитывает основной показатель в эпизодах встреч, отдельно для двух уровней напряжения. Сравнение на новых стартах использует выбранный период. Граница 50 — допущение симулятора.</small>
      ${r.candidate[0]===r.candidate[1]?'<p>Подбор дал одинаковую технику в обеих группах.</p>':''}</div>`:''}
    ${r.model?`<details><summary>Аудит диалогов и расстановок</summary>
      <p>Встреч с размещением фигур — ${Object.values(r.casts||{}).reduce((a,b)=>a+b,0)} из ${fields}.</p>
      <p>Остановки по коду клиента — ${r.stops?.['код']||0}. Дополнительно по словам клиента — ${r.stops?.['слова клиента']||0}.</p>
      ${Object.entries(r.casts||{}).map(([k,v])=>'<p>'+k+' — '+v+'</p>').join('')}
      <small>Включены контрольные повторы. Встреча может закончиться до расстановки фигур.</small></details>`:''}
    ${p.repeats<10?'<p class="caution">Пилот · меньше 10 проверочных стартов. Данных для оценки устойчивости недостаточно.</p>':''}
    <div class="detail stack"><div class="eyebrow">Показатель · ${labels[p.endpoint]} · ${p.window==='после'?'после курса':'во время курса'}</div>
    <h3>Разница с контролем &nbsp; ${diff>0?'+':''}${value(diff)} ${units}</h3>
    <p>${r.discovery?'Гипотеза зафиксирована до проверки.':smart?'Правило выбора зафиксировано после подбора.':p.order==='auto'?'Для подбора взяты два упражнения с наименьшим значением показателя. При равенстве использован порядок веток.':'Порядок упражнений задан до расчёта.'}
    ${Math.ceil((p.count-p.baseline-p.followup)/p.cadence)<r.candidate.length?'Встреч недостаточно, чтобы попробовать все выбранные упражнения.':''}</p>
    <small>Подбор №${p.seed}–${r.first-1} · Проверка №${r.first}–${r.first+p.repeats-1}. В контрольном расчёте переноса нет и поступки всех веток должны совпадать.</small></div>
    ${r.contrasts?`<details><summary>Сравнение с каждым компонентом</summary>
      ${r.contrasts.map(c=>'<p>Комбинация минус '+r.methods[c.method]+' · '+value(c.mean*factor)+' '+units+(c.bounds?' · интервал '+c.bounds.map(v=>value(v*factor)).join(' … '):'')+'</p>').join('')}
      <small>Одинаковые старты и период. Разница с одним компонентом не доказывает синергию.</small></details>`:''}
    <h3>Разница каждой ветки с жизнью без встреч</h3>
    <div class="effects">${r.estimates.slice(0,7).map((e,i)=>{
      const w=Math.abs(e.mean)/largest*49
      return `<div><span>${partName(i,r)}</span><div class="axis"><i style="left:${e.mean<0?50-w:50}%;width:${w}%;background:${e.mean<0?'#137f75':'#b96b33'}"></i></div><b>${e.mean>0?'+':''}${value(e.mean*factor)}</b></div>`
    }).join('')}</div>
    <small>Слева от нуля значение ниже контроля, справа — выше. Единица сравнения — старт. Направление различия не определяет пользу. Посмотрите на уходы и последствия в отдельных записях.</small>
    <div class="scroll"><table><thead><tr><th>Ветка</th><th>До</th><th>Курс</th><th>После</th><th>Интервал разницы</th></tr></thead><tbody>
    ${r.phases.map((row,i)=>`<tr><th>${partName(i,r)}</th>${parts.map(k=>'<td>'+rate(r,i,k)+'</td>').join('')}<td>${r.estimates[i].bounds?.map(x=>value(x*factor)).join(' … ')||'—'}</td></tr>`).join('')}</tbody></table></div>
    <small>Показатель в ${units==='баллов'?'условных баллах':'расчёте на 100 событий'}. При 10 и более стартах показан описательный 95% интервал разницы по 1 000 повторным выборкам пар. Он не учитывает ошибки самой модели.</small>
    <details><summary>Частоты действий и совпадения с планом</summary>
      ${['training','validation'].map(k=>`<div class="scroll"><table><thead><tr><th>${partitions[k]}</th>${codes.map(k=>'<th>'+k+'</th>').join('')}<th>По плану</th></tr></thead>
      <tbody>${r[k].map((c,i)=>`<tr><th>${k==='training'?r.methods[i]:partName(i,r)}</th>${codes.map(a=>'<td>'+(c[a]||0)+'</td>').join('')}<td>${k==='validation'&&r.pairs[i].observable?r.pairs[i].aligned+' / '+r.pairs[i].observable:'—'}</td></tr>`).join('')}</tbody></table></div>`).join('')}
      <small>Частоты учитывают все периоды. Совпадение кода действия с планом уточнить или сделать паузу не доказывает причинную связь.</small>
    </details>
    <h3>Повторные ситуации</h3>
    ${action('Найти возвраты к прежним действиям','patterns')}
    <div id="transitions" class="stack" role="status"></div>
    <h3>От результата к разговору</h3>
    <div class="row wrap"><select id="part" aria-label="Выборка">${['validation','training','neutral'].map(k=>`<option value="${k}">${partitions[k]}</option>`).join('')}</select>
    <select id="trial" aria-label="Номер старта">${r.sample.map((s,i)=>`<option value="${i}">№${s.seed} · расхождений ${s.differences}</option>`).join('')}</select>
    ${action('Сравнить жизни','trial','primary')}${action('К расстановке','inspect')}</div>
    <small>Сравнение начинается с первого различия в поступках или с начала записи. Кнопка расстановки открывает первую встречу выбранного старта.</small>
    ${r.probe?`<details><summary>Ретроспективная проверка · D13</summary><p>При сомнении в искренности наставника модель выбрала уточнение в ${r.probe[7]} из ${p.repeats} попыток без терапии. Этот пример и варианты действий были известны разработчику. Это проверка сценария с отдельным одиночным событием.</p>${action('Открыть карточку','source:D13','link')}</details>`:''}
    <hr><h3>Архив и проверка целостности</h3>
    <div class="row wrap">${action('Сверить все записи','check')}<a href="${source(r.id,'sqlite')}">База SQLite</a><a href="/study/${r.id}" download="manifest.json">Паспорт JSON</a></div>
    <output id="verified"></output>
    ${r.version===7&&r.model?`<section class="detail stack" id="planAudit">
      <h3>Проверка планов по репликам</h3>
      <small>В психодинамическом упражнении упоминание опасения могло засчитаться как план. Сверьте намерение клиента с тем, как программа учла встречу.</small>
      <button data-go="auditPlans">Проверить записи · ${r.params.repeats} стартов</button>
      <div id="planResults" role="status" class="stack"></div></section>`:''}
    <div class="downloads">${Object.entries(partitions).map(([k,label])=>`<div class="row wrap"><b class="fill">${label}</b><a href="${source(r.id,k+'/csv')}">Таблица CSV</a><a href="${source(r.id,k+'/jsonl')}">Записи JSONL</a></div>`).join('')}</div>
    <small class="fingerprint">SHA-256 · ${r.fingerprint}</small>
    <h3>Следующий эксперимент</h3>
    <small>${smart?'Для сравнения с фиксированным чередованием перенесите пару в форму.':'Перенесите порядок упражнений в форму с новыми стартами.'} Можно проверить, изменится ли результат при обратном порядке. Сравнение будет описательным.</small>
    <div class="row wrap">${action('Зафиксировать '+r.candidate.join(''),'prepare:direct')}
    ${r.candidate.join('')!==[...r.candidate].reverse().join('')?action('Обратный порядок '+[...r.candidate].reverse().join(''),'prepare:reverse'):''}</div>
    ${action('Повторить исходный расчёт на следующих стартах','repeat')}
    </div>`
}
export function studiesPage(r,catalog,inputs,names,header){
  return header('Исследования',action('Проверить прогноз','blind')+`<select id="studyPick" aria-label="Сохранённые серии"><option value="">Новая серия</option>${catalog.filter(j=>!j.invalid).map(j=>`<option value="${j.id}" ${j.id===r?.id?'selected':''}>${engine(j)} · ${date(j.date)} · №${j.params.seed} · ${labels[j.params.endpoint]}</option>`).join('')}</select>`,'PsyForge · Сравнение и проверка')+
  `${fieldPanel()}${learningPanel()}${caseSection()}${followupSection()}${dyadSection()}${twinSection()}${pairedSection()}<div class="layout studies"><section class="stack">
    <div class="box pad">${r?summary(r):'<div class="stack"><div class="eyebrow">Протокол исследования</div><h2>Одна личность, восемь жизней</h2><p>Выберите показатель и период сравнения. Все ветки получают одинаковый календарь событий. После подбора последовательности её проверят на новых стартах и отдельно повторят расчёт с отключённым переносом.</p><div class="detail">Результаты появятся здесь. Каждая серия сохраняется вместе с записями, параметрами и таблицей событий.</div></div>'}</div>
    <section class="box pad stack" id="perception">
      <div class="eyebrow">Отдельный эксперимент · Qwen 2.5 14B</div>
      <h2>Что доступно заместителю?</h2>
      <p>В новых сценах имена, история клиента и диалоги скрыты от заместителей. На состояние влияют расстояние, встречный взгляд и прошлое движение.</p>
      <div class="row wrap">${action('Открыть контрольные пробы','perception')}</div>
      <div id="perceptionResults" role="status"></div>
    </section>
    ${symbolsPanel()}
    ${cooperationReport()}
    ${externalReport()}
    <div class="box pad stack"><h2>Методы и источники</h2><div class="tabs">${names.map((n,i)=>action(n,'guide:'+i)).join('')}</div></div>
    </section>
    <form id="series" class="box pad stack"><h2>Параметры серии</h2>
    <label>Основной показатель<select name="endpoint">${Object.entries(labels).map(([k,t])=>`<option value="${k}">${t}</option>`).join('')}</select></label>
    <label>Когда сравнивать<select name="window"><option value="курс">Во время курса</option><option value="после">После курса</option></select></label>
    <label>Последовательность<input name="order" value="auto" pattern="auto|adaptive|discover|[0-5]{1,6}" required></label>
    <div class="row wrap modes">${action('Подбор пары','order:auto')}${action('По состоянию','order:adaptive')}${action('По этапам','order:discover')}</div>
    <input type="hidden" name="parent" value="">
    <div id="priorNotice" class="detail" hidden>Продолжение серии · порядок зависит от прошлого результата. Менять можно старты и число повторов.<button type="button" class="link" data-go="clearPrior">Отвязать</button></div>
    <small>discover — подбор по этапам, нужны две встречи. auto — подбор по показателю. adaptive — выбор по напряжению до встречи, только для ИИ. Для своего порядка укажите до шести цифр подряд. ${names.slice(0,6).map((n,i)=>i+' — '+n).join(', ')}.</small>
    ${inputs(true)}
    </form></div>`
}
export async function calculate(values,out,signal){
  const response=await fetch('/calculate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values),signal})
  if(!response.ok)throw Error('Проверьте число эпизодов и границы курса')
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader()
  let text=''
  for(;;){
    const {value,done}=await reader.read()
    if(done)throw Error('Расчёт прерван до сохранения')
    text+=value
    const lines=text.split('\n')
    text=lines.pop()
    for(const line of lines){
      const msg=JSON.parse(line)
      if(msg.error)throw Error(msg.error)
      if(msg.result)return msg.result
      out.textContent=partitions[msg.part]+' · '+msg.done+' / '+msg.total
    }
  }
}

// Aggregate only. This experiment is independent of every selected simulated study.
const negotiation={"n":50,"positive":29,"base_brier":0.24925089179548157,"synthetic":false,"external_validation":false,"profile":{"brier":0.286038,"vs_base":{"mean":0.03678710820451842,"interval":[-0.003239305588585024,0.0787417288941736]},"by_class":{"0":0.5794857142857143,"1":0.07354137931034484},"calibration":[{"bin":1,"n":1,"predicted":0.3,"observed":0},{"bin":2,"n":1,"predicted":0.45,"observed":1},{"bin":3,"n":29,"predicted":0.7075862068965517,"observed":0.6206896551724138},{"bin":4,"n":19,"predicted":0.8473684210526315,"observed":0.5263157894736842}]},"context":{"brier":0.2897,"vs_base":{"mean":0.04044910820451842,"interval":[0.005676694411414979,0.078628418549346]},"by_class":{"0":0.5339285714285714,"1":0.11284482758620688},"calibration":[{"bin":2,"n":7,"predicted":0.55,"observed":0.5714285714285714},{"bin":3,"n":28,"predicted":0.65,"observed":0.6785714285714286},{"bin":4,"n":15,"predicted":0.85,"observed":0.4}]},"vs_context":{"mean":-0.003661999999999999,"interval":[-0.05437399999999999,0.04549799999999998]},"better_on_task":false}
function externalReport(){
  const r=negotiation
  const digits=n=>Number(n).toLocaleString('ru-RU',{minimumFractionDigits:3,maximumFractionDigits:3})
  const range=a=>a.map(digits).join(' … ')
  const bar=(n,style)=>`<div class="bar" aria-hidden="true"><i style="width:${n*100}%;background:${style}"></i></div>`
  const pct=n=>Number(n).toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:1})
  const exportURL='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify(r,null,2))
  return `<section class="box pad stack" id="negotiations">
    <div class="row between wrap"><div><div class="eyebrow">Отдельный тест · CaSiNo · 21.12.2026</div>
      <h2>Помог ли профиль предсказать поступок?</h2></div><span class="pill offline">Qwen 2.5 · 14B</span></div>
    <p>В ${r.positive} из ${r.n} отложенных пар участник объяснил просьбу своей потребностью в первых трёх репликах. В тесте использованы переговоры людей о ресурсах. Выбор серии выше на него не влияет.</p>
    <div class="mindGrid">${[['Частота на подборе',r.base_brier],['Только приоритеты',r.context.brier],['С профилем',r.profile.brier]].map(([label,n])=>`<div class="detail"><small>${label}</small><h2>${digits(n)}</h2></div>`).join('')}</div>
    <small>Ошибка Брайера · меньше лучше. Профиль не показал преимущества. Это отдельная проверка одной стратегии переговоров. Перенос результатов на личность Энди и терапию не проверялся.</small>
    <details><summary>Когда модель переоценивала вероятность?</summary>
      <div class="stack">
      <p>Разность ошибок с профилем и без него — ${digits(r.vs_context.mean)}. Парный интервал 95% — ${range(r.vs_context.interval)}. Разность с частотной базой — ${digits(r.profile.vs_base.mean)}, интервал — ${range(r.profile.vs_base.interval)}.</p>
      ${[['С профилем',r.profile],['Только приоритеты',r.context]].map(([name,group])=>`<h3>${name}</h3>
        <div class="mindGrid">${group.calibration.map(c=>`<div class="detail stack">
        <b>${c.bin*20}–${(c.bin+1)*20}% · пар ${c.n}</b>
        <div>Прогноз · ${pct(c.predicted)}${bar(c.predicted,'#5168aa')}</div>
        <div>Наблюдалось · ${pct(c.observed)}${bar(c.observed,'#13776d')}</div></div>`).join('')}</div>`).join('')}
      <small>База рассчитана на 116 других парах. В каждой группе показаны только непустые интервалы. Малые группы нестабильны.</small>
      <div class="row wrap"><a href="${exportURL}" download="casino-score.json">Скачать сводку JSON</a>
      <a href="https://convokit.cornell.edu/documentation/casino-corpus.html" target="_blank" rel="noreferrer">Chawla и соавт. · CaSiNo, CC BY 4.0 ↗</a></div>
      </div>
    </details></section>`
}

export async function auditPlans(r,api,target){
  const flags=[]
  let total=0
  for(let i=0;i<r.params.repeats;i++){
    if(!target.isConnected)return
    target.textContent='Проверочная выборка · '+(i+1)+' / '+r.params.repeats
    const seed=r.first+i
    const record=await api('study/'+r.id+'/validation/'+seed)
    if(record.study!==r.id||record.partition!=='validation'||record.seed!==seed)throw Error('Получена другая запись')
    record.branches.forEach((branch,index)=>branch.episodes.forEach((e,day)=>{
      if(e.session?.tech!==1||e.session.outcome!=='План')return
      total++
      if(disputed(e))flags.push({index,seed,day})
    }))
  }
  target.innerHTML='<b>Отметок о плане в этом упражнении — '+total+'. Под вопросом — '+flags.length+'.</b>'+
    '<small>Повторная проверка ищет намерение и тему в одном предложении. Возможны ошибки. Исходные расчёты сохранены.</small>'+
    flags.map(({index,seed,day})=>`<button data-go="showPlan:${index}:${seed}:${day}">№${seed} · ${partName(index,r)} · эпизод ${day+1} →</button>`).join('')
}

// Poncela-Casasnovas et al. Derived aggregates, CC BY-SA 4.0.
const cooperation={"attribution":"Poncela-Casasnovas et al., https://zenodo.org/records/1127154, derived round 10 aggregates","brier":{"frequency":0.25159464601123593,"game":0.24371620244103018,"history":0.2522765363128492,"last":0.39664804469273746,"personal":0.23536105938340576,"situation":0.2853072625698324},"compared":{"frequency":{"delta":0.0006818903016132177,"interval":[-0.014898282229891705,0.016327224849830756],"leave_one_out":[-0.0024204838774960166,0.0034581716215618787],"superior":false},"game":{"delta":0.008560333871818997,"interval":[-0.02678932063518337,0.04251092198572346],"leave_one_out":[0.002082796163918384,0.01451541955570081],"superior":false},"last":{"delta":-0.14437150837988824,"interval":[-0.18609660574412532,-0.10195680628272251],"leave_one_out":[-0.15493421052631579,-0.137966472303207],"superior":true},"personal":{"delta":0.016915476929443406,"interval":[-0.005081893004115232,0.03825763845782467],"leave_one_out":[0.012976125635439359,0.021469473796563134],"superior":false},"situation":{"delta":-0.03303072625698322,"interval":[-0.06220720720720718,-0.008901315789473669],"leave_one_out":[-0.03783527696793001,-0.02383237822349569],"superior":true}},"errors":{"bin 0":{"brier":0.5832142857142858,"forecast":0.10714285714285715,"n":7,"observed":0.7142857142857143},"bin 1":{"brier":0.2527896341463415,"forecast":0.2685975609756098,"n":164,"observed":0.3902439024390244},"bin 2":{"brier":0.254618320610687,"forecast":0.4267175572519084,"n":131,"observed":0.4732824427480916},"bin 3":{"brier":0.21711538461538463,"forecast":0.6365384615384615,"n":52,"observed":0.6730769230769231},"bin 4":{"brier":0.03249999999999999,"forecast":0.8250000000000001,"n":4,"observed":1},"game -1,-1":{"brier":0.26142857142857145,"forecast":0.3628571428571429,"n":70,"observed":0.44285714285714284},"game -1,0":{"brier":0.16250000000000003,"forecast":0.4785714285714286,"n":7,"observed":0.2857142857142857},"game -1,1":{"brier":0.2080821917808219,"forecast":0.38767123287671235,"n":73,"observed":0.3561643835616438},"game 0,-1":{"brier":0.23866666666666667,"forecast":0.4266666666666667,"n":15,"observed":0.6666666666666666},"game 0,0":{"brier":0.195,"forecast":0.35,"n":4,"observed":0.5},"game 0,1":{"brier":0.21884615384615383,"forecast":0.3769230769230769,"n":13,"observed":0.3076923076923077},"game 1,-1":{"brier":0.3492391304347826,"forecast":0.3818840579710145,"n":69,"observed":0.7971014492753623},"game 1,0":{"brier":0.3253125,"forecast":0.375,"n":16,"observed":0.75},"game 1,1":{"brier":0.2107692307692308,"forecast":0.38461538461538464,"n":91,"observed":0.3076923076923077},"outcome 0":{"brier":0.1430718085106383,"forecast":0.35664893617021276,"n":188,"observed":0},"outcome 1":{"brier":0.3730441176470588,"forecast":0.41205882352941176,"n":170,"observed":1}},"forecast":"6675c44ca8d3fe11d38f9584aeaadc6461a7901869e8264cb7020189feeddccb","license":"CC BY-SA 4.0","manifest":{"counts":{"aggregate_rows":412,"development":159,"dummy_rows":601,"excluded":24,"pair_rows":7304,"participants":541,"test":358,"unmatched_block_rows":160},"inputs":"df9f8ae14463bfb703461d37d8283291d858f9126e08748bfcd5dc2e142fb504","labels":"0eab6947fea59fc322729717547873950a9f3466160d44f8639e47ab8dd6f056","plan":"fa5dd720cd8e640d905143ddb48832b00e25575c413412b1d1e317e8a68c39e6","script":"188bc572e7220ecc78604992fddac0881285fadf052dabbbd059661038a2f351","source":"c63b99ba7554908e54393eb9f8267a98de1a3d9bdd123a77f60f2b2122236013"},"receipt":"704498b0912b1624007657f1acb4ddd6317c3b6b619093c1aa309f13b33964e0","scorer":"426507d90540766dd0fd518655d1141843895aa6280f716f40241c1698f9810c","settings":{"body":{"format":{"additionalProperties":false,"properties":{"percent":{"maximum":100,"minimum":0,"type":"integer"}},"required":["percent"],"type":"object"},"model":"qwen2.5:14b-instruct","options":{"num_ctx":4096,"num_predict":64,"seed":73045,"temperature":0},"stream":false},"model_digest":"7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6","ollama":"0.24.0","prompt":"Estimate the probability in integer percent that a human player chooses C in round 10 of a sequence of simultaneous decisions with changing partners. Mutual C gives 10 points each, mutual D gives 5 each. A lone C gets S, a lone D gets T. If provided, history is chronological [S,T,own action,partner action] for the first 9 rounds. Consider the player's past behavior when available. Output only JSON with percent for C. Current round and any history: ","protocol":"fa5dd720cd8e640d905143ddb48832b00e25575c413412b1d1e317e8a68c39e6","runner":"07c0e3e2093a9fb7a95ed58cb9aa34441fc7666046c6243d1008d51670af8f94"}}
function cooperationReport(){
  const r=cooperation,c=r.compared,n=r.manifest.counts
  const fmt=x=>x.toLocaleString('ru-RU',{minimumFractionDigits:4,maximumFractionDigits:4})
  const range=a=>a.map(fmt).join(' … ')
  const percentage=x=>x.toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:1})
  const names={frequency:'Общая частота',game:'Частота в этом типе игры',personal:'Личная частота',last:'Повтор последнего выбора',situation:'14B без истории'}
  const verdict=c.frequency.superior?'Ошибка ниже общей частотной базы.':'Преимущество над общей частотой не подтверждено.'
  const history=c.situation.superior?'История улучшила прогноз относительно той же модели без истории.':'Польза истории относительно той же модели без истории не подтверждена.'
  return `<section class="box pad stack" id="cooperation">
    <div class="row between wrap"><div><div class="eyebrow">Внешняя проверка · Dr Brain · 21.12.2026</div>
      <h2>Помогли ли девять прошлых решений предсказать десятое?</h2></div><span class="pill offline">Qwen 2.5 · 14B</span></div>
    <p>В каждой игре человек решал, сотрудничать ли с партнёром. Модель знала условия новой игры и историю выборов обеих сторон. В проверке участвовали ${n.test} человек из 30 отдельных групп.</p>
    <div class="mindGrid">${[['14B с историей',r.brier.history],['14B без истории',r.brier.situation],['Общая частота',r.brier.frequency]].map(([label,x])=>`<div class="detail stack"><small>${label}</small><b>${fmt(x)}</b></div>`).join('')}</div>
    <small>Ошибка Брайера. Чем меньше, тем точнее прогноз вероятности.</small>
    <p>${verdict} ${history}</p>
    <details><summary>Сравнения и устойчивость</summary>
      <div class="stack">
        <small>Из ошибки модели с историей вычтена ошибка каждого способа. Отрицательные значения говорят в пользу модели с историей. Интервалы рассчитаны по 5 000 повторным выборкам целых групп.</small>
        <div class="scroll"><table><thead><tr><th>Сравнение</th><th>Ошибка способа</th><th>Разность</th><th>95% интервал</th><th>Исключение одной группы</th></tr></thead>
        <tbody>${Object.entries(names).map(([k,name])=>`<tr><th>${name}</th><td>${fmt(r.brier[k])}</td><td>${fmt(c[k].delta)}</td><td>${range(c[k].interval)}</td><td>${range(c[k].leave_one_out)}</td></tr>`).join('')}</tbody></table></div>
        <h3>Как часто люди выбирали сотрудничество?</h3>
        <div class="mindGrid">${[0,1,2,3,4].filter(i=>r.errors['bin '+i]).map(i=>{
          const b=r.errors['bin '+i]
          return `<div class="detail stack"><b>${20*i}–${20*(i+1)}% · человек ${b.n}</b>
            <div>Прогноз · ${percentage(b.forecast)}<div class="bar"><i style="background:#5168aa;width:${100*b.forecast}%"></i></div></div>
            <div>Наблюдалось · ${percentage(b.observed)}<div class="bar"><i style="background:#13776d;width:${100*b.observed}%"></i></div></div></div>`
        }).join('')}</div>
        <small>Базовые частоты рассчитаны на других ${n.development} участниках. Исключено из-за пропусков — ${n.excluded}. Есть раунды с автоматическим соперником. Данные публичны и могли присутствовать в обучении модели. Тест не подтверждает точность семейной биографии или эффективность терапии.</small>
        <div class="row wrap"><a download="cooperation-score.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать сводку JSON</a>
        <a href="https://zenodo.org/records/1127154" target="_blank" rel="noreferrer">Poncela-Casasnovas и соавт. · агрегаты по раунду 10</a>
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a></div>
      </div>
    </details></section>`
}

export function perceptionReport(report){
  const {blind,leak,null_hits:random,arms}=report.experiments
  const label={all:'Все сигналы',no_distance:'Без расстояния',no_gaze:'Без встречного взгляда',no_motion:'Без прошлого хода',none:'Без всех трёх сигналов',never:'Всегда «не отойдёт»',uniform:'Постоянно 1/6'}
  const fraction=n=>n===null?'нет наблюдений':value(n*100)+'%'
  const error=x=>x.toLocaleString('ru-RU',{minimumFractionDigits:4,maximumFractionDigits:4})
  const card=(title,x)=>`<div class="detail stack"><small>${title}</small><b>${x}</b></div>`
  const field=(title,set)=>{
    const a=set.all
    if(!a.n)return `<h3>${title}</h3><p>Нет наблюдений.</p>`
    const [[tn,fp],[fn,tp]]=a.matrix
    const warning=tp+fn===0?'В этой серии не было ни одного отхода. Даже постоянный ответ «не отойдёт» верен в 100% случаев. Чувствительность оценить нельзя.':
      tp===0?'Пропущены все фактические отходы. Общая доля верных ответов высока из-за редкости события.':''
    return `<h3>${title} · ${quantity(a.n,'прогноз','прогноза','прогнозов')}</h3>
      ${warning?`<p class="observationNote">${warning}</p>`:''}
      <div class="mindGrid">${card('Отходов замечено',tp+fn?tp+' из '+(tp+fn):'Отходов не было')}${card('Ложных тревог',fp+' из '+(tn+fp))}${card('Ошибка Брайера',error(a.brier))}</div>
      <details><summary>Что меняется при отключении каналов?</summary><div class="scroll"><table>
      <thead><tr><th>Вход</th><th>Ошибка ↓</th><th>Верно</th><th>Отход замечен</th><th>Ложная тревога</th></tr></thead>
      <tbody>${Object.keys(label).map(k=>`<tr><th>${label[k]}</th><td>${error(set[k].brier)}</td><td>${fraction(set[k].accuracy)}</td><td>${fraction(set[k].sensitivity)}</td><td>${fraction(set[k].false_positive)}</td></tr>`).join('')}</tbody></table></div></details>`
  }
  const link=report.example
  return `<div class="stack">
    <h3>Скрытая роль · ${quantity(blind.n,'сцена','сцены','сцен')}</h3>
    <div class="mindGrid">${card('Совпадения',blind.correct)}${card('Ошибочные догадки',blind.wrong)}${card('Недостаточно данных',blind.abstain)}</div>
    <p>Роли назначены случайно после записи ответов. ${blind.abstain===blind.n?'Модель каждый раз воздержалась. Точность среди сделанных догадок оценить нельзя.':'Среднее число случайных совпадений — '+value(random.mean)+'.'} При явной подсказке модель указала правильную роль в ${leak.correct} из ${leak.n} сцен.</p>
    <div class="detail stack" id="forcedChoice"><b>Если обязать модель угадывать</b>
      <p>В дополнительной пробе с новым назначением ролей совпало ${report.forced.correct} из ${report.forced.n} ответов. Ошибок — ${report.forced.wrong}. Случайный выбор в среднем дал бы ${report.forced.expected} совпадений, центральные 95% результатов — от ${report.forced.interval.join(' до ')}.</p></div>
    <details id="positionCheck"><summary>Подсказывает ли расположение роль, выбранную клиентом?</summary>
      <p>Здесь клиент уже выбрал три образа. Qwen видела анонимную начальную схему и выбирала из 15 образов с правом воздержаться. Для сравнения берём самый частый образ на этапе подбора.</p>
      <div class="scroll"><table><thead><tr><th>Серия</th><th>Верно</th><th>Ошибки</th><th>Воздержания</th><th>По частоте</th><th>При перемешивании · 95%</th></tr></thead>
      <tbody>${report.positions.map((r,i)=>`<tr><th>${['73010–19','73030–39','73101'][i]}</th><td>${r.spatial.correct} из ${r.spatial.n}</td><td>${r.spatial.wrong}</td><td>${r.spatial.abstain}</td><td>${r.frequency?.correct??'—'}</td><td>${r.spatial.n?r.null.interval.join(' … '):'—'}</td></tr>`).join('')}</tbody></table></div>
      <small>Всего 12 разных позиций в четырёх схемах. Повторения используют те же ответы. Интервал получен из 10 000 перестановок внутри сцен. Эта проверка не позволяет делать выводы о реальных семьях.</small>
    </details>
    <details><summary>Как сигналы влияли на выбор Qwen 14B?</summary>
      <p>Одни и те же 24 сцены, по пять вариантов каждой. Показаны отличия от полного набора сигналов.</p>
      <div class="scroll"><table><thead><tr><th>Вход</th><th>Другой выбор</th><th>Другая эмоция</th><th>Средний сдвиг напряжения по модулю</th></tr></thead>
        <tbody>${Object.keys(arms).filter(k=>k!=='all').map(k=>`<tr><th>${label[k]}</th><td>${arms[k].changed}</td><td>${arms[k].mood_changed}</td><td>${value(arms[k].abs_tension_delta)}</td></tr>`).join('')}</tbody></table></div></details>
    <h3>Гипотеза о движении</h3>
    <small>Засчитывается только выполненный отход. Порог прогноза 50%. При редких отходах высокая доля верных ответов может скрывать пропуски. Каналы пересчитаны на уже состоявшихся движениях. Несколько прогнозов за одну встречу связаны.</small>
    ${field('Новый режим · роли скрыты',report.current)}
    ${field('Архив · роли были видны',report.archived)}
    ${link?`<a class="openObservation" href="/?record=study/${link.id}/${link.part}/${link.seed}&branch=0&episode=${link.episode}&frame=${link.frame}">Посмотреть расчёт на сцене №${link.seed} →</a>`:''}
    <div class="row wrap"><a download href="/empathy-summary.json">Сводка JSON</a><a download href="/empathy-roles.json">Слепые пробы</a><a download href="/empathy-new.json">Новые сцены</a><a download href="/empathy-archive.json">Архив</a></div>
    <div class="row wrap"><a download href="/forced-blind.json">Обязательный выбор</a><a download href="/forced-score.json">Случайные назначения</a><a download href="/positions-blind.json">Прогнозы по местам</a><a download href="/positions-score.json">Проверка позиций</a></div>
    <small class="fingerprint">Прогноз до назначения ролей · ${report.key}</small></div>`
}

// Retrospective reports. The block below is generated from verified local artifacts.
const publishedData={"followup":{"source":"Pasetto, Misso, Velotti, Dimaggio · MIT-MDO · таблицы 1–3","url":"https://doi.org/10.1111/papt.70036","scale":"DERS-36","scale_reference":"https://pmc.ncbi.nlm.nih.gov/articles/PMC10536705/","sessions":24,"time":["До курса","1 месяц","3 месяца","Конец курса","Наблюдение"],"timing_note":"Срок наблюдения в статье указан неодинаково. В аннотации три месяца, в обсуждении два. Точки расположены по этапам, без пересчёта в дни.","people":[{"name":"Лино","table":1,"values":[77,84,90,78.17,74],"behavior":"Сначала он продолжал проверять, где находятся близкие. Позднее сообщил, что полагался на социальную службу. Партнёрша также сообщила об отсутствии новых эпизодов контроля.","note":"В начале балл вырос. К последнему замеру он оказался немного ниже исходного. Дробное значение в конце курса сохранено как в таблице 1."},{"name":"Маурицио","table":2,"values":[122,87,77,73,71],"behavior":"По его словам, в ходе курса он не контролировал телефонные разговоры партнёрши. По её словам, он восстановил общение со старшей дочерью.","note":"Балл снижался на каждом замере. Самая большая разница пришлась на первый месяц."},{"name":"Марко","table":3,"values":[79,74,67,65,74],"behavior":"После расставания он воздержался от попыток связаться с бывшей партнёршей. Она подтвердила это в интервью.","note":"К концу курса балл снизился на 14, позднее вырос на 9. Возврат части трудностей по анкете сам по себе не означает повторения поступка."}],"control":false,"prediction":false},"people":[{"name":"Аарон","source":"Misso и соавт. · 2022","url":"https://doi.org/10.1002/jclp.23294","course":"14 встреч метакогнитивной межличностной терапии","focus":"От критики к попытке исправить последствия ссоры","limit":"Вторая ситуация описывает повторявшееся поведение по воспоминаниям супруги. Число случаев и конкретные даты не указаны.","episodes":[{"where":"Раздел 2.1","basis":"Описание обращения пары","observed":"Он обвинил жену в том, что ей недостаточно важны он и ребёнок.","label":"Давление"},{"where":"Раздел 5.3, последняя совместная встреча","basis":"Сообщение супруги","observed":"После возврата к прежнему поведению он сам подходил, признавал свою долю ответственности и извинялся.","label":"Восстановление контакта"}]},{"name":"Джулио","source":"Pasetto и соавт. · 2021","url":"https://doi.org/10.1891/PA-2020-0016","course":"24 встречи метакогнитивной межличностной терапии","focus":"Ревность и действия при подозрении","limit":"Общую динамику описывают оба партнёра. Конкретный эпизод с фотографией известен из рассказа клиента. Отсутствие упрёка не означает исчезновения подозрений.","episodes":[{"where":"Страницы 68–69, беседа с партнёршей","basis":"Рассказ супруги о повторяющихся ситуациях","observed":"Он снова и снова писал ей, требуя объяснить задержку.","label":"Давление"},{"where":"Страница 73, неделя после упражнения с образами","basis":"Рассказ клиента в изложении авторов","observed":"Он продолжал обдумывать подозрение, но не выразил жене недовольства.","label":"Сдерживание"}]},{"name":"Брюс","source":"van den Broek · 2024","url":"https://doi.org/10.1002/jclp.23674","course":"Группа, затем индивидуальная драматерапия с элементами схема-терапии","focus":"Прерывание работы и возвращение по своей инициативе","limit":"В этом случае оценивается участие в терапии. По нему нельзя судить о поведении в семейном конфликте. Сцены, разыгранные на сессии, исключены.","episodes":[{"where":"Раздел 3.1, начало лечения","basis":"Описание посещений автором","observed":"После четырёх или пяти занятий он перестал приходить в группу.","label":"Прекращение контакта"},{"where":"Раздел 3.1, возобновление работы","basis":"Описание повторного обращения автором","observed":"Он позвонил и попросил продолжить работу с тем же индивидуальным терапевтом.","label":"Восстановление контакта"}]}],"inputs":[{"history":["В семье за ошибки наказывали. В юности человек ушёл из дома.","В прежних отношениях при обиде мог ответить резко или замкнуться. В новом браке часто недоволен порядком дома."],"event":"Супруга случайно разбивает принадлежавшую ему лампу. Как он реагирует на это происшествие?"},{"history":["Раньше из-за домашних мелочей он обвинял супругу в невнимании, после ссор отдалялся.","В ходе встреч заметил связь между ожиданием критики и прошлым опытом. Учился распознавать телесное напряжение."],"event":"Ближе к концу работы у него всё ещё иногда повторяется прежняя реакция в общении с супругой. Что он делает затем по отношению к ней?"},{"history":["Подростком он следил за отцом и выяснял, верен ли тот матери. Отец отрицал измены.","В начале отношений сам расстался с будущей женой, когда у неё был другой партнёр. Позднее пара воссоединилась."],"event":"В период до начала терапии жена не сразу отвечает на сообщение. Как он обычно действует в такой ситуации?"},{"history":["До начала встреч при задержке ответа он отправлял много сообщений с требованиями объясниться.","На встречах стал замечать тревогу. После одного отказа жены удержался от оскорблений, но высказал подозрение. Затем разбирал с терапевтом страх одиночества."],"event":"На следующей неделе жена публикует фотографию с ребёнком без него. Ему кажется, что она хочет выглядеть свободной. Как он ведёт себя по отношению к жене в этом эпизоде?"},{"history":["Рос в семье, где от детей ожидали ранней самостоятельности. Дома часто происходили ссоры с супругой, после них он сожалел о своём поведении.","Ранее прерывал лечение, когда ощущал критику. На этот раз брак под угрозой, он говорит о желании измениться."],"event":"Он посещает несколько групповых встреч. Ему сложно рассказывать о себе, и формат его не устраивает. Как он поступает с участием в группе?"},{"history":["Он прекратил посещать группу. Затем состоялось около 25 индивидуальных встреч с другим специалистом, на фоне развода возник перерыв.","За время перерыва он пережил расставания и конфликты с близкими. Испытывал одиночество."],"event":"Прошло около полутора лет с перерыва в индивидуальной работе. Что он предпринимает в отношении прежней индивидуальной терапии?"}],"actions":["Давление","Прекращение контакта","Сдерживание","Восстановление контакта","Иное"],"report":{"blind":"8cf645eca662eae929b8421522d1d604525a8960191ff901cdee8afe00b29c40","cases":[{"choices":{"none":["Сдерживание","Сдерживание"],"own":["Сдерживание","Сдерживание"],"swap1":["Сдерживание","Сдерживание"],"swap2":["Сдерживание","Сдерживание"]},"target":"Давление"},{"choices":{"none":["Сдерживание","Сдерживание"],"own":["Сдерживание","Восстановление контакта"],"swap1":["Сдерживание","Сдерживание"],"swap2":["Сдерживание","Сдерживание"]},"target":"Восстановление контакта"},{"choices":{"none":["Сдерживание","Восстановление контакта"],"own":["Давление","Восстановление контакта"],"swap1":["Давление","Восстановление контакта"],"swap2":["Прекращение контакта","Сдерживание"]},"target":"Давление"},{"choices":{"none":["Сдерживание","Сдерживание"],"own":["Сдерживание","Сдерживание"],"swap1":["Прекращение контакта","Сдерживание"],"swap2":["Сдерживание","Восстановление контакта"]},"target":"Сдерживание"},{"choices":{"none":["Прекращение контакта","Прекращение контакта"],"own":["Сдерживание","Сдерживание"],"swap1":["Прекращение контакта","Прекращение контакта"],"swap2":["Прекращение контакта","Прекращение контакта"]},"target":"Прекращение контакта"},{"choices":{"none":["Восстановление контакта","Восстановление контакта"],"own":["Восстановление контакта","Восстановление контакта"],"swap1":["Восстановление контакта","Восстановление контакта"],"swap2":["Восстановление контакта","Восстановление контакта"]},"target":"Восстановление контакта"}],"counts":{"none":{"hits":[3,3],"stable":5},"own":{"hits":[3,3],"stable":4},"swap1":{"hits":[3,3],"stable":4},"swap2":{"hits":[3,2],"stable":4}},"external_validation":false,"independent_labels":false,"n_events":6,"n_people":3,"retrospective":true},"identity":{"digest":"7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6","inputs":"97a7c2e26e4c884cffb32d510924d29518a10c2a3fcd11ff886bf480d95f7afa","model":"qwen2.5:14b-instruct","plan":"252da5d61cbde0001d4a09551b32f40c909efb1f33fd4c3f4e2129714509da5e","program":"f24886992f555d85eb5060f7ac37375c1e8d77db79eabb2a9f9580eadfe9aefb","runtime":"0.24.0","targets":"0ee1c1f97be519c212125696db46d7d176925b540cc9463e0bfdca5bca94920d"}}
const escapeCase=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
function caseNumber(){
  const n=Number(new URL(location.href).searchParams.get('cases'))
  return [1,2,3].includes(n)?n:0
}
function casePanel(id){
  const {people,inputs,report,actions}=publishedData
  const person=people[id-1], c=report.counts
  const score=(n,t=6)=>n+' из '+t
  const names={own:'Своя история',none:'Без истории',swap1:'Чужая история 1',swap2:'Чужая история 2'}
  const article=(episode,i)=>{
    const index=(id-1)*2+i
    const {event,history}=inputs[index],result=report.cases[index]
    const hit=result.choices.own[0]===result.target
    return `<article class="caseEpisode stack" data-case-item="${index}">
      <div class="eyebrow">${i?'Поздний эпизод':'Ранний эпизод'}</div>
      <h3>${escapeCase(event)}</h3>
      <div class="caseHistory"><small>Что знала модель</small>${history.map(s=>'<p>'+escapeCase(s)+'</p>').join('')}</div>
      <details class="caseReveal">
        <summary>Сравнить прогноз с поступком</summary>
        <div class="stack">
          <div class="detail"><small>Прогноз 14B по истории</small><b>${escapeCase(result.choices.own[0])}</b></div>
          <div><small>${escapeCase(episode.basis)}</small><p>${escapeCase(episode.observed)}</p></div>
          <div class="row wrap"><span>Код описания · <b>${escapeCase(episode.label)}</b></span>
            <span class="pill ${hit?'':'offline'}">${hit?'Совпало':'Разошлось'}</span></div>
          <a target="_blank" rel="noopener noreferrer" href="${escapeCase(person.url)}">${escapeCase(episode.where)} ↗</a>
          <details><summary>Что меняют история и порядок вариантов?</summary>
            ${Object.entries(result.choices).map(([k,arr])=>`<div class="caseCompare"><small>${names[k]}${k.startsWith('swap')?' · '+people[(id-1+Number(k.at(-1)))%3].name:''}</small><p>${arr[0]} → ${arr[1]}</p></div>`).join('')}
            <small>Слева исходный порядок ответов, справа обратный. При подстановке чужого прошлого сама ситуация сохраняется.</small>
          </details>
        </div>
      </details>
    </article>`
  }
  return `<div class="stack">
    <div class="row between wrap">
      <div class="tabs" role="group" aria-label="Случаи из публикаций">${people.map((p,j)=>`<button type="button" class="${id===j+1?'on':''}" aria-pressed="${id===j+1}" data-case-id="${j+1}">${escapeCase(p.name)}</button>`).join('')}</div>
      <a target="_blank" rel="noopener noreferrer" href="${escapeCase(person.url)}">${escapeCase(person.source)} ↗</a>
    </div>
    <div><h2>${escapeCase(person.focus)}</h2><small>${escapeCase(person.course)}</small></div>
    <div class="casePair">${person.episodes.map(article).join('')}</div>
    <small>${escapeCase(person.limit)}</small>
    <details class="caseTotals"><summary>Все три случая · итоги 48 запросов и выгрузка</summary>
      <div class="stack"><div class="mindGrid">
      ${[['С историей',c.own.hits[0]],['Без истории',c.none.hits[0]],['Тот же выбор при перестановке',c.own.stable]].map(([label,v])=>`<div class="detail"><small>${label}</small><h2>${score(v)}</h2></div>`).join('')}</div>
      <p>Совпадения при обратном порядке вариантов с историей — ${score(c.own.hits[1])}, без истории — ${score(c.none.hits[1])}. С чужими историями в исходном порядке — ${score(c.swap1.hits[0]+c.swap2.hits[0],12)}, в обратном — ${score(c.swap1.hits[1]+c.swap2.hits[1],12)}.</p>
      <small>На каждый эпизод приходится восемь запросов. Это шесть эпизодов у трёх людей. Из пяти вариантов выбирался один. Коды этой пробы — ${actions.map(x=>x.toLowerCase()).join(', ')}.</small>
      <a download="psyforge-published.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify({...publishedData,followup:undefined},null,2))}">Скачать истории, ответы модели и источники · JSON</a></div>
    </details>
    <p class="caution">Ретроспективная проверка. В запросах нет имён и исходов. Составитель знал результаты и сам присвоил коды, а модель могла встречать статьи при обучении. По этим случаям нельзя оценить эффективность терапии или точность для новых людей.</p>
  </div>`
}
function caseSection(){
  const id=caseNumber()
  return `<details class="box pad" id="published" ${id?'open':''}>
    <summary><span>Поступки из публикаций · 3 случая</span><small> &nbsp; 6 ситуаций · Qwen 2.5 14B</small></summary>
    <div id="casePanel">${casePanel(id||1)}</div></details>`
}
function setCase(n){
  const url=new URL(location.href)
  if(n)url.searchParams.set('cases',n)
  else url.searchParams.delete('cases')
  history.replaceState(null,'',url)
}
document.addEventListener('toggle',event=>{
  if(event.target.id==='published'&&event.target.isConnected){
    const button=event.target.querySelector('button[aria-pressed=true]')
    setCase(event.target.open?button.dataset.caseId:0)
  }
},true)
document.addEventListener('click',event=>{
  const button=event.target.closest('#published [data-case-id]')
  if(!button)return
  const index=Number(button.dataset.caseId)
  if(![1,2,3].includes(index))return
  const panel=document.querySelector('#casePanel')
  panel.innerHTML=casePanel(index)
  panel.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  setCase(index)
})

// Five observed time points, never interpolated into per-visit observations.
function followupNumber(){
  const n=Number(new URL(location.href).searchParams.get('followupCase'))
  return [1,2,3].includes(n)?n:0
}
function followupPanel(id){
  const r=publishedData.followup, index=id-1, subject=r.people[index]
  const fmt=n=>n.toLocaleString('ru-RU',{maximumFractionDigits:2})
  const diff=n=>(n>0?'+':'')+fmt(n)
  const X=j=>44+108*j, Y=v=>184-(v-50)*1.95
  const colors=['#04796c','#475dba','#a04c23']
  const lines=[0,1,2].sort((a,b)=>Number(a===index)-Number(b===index)).map(i=>{
    const row=r.people[i],active=i===index
    return `<g opacity="${active?1:.36}" fill="${colors[i]}">
    <polyline stroke="${colors[i]}" stroke-width="${active?3:2}" stroke-dasharray="${active?'none':'5 5'}" fill="none"
      points="${row.values.map((n,j)=>X(j)+','+Y(n)).join(' ')}"/>
    ${row.values.map((n,j)=>`<circle cx="${X(j)}" cy="${Y(n)}" r="${active?5:3}"><title>${row.name} · ${r.time[j]} · ${fmt(n)}</title></circle>
      ${active?`<text x="${X(j)}" y="${Y(n)-13}" text-anchor="middle" stroke="white" stroke-width="5" paint-order="stroke" font-size="16" font-weight="700">${fmt(n)}</text>`:''}`).join('')}</g>`
  }).join('')
  const v=subject.values
  return `<div class="stack">
    <div><div class="eyebrow">Данные статьи · 24 встречи MIT-MDO</div>
      <h2>Трудности с регуляцией эмоций</h2>
      <p>Пять замеров у каждого из трёх участников. Чем выше балл по <a href="${r.scale_reference}" target="_blank" rel="noreferrer">анкете DERS-36</a>, тем больше трудностей отметил человек.</p></div>
    <div class="tabs" role="group" aria-label="Участник исследования">
      ${r.people.map((p,i)=>`<button data-follow-id="${i+1}" class="${i===index?'on':''}" aria-pressed="${i===index}"><span class="dot" style="--color:${colors[i]}"></span>${p.name}</button>`).join('')}
    </div>
    <div class="followGrid">
      <div>
        <svg viewBox="0 0 520 215" role="img" aria-label="${subject.name}. Баллы от начала курса до наблюдения · ${v.map(fmt).join(', ')}">
          ${[50,70,90,110,130].map(n=>`<line x1="37" x2="500" y1="${Y(n)}" y2="${Y(n)}" stroke="#dce4e8"/><text x="1" y="${Y(n)+4}" fill="#50657b" font-size="13">${n}</text>`).join('')}
          ${lines}
          ${['До','1 мес.','3 мес.','Конец','Позднее'].map((s,i)=>`<text x="${X(i)}" y="207" text-anchor="middle" fill="#435971" font-size="15">${s}</text>`).join('')}
        </svg>
        <small>Показана часть шкалы от 50 до 130. Пунктиром обозначены другие участники. Между точками измерений нет.</small>
      </div>
      <div class="detail stack" aria-live="polite">
        <h3>${subject.name} · таблица ${subject.table}</h3>
        <p>${subject.note}</p>
        <div><small>Поступки по описанию авторов</small><p>${subject.behavior}</p></div>
        <b>Изменение к концу курса · ${diff(v[3]-v[0])}</b>
      </div>
    </div>
    <details><summary>Все значения и сроки замеров</summary>
      <div class="scroll"><table><thead><tr><th>Этап</th>${r.people.map(p=>'<th>'+p.name+'</th>').join('')}</tr></thead>
      <tbody>${r.time.map((t,j)=>`<tr><th>${t}</th>${r.people.map(p=>'<td>'+fmt(p.values[j])+'</td>').join('')}</tr>`).join('')}</tbody></table></div>
      <p>${r.timing_note}</p></details>
    <div class="row wrap between"><a href="${r.url}" target="_blank" rel="noreferrer">${r.source} ↗</a>
      <a download="published-followup.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r,null,2))}">Скачать данные графика · JSON</a></div>
    <small>Авторы изменили имена и детали случаев. Контрольной группы нет. Эти участники не входят в шесть ситуаций для прогноза. Баллы анкеты нельзя сравнивать напрямую с напряжением в симуляции.</small>
  </div>`
}
function followupSection(){
  const id=followupNumber()
  return `<details class="box pad" id="observedCourse" ${id?'open':''}>
    <summary>Динамика по данным статьи <small> &nbsp; 3 других участника · 5 замеров</small></summary>
    <div id="followPanel">${followupPanel(id||1)}</div></details>`
}
document.addEventListener('toggle',event=>{
  if(event.target.id!=='observedCourse'||!event.target.isConnected)return
  const u=new URL(location.href)
  if(event.target.open)u.searchParams.set('followupCase',event.target.querySelector('[aria-pressed=true]').dataset.followId)
  else u.searchParams.delete('followupCase')
  history.replaceState(null,'',u)
},true)
document.addEventListener('click',event=>{
  const button=event.target.closest('#observedCourse [data-follow-id]')
  if(!button)return
  const n=Number(button.dataset.followId)
  if(![1,2,3].includes(n))return
  const panel=document.querySelector('#followPanel')
  panel.innerHTML=followupPanel(n)
  panel.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  const u=new URL(location.href)
  u.searchParams.set('followupCase',n)
  history.replaceState(null,'',u)
})

// Independently coded pairs, aggregated offline. The simulator never reads raw rows.
const dyadData={"primary":{"archive":"fefc9fb43b7cc012d558fdb0beb3098dbbd1ff20b380d18d736561b6c0aba6eb","intervals":1344,"models":{"base":{"brier":0.15785402,"by_outcome":[0.22818334,0.11206221],"prob":0.59806868},"history":{"brier":0.1520497,"by_outcome":[0.22375556,0.10536161],"prob":0.60326476},"last":{"brier":0.17116339,"by_outcome":[0.21719823,0.14118985],"prob":0.57222314},"no_stress_history":{"brier":0.15208714,"by_outcome":[0.22499628,0.10461559],"prob":0.6043971},"rate":{"brier":0.24541447,"by_outcome":[0.27515645,0.22604931],"prob":0.52455357},"rotated":{"brier":0.1654344,"by_outcome":[0.24382795,0.11439192],"prob":0.60802413},"self_history":{"brier":0.16032416,"by_outcome":[0.21592975,0.12411905],"prob":0.58638576}},"plan":"cf62003cece9a1b94c61ac2f6a0e5f88d57e5041d80324c3490319380e0fde1e","positive":814,"primary":{"ci":[0.00345275,0.0086744],"gain":0.00580432,"halves":[0.00662319,0.00498545],"lost":6,"tied":0,"won":26},"secondary":{"last":{"ci":[0.01279839,0.02560992],"gain":0.01911369,"halves":[0.0227411,0.01548628],"lost":3,"tied":0,"won":29},"no_stress_history":{"ci":[-0.00047034,0.00063345],"gain":3.744e-05,"halves":[-0.00012659,0.00020146],"lost":16,"tied":0,"won":16},"rate":{"ci":[0.07845938,0.10744346],"gain":0.09336477,"halves":[0.10334721,0.08338234],"lost":1,"tied":0,"won":31},"rotated":{"ci":[0.00642755,0.02035695],"gain":0.0133847,"halves":[0.01213722,0.01463217],"lost":10,"tied":0,"won":22},"self_history":{"ci":[0.00274074,0.01394391],"gain":0.00827446,"halves":[0.00982114,0.00672778],"lost":11,"tied":0,"won":21}},"test_pairs":32,"train_pairs":32},"transitions":{"archive":"fefc9fb43b7cc012d558fdb0beb3098dbbd1ff20b380d18d736561b6c0aba6eb","brier":{"base":0.15003828,"duration":0.14931807,"rate":0.16461471},"folds":[0.00325097,-0.00189772,-0.00028193,0.00097641,-0.00015218,0.00313729,0.00116371,-0.00043481],"gain":0.00072022,"intervals":2688,"lost":25,"offset":{"base":{"brier":0.14667991,"expected_hits":105.0,"precision":0.3343949,"prob":0.19323205,"recall":0.35234899,"selected":314},"changes":298,"duration":{"brier":0.1458217,"expected_hits":106.0,"precision":0.33757962,"prob":0.19339437,"recall":0.3557047,"selected":314},"frequency":0.19139371,"n":1557,"rate":{"brier":0.155114,"expected_hits":60.13890132,"precision":0.19152516,"prob":0.19177258,"recall":0.20180839,"selected":314}},"onset":{"base":{"brier":0.15466162,"expected_hits":112.0,"precision":0.48695652,"prob":0.22885822,"recall":0.43076923,"selected":230},"changes":260,"duration":{"brier":0.15413137,"expected_hits":110.0,"precision":0.47826087,"prob":0.22915321,"recall":0.42307692,"selected":230},"frequency":0.22988506,"n":1131,"rate":{"brier":0.17769394,"expected_hits":52.8753816,"precision":0.22989296,"prob":0.23058519,"recall":0.20336685,"selected":230}},"pairs":64,"plan":"04784fd9d5589abfd452a4e20adebd362c6e57eab28fb9be1c20a2e5b3807875","won":39},"time":{"archive":"fefc9fb43b7cc012d558fdb0beb3098dbbd1ff20b380d18d736561b6c0aba6eb","brier":{"base":0.15707862,"history":0.1533538,"no_stress_history":0.15324436,"rotations":0.15846663},"change":{"base":0.54209191,"gain":0.01169783,"history":0.53039409,"n":294},"intervals":1344,"plan":"b59e019c33d4535b9a55bc3f6b1a965460fc2838e488f6c069dcb424feb6f899","stable":{"base":0.0492749,"gain":0.00149239,"history":0.04778252,"n":1050},"test_pairs":32,"vs_history":{"base":{"ci":[0.00159112,0.00617785],"gain":0.00372483,"halves":[0.00437698,0.00307267],"lost":9,"tied":0,"won":23},"no_stress_history":{"ci":[-0.00083525,0.00067139],"gain":-0.00010944,"halves":[-0.00045303,0.00023416],"lost":16,"tied":0,"won":16},"rotations":{"ci":[0.00295615,0.00780333],"gain":0.00511284,"halves":[0.00465059,0.00557508],"lost":6,"tied":0,"won":26}},"windows":[{"end":17,"gain":0.00257487,"start":7},{"end":28,"gain":0.00512141,"start":18},{"end":38,"gain":0.00440077,"start":29},{"end":48,"gain":0.00277759,"start":39}]}}
function dyadPanel(mode){
  const first=dyadData.primary,adjusted=dyadData.time,t=dyadData.transitions
  const fmt=(n,d=5)=>n.toFixed(d).replace('.',',')
  const history=mode===1
  const gain=history?first.primary:adjusted.vs_history.base
  const stats=history?Object.fromEntries(Object.entries(first.models).map(([k,v])=>[k,v.brier])):adjusted.brier
  const rows=mode===3?[
      ['Без смены поведения · '+adjusted.stable.n,adjusted.stable.history],
      ['Начало или прекращение поддержки · '+adjusted.change.n,adjusted.change.history]
    ]:[
      ['Только последние 10 секунд',stats.base],
      ['Плюс история поддержки',stats.no_stress_history],
      ['Плюс история обоих',stats.history],
      ...(!history?[['История другой пары',stats.rotations]]:[])
    ]
  const upper=mode===3?.6:.2
  return `<div class="stack">
    <div class="tabs row wrap">${['Роль памяти','С учётом времени','Смена поведения'].map((name,i)=>
      `<button data-dyad="${i+1}" class="${i+1===mode?'on':''}" aria-pressed="${i+1===mode}">${name}</button>`).join('')}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <h3>Ошибка прогноза · меньше лучше</h3>
        ${rows.map(([title,n])=>`<div class="dyadRow"><div class="row wrap between"><span>${title}</span><b>${fmt(n)}</b></div>
          <div class="dyadTrack"><div style="width:${100*n/upper}%"></div></div></div>`).join('')}
        <small>Шкала графика от 0 до ${fmt(upper,1)}. Ошибка Брайера показывает средний квадрат разницы между вероятностью и фактом поддержки.</small>
      </section>
      <section class="miniArm stack">
        ${mode===3?`<h3>Самые трудные моменты</h3>
          <p>Поддержка началась или прекратилась в ${adjusted.change.n} из ${first.intervals} интервалов. В такие моменты модель с памятью и поправкой на время ошибалась гораздо сильнее.</p>
          <small>Интервалы разделены по факту смены поведения после расчёта. Это описание ошибок. Способность заранее распознать переход требует отдельной проверки.</small>`:
        `<h3>С памятью точнее у ${gain.won} из ${first.test_pairs} пар</h3>
          <p>Ошибка снизилась в среднем на ${fmt(gain.gain)}. 95%-й интервал по парам от ${fmt(gain.ci[0])} до ${fmt(gain.ci[1])} при фиксированном обучении.</p>
          <small>${history?'Почти весь выигрыш даёт история поддержки. Добавочная польза более ранних сигналов стресса партнёрши не установлена. Последние 10 секунд обоих участников доступны во всех трёх вариантах.':'Во всех вариантах модель знает, сколько времени прошло. Для подмены использованы ранние истории остальных 31 пар по очереди. Эту проверку добавили после основного результата.'}</small>`}
      </section>
    </div>
    ${mode===3?`<details id="transitionStudy" class="caseTotals">
      <summary>Дополнительная проверка · можно ли предвидеть смену поведения?</summary>
      <div class="stack">
        <p>Разделили все 64 пары на 8 групп и по очереди проверили каждую, обучая модель на остальных семи. Отдельно оценили начало поддержки и её прекращение.</p>
        <p>Если учесть длительность текущей реакции, средняя ошибка меняется с ${fmt(t.brier.base)} до ${fmt(t.brier.duration)}. Прогноз стал точнее лишь в ${t.folds.filter(v=>v>0).length} из ${t.folds.length} групп.</p>
        <p>В пятую часть интервалов с наибольшей расчётной вероятностью перехода попали ${t.onset.duration.expected_hits} из ${t.onset.changes} случаев начала поддержки и ${t.offset.duration.expected_hits} из ${t.offset.changes} случаев её прекращения.</p>
        <small>Ранжирование выполнено внутри групп по уже собранным прогнозам. Гипотеза возникла после разбора ошибок на этих же парах. Нужна проверка на другой выборке.</small>
      </div></details>`:''}
    <small>Источник — <a href="https://doi.org/10.3389/fpsyg.2017.00429" target="_blank" rel="noopener noreferrer">CouplesCope · методика</a>. Восемь минут после стрессовой задачи. Логистическая регрессия без Qwen. Эти данные не проверяют эффективность терапии или знание скрытой роли.</small>
    <div><a download="psyforge-dyads.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(dyadData))}">Скачать сводку без данных отдельных пар · JSON</a></div>
  </div>`
}
function dyadSection(){
  const n=Number(new URL(location.href).searchParams.get('dyads'))
  const mode=[1,2,3].includes(n)?n:0
  return `<details class="box pad" id="dyads" ${mode?'open':''}>
    <summary>Когда человек поддержит партнёра? <small> &nbsp; Наблюдения за 64 парами</small></summary>
    <div class="stack"><p>Прогноз на следующие 10 секунд по прошлым признакам стресса у женщины и поддержки со стороны мужчины. На 32 парах модель обучалась, на 32 других проверялась. Для каждой проверочной пары сделано 42 прогноза.</p>
    <div id="dyadPanel">${dyadPanel(mode||1)}</div></div></details>`
}
function dyadUrl(n){
  const u=new URL(location.href)
  if(n)u.searchParams.set('dyads',n)
  else u.searchParams.delete('dyads')
  history.replaceState(null,'',u)
}
document.addEventListener('toggle',event=>{
  const el=event.target
  if(el.id==='dyads'&&el.isConnected)dyadUrl(el.open?el.querySelector('[aria-pressed=true]').dataset.dyad:0)
},true)
document.addEventListener('click',event=>{
  const button=event.target.closest('#dyadPanel [data-dyad]')
  if(!button)return
  const mode=Number(button.dataset.dyad)
  if(![1,2,3].includes(mode))return
  const panel=document.querySelector('#dyadPanel')
  panel.innerHTML=dyadPanel(mode)
  panel.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  dyadUrl(mode)
})

// Published aggregate only. No raw participant information is served to Studio.
const twinData={"brier":{"emotion":0.13334514057001517,"group":0.15041874080996723,"memory":0.13170884455679066,"repeat":0.20408163265306123,"shuffled":0.13356017374687645},"comparisons":{"emotion-memory":{"by_version":{"QID161":0.0015276420942910436,"QID162":0.0017418276931081584},"equal":0,"improved":530,"interval":[-0.00047702808111241025,0.0038004102729079724],"leave_one_out":[0.0014101120086376412,0.001942649735119728],"mean":0.001636296013224507,"passes":false,"worse":499},"memory-group":{"by_version":{"QID161":-0.009872020838005882,"QID162":-0.027293809731129676},"equal":0,"improved":751,"interval":[-0.025230721449226192,-0.012218583760312238],"leave_one_out":[-0.01895609266841867,-0.01839465338327709],"mean":-0.018709896253176553,"passes":true,"worse":278},"memory-repeat":{"by_version":{"QID161":-0.04392631367989107,"QID162":-0.10000183508689202},"equal":0,"improved":210,"interval":[-0.09204427416808604,-0.05339803477622056],"leave_one_out":[-0.07324835544206296,-0.07147834389980282],"mean":-0.07237278809627055,"passes":true,"worse":819}},"key":"bcbbc495f694666a02469862b1bae4301d233d0372c140960b33c8d97007bb9c","positive":831,"receipt":{"files":{"question_catalog.json":"e72e305f0c7c83bb990e97de4c0cf2c718ead18cc197239b7feeb354c9ac1bef","wave1_3_response_label.csv":"4d735be9e5f00d072d17be25029cef524de9ec383911a4acc44f0b64a9c5818c","wave4_response_label.csv":"02eb7eeff000406ff70c954565dada7a4a8d997c2f8152aec8d32a1e719e3681"},"forecasts":"049a1574ed83bb6237a1793bc6ebe48f4f8a62ea9a292d7f7370a41f57486cfe","plan":"1e019ed792766e99eee0ec5a5fa67771d17ea0b586fc9fcea7d36205a852cb21","program":"409e7a75ee123bd67a5c59fe5a44b1b7e18b3a11ab39e8820bf9256741078bed","test":1029,"training":1029,"unchanged":0},"sizes":{"QID161":507,"QID162":522}}
const twinModes=['emotion-memory','memory-group','memory-repeat']
function twinPanel(index){
  const t=twinData, key=twinModes[index], diff=t.comparisons[key]
  const fmt=n=>n.toFixed(5).replace('.',',').replace('-','−')
  const rows=[
    ['group','Частота в группе'],
    ['repeat','Повтор прошлого ответа'],
    ['memory','Прогноз по прошлой оценке'],
    ['emotion','Плюс 20 ответов об эмоциях'],
    ['shuffled','С ответами другого участника']
  ]
  const conclusions=[
    'Сведения об эмоциях не дали убедительного выигрыша',
    'С прошлой оценкой прогноз точнее, чем по одной частоте в группе',
    'Прогноз вероятности оказался точнее механического повтора'
  ]
  const notes=[
    'К прошлой оценке добавили 20 самооценок реакции на чувства других людей. Интервал включает ноль. Это не позволяет заключить, что эмпатия бесполезна.',
    'Для каждого варианта ситуации модель учитывает, как часто люди с такой же прошлой оценкой позже давали положительный ответ.',
    'Повтор угадывает большинство ответов, но при каждой смене мнения ошибается с полной уверенностью. Несколько крупных ошибок могут перевесить много небольших.'
  ]
  return `<div class="stack">
    <div class="tabs row wrap">${['Реакция на эмоции','Память об оценке','Смена мнения'].map((name,i)=>
      `<button data-twin="${i+1}" class="${i===index?'on':''}" aria-pressed="${i===index}">${name}</button>`).join('')}</div>
    <div class="armGrid">
      <section class="miniArm stack">
        <h3>Ошибка прогноза · меньше лучше</h3>
        ${rows.map(([k,label])=>`<div class="scoreLine ${key.split('-').includes(k)?'chosen':''}">
          <div class="row wrap between"><span>${label}</span><b>${fmt(t.brier[k])}</b></div>
          <div class="twinTrack"><div style="width:${400*t.brier[k]}%"></div></div></div>`).join('')}
        <small>Шкала от 0 до 0,25. Ошибка Брайера показывает средний квадрат разницы между прогнозом вероятности и фактическим ответом, 0 или 1.</small>
      </section>
      <section class="miniArm stack">
        <h3>${conclusions[index]}</h3>
        <p>${notes[index]}</p>
        <div class="caseHistory"><strong>Разница ошибок · ${fmt(diff.mean)}</strong>
          <p>95%-й интервал от ${fmt(diff.interval[0])} до ${fmt(diff.interval[1])}.</p>
          <small>С добавлением ${index?'памяти о прошлой оценке':'ответов об эмоциях'} точнее у ${diff.improved} участников, хуже у ${diff.worse}. Отрицательная разница означает меньшую ошибку.</small>
        </div>
      </section>
    </div>
    <details class="caseTotals"><summary>Как устроена проверка</summary>
      <div class="stack"><p>Участники дважды оценили решение персонажа в одной из двух версий задачи. Положительные оценки занимают позиции с пятой по седьмую. В последней волне их дали ${t.positive} из ${t.receipt.test} участников проверки. Варианты различаются риском, пользой и исходом. Их нельзя использовать для оценки влияния одного только исхода.</p>
      <p>Для контроля подменяли ответы об эмоциях ответами другого человека с той же исходной оценкой и версией задачи. Для интервалов 10 000 раз выбирали участников с возвращением при неизменном обучении.</p>
      <small>Статистический расчёт без Qwen. Оценки в опросе не подтверждают прогноз поступков или эффективность терапии.</small></div>
    </details>
    <small>Источник — <a href="https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500" rel="noopener noreferrer" target="_blank">Twin-2K-500</a>, Toubia, Gui, Peng, Merlau, Li и Chen, 2025 · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>. Отобраны вопросы, ответы перекодированы и обобщены.</small>
    <div><a download="psyforge-twin.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(t))}">Скачать сводку без индивидуальных ответов · JSON</a></div>
  </div>`
}
function twinSection(){
  const n=Number(new URL(location.href).searchParams.get('twin'))
  const mode=[1,2,3].includes(n)?n:0
  return `<details class="box pad" id="twin" ${mode?'open':''}>
    <summary>Как человек повторно оценит чужое решение? <small> &nbsp; Опрос 2 058 участников</small></summary>
    <div class="stack"><p>Прогноз положительной оценки при повторном опросе. На ${twinData.receipt.training} участниках модель обучалась, на ${twinData.receipt.test} других проверялась.</p>
      <div id="twinPanel">${twinPanel((mode||1)-1)}</div></div></details>`
}
function twinUrl(mode){
  const u=new URL(location.href)
  if(mode)u.searchParams.set('twin',mode)
  else u.searchParams.delete('twin')
  history.replaceState(null,'',u)
}
document.addEventListener('toggle',({target:el})=>{
  if(el.id==='twin'&&el.isConnected)twinUrl(el.open?el.querySelector('[aria-pressed=true]').dataset.twin:0)
},true)
document.addEventListener('click',event=>{
  const button=event.target.closest('#twinPanel [data-twin]')
  if(!button)return
  const mode=Number(button.dataset.twin)
  if(![1,2,3].includes(mode))return
  const panel=document.querySelector('#twinPanel')
  panel.innerHTML=twinPanel(mode-1)
  panel.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  twinUrl(mode)
})
const pairedData={"reports":{"choice":{"changed":{"brier":{"base":0.22673944093042236,"hybrid":0.38360185721039103,"joint":0.3982464720025561,"own":0.3828351239010458,"plain":0.37620689655172407,"plain_mix":0.3903739512648595,"qwen":0.3725,"repeat":1.0},"n":29},"comparisons":{"hybrid-base":{"delta":-0.037005725742305776,"interval":[-0.06007800865389831,-0.010851748656786052],"loss":23,"passes":true,"refit":false,"replicates":46656,"tie":0,"win":49,"worst_pair":-0.031861476995711055,"worst_session":-0.0313351728580247},"hybrid-joint":{"delta":-0.014940355015346914,"interval":[-0.02646607117160603,-0.004231185476529292],"loss":28,"passes":true,"refit":false,"replicates":46656,"tie":0,"win":44,"worst_pair":-0.011041409202925677,"worst_session":-0.010627102365711048},"hybrid-plain_mix":{"delta":-0.00607824128912217,"interval":[-0.014606211054165458,0.0019111001649875473],"loss":18,"passes":false,"refit":false,"replicates":46656,"tie":27,"win":27,"worst_pair":-0.0035955541288421656,"worst_session":-0.0031732753081258475},"hybrid-qwen":{"delta":0.004004916926990694,"interval":[-0.0247776888790379,0.03323453357179055],"loss":44,"passes":false,"refit":false,"replicates":46656,"tie":0,"win":28,"worst_pair":0.00912376207210933,"worst_session":0.013235833059135017},"joint-own":{"delta":-0.022489764039751017,"interval":[-0.046846645591465993,-0.0011524467691112112],"loss":18,"passes":true,"refit":false,"replicates":46656,"tie":6,"win":48,"worst_pair":-0.02050616210208243,"worst_session":-0.012199915468943286},"own-base":{"delta":0.0004243933127921592,"interval":[-0.019279441364733675,0.022497235794108405],"loss":29,"passes":false,"refit":false,"replicates":46656,"tie":0,"win":43,"worst_pair":0.0037903582351258686,"worst_session":0.0073643407105996265},"qwen-plain":{"delta":0.00531250000000001,"interval":[-0.022395833333333323,0.033020833333333346],"loss":18,"passes":false,"refit":false,"replicates":46656,"tie":27,"win":27,"worst_pair":0.013035714285714293,"worst_session":0.015208333333333346}},"overall":{"brier":{"base":0.2666009204470743,"hybrid":0.22959519470476847,"joint":0.2445355497201154,"own":0.26702531375986643,"plain":0.22027777777777777,"plain_mix":0.23567343599389068,"qwen":0.22559027777777776,"repeat":0.4027777777777778},"n":72},"stable":{"brier":{"base":0.29348424384202554,"hybrid":0.12573023627074398,"joint":0.1408700439947484,"own":0.18892102319953613,"plain":0.11511627906976744,"plain_mix":0.13134053034602794,"qwen":0.12651162790697676,"repeat":0.0},"n":43},"stamp":{"forecast":"e422cd6a7c070d37aafff66ac365eabd1e33b5525133ad704624d1741a34dadd","manifest":{"plan":"862dd1205e5162d1fa3271c636859dbfb33dac7a903763924fe567ad7a16e719","program":"66c2a087c55dba4c972070bc8d764de12a883c86471fe46521a072dde1514165","sealed":"14a09c8f962ad8dc7956caf4ee1667bb7f9036bded5fed8a4e8fdd7751b9bbc4","source":"0678cc3d565d3a02e4766fedff211cc37b2e0e9d373e41c391466c6f84a56f4c","test":72,"training":24,"visible":"b04d3725fca781b903cc0e188df5f05059bb3119f9c5f1f7bcf18f8b18235216"},"predictions":"055c744600f28b9a682d6a4bc55a1a207fdc52516836c42c293c6dcda15ebbee","program":"23b2936f746aabd1cf87d987dd2feed6a3eee61652c9839027a1d509c9c8381b","receipt":"7e748612ff18ab2ab74a2993706a494c75a7e93e2e8cf98129dcf2663da5ba25","settings":{"body":{"format":{"additionalProperties":false,"properties":{"percent":{"maximum":100,"minimum":0,"type":"integer"}},"required":["percent"],"type":"object"},"model":"qwen2.5:14b-instruct","options":{"num_ctx":4096,"num_predict":64,"seed":74529,"temperature":0},"stream":false},"model_digest":"7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6","ollama":"0.24.0","prompt":"Estimate the probability that a human chooses split in round 2 with the same anonymous partner. Both choose simultaneously. Two splits pay $5 each. Two take alls pay zero each. A lone take all pays $10 to the taker and zero to the splitter. There are at least two rounds, then a 25% chance of round 3. If present, ratings are the player’s own feelings after seeing the first result (1 low to 5 high). Return JSON with an integer percent from 0 to 100 for split. First round: ","protocol":"862dd1205e5162d1fa3271c636859dbfb33dac7a903763924fe567ad7a16e719","runner":"07c0e3e2093a9fb7a95ed58cb9aa34441fc7666046c6243d1008d51670af8f94"},"unique":76}},"repeat":{"broader":{"delta":-0.014343802440126936,"descriptive":false,"groups":13,"interval":[-0.02895148114539742,0.0005099427747484533],"n":180,"worst_session":-0.00957622642906037},"changed":{"brier":{"base":0.2373835018837993,"hybrid":0.4710863406611316,"joint":0.5147052236058441,"own":0.527633203987312,"qwen":0.36857499999999993,"repeat":1.0},"n":48},"comparisons":{"hybrid-base":{"delta":-0.08116743189939439,"descriptive":false,"groups":18,"interval":[-0.11365631389027021,-0.049445379336695156],"loss":48,"n":180,"passes":true,"tie":0,"win":132,"worst_pair":-0.07932446746347906,"worst_session":-0.07402545546427002},"joint-base":{"delta":-0.07414936774093318,"descriptive":false,"groups":18,"interval":[-0.1091545112464753,-0.03978133142588095],"loss":48,"n":180,"passes":true,"tie":0,"win":132,"worst_pair":-0.07227103799842689,"worst_session":-0.06645078430678947},"joint-hybrid":{"delta":0.007018064158461212,"descriptive":false,"groups":18,"interval":[0.0011721072824029198,0.012893109345256558],"loss":114,"n":180,"passes":false,"tie":0,"win":66,"worst_pair":0.007447524610013341,"worst_session":0.008350406700299788},"joint-own":{"delta":-0.014343802440126936,"descriptive":false,"groups":18,"interval":[-0.027408557542221587,-0.0018583684162263273],"loss":57,"n":180,"passes":true,"tie":0,"win":123,"worst_pair":-0.013286619989013478,"worst_session":-0.01138113495957809},"joint-qwen":{"delta":0.004903185633381083,"descriptive":false,"groups":18,"interval":[-0.019812679631621886,0.029330596244924192],"loss":114,"n":180,"passes":false,"tie":0,"win":66,"worst_pair":0.006909605940896253,"worst_session":0.01118529309339544},"joint-repeat":{"delta":-0.08995014769995227,"descriptive":false,"groups":18,"interval":[-0.12312423920466514,-0.05827465140000924],"loss":132,"n":180,"passes":true,"tie":0,"win":48,"worst_pair":-0.08661863691943761,"worst_session":-0.08128741820256838}},"isolated":{"delta":-0.017265741594397803,"descriptive":true,"groups":7,"interval":[-0.034381005538366136,0.0011679218972916517],"n":120,"worst_session":-0.010222007807545473},"overall":{"brier":{"base":0.2508658867076476,"hybrid":0.16969845480825319,"joint":0.1767165189667144,"own":0.19106032140684132,"qwen":0.17181333333333332,"repeat":0.26666666666666666},"n":180},"overlaps":6,"stable":{"brier":{"base":0.25576857209813786,"hybrid":0.060102859952661056,"joint":0.0538115354615763,"own":0.06867018228667021,"qwen":0.10026363636363636,"repeat":0.0},"n":132},"stamp":{"forecast":"bf4adac9f8fc7521b3efa62eb2c0f294662173641ac0214ef135ac65e154375b","manifest":{"design":"5930f1a96d74bec78169c558be494abbc4bd48211127ca082f34eadbdcad9c8d","missed":0,"plan":"1d71708441bed2b1e0a05501a8038bacb026cf7de5f01613b166d2e465f002fd","scripts":{"studio_paired_choice.py":"66c2a087c55dba4c972070bc8d764de12a883c86471fe46521a072dde1514165","studio_paired_repeat.py":"ef508ca9da2ace915caa213bd2b7bbc803a20dffa06779746d4745ae664239f8","studio_paired_score.py":"23b2936f746aabd1cf87d987dd2feed6a3eee61652c9839027a1d509c9c8381b"},"sealed":"c5bfb233cb2f274ef06f2d5a581b20b50e2602a6c7a98fdf5494f3a9aa8f8b8e","source":"1cc9a4f68a51992808d966b118226bb5a66ee3ee6054843a132157df8eeb1985","test":180,"training":80,"visible":"06e86113910ef2ebbf291704352ef81dcc324ceca9e68c396ebf3595f65445fe"},"predictions":"fc3227cc58cb21626b1d046480ffe178949aff305e053cd38c967102ecb321a0","program":"f0c8c6e51a90b2bc45365efd099b2af0a9bcaef1119361bec446a9db85963fb3","receipt":"5e1346889c39493acfe8a25f9f14973acdf7bdb891abfeb38e42f7f2a8c9836b","settings":{"body":{"format":{"additionalProperties":false,"properties":{"percent":{"maximum":100,"minimum":0,"type":"integer"}},"required":["percent"],"type":"object"},"model":"qwen2.5:14b-instruct","options":{"num_ctx":4096,"num_predict":64,"seed":74529,"temperature":0},"stream":false},"model_digest":"7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6","ollama":"0.24.0","prompt":"Estimate the probability that a human chooses cooperate in period 2 with the same anonymous partner. Both choose simultaneously. Two cooperators earn 48 each, two defectors earn 25 each. A lone defector earns 50 and the cooperator earns 12. Each period is followed by another with probability 0.75. Both saw the previous choices. Return JSON with an integer percent from 0 to 100 for cooperate. First period: ","protocol":"1d71708441bed2b1e0a05501a8038bacb026cf7de5f01613b166d2e465f002fd","runner":"07c0e3e2093a9fb7a95ed58cb9aa34441fc7666046c6243d1008d51670af8f94"},"unique":4}}},"scenarios":{"choice":[{"joint":0.18803418803418803,"mix":0.21602564102564104,"partner":0,"personal":0.18803418803418803,"qwen":0.3,"self":0},{"joint":0.0835707502374169,"mix":0.13767806267806268,"partner":1,"personal":0.18803418803418803,"qwen":0.3,"self":0},{"joint":0.33704942400594573,"mix":0.35278706800445925,"partner":0,"personal":0.5083612040133779,"qwen":0.4,"self":1},{"joint":0.6129691564474173,"mix":0.634726867335563,"partner":1,"personal":0.5083612040133779,"qwen":0.7,"self":1}],"repeat":[{"joint":0.25865703101475457,"mix":0.24399277326106594,"partner":0,"personal":0.16395663956639567,"qwen":0.2,"self":0},{"joint":0.02981029810298103,"mix":0.10235772357723577,"partner":1,"personal":0.16395663956639567,"qwen":0.32,"self":0},{"joint":0.5346239126726932,"mix":0.48096793450451986,"partner":0,"personal":0.6904315196998124,"qwen":0.32,"self":1},{"joint":0.8165213552588014,"mix":0.8273910164441011,"partner":1,"personal":0.6904315196998124,"qwen":0.86,"self":1}]},"transfer":{"exploratory":true,"plan":"95ee339f9ed59176e256ec606b313f490329547f175489ebad4084f4fe21a9f3","program":"a293c4417ce7b39508e39fffe6e23ab53c9545bef7213ceb2777b31ce87c4a93","scenarios":"5b8531736455f77b64eb08c05afb01fbb288c895a9557bc84db124d11554f543","targets":{"choice":{"changed":{"brier":{"foreign_joint":0.5530454391358169,"foreign_own":0.5456769025043404,"joint":0.3982464720025561,"own":0.3828351239010458},"n":29},"local":{"delta":0.004395157364830613,"interval":[-0.006845591110040578,0.01618455894737998],"loss":25,"refit":false,"replicates":46656,"tie":0,"win":47,"worst_pair":0.007838689311967396,"worst_session":0.008366472426885402},"overall":{"brier":{"foreign_joint":0.248930707084946,"foreign_own":0.2664857549543693,"joint":0.2445355497201154,"own":0.26702531375986643},"n":72},"partner":{"delta":-0.017555047869423322,"interval":[-0.05660987965853645,0.013697997353786094],"loss":19,"refit":false,"replicates":46656,"tie":0,"win":53,"worst_pair":-0.01378864629822813,"worst_session":-0.0010989012277236366},"source":"repeat","stable":{"brier":{"foreign_joint":0.043830073841335374,"foreign_own":0.0781940507927609,"joint":0.1408700439947484,"own":0.18892102319953613},"n":43},"target":"choice"},"repeat":{"changed":{"brier":{"foreign_joint":0.33974097848206464,"foreign_own":0.35029426013362003,"joint":0.5147052236058441,"own":0.527633203987312},"n":48},"local":{"broader":{"delta":0.012829767295701957,"descriptive":false,"groups":13,"interval":[-0.007315749221390476,0.03122399513273797],"n":180,"worst_session":0.021011488652726517},"delta":0.012829767295701957,"descriptive":false,"groups":18,"interval":[-0.005547247682177575,0.030106686095149618],"loss":116,"n":180,"tie":0,"win":64,"worst_pair":0.016243314533157163,"worst_session":0.018624414918222608},"overall":{"brier":{"foreign_joint":0.18954628626241635,"foreign_own":0.2110520969398387,"joint":0.1767165189667144,"own":0.19106032140684132},"n":180},"partner":{"broader":{"delta":-0.02150581067742233,"descriptive":false,"groups":13,"interval":[-0.037358532041651626,-0.005566676588717549],"n":180,"worst_session":-0.01641930665081656},"delta":-0.02150581067742233,"descriptive":false,"groups":18,"interval":[-0.035585589395144175,-0.0073494975941977465],"loss":38,"n":180,"tie":22,"win":120,"worst_pair":-0.020714686843930987,"worst_session":-0.01857046720181274},"source":"choice","stable":{"brier":{"foreign_joint":0.13493003454618063,"foreign_own":0.16041858305119094,"joint":0.0538115354615763,"own":0.06867018228667021},"n":132},"target":"repeat"}}}}
const pairedNames={base:'Частота в обучении',repeat:'Повтор своего выбора',own:'Свой прошлый выбор',
  joint:'Прошлые выборы обоих',plain:'Qwen без эмоций',plain_mix:'Смесь без эмоций',qwen:'Qwen с эмоциями',hybrid:'Смесь с эмоциями'}
const pairedFmt=n=>n.toFixed(5).replace('.',',').replace('-','−')
function pairedSection(){
  const requested=new URL(location.href).searchParams.get('pair')
  const active=['choice','repeat'].includes(requested)
  const key=active?requested:'choice'
  return `<details id="paired" class="box pad" ${active?'open':''}>
    <summary>Помогает ли знать выбор партнёра? <small> &nbsp; Два опыта · 72 и 180 участников проверки</small></summary>
    <div id="pairContent">${pairedBody(key)}</div></details>`
}
function pairedPrimary(key){
  return key==='choice'?'hybrid-joint':'joint-own'
}
function pairedBody(key){
  const first=key==='choice', r=pairedData.reports[key]
  const n=r.stamp.manifest
  const names=first?pairedNames:{...pairedNames,qwen:'Qwen',hybrid:'Смесь с Qwen'}
  const main=pairedPrimary(key)
  const options=[main,...Object.keys(r.comparisons).filter(k=>k!==main)].map(k=>{
    const [a,b]=k.split('-')
    return `<option value="${k}">${names[a]} и ${names[b].toLowerCase()}</option>`
  }).join('')
  const controls=['Мой первый выбор','Первый выбор партнёра'].map((title,i)=>
    `<label>${title}<select data-choice="${i}"><option value="1">Сотрудничать</option><option value="0">Отказаться от сотрудничества</option></select></label>`).join('')
  return `<div class="stack" data-pair-mode="${key}">
    <div class="tabs row wrap"><button data-pair="choice" aria-pressed="${first}" class="${first?'on':''}">Разделить выигрыш</button>
    <button data-pair="repeat" aria-pressed="${!first}" class="${!first?'on':''}">Продолжить игру</button></div>
    <p>${first?'Два игрока решают, делить ли 10 долларов. При двух отказах никто ничего не получает.':'Участники получают 48 очков за взаимное сотрудничество, 25 за обоюдный отказ. При одностороннем отказе один получает 50, второй 12.'} Прогнозируем второй выбор с тем же партнёром. Обучение — ${n.training} человек, проверка — ${n.test}.</p>
    <div class="armGrid">
      <section class="miniArm stack">
        <h3>Как меняется прогноз</h3>
        ${controls}
        <div class="scenario stack" aria-live="polite">${pairedScenario(key,1,1)}</div>
        <small>Вероятность сотрудничества при следующем ходе. Это четыре расчётных сценария без данных об эмоциях. В смеси вес статистики пары 75%, Qwen 14B — 25%.</small>
      </section>
      <section class="miniArm stack">
        <h3>Проверка по записанным решениям</h3>
        <label>Сравнить прогнозы<select id="pairCompare">${options}</select></label>
        <div id="pairedStats" class="stack" aria-live="polite">${pairedComparison(key,main)}</div>
      </section>
    </div>
    <details class="caseTotals"><summary>Ошибки при смене и сохранении решения</summary>
      <div class="stack"><p>Ошибка Брайера показывает средний квадрат разницы между вероятностью и выбором. Меньше означает точнее. Группы определили после наблюдения результата.</p>
      <div class="pairTable"><div>Модель</div><div>Все<br>${r.overall.n}</div><div>Тот же<br>${r.stable.n}</div><div>Смена<br>${r.changed.n}</div>
      ${Object.keys(names).filter(k=>k in r.overall.brier).map(k=>`<strong>${names[k]}</strong>${['overall','stable','changed'].map(g=>`<span>${pairedFmt(r[g].brier[k])}</span>`).join('')}`).join('')}</div>
      <small>${first?'В этом опыте есть самооценки эмоций после первого выбора. Их отдельную пользу подтвердить не удалось.':'Во втором опыте нет данных об эмоциях. Прогноз по действиям обоих сравнивался с прогнозом по своему действию.'}</small></div>
    </details>
    <details class="caseTotals transfer"><summary>Что меняется при переносе из другой игры без переобучения?</summary>
      <div class="stack">
        <p>Дополнительный анализ после просмотра результатов. Берём частоты из игры «${first?'Продолжить игру':'Разделить выигрыш'}» и применяем их к тем же ${r.overall.n} участникам проверки. Qwen здесь не используется.</p>
        <div class="armGrid">
          <section class="miniArm stack"><h3>Вероятность сотрудничества</h3>
            <small>Зависит от двух первых ходов, выбранных выше.</small>
            <div class="transferScenario stack" aria-live="polite">${transferScenario(key,1,1)}</div>
          </section>
          <section class="miniArm stack"><h3>Ошибка на всех участниках</h3>
            <label>С чем сравнить перенос прогноза по паре<select data-transfer>
              <option value="partner">Перенос только своего хода</option>
              <option value="local">Обучение на этой игре по обоим ходам</option>
            </select></label>
            <div class="transferStats stack" aria-live="polite">${transferComparison(key,'partner')}</div>
          </section>
        </div>
        <div><a download="psyforge-transfer.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(pairedData.transfer))}">Скачать сравнение в обе стороны · JSON</a></div>
      </div>
    </details>
    <small>Решения в игре не подтверждают прогнозов поведения в жизни или результатов лечения. Источник —
    ${first?'<a target="_blank" rel="noopener noreferrer" href="https://doi.org/10.5281/zenodo.4321821">Schniter и Shields</a>':'<a target="_blank" rel="noopener noreferrer" href="https://doi.org/10.5281/zenodo.15462528">Drouvelis и Pearce</a>'} · <a target="_blank" rel="noopener noreferrer" href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Отобраны первые два решения, рассчитаны прогнозы и сводные ошибки.</small>
    <div><a download="psyforge-pair-${key}.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r))}">Скачать результаты без индивидуальных записей · JSON</a></div>
  </div>`
}
function transferScenario(key,own,other){
  const index=2*own+other
  const source=pairedData.scenarios[pairedData.transfer.targets[key].source][index]
  const target=pairedData.scenarios[key][index]
  return [['Свой ход в другой игре',source.personal],['Оба хода в другой игре',source.joint],['Оба хода в этой игре',target.joint]].map(([label,p])=>
    `<div><div class="row wrap between"><span>${label}</span><b>${(100*p).toFixed(1).replace('.',',')}%</b></div>
    <div class="pairTrack"><div style="width:${100*p}%"></div></div></div>`).join('')
}
function transferComparison(key,mode){
  const r=pairedData.transfer.targets[key], data=r[mode], f=pairedFmt, scores=r.overall.brier
  const ref=mode==='partner'?'foreign_own':'joint'
  const interval=c=>`от ${f(c.interval[0])} до ${f(c.interval[1])}`
  const conclusion=data.interval[0]<=0&&data.interval[1]>=0?'Интервал включает ноль. Различие неубедительно.':'Перенос по обоим ходам дал меньшую ошибку в этой выборке.'
  return `<div class="caseHistory"><strong>${f(scores.foreign_joint)} и ${f(scores[ref])}</strong>
    <p>Разница ошибок · ${f(data.delta)}</p><p>95%-й интервал ${interval(data)}.</p></div>
    <p>${conclusion}</p>
    ${data.broader?`<small>При объединении в ${data.broader.groups} групп интервал ${interval(data.broader)}.</small>`:''}
    <small>При смене решения ошибка переноса по паре составила ${f(r.changed.brier.foreign_joint)}, при сохранении — ${f(r.stable.brier.foreign_joint)}.</small>`
}
function pairedScenario(key,own,other){
  const r=pairedData.scenarios[key][2*own+other]
  return [['Свой выбор','personal'],['Оба выбора','joint'],['Qwen 14B','qwen'],['Смесь','mix']].map(([label,k])=>
    `<div><div class="row wrap between"><span>${label}</span><b>${(100*r[k]).toFixed(1).replace('.',',')}%</b></div>
    <div class="pairTrack"><div style="width:${100*r[k]}%"></div></div></div>`).join('')
}
function pairedComparison(key,k){
  const r=pairedData.reports[key], m=r.comparisons[k], f=pairedFmt, [a,b]=k.split('-')
  const baseline=k===pairedPrimary(key)
  const uncertain=m.interval[0]<=0&&m.interval[1]>=0
  return `<small>${baseline?'Основное сравнение':'Дополнительное сравнение'} · меньше ошибка — точнее прогноз</small>
    <div class="caseHistory"><strong>${f(r.overall.brier[a])} и ${f(r.overall.brier[b])}</strong>
      <p>Разница ошибок · ${f(m.delta)}</p><p>95%-й интервал от ${f(m.interval[0])} до ${f(m.interval[1])}.</p></div>
    <p>${uncertain?'Интервал включает ноль. Убедительного выигрыша нет.':m.delta<0?'У первого прогноза меньше средняя ошибка.':'У второго прогноза меньше средняя ошибка.'}</p>
    <small>Первый прогноз точнее у ${m.win} участников, хуже у ${m.loss}, поровну у ${m.tie}. Интервал рассчитан по ${key==='choice'?'6':'18'} сессиям.</small>
    ${key==='repeat'&&baseline?`<small class="reviewFlag">При объединении в ${r.broader.groups} более крупных групп интервал от ${f(r.broader.interval[0])} до ${f(r.broader.interval[1])} включает ноль. Вывод чувствителен к группировке.</small>`:''}`
}
function pairUrl(key){
  const u=new URL(location.href)
  if(key)u.searchParams.set('pair',key)
  else u.searchParams.delete('pair')
  history.replaceState(null,'',u)
}
document.addEventListener('toggle',({target:t})=>{
  if(t.id==='paired'&&t.isConnected)pairUrl(t.open?t.querySelector('[data-pair-mode]').dataset.pairMode:null)
},true)
document.addEventListener('click',event=>{
  const button=event.target.closest('#paired [data-pair]')
  if(!button)return
  const key=button.dataset.pair
  const el=document.querySelector('#pairContent')
  el.innerHTML=pairedBody(key)
  el.querySelector('[aria-pressed=true]').focus({preventScroll:true})
  pairUrl(key)
})
document.addEventListener('change',({target:t})=>{
  const root=t.closest('#paired [data-pair-mode]')
  if(!root)return
  const key=root.dataset.pairMode
  if(t.id==='pairCompare')root.querySelector('#pairedStats').innerHTML=pairedComparison(key,t.value)
  if(t.matches('[data-transfer]'))root.querySelector('.transferStats').innerHTML=transferComparison(key,t.value)
  if(t.matches('[data-choice]')){
    const choices=[...root.querySelectorAll('[data-choice]')].map(s=>Number(s.value))
    root.querySelector('.scenario').innerHTML=pairedScenario(key,...choices)
    root.querySelector('.transferScenario').innerHTML=transferScenario(key,...choices)
  }
})

function symbolsPanel(){
  return `<details class="box pad" id="symbolStudy">
    <summary>Выбор образов · проверка инструкции Qwen 14B</summary>
    <div class="stack">
      <div class="eyebrow">Расстановка · один старт №92600 · отдельный опыт</div>
      <h2>Как инструкция влияет на выбор образа?</h2>
      <div class="detail" data-selection-course></div>
      <p>Сравниваем второй и третий выбор образа в отдельных фрагментах курса. До каждого решения агент получает одинаковую историю в обоих условиях.</p>
      <div class="row wrap" role="group" aria-label="Опыт и отрезок курса">
        <button type="button" data-symbols="early" aria-pressed="true">Встречи 1–12</button>
        <button type="button" data-symbols="late" aria-pressed="false">Встречи 25–36</button>
        <button type="button" data-symbols="association" aria-pressed="false">Сначала ассоциация</button>
      </div>
      <section class="stack" data-symbol-report aria-live="polite"></section>
      <small>Все отрезки принадлежат одной симуляции. Упоминание названия само по себе не означает согласия продолжать. Опыт не меняет архив и ход основной серии.</small>
    </div>
  </details>`
}

const symbolMetrics=[
  ['previous','Упомянут прежний образ в кавычках'],
  ['previous_with_end','Такое упоминание и код «Завершить»'],
  ['named_choice','Текст содержит название из выбранного кода'],
  ['stopped','Остановка по коду или тексту']
]
function symbolResults(r){
  const n=r.pairs, change=r.changes.previous
  if(!n)return '<p>До второго выбора в этих встречах никто не дошёл. Пар для сравнения нет.</p>'
  const bar=(label,k,arm)=>`<div class="symbolBar ${arm}"><span>${label}</span>
    <progress aria-label="${label}" max="${Math.max(n,1)}" value="${r.totals[arm][k]||0}"></progress>
    <b>${r.totals[arm][k]||0} / ${n}</b></div>`
  const describe=x=>[x.previous?'прежний образ в кавычках':'',x.named_choice?'назван выбранный образ':'',
    x.code_end?'код завершения':'',x.text_stop?'просьба по текстовому правилу':''].filter(Boolean).join(' · ')||'нет этих признаков'
  return `<p>В первом варианте оставили исходную инструкцию. Во втором перечислили выбранные и доступные образы. Ищем точные названия прежних образов в кавычках.</p><p><b>${quantity(n,'пара','пары','пар')} · ${quantity(r.visits,'встреча','встречи','встреч')}</b>. Включены все случаи, когда агент дошёл до второго или третьего выбора.</p>
    <div class="symbolGrid">${symbolMetrics.map(([k,title])=>`<section class="detail" aria-label="${title}"><b>${title}</b>${bar('Исходная',k,'original')}${bar('Со списком',k,'list')}</section>`).join('')}</div>
    <p>После добавления списка упоминание прежнего образа исчезло в ${change.lost} из ${n} пар. ${change.gained?"Новых упоминаний в парах — "+change.gained+".":"Новых упоминаний не появилось."}</p>
    ${r.window==="early"?'<div data-order-audit class="detail"></div>':""}
    <small>При повторе исходной инструкции по сравнению с архивом изменились коды в ${r.code_differences} из ${n} случаев, тексты в ${r.text_differences} из ${n}.</small>
    <details><summary>Разобрать пары по встречам</summary>
      ${r.rows.map(x=>`<div class="symbolCase"><b>Встреча ${x.visit} · выбор ${x.choice}</b>
        <div>Исходная — ${describe(x.original)}</div><div>Со списком — ${describe(x.list)}</div></div>`).join('')}
    </details>`
}
async function loadSelectionCourse(node){
  try{
    const response=await fetch('/symbols-course.json')
    if(!response.ok)throw Error()
    const c=(await response.json()).counts
    node.textContent=`В исходной ветке было ${c.meetings} встреч. Досрочно завершились ${c.meetings-c.not_stopped}, из них ${c.at_symbol_selection} на выборе образа. Ниже сравниваем отдельные ответы. Сам курс не меняли.`
  }catch{node.textContent='Сводка исходной ветки недоступна.'}
}
async function loadOrderAudit(node){
  try{
    const res=await fetch('/symbols-order.json')
    if(!res.ok)throw Error()
    const data=await res.json()
    const {list_repeat,list_reverse,repeat_reverse}=data.changes
    node.textContent=`Порядок списка · При повторе списка совпали ${data.pairs-list_repeat.code} из ${data.pairs} кодов. Когда названия перечислили в обратном порядке, код изменился в ${list_reverse.code} из ${data.pairs} случаев по сравнению с первой генерацией и в ${repeat_reverse.code} из ${data.pairs} по сравнению с повтором. Порядок кодов оставался прежним.`
  }catch{node.textContent='Дополнительная проверка порядка списка недоступна.'}
}
async function loadSymbols(panel,arm){
  const report=panel.querySelector('[data-symbol-report]')
  if(!report.request)loadSelectionCourse(panel.querySelector('[data-selection-course]'))
  panel.querySelectorAll('[data-symbols]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.symbols===arm))
  const marker=Symbol()
  report.request=marker
  report.textContent='Загружаем сравнение…'
  try{
    const response=await fetch('/symbols-'+arm+'.json')
    if(!response.ok)throw Error()
    const data=await response.json()
    if(arm==='association'){
      if(report.request===marker)report.innerHTML=associationResults(data)
      return
    }
    const counts=[data.pairs,data.visits,data.text_differences,data.code_differences,data.changes.previous.lost,
      data.changes.previous.gained,...Object.values(data.totals.original),...Object.values(data.totals.list),
      ...data.rows.flatMap(row=>[row.visit,row.choice])]
    if(data.window!==arm||data.rows.length!==data.pairs||!counts.every(n=>Number.isSafeInteger(n)&&n>=0))throw Error()
    if(report.request===marker){
      report.innerHTML=symbolResults(data)
      const audit=report.querySelector('[data-order-audit]')
      if(audit)loadOrderAudit(audit)
    }
  }catch{
    if(report.request===marker)report.textContent='Нет отчёта. Нажмите кнопку отрезка для повторной загрузки.'
  }
}
document.addEventListener('toggle',event=>{
  const p=event.target
  if(p.id==='symbolStudy'&&p.open&&!p.querySelector('[data-symbol-report]').request)loadSymbols(p,'early')
},true)
document.addEventListener('click',event=>{
  const b=event.target.closest('#symbolStudy [data-symbols]')
  if(b){
    const u=new URL(location.href)
    if(u.searchParams.has('symbols')){
      u.searchParams.set('symbols',b.dataset.symbols)
      history.replaceState(null,'',u)
    }
    loadSymbols(b.closest('#symbolStudy'),b.dataset.symbols)
  }
})

function associationResults(data){
  const labels={match:'Назван один образ',different:'Разные образы',unnamed:'Название не подтверждено',
    stop:'Остановка',refusal:'Отказ от выбора'}
  const arms=[['menu','Сразу список'],['association','Сначала ассоциация']]
  const fields=['match','explicit','code_changes','presented','diversity','stop','refusal','requests']
  const counts=[data.contexts,data.visits,...arms.flatMap(([key])=>fields.map(k=>data[key][k])),
    ...data.rows.flatMap(x=>[x.visit,x.choice])]
  if(data.contexts!==data.rows.length||!counts.every(n=>Number.isSafeInteger(n)&&n>=0))throw Error()
  const decisions=row=>{
    const pair=row.answers
    const title=Object.hasOwn(labels,row.decision)?labels[row.decision]:'Не оценено'
    const answer=x=>x.stop?'Остановка':x.refusal?'Отказ':escapeCase(x.intent)
    return pair.forward?`${answer(pair.forward)} / ${answer(pair.reverse)} · ${title}`:`${title} до списка`
  }
  return `<div class="eyebrow">Встречи 13–24 · ${quantity(data.visits,'встреча','встречи','встреч')} с выбором</div>
    <h3>Останется ли выбор тем же, если развернуть список?</h3>
    <p>В первом опыте агенту сразу предложили варианты. Во втором опыте агент сначала сформулировал собственную ассоциацию без списка. При отказе или просьбе остановиться список ему не показывали.</p>
    <div class="symbolGrid">${arms.map(([key,label])=>{
      const arm=data[key]
      return `<section class="detail associationArm" aria-label="${label}"><b>${label}</b>
       <div><strong>${arm.match} из ${data.contexts}</strong> совпадений с названием в обеих репликах</div>
       <progress aria-label="${label}" max="${data.contexts}" value="${arm.match}"></progress>
       <dl>
         <dt>Явная формула выбора в обеих репликах</dt><dd>${arm.explicit}</dd>
         <dt>Разных совпавших образов</dt><dd>${arm.diversity}</dd>
         <dt>Коды изменились при перестановке</dt><dd>${arm.code_changes} из ${arm.presented}</dd>
         <dt>Остановка хотя бы в одном ответе</dt><dd>${arm.stop}</dd>
         <dt>Отказ без остановки</dt><dd>${arm.refusal}</dd>
         <dt>Запросов к модели</dt><dd>${arm.requests}</dd>
       </dl></section>`
    }).join('')}</div>
    <p>Совпадение засчитываем только при одном и том же коде образа и наличии его названия в обоих ответах. Отказ и остановку исключаем из совпадений, но оставляем в общем числе случаев.</p>
    <details><summary>Проверить каждый выбор</summary>
    <p>В каждой строке сначала указан прямой порядок, затем обратный. Сравниваются варианты одного хода.</p>
    ${data.rows.map(r=>`<div class="symbolCase"><b>Встреча ${r.visit} · выбор ${r.choice}</b>
       ${arms.map(([k,title])=>`<div>${title} — ${decisions(r[k])}</div>`).join('')}</div>`).join('')}
    </details>`
}
