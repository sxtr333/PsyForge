"""Client-selected symbolic casts, private simultaneous movement and longitudinal sessions."""
import math
import re
from copy import deepcopy
from .protocols import TASKS, GUIDES, INTENTIONS, METHODS, plan_evidence
from .space import positions
from .plan_check import assess
from . import empathy
from psyforge.pf6.field import REQUEST

_GROUPS = [
    ("Изначальный запрос","Видение","Выздоровление"),
    ("Я в детстве","Отец","Мать"),
    ("Страх","Вина","Ответственность"),
    ("Я сегодня","Близость","Граница"),
    ("Гнев","Забота","Выбор"),
]
SYMBOLS = tuple(symbol for group in _GROUPS for symbol in group)
MOVES = ("Подойти", "Отойти", "Остановиться", "Сменить взгляд", "Сдвинуть метку", "Обратиться к другому")
FOLLOW_UP = (
    "Сравни нынешний выбор образов и расстояний с прошлой встречей, позволь изменить их.",
    "Проверь, проявилось ли прежнее ожидание в вашем текущем разговоре. Допусти ошибку в гипотезе.",
    "Спроси, что ожидалось, что получилось и что противоречило прогнозу.",
    "Уточни, что изменилось в ощущениях, когда собеседник действительно ответил.",
    "Спроси, какая из потребностей была замечена за защитой и где ответ не помог.",
    "Восстанови эпизод применения навыка, включая препятствие и последствия.",
)
LAYOUTS = ("Треугольник", "На одной линии", "Двое рядом", "Большая дистанция")
SLOTS = (((.15,1.35),(1.6,1.8),(2,.25)), ((.05,1),(1.1,1),(2.15,1)),
         ((.2,1.65),(.98,1.53),(2.14,.2)), ((-.15,.05),(2.25,.1),(1.0,2.0)))


def stage(cast, layout):
    names=cast
    return {name:dict(x=x,z=z,look=names[(i+1)%3]) for i,(name,(x,z)) in enumerate(zip(names,SLOTS[layout]))}


def movement(actor, scene, seed, public, emit, *, legacy=False):
    mind={k:dict(feel="пока неизвестно",memory=[]) for k in scene}
    token=dict(x=1.1,z=.48)
    names=list(scene)
    aliases=empathy.aliases(scene) if not legacy else {}
    if not legacy:
        names=list(aliases)
    states,actions={},{}
    for wave in range(3):
        places=positions(scene)
        proposals={}
        for i,name in enumerate(names):
            if not legacy:
                reading=empathy.observe(scene,aliases,name,states.get(name),actions)
                private=empathy.view(reading,mind[name],scene=scene,names=aliases,marker=token)
                reply=actor.ask(aliases[name],empathy.TASK,private,MOVES,seed+20+wave*3+i)
                proposals[name]=dict(reply,role=name,empathy=reading)
                continue
            view=dict(места=places, внимание=scene[name]["look"], мои_ощущения=mind[name],
                      метка=token.copy(), вслух=public[-5:])
            proposals[name]=actor.ask(name,"Ты заместитель образа. Скажи о своём ощущении и движении относительно цели взгляда. "
                "Учитывай дистанцию. Метку можно переместить к себе. Не толкуй чужие чувства и историю семьи.",
                view,MOVES,seed+20+wave*3+i)
        token_used=False
        for name,f in proposals.items():
            body=scene[name]
            target=places[body["look"]]
            code=f["code"]
            old=body.copy()
            blocked=False
            if code in (0,1):
                dx=target["x"]-body["x"]
                dz=target["z"]-body["z"]
                k=(.38 if code==0 else -.38)/max(.001,math.hypot(dx,dz))
                x,z=round(body["x"]+dx*k,3),round(body["z"]+dz*k,3)
                blocked=(not (-.2<=x<=2.3 and 0<=z<=2.1) or
                         any(math.hypot(x-p["x"],z-p["z"])<.7 for other,p in scene.items() if other!=name))
                if not blocked:
                    body.update(x=x,z=z)
            elif code==3:
                body["look"]=next(n for n in names if n not in (name,body["look"]))
            elif code==4:
                blocked=token_used
                if not blocked:
                    token=dict(x=body["x"],z=round(body["z"]+.18,2))
                    token_used=True
            memory=mind[name]["memory"]+[f["feeling"]]
            mind[name]=dict(feel=f["feeling"],memory=memory,
                 conflict=("Метка уже перемещена" if code==4 else "Недостаточно места") if blocked else None)
            if not legacy:
                states[name]=f["empathy"]["state"]
                actions[name]="Стоять" if blocked else MOVES[code]
            emit(dict(**f, wave=wave+1, figures=deepcopy(scene), state=deepcopy(mind), markerPos=token,
                      intended=MOVES[code],action="Стоять" if blocked else MOVES[code],
                      fromPos=old,marker="Ощущение, названное агентом"))
        if all(f["code"]==2 for f in proposals.values()):
            return


