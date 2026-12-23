const template=`<div class="stack">
<p>Для профиля Энди. Прогноз строится до загрузки файла исходов. Каждый пример разыгрывается отдельно без встречи.</p>
<small>Только обезличенные данные. Текст ситуации не должен раскрывать исход. На правилах текст не анализируется, используются коды и состояние. Для смысловой реакции выберите локальную модель.</small>
<div class="row wrap"><a href="/example-input" download="situations.json">Образец ситуаций</a><a href="/example-labels" download="outcomes.json">Образец исходов</a></div>
<details><summary>Формат JSON</summary><p>Массив объектов с полями id, event, person, anchor. Допустимы Мать, Отец, Коллега, Сотрудник и Наставник. Основание воспоминания — D02, D03, D05, D06 или D07. Исходы загружаются отдельно по id. Варианты action — Уточнить, Настаивать, Взять паузу, Уйти. Для ИИ также Признать ошибку, Предложить решение, Обозначить границу, Поддержать, Отказаться, Другое.</p></details>
<label>1 · Ситуации<input id="stimuli" type="file" accept=".json"></label>
<label>Модель<select id="provider"><option value="">Правила</option></select></label>
<div class="schedule"><label>Старт<input type="number" id="blindseed" min="0" value="42"></label><label>Повторов<input id="draws" type="number" min="1" max="50" value="10"></label></div>
<label>Реконструкция<select id="profile"><option value="0">Смешанные ожидания</option><option value="-1">Ожидает поддержки</option><option value="1">Ожидает подвоха</option></select></label>
<button id="seal" class="primary">Зафиксировать прогноз</button>
<output id="message"></output>
<label>2 · Код прогноза<input id="key" autocomplete="off"></label>
<label>Фактические исходы<input type="file" accept=".json" id="answers"></label>
<button id="reveal">Сопоставить результаты</button>
<div id="score" class="stack"></div></div>`

async function readFile(el){
  const file=el.files[0]
  if(!file||file.size>250000)throw Error('Выберите JSON размером до 250 КБ.')
  try{return JSON.parse(await file.text())}catch{throw Error('Неверный формат JSON.')}
}
export function blind(popup,api,available){
  popup('Раздельная проверка исходов',template)
  const el=k=>document.querySelector('dialog #'+k)
  for(const name of Object.keys(available).filter(k=>['qwen2.5:14b-instruct','qwen2.5:7b-instruct'].includes(k)))el('provider').add(new Option(name,name))
  if(available['qwen2.5:14b-instruct'])el('provider').value='qwen2.5:14b-instruct'
  const key=el('key'),message=el('message'),output=el('score')
  key.value=localStorage.getItem('pf-last-forecast')||''
  el('seal').onclick=async function(){
    this.disabled=true
    message.textContent='Фиксируем прогноз…'
    output.textContent=''
    key.value=''
    try{
      const data={items:await readFile(el('stimuli')),seed:Number(el('blindseed').value),
        variant:Number(el('profile').value),draws:Number(el('draws').value),model:el('provider').value||null}
      const r=await api('predict',data)
      key.value=r.key
      localStorage.setItem('pf-last-forecast',r.key)
      message.textContent=(r.example?'Искусственный пример. ':'')+'Ситуаций — '+r.count+'. Сохраните код прогноза для повторной сверки.'
    }catch(error){message.textContent=error.message}
    finally{this.disabled=false}
  }
  el('reveal').onclick=async function(){
    this.disabled=true
    output.textContent=''
    try{
      const r=await api('reveal',{key:key.value.trim(),labels:await readFile(el('answers'))})
      const title=document.createElement('h3')
      title.textContent=(r.example?'Искусственный пример · ':'')+'Ошибка Брайера '+r.brier.toFixed(3)
      output.append(title)
      const desc=document.createElement('p')
      desc.textContent='Чем меньше, тем лучше. Равномерный прогноз даёт '+r.uniform+'. Однозначных совпадений — '+r.unambiguous_hits+' из '+r.cases.length+'. Ничьих — '+r.ties+'.'
      output.append(desc)
      for(const row of r.cases){
        const div=document.createElement('div')
        div.className='detail'
        div.textContent=row.id+' · Прогноз — '+row.top.join(' / ')+'. Исход — '+row.actual+'.'
        output.append(div)
      }
      const exportButton=document.createElement('a')
      exportButton.textContent='Сохранить оценку JSON'
      exportButton.download='evaluation.json'
      exportButton.href='data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify({...r,key:key.value},null,2))
      output.append(exportButton)
    }catch(error){output.textContent=error.message}
    finally{this.disabled=false}
  }
}
