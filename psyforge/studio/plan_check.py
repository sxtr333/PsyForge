"""Historical warnings and version 8 plan recognition. Never rewrite a saved outcome."""
import re

INTENT = re.compile(r'(?<![а-яё])(?:попробую|постараюсь|буду|собираюсь|планирую|хочу)\s+(?:\w+\s+){0,3}(?:заметить|замечать|отследить|отслеживать|проверить|проверять|различать|обратить внимание|наблюдать|сравнить|отмечать|отметить)|(?<![а-яё])(?:замечу|проверю|отслежу|обращу внимание|отмечу|сравню)')
TOPIC = re.compile(r'ожида|подвед|жду')


def explicit_expectation(line):
    """Require both a proposed self-observation and its subject in one sentence."""
    for sentence in re.split(r'[.!?;\n]',line.lower()):
        if TOPIC.search(sentence) and not re.search(r'(?<![а-яё])не\s+',sentence):
            if INTENT.search(sentence):
                return True
    return False


def disputed(event):
    s=event['session']
    return 'assessment' not in s and s['tech']==1 and s['outcome']=='План' and not explicit_expectation(event['frames'][-1]['line'])


# Version 8. Positive evidence is conservative, not a judgement of adherence.
_FUTURE = r'(?:попробую|постараюсь|буду|собираюсь|планирую|хочу|решил[а]?)\s+(?:(?:сначала|сам[а]?|завтра|сразу|заранее|внимательно|потом|теперь|впредь|чаще|лучше)\s+){0,3}'
_PAUSE = r'(?:остановлюсь|подожду|(?:сделаю|возьму|выдержу)\s+паузу|'+_FUTURE+r'(?:остановиться|подождать|(?:сделать|взять|выдержать)\s+паузу))'
_OBSERVE = r'(?:отмечу|замечу|проверю|отслежу|сравню|различу|обращу внимание|'+_FUTURE+r'(?:заметить|замечать|отследить|отслеживать|проверить|проверять|различить|различать|обратить внимание|наблюдать|сравнить|отмечать|отметить))'
_ACTIONS = tuple(re.compile(r'\b(?:'+v+r')\b') for v in (
    _PAUSE,
    _OBSERVE,
    r'уточню|спрошу|переспрошу|проверю|'+_FUTURE+r'(?:спросить|спрашивать|переспросить|проверить|проверять|уточнять|уточнить)',
    _OBSERVE,
    _OBSERVE+r'|назову|'+_FUTURE+r'назвать',
    _PAUSE+r'|выдохну|сделаю выдох|сформулирую просьбу|назову свою просьбу|'+_FUTURE+r'(?:выдохнуть|сделать выдох|сформулировать просьбу)',
))
_TOPICS=(None,TOPIC,None,re.compile(r'плеч|ощущ|напряж|теле|дыхани'),
         re.compile(r'защи[тщ]|нуж|потреб'),None)


def assess(tech,line):
    """Return one auditable outcome for the last, non-stopped client response."""
    reason='нет действия'
    for m in re.finditer(r'[^.!?;\n]+[.!?;]*',line.lower()):
        sentence=m.group().strip()
        if '?' in sentence or re.search(r'[«»"“”]|(?:^|\s)(?:сказал[аи]?|советует|цитирую)\b',sentence):
            reason='вопрос или цитата'
            continue
        if re.search(r'\b(?:боюсь|опасаюсь|сомневаюсь|не уверен[а]?|не знаю|не думаю|не обещаю|не факт)\b',sentence):
            reason='условие или сомнение'
            continue
        if re.search(r'\bне\s+(?:хочу|буду|готов[а]?|собираюсь|могу|планирую|стану|решил[а]?|смогу)\b',sentence):
            reason='отрицание'
            continue
        for match in _ACTIONS[tech].finditer(sentence):
            prefix=sentence[:match.start()]
            if re.search(r'\bне\s*$',prefix):
                reason='отрицание'
                continue
            if re.search(r'\b(?:если|вдруг|может быть|вряд ли)\b[^,]*$',prefix):
                reason='условие или сомнение'
                continue
            if _TOPICS[tech] and not _TOPICS[tech].search(sentence[match.end():]):
                reason='нет темы упражнения'
                continue
            return dict(reason='план',evidence=match.group())
    return dict(reason=reason,evidence=None)


def verify_transfer(event,episodes,index,transfer):
    from .protocols import INTENTIONS
    s=event['session']
    if event['frames']:
        last=event['frames'][-1]
        decision=None
        if last['role']=='Клиент' and not last.get('stop_reason') and last.get('code')==0:
            decision=assess(s['tech'],last['line'])
        if 'assessment' not in s or s['assessment']!=decision:
            raise ValueError('Не совпадает разбор последней реплики')
        expected=INTENTIONS[s['tech']][0] if decision and decision['evidence'] else None
        if s['skill']!=expected or (s['outcome']=='План')!=bool(expected):
            raise ValueError('Перенос без основания в реплике')
        if expected and event['experience']!=last['line']:
            raise ValueError('Подмена текста плана')
    elif s['skill']:
        raise ValueError('План без встречи')
    active=[]
    if transfer and not s['outcome'].startswith('Остановка'):
        for i in range(index,-1,-1):
            e=episodes[i]
            if event['date']-e['date']>42:
                break
            if e['session']['skill']:
                active.append(dict(day=i,date=e['date'],skill=e['session']['skill'],line=e['experience']))
                if len(active)==3:
                    break
        active.reverse()
    if event['plans']!=active or s['remembered']!=(active[-1] if active else None):
        raise ValueError('В следующую ситуацию перенесён другой план')