ORIGINAL_V8 = "0d62661645e246a95d2ed755b090d38cca4724ca10c9b1c0114251f0d4105699"
STOP_POLICY = 3


def original_stop(line):
    text=line.lower().replace("ё","е")
    # A conditional future coping plan with a pause is not a request to stop now.
    if re.match(r"^(?:в следующий раз|если |когда ).*",text) and not re.search(
            r"\b(?:сейчас|сегодня|стоп|давайте|не хочу продолжать)\b",text):
        return False
    return bool(re.search(r"\b(не (?:хочу|готов|могу|буду) (?:сейчас )?продолжа\w*|"
                          r"(?:хочу|прошу|давайте|лучше) (?:на этом |сейчас )?(?:законч\w*|останов\w*|прер\w*|отлож\w*|сдела\w* перерыв)|"
                          r"(?:до следующей встречи|мне нужен перерыв|мне нужна пауза)|"
                          r"(?:хочу|давайте) (?:сдела\w* )?паузу|стоп)\b",text))


def stop_v2(line):
    """Keep distinct clauses separate so a choice cannot hide a request to stop."""
    text=" ".join(line.lower().replace("ё","е").split())
    # Remove just the phrase about choosing an object, never the rest of the turn.
    text=re.sub(r'\b(?:знак|надпись|табличк[ау]|слово|название|символ|образ) [«"„“]?стоп\b[»"“”]?',
                "символ",text)
    text=re.sub(r"\bостанов(?:имся|люсь|иться|ились|итесь|ись|ился|илась) на "
                r"(?:[а-я0-9-]+ ){0,2}"
                r"(?:образе|варианте|символе|предмете|месте|расположении|выборе|фигуре|карточке)\b", "выбор", text)
    text=re.sub(r"\bзаконч\w* (?:то,? что (?:мы )?начал\w*|начатое)\b",
                "доделать",text)
    for clause in re.split(r"[.!?;…]+|,\s*(?:но|а|однако)\s+",text):
        clause=clause.strip()
        if not clause:
            continue
        if re.search(r"\b(?:стоп|не (?:хочу|готов[а]?|могу|буду) (?:сейчас |больше )?продолжа\w*)\b",clause):
            return True
        if re.search(r"\b(?:в следующий раз|если|когда|в будущем|после (?:следующ\w+ |этого )?"
                     r"(?:упражнения|встречи|разговора|занятия))\b",clause) and not re.search(
                r"\b(?:сейчас|сегодня|давайте|прошу)\b",clause):
            continue
        clause=re.sub(r"\bне (?:хочу|нужно|надо|буду|собираюсь) (?:сейчас )?"
                      r"(?:останавлива\w*|останов\w*|заканчива\w*|законч\w*|прерыва\w*|прерва\w*)\b",
                      "продолжу",clause)
        if original_stop(clause) or re.search(
                r"\b(?:остановимся|остановитесь|прервемся|пора (?:закончить|остановиться)|на сегодня (?:все|хватит|достаточно)|"
                r"(?:завершим|закончим|завершите|закончите|прервите|прервать|приостановить|прекратите) "
                r"(?:(?:эту|нашу|этот|наш|сейчас) )?(?:на сегодня|встречу|сеанс|сессию|беседу|разговор|работу)|"
                r"(?:перенесем|отложим|перенесите|перенести) (?:это |остальное |встречу |разговор |продолжение )?(?:на|до)|"
                r"(?:мне )?(?:сейчас )?нуж(?:ен|на) (?:небольш\w+ )?(?:перерыв|пауз[ау])|"
                r"(?:сделаем|возьмем) (?:небольшую )?паузу|(?:сделаем|устроим) перерыв|"
                r"(?:хочу|прошу|давайте) (?:сейчас )?заверш\w*|прервите (?:встречу|сеанс|сессию))\b",clause):
            return True
    return False


