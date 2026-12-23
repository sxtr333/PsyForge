const decimal=n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:3})
export function discovery(r){
  if(!r.discovery)return ''
  const {plan,commitment}=r.discovery
  const {training:t,prior}=plan
  const format=s=>decimal(s.delta*(r.params.endpoint==='strain'?1:100))
  const pair=indices=>indices.map(i=>r.methods[i]).join(' → ')
  const control=r.directions[7]
  return `<section class="detail stack" id="discovery">
    <div class="row wrap between"><h3>Гипотеза · цикл ${plan.cycle}</h3>
      <span class="pill">Выбор до проверки</span></div>
    <b>${pair(plan.candidate)}</b>
    ${prior?`<p>В прошлом цикле проверяли ${pair(prior.previous)}. ${prior.decision==='reverse'?'Не все интервалы разницы с контролем и обоими компонентами находились ниже нуля. Для новой проверки порядок изменён на обратный.':'Все три интервала лежали ниже нуля. Для повторной проверки сохранён тот же порядок.'}</p>
      <a href="/?study=${prior.parent}#research">Открыть предыдущий цикл</a>`:
      `<p>Для начала выбрана ветка с наименьшей разницей относительно контроля в первом интервале курса. Для продолжения — другая ветка с наименьшей разницей в оставшейся части. Упражнения чередуются.</p>`}
    <details><summary>Как проходил подбор · ${r.params.repeats} на ветку</summary>
      <p>Показатель в ветке минус контроль ${r.params.endpoint==='strain'?'в баллах':'на 100 событий'}. Начало длится до второй встречи, продолжение — с неё до окончания курса. У каждого старта одинаковый вес.</p>
      <div class="scroll"><table><thead><tr><th>Ветка</th><th>Начало</th><th>Продолжение</th><th>Возвраты / смены / тройки</th></tr></thead><tbody>
      ${t.profiles.map((p,i)=>`<tr><th>${r.methods[i]}</th><td>${format(p.early)}</td><td>${format(p.late)}</td><td>${p.cycles.returned} / ${p.cycles.changed} / ${p.cycles.triples}</td></tr>`).join('')}
      </tbody></table></div>
      <small>При равенстве берётся первая ветка по номеру. Число кандидатов с минимумом — ${t.ties.join(' и ')}. ${prior?'Новый подбор показан для сравнения и не меняет порядок из прошлого цикла.':''} Тройки — последовательные появления одной ситуации. Для возврата после смены третье действие должно совпасть с первым. При нуле троек вывод о возвратах невозможен.</small>
    </details>
    <p>В сравнении с контролем показатель ниже в ${control.lower} случаях, выше в ${control.higher}, совпал в ${control.equal}. Единица сравнения — парный старт.</p>
    <small class="fingerprint">План SHA-256 · ${commitment}</small>
    ${r.compatible===false?'<p>Архив другой версии. Для проверки на новом движке начните отдельную серию.</p>':'<button type="button" data-go="continueStudy">Подготовить следующий цикл →</button>'}
    <small>При отсутствии трёх интервалов целиком ниже нуля следующий цикл проверит обратный порядок. Для него нужны новые старты с теми же условиями.</small>
  </section>`
}
