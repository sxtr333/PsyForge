// Display stored choices and hypotheses only through the selected episode.
const esc = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;')
const signed = n => n > 0 ? '+' + n : String(n)

export function changes(events) {
  const previous = new Map(), rows = []
  events.forEach((e, day) => {
    const key = JSON.stringify([e.who, e.anchor])
    const history = previous.get(key) || []
    const last = history.at(-1)
    const same = history.findLast(i => events[i].action === e.action)
    const status = last === undefined ? 'первый' : same === last ? 'повтор' :
      same === undefined ? 'смена' : 'возврат'
    rows.push({day, last, same, status, stress:e.after.stress - e.before.stress,
      trust:e.trust[1] - e.trust[0]})
    history.push(day)
    previous.set(key, history)
  })
  return rows
}

export function inner(run, method, day) {
  if (!Number.isInteger(method) || !Number.isInteger(day) || day < 0) return ''
  const events = run.branches[method]?.episodes.slice(0, day + 1)
  const e = events?.[day], view = e?.inner
  if (!view) return ''
  const trace = i => Number.isInteger(i) && i >= 0 && i <= day ?
    `<button class="link" type="button" data-go="trace:${method}:${i}">Эпизод ${i+1}</button>` : ''
  const revisions = e.memories.map(m => `<div class="detail stack">
    <div class="row wrap between">${trace(m.day)}
      <small>${m.match && m.topic ? 'Тема и собеседник' : m.match ? 'Тот же собеседник' : 'Общая тема'} · ${esc(m.age)} дн. назад</small>
    </div><b>${esc(m.event)}</b>
    <div><small>В записи</small>«${esc(m.response)}»</div>
    <div><small>Впечатление тогда</small>${esc(m.interpretation)}</div>
    ${m.revision ? `<div><small>Новый взгляд после следующего контакта</small>
      ${esc(m.revision)} ${trace(m.evidence)}</div>` : ''}
    <small>Доступность ${esc(Math.round(m.strength*100))}% · Вклад до усреднения ${esc(signed(m.pressure))}</small>
  </div>`).join('')
  return `<section class="box pad stack patient" id="inner" style="overflow-wrap:anywhere">
    <div class="row wrap between">
      <div><div class="eyebrow">Гипотеза модели · день ${esc(e.date)}</div><h2>Что повлияло на решение</h2></div>
      ${trace(day)}
    </div>
    <div><b>${esc(e.event)}</b><p>${esc(view.perception)}</p></div>
    <div class="mindGrid">
      <div class="detail stack"><h3>До ответа</h3>
        <div><small>Чувства</small>${esc(view.feeling)}</div>
        <div><small>Потребность · ценность</small>${esc(view.need)} · ${esc(view.value)}</div>
        <p>${esc(view.conflict)}</p>
      </div>
      <div class="detail stack"><h3>Выбор</h3>
        <div><small>Защитный импульс</small>${esc(view.defense)}</div>
        <small>Ожидание угрозы ${esc(view.threat)} · Готовность к контакту ${esc(view.initiative)}</small>
        <b>${esc(e.action)}${e.action !== view.final_action ? ' → ' + esc(view.final_action) : ''}</b>
        <p>«${esc(e.line)}»</p>
      </div>
      <div class="detail stack"><h3>После разговора</h3>
        <div><small>${esc(e.who)} · ${esc(view.response)}</small>«${esc(e.answer)}»</div>
        <p>${esc(view.imprint.interpretation)}</p>
        <small>Напряжение Энди ${esc(e.before.stress)} → ${esc(e.after.stress)}<br>
        Доверие собеседника ${esc(e.trust[0])} → ${esc(e.trust[1])}</small>
      </div>
    </div>
    <small>Шкалы и импульсы рассчитаны по правилам. Они входят в контекст роли и не определяют её поступок однозначно.</small>
    <details id="recalled"><summary>Воспоминания · ${e.memories.length} · Поправка к напряжению ${esc(signed(view.recall_delta))}</summary>
      ${revisions ? `<div class="mindGrid">${revisions}</div>
        <small>Вклад зависит от давности и силы впечатления. Последующий разговор с тем же человеком может изменить трактовку. Первоначальная запись сохраняется.</small>` :
        `<p>${view.recall_enabled ? 'Нет доступных воспоминаний о похожих разговорах.' : 'Извлечение прошлых разговоров отключено.'} Основание из досье · ${esc(e.anchor)}</p>`}
    </details>
    ${outcomes(events,trace)}
  </section>`
}

export function archiveOutcomes(run,method,day){
  const events=run.branches[method].episodes.slice(0,day+1)
  if(!events.length||events.at(-1).inner||!events.every(e=>e.anchor&&e.trust&&e.before&&e.after))return ''
  const trace=i=>`<button class="link" data-go="trace:${method}:${i}">Эпизод ${i+1}</button>`
  return `<section class="box pad stack patient"><h2>История поведения · по эпизод ${day+1}</h2>${outcomes(events,trace)}</section>`
}

function outcomes(events,trace){
  const rows = changes(events)
  const repeated = rows.filter(r => r.status !== 'первый')
  const count = status => repeated.filter(r => r.status === status).length
  const drops = rows.filter(r => r.stress > 0 || r.trust < 0)
  return `
    <details id="recurrence"><summary>Первое действие · повторов ${count('повтор')} · смен ${count('смена')} · возвратов ${count('возврат')}</summary>
      <p>Сравниваем только ситуации с тем же собеседником и темой по выбранный день включительно. Возврат означает повтор прежнего кода после другого действия. Устойчивость оценивается по повторам подряд.</p>
      <div class="stack">${repeated.map(r => `<div class="row wrap detail">
        <b>${esc(events[r.day].who)} · ${esc(events[r.day].anchor)} · ${r.status}</b>
        ${r.status === 'возврат' ? trace(r.same) + ' → ' : ''}${trace(r.last)} → ${trace(r.day)}
        <span>${esc(events[r.last].action)} → ${esc(events[r.day].action)}</span>
      </div>`).join('') || '<small>Сопоставимых ситуаций пока нет.</small>'}</div>
    </details>
    <details id="slips"><summary>Рост напряжения или снижение доверия · ${drops.length} из ${rows.length}</summary>
      <p>Изменения за каждый эпизод. Их связь со встречами требует отдельной проверки.</p>
      ${drops.map(r => `<div class="row wrap">${trace(r.day)}
        <span>Напряжение Энди ${esc(signed(r.stress))} · Доверие собеседника ${esc(signed(r.trust))}</span></div>`).join('')}
    </details>
`
}