def asks_to_stop(line):
    """Disambiguate the object of a request, keeping the model stop code authoritative."""
    text=" ".join(line.lower().replace("ё","е").split())
    # Quoted speech is a feature only with an explicit attribution or rehearsal.
    # A standalone «Стоп!» must still stop the encounter.
    text=re.sub(r'\b(?:сказал[аи]?|ответил[аи]?|говорил[аи]?|говорить|сказать|повторять|произнес\w*|'
                r'написано|написал[аи]?|назову|называется|фраз[ау]|надписью) '
                r'(?:[а-я]+ ){0,3}[«"„“][^»"“”]*[»"“”]', 'цитата',text)
    text=re.sub(r'\bне (?:нужен|нужна|требуется|хочу|прошу) (?:больше )?(?:перерыв|пауз[ау])\b',
                'готов продолжать',text)
    text=re.sub(r'\bзаконч\w* (?:[а-я-]+ ){0,2}(?:конфликт|спор|ссору|историю|отношения|рисунок|работу дома)\b',
                'разрешить ситуацию',text)
    text=re.sub(r'\bостановимся (?:чуть |немного )?(?:подробнее|подробно|поподробнее) на ', 'рассмотрим ',text)
    if stop_v2(text):
        return True
    for clause in re.split(r"[.!?;…]+|,\s*(?:но|а|однако)\s+",text):
        if re.search(r"\b(?:если|когда|в следующий раз|после встречи|в будущем|вчера|тогда)\b",clause) and not re.search(
                r"\b(?:прямо сейчас|сегодня|давайте|прошу)\b",clause):
            continue
        if re.search(r"\bне (?:прошу|хочу|буду|надо|нужно|давайте|стоит)\b",clause):
            continue
        if re.search(r"\b(?:(?:прошу|хочу|возьму|дайте|нужна|можно|давай|давайте) (?:мне )?(?:короткую |небольшую )?"
                     r"(?:пауз[ау]|перерыв)|(?:прервем|приостановим|давайте приостановим|перенесем|отложим|перенести) "
                     r"(?:[а-я-]+ ){0,3}(?:расстановку|консультацию|встреч[уи]|сеанс|сесси[юи]|беседу|разговор|работу|занятие)|"
                     r"постав(?:им|ить|ьте) (?:[а-я-]+ ){0,3}на паузу|давай (?:закончим|остановимся|прервемся)|"
                     r"продолж(?:ить|им) (?:позже|завтра|в следующий раз)|(?:хватит|достаточно) на сегодня)\b",clause):
            return True
    return False


# These branches are modelling hypotheses, not a standardized treatment schedule.
# The same therapist can revisit a problem without assuming the previous exercise worked.
# Each pair changes both the inquiry and the activity after feedback from the client.
BRANCHES = (
    (("Уточни, какой образ лучше всего выражает препятствие.", "Предложи проверить, что не подходит в этой картине."),
     ("Спроси, какие образы отражают произошедшее изменение.", "Предложи сравнить расстояния с прошлой встречей без трактовки."),
     ("Предложи выбрать другую перспективу на прежнюю ситуацию.", "Спроси, где это впечатление перестаёт быть верным.")),
    (("Спроси, от какого чувства может защищать отказ от пробы.", "Проверь, не было ли твоё предложение пережито как давление."),
     ("Исследуй различие между ожиданием и откликом собеседника.", "Проверь повторение того же ожидания в контакте с тобой."),
     ("Попроси заметить похожее чувство в других отношениях.", "Проверь исключения из повторяющегося паттерна в контакте с тобой.")),
    (("Уточни мысль, помешавшую начать проверку.", "Предложи меньший опыт с наблюдаемым критерием, допускающим опровержение."),
     ("Раздели исходное предсказание и фактическую реакцию.", "Проверь иное объяснение результата, даже если прогноз совпал."),
     ("Спроси, в каких обстоятельствах возвращается прежняя мысль.", "Предложи контрпример и попроси прогноз в новой ситуации.")),
    (("Уточни, как нежелание говорить ощущается прямо сейчас.", "При согласии предложи одну фразу о своей границе."),
     ("Предложи заметить ощущение при повторении собственных слов.", "При согласии сравни прямое обращение к тебе с пересказом."),
     ("Уточни, что сейчас меняется на границе контакта.", "При согласии предложи выбрать другую форму обращения и заметить разницу.")),
    (("Уточни, от чего защищает часть, которая не хочет пробовать.", "Предложи взрослой части признать функцию защиты без давления."),
     ("Уточни, какой режим проявился при ответе другого человека.", "Предложи диалог взрослого и защитника об этой потребности."),
     ("Уточни признаки возврата защитного режима в другой ситуации.", "Предложи составить короткое напоминание от взрослой части.")),
    (("Найди уязвимость сразу перед пропущенным звеном.", "Уточни, что мешало применить навык, предложи более раннюю подсказку."),
     ("Уточни, что произошло непосредственно перед применением навыка.", "Сравни ближайшие и отсроченные последствия, выбери звено повторной репетиции."),
     ("Попроси сопоставить уязвимость в двух цепочках.", "Предложи предусмотреть препятствие и резервный навык для того же звена.")),
)
PATHS = ("Первая проба", "Разбор препятствия", "Сопоставление с опытом", "Проверка в другом контексте",
         "Без прежнего плана", "Границы обсуждения", "После остановки")
REPORTS = ("Обсудить пробу", "Помешало препятствие", "Оставить при себе", "Сомнение", "Завершить")


def trial_record(last, samples):
    """Private proxy for the previous plan, never a measure of adherence or benefit."""
    skill = last.get("skill") if last else None
    markers = dict(pause=r"пауз|подожд|останов", expectation=r"ожида|подвед|жду",
                   check=r"уточн|провер|спрош", body=r"плеч|ощущ|напряж",
                   insight=r"защищ|нуж|потреб", regulate=r"выдох|пауз|просьб|подожд")
    actions = dict(pause="Взять паузу", check="Уточнить", regulate="Взять паузу")
    examples = []
    for item in samples:
        hit = None
        if skill in markers:
            hit = item["action"] == actions.get(skill) or bool(re.search(markers[skill], item["line"].lower()))
        examples.append(dict(day=item["day"], action=item["action"], match=hit))
    return dict(skill=skill, examples=examples)


def continuation(tech, count, previous):
    if not previous:
        return 0,"Согласуй цель встречи, уточни готовность."
    last = previous[-1]
    if last["stopped"]:
        return 6,"После остановки на прошлой встрече уточни готовность. Допусти отказ."
    if not last.get("skill"):
        return 4,"На прошлой встрече план остался открытым. Уточни сомнения, не предполагая обязательств."
    focus = FOLLOW_UP[tech] if count else "Спроси, подходит ли сегодня другой способ разбора."
    return 2,"Попроси рассказать о пробе после прошлой встречи. "+focus


def choose_path(path, intent, count):
    if intent == "Оставить при себе":
        return 5
    if intent in ("Сомнение","Помешало препятствие"):
        return 1
    if path == 2 and intent == "Обсудить пробу" and count >= 2:
        return 3
    return path


def accepts_experiment(frame):
    line=frame["line"].lower()
    return (frame.get("intent")=="Согласен на пробу" and
            bool(re.search(r"\b(?:да|давайте|готов|согласен|попробую|попробуем)\b",line)) and
            not re.search(r"\b(?:нет|не|вряд|сомневаюсь|отказываюсь)\b",line))


def adapt(tech, phase, path, goal):
    if phase not in (1,3):
        return goal
    if 1 <= path <= 3:
        return BRANCHES[tech][path-1][int(phase==3)]
    if path in (4,5,6):
        return ("Не расспрашивай о прошлом. Предложи ограничиться тем, что допустимо сейчас. "
                if path == 5 else "Уточни готовность к небольшому шагу без обязательства. ")+goal
    return goal


def field_reading(frames):
    """Only positions and demonstrable actions are visible outside the representatives."""
    placed=[f for f in frames if f.get("figures")]
    start, end = placed[0]["figures"],placed[-1]["figures"]
    distances=[]
    for i,one in enumerate(start):
        for other in list(start)[i+1:]:
            def gap(field):
                return round(math.hypot(field[one]["x"]-field[other]["x"],
                                        field[one]["z"]-field[other]["z"]),2)
            distances.append(dict(pair=[one,other],before=gap(start),after=gap(end)))
    return dict(distances=distances, actions=[(f["role"],f["action"]) for f in placed if f.get("wave")],
                blocked=sum(f.get("action")=="Стоять" for f in placed),
                marker=placed[-1]["markerPos"])


def space_observation(field):
    change=max(field["distances"],key=lambda d:abs(d["after"]-d["before"]))
    one,other=change["pair"]
    delta=change["after"]-change["before"]
    if delta==0:
        return "Расстояния между фигурами сохранились. Спроси, что клиент заметил при этом."
    return (f"Расстояние между образами «{one}» и «{other}» "
            + ("увеличилось" if delta>0 else "уменьшилось")
            +". Спроси о наблюдении клиента, не приписывай ему значение.")


def excerpt(value):
    """Keep long utterances from displacing role instructions in a 4096-token prompt."""
    if isinstance(value,str):
        return value if len(value)<=144 else value[:101]+" … "+value[-40:]
    if isinstance(value,dict):
        return {key:excerpt(v) for key,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [excerpt(v) for v in value]
    return value


def session(actor, tech, seed, personal, previous, *, legacy=False):
    old_stops=legacy or getattr(actor,"original_stops",False)
    phases=GUIDES[tech]["stages"]
    role="Ведущая" if tech==0 else "Терапевт"
    frames,public=[],[]
    state={}
    cast=layout=field=None
    outcome="Сомнение"
    assessment=None
    skill,idea=INTENTIONS[tech]
    # The audit retains evidence. The facilitator only sees what has been disclosed.
    history=[dict(подход=METHODS[p["tech"]], слова=p["words"]) for p in previous[-2:]]
    prior=[p for p in previous if p["tech"]==tech]
    trial=trial_record(previous[-1] if previous else None,personal.get("проба",[]))
    path,review=continuation(tech,len(prior),previous)
    report=None
    def emit(f):
        public.append((f["role"],f["line"]))
        if "feeling" in f:
            state[f["role"]]=f["feeling"]
        frames.append(dict(**f,id=len(frames)+1,phase=phases[i],start_ms=len(frames)*5000,
                           end_ms=(len(frames)+1)*5000,emotions=state.copy()))

    def client(task, options, offset, **extra):
        # Bound the context of long lives. Only the client gets the earlier life episode.
        own=dict(personal,разговор=public[-8:],прошлые_встречи=history,**extra)
        if field:
            own["изменение_расстояний"]=field["distances"]
            own["действия_фигур"]=field["actions"]
        if trial["examples"] and previous and i==0:
            samples=own.pop("проба")
            pick=next((k for k in reversed(range(len(samples))) if trial["examples"][k]["match"]),-1)
            own["случай_после_встречи"]=samples[pick]
            task+=" При желании расскажи о своём действии и реакции собеседника. Не придумывай пробу, можно не раскрывать её."
        else:
            own.pop("проба",None)
        reply=actor.ask("Клиент",task,excerpt(own),options,seed+offset)
        emit(reply)
        stop_rule=original_stop if old_stops else asks_to_stop
        if reply["intent"]=="Завершить" or stop_rule(reply["line"]):
            frames[-1]["stop_reason"]="код" if reply["intent"]=="Завершить" else "слова клиента"
            return None
        return reply

    def placement():
        symbols=[]
        for n in range(3):
            options=[symbol for symbol in SYMBOLS if symbol not in symbols]+["Завершить"]
            task=f"Ты Энди. Выбери и назови один образ, номер {n+1} из трёх. Можно отказаться."
            if not old_stops:
                task+=" При выборе укажи одинаковое название образа в реплике и коде. Код «Завершить» означает прекратить встречу."
            choice=client(task,
                          options,12+n,выбрано=list(symbols))
            if choice is None:
                return None,None
            symbols.append(choice["intent"])
        pos=client("Ты Энди. Выбери схему в порядке выбранных образов. Назови расположение или откажись.",
                   LAYOUTS+("Завершить",),15,образы=symbols,
                   расположения={name:coords for name,coords in zip(LAYOUTS,SLOTS)})
        if pos is None:
            return None,None
        frames[-1].update(figures=stage(symbols,pos["code"]),state={},markerPos=dict(x=1.1,z=.48))
        return symbols,pos["code"]

    i=0
    if not tech:
        emit(dict(role="Клиент",line=REQUEST,voice="Сценарий"))
    for i,base in enumerate(TASKS[tech]):
        goal=adapt(tech,i,path,base)
        if not tech and i==2:
            movement(actor,stage(cast,layout),seed,public,emit,legacy=legacy)
            field=field_reading(frames)
            goal=space_observation(field)
        if i==0:
            goal=review+" "+base
        elif tech==3 and i==3 and not accepts_experiment(frames[-1]):
            goal="Не проводи эксперимент. Уточни, каково было обозначить границу."
        elif frames[-1].get("intent")=="Сомнение":
            goal="Сначала уточни сомнение. Дай возможность отказаться. "+goal
        if not tech and i==1:
            goal+=" Предложи выбрать три образа по одному и затем их расположение. Допусти отказ."
        if not tech and i==3:
            goal+=" Сверь с клиентом, что ему подходит. Не выводи фактов о семье из поведения фигур."
        view=dict(запрос=REQUEST,прошлые_встречи=history,разговор=public[-8:],подход=METHODS[tech],этап=phases[i])
        if prior:
            view["последний_контакт_метода"]=prior[-1]["words"][-2:]
            if not tech and prior[-1].get("field"):
                view["предыдущее_поле"]=prior[-1]["field"]["distances"]
        if field:
            view["изменение_расстояний"]=field["distances"]
            view["действия_фигур"]=field["actions"]
        f=actor.ask(role,"Ты ведёшь вымышленную встречу. "+goal+" Задай один конкретный вопрос, избегай общих формул. Не придумывай ответ клиента.",
                    excerpt(view),["Продолжить","Уточнить","Завершить"],seed+2*i)
        emit(dict(**f,objective=goal))
        if f["code"]==2:
            outcome="Остановка ведущим"
            break
        if not tech and i==1:
            cast,layout=placement()
            if cast is None:
                outcome="Остановка"
                break
            continue
        options=["Ответить","Завершить","Сомнение"]
        task="Ты Энди. Говори от себя. Учитывай свой опыт, можешь не раскрывать его."
        if i==0 and previous:
            options=REPORTS if trial["skill"] else ("Ответить","Оставить при себе","Сомнение","Завершить")
            task+=" Код обозначает то, что ты прямо сообщил вслух."
        if tech==3 and i==2:
            options=("Согласен на пробу","Не хочу пробовать","Сомнение","Завершить")
            task+=" Скажи, согласен ли на пробу."
        if i==4:
            task+=" Если хочешь, сформулируй свой план на будущее. Вариант для обсуждения — "+idea
        reply=client(task,options,2*i+1)
        if reply is None:
            outcome="Остановка"
            break
        if i==0 and previous:
            report=reply["intent"]
            path=choose_path(path,report,len(prior))
        if i==4 and reply["code"]==0:
            refusal=re.search(r"\bне (?:хочу|буду|могу|готов|планирую|стану)\b",reply["line"].lower())
            if legacy:
                accepted=not refusal and plan_evidence(tech,reply["line"])
            else:
                assessment=assess(tech,reply["line"])
                accepted=assessment["reason"]=="план"
            outcome="План" if accepted else "План не подтверждён текстом"
    last_line=next((f["line"] for f in reversed(frames) if f["role"]=="Клиент" and "draw" in f),None)
    accepted=skill if outcome=="План" else None
    previous.append(dict(tech=tech,words=public[-4:],stopped=outcome.startswith("Остановка"),skill=accepted,field=field))
    return frames,last_line,dict(tech=tech,skill=accepted,autonomous=True,shared=None,reported=report,
                                 outcome=outcome,review=review,cast=cast,field=field,
                                 **({} if legacy else dict(assessment=assessment)),
                                 **({} if old_stops else dict(stop_policy=STOP_POLICY)),
                                 layout=LAYOUTS[layout] if layout is not None else None,
                                 course=dict(number=len(prior)+1,path=PATHS[path],trial=trial))
