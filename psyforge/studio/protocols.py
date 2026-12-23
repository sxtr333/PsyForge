"""Teaching models of selected processes, not clinical treatment protocols."""
import re

from .protocols_base import utterance
from .space import waves

from psyforge.pf6.field import REQUEST, simulate

METHODS = ["Расстановка", "Психодинамическая", "КПТ", "Гештальт", "Схема-терапия",
           "ДПТ", "Комбинация", "Без терапии"]


def guide(focus, stages, limit, *links):
    return dict(focus=focus, stages=stages.split(" / "), limit=limit, links=links)


GUIDES = [
    guide("Как меняется переживание клиента при изменении расположения фигур?",
          "Запрос / Роли и позиции / Наблюдение / Обратная связь / Сверка",
          "Выбраны три образа из проекта. Это адаптация группового формата. В диалоге агентов заместители выбирают движения. В других режимах ими управляют правила дистанции. Реплики фигур не устанавливают факты о семье. Качество доказательств ограничено.",
          ("Протокол исследования NCT05051462, с. 2–3","https://cdn.clinicaltrials.gov/large-docs/62/NCT05051462/Prot_SAP_ICF_000.pdf"),
          ("Систематический обзор, 2021","https://pubmed.ncbi.nlm.nih.gov/33528854/")),
    guide("Какое ожидание от других может повторяться в отношениях с терапевтом?",
          "Аффект / Защита / Отношения здесь / Гипотеза / Отклик",
          "Выбран один повторяющийся конфликт. Интерпретация остаётся предположением. Длительная проработка и контрперенос не моделируются.",
          ("J. Shedler, особенности психодинамической работы","https://www.iaap.org/wp-content/uploads/2017/05/Shedler-2010-Efficacy-of-Psychodynamic-Psychotherapy.pdf")),
    guide("Какие наблюдения поддерживают автоматическую мысль и что могло бы её опровергнуть?",
          "Обзор и цель / Автоматическая мысль / Проверка / Альтернатива / План и отклик",
          "Одна запись мысли и проверяемый план. Нет полной индивидуальной концептуализации и протокола для конкретного расстройства.",
          ("Beck Institute, CBT Session Checklist","https://beckinstitute.org/wp-content/uploads/2022/09/Beck-Institute-CTRS-R-Scoring-Rubric-and-CBT-Checklist.pdf#page=13")),
    guide("Что клиент замечает в контакте с собеседником прямо сейчас?",
          "Контакт / Ощущение / Приглашение / Эксперимент / Осознавание",
          "Телесные ощущения синтетические. Один диалогический эксперимент не охватывает гештальт-терапию.",
          ("G. Yontef, Gestalt Therapy: An Introduction","https://gestalt.org/yontef.htm")),
    guide("Какая потребность скрывается за защитной реакцией и как может ответить взрослая часть?",
          "Триггер / Режим / Потребность / Диалог частей / Новый ответ",
          "Смоделирован короткий диалог режимов. Нет полной оценки схем, ограниченного замещающего родительства и переработки образов.",
          ("Международное общество схема-терапии, техники","https://schematherapysociety.org/Techniques")),
    guide("В каком звене цепочки поведения было возможно другое действие?",
          "Выбор цели / Уязвимость / Цепочка / Анализ решений / Репетиция",
          "Взята одна цель качества жизни. Стандартная ДПТ также включает обучение навыкам, телефонный коучинг и консультационную команду. Полная иерархия целей не реализована.",
          ("Behavioral Tech Institute, компоненты ДПТ","https://behavioraltech.org/dialectical-behavior-therapy-dbt/"),
          ("Behavioral Tech Institute, анализ цепочек","https://behavioraltech.org/event/10-10-2022-strengthening-your-practice-of-dbt/")),
    guide("Как меняется поведение при последовательной смене упражнений?",
          "Выбор упражнения / Встреча / Проверка в жизни",
          "Экспериментальное чередование отдельных техник. Порядок задаётся в модели. Валидированного интегративного протокола здесь нет.",
          ("Integrative Psychotherapy Works, обзор подходов","https://pmc.ncbi.nlm.nih.gov/articles/PMC4707273/")),
    guide("Как меняется поведение при тех же внешних событиях без встречи?",
          "Исходное состояние / Событие / Реакция / Последствия",
          "Ветка сохраняет память и отношения. Она не контролирует внимание специалиста и ожидания от терапии.")
]

# Candidate intentions available to the client after the dialogue.
INTENTIONS = [
    ("pause", "Если захочу надавить, попробую остановиться."),
    ("expectation", "Попробую заметить, жду ли я заранее, что меня подведут."),
    ("check", "Спрошу о фактах и проверю, верна ли моя догадка."),
    ("body", "Попробую заметить, как напрягаются плечи, и сделать паузу."),
    ("insight", "Попробую различить желание защититься и то, что мне нужно."),
    ("regulate", "Когда захочется ответить сразу, выдержу паузу и назову свою просьбу."),
]


def dialogue(tech, client, prior, last, rng, model, seed, choose):
    """Dialogue has a public transcript. No access to today's future probe."""
    phases = GUIDES[tech]["stages"]
    facilitator = "Ведущая" if tech == 0 else "Терапевт"
    frames = []

    def say(index, line, speaker=None, **extra):
        frames.append(dict(role=speaker or facilitator, line=line, phase=phases[index], **extra))

    def self_report(index, line):
        say(index, line, "Клиент")

    # A previous encounter becomes public only if the client reports it.
    share = prior is not None and rng.random() > client["stress"]/145
    event = prior["event"] if share else "Встреча началась позже, чем я ожидал."
    feeling = prior["emotion"] if share else "гнев"
    thought = prior["perception"] if share else "Со мной не считаются."
    report = f"{event} Я чувствую {feeling}."
    if prior and not share:
        report = "Про прошлый разговор не хочу говорить. Вспоминаю другую ситуацию. " + report
    if tech == 0:
        field = simulate(spread=(client["stress"]-50)/120+rng.uniform(-.12,.12))
        field[0].update(role="Клиент", line=REQUEST, phase=phases[0])
        frames.append(field[0])
        say(1, "Какие образы вы хотите поставить и как они расположены?")
        self_report(1, "Запрос слева. Справа моё видение и выздоровление. Хочу посмотреть со стороны.")
        say(2, "Заместители, что меняется в ощущениях, когда вы смотрите друг на друга?")
        for frame in field[1:]:
            frames.append(dict(frame, phase=phases[2]))
        stop = next((f for f in reversed(field) if f.get("action") == "observe"), None)
        say(3, f"«{stop['role']}» говорит «{stop['feel']}». Вам это знакомо?" if stop
            else "Что из увиденного вам знакомо?")
        self_report(3, report)
        question = "Что из увиденного вам подходит, а что кажется чужим?"
    else:
        say(0, ["", "Что труднее всего было пережить?",
                "Как ваше настроение? Какую ситуацию разберём и что удалось проверить?",
                "Что вы замечаете между нами, пока вспоминаете разговор?",
                "Когда в последний раз вам понадобилось защищаться?",
                "Какой трудный разговор возьмём для разбора по шагам?"][tech])
        self_report(0, report)
        if share:
            self_report(0, f"Я сказал «{prior['line']}» В ответ услышал «{prior['answer']}»")
        if tech == 1:
            say(1, "Что происходит с вами, когда мы остаёмся с этим чувством?")
            self_report(1, "Мне легче объяснить, кто неправ, чем говорить, что мне больно.")
            say(2, "А какого ответа вы ждёте от меня сейчас?")
            self_report(2, "Думаю, вы тоже станете оправдываться.")
            say(3, "Может быть, в разговоре со мной тоже появляется ожидание, что вас подведут.")
            question = "Как вы воспринимаете эту догадку?"
        elif tech == 2:
            if share and prior["session"]["skill"]:
                trial = prior["session"]["aligned"]
                self_report(0, "Я попробовал то, что планировал." if trial else
                            "Перенос прошлого плана в разговор мне пока неясен.")
            say(1, "Какая мысль мелькнула тогда?")
            self_report(1, thought)
            say(2, "Что вы наблюдали и чего пока не знаете?")
            self_report(2, event+" Почему так вышло, точно не знаю.")
            say(3, "Какое ещё объяснение можно было бы проверить?")
            self_report(3, "Может быть, у человека были свои причины.")
            question = "Как проверите догадку в следующий раз? Насколько вам подходит такой план?"
        elif tech == 3:
            say(1, "Пока говорите об этом, что происходит в теле?")
            self_report(1, "Поднимаю плечи. Даже голос становится тише.")
            say(2, "Если вам подходит, попробуйте сказать мне прямо, чего хотите.")
            if rng.random() < client["stress"]/150:
                self_report(3, "Сейчас не хочу пробовать.")
                say(3, "Остановимся. Каково вам было сказать мне «нет»?")
            else:
                self_report(3, "Я хочу, чтобы вы меня дослушали.")
                say(3, "Я слушаю. Что сейчас изменилось в контакте со мной?")
            question = "Что из этого вы заметили для себя?"
        elif tech == 4:
            say(1, "Если дать слово той части, которая защищается, что она скажет?")
            self_report(1, "Если я уступлю, меня опять не услышат.")
            say(2, "Защита понятна. А в чём нуждается уязвимая часть?")
            self_report(2, "Хочу, чтобы ко мне отнеслись серьёзно.")
            say(3, "Как могла бы ответить взрослая часть, учитывая и другого человека?")
            self_report(3, "Мне важно быть услышанным. Другой тоже может сказать «нет».")
            question = "Какой ответ вы хотели бы попробовать вне встречи?"
        else:
            say(1, "Что до разговора сделало вас уязвимее?")
            self_report(1, "Я уже был напряжён." if client["stress"] > 45 else "Я не ожидал трудностей.")
            say(2, "Что мелькнуло между событием и вашей реакцией?")
            self_report(2, thought+" Потом я почувствовал "+feeling+".")
            say(3, "Понятно, почему это задело. На каком шаге можно попробовать навык?")
            self_report(3, "Когда появляется первый порыв ответить.")
            question = "Давайте отрепетируем паузу. Как это будет звучать?"
    question_source = reply_source = "Сценарий"
    if model:
        choices = [question, "Что из нашей работы вызывает сомнение?",
                   "Как это соотносится с тем, чего вы хотели от встречи?"]
        visible = dict(role=facilitator, method=METHODS[tech], request=REQUEST, last=last,
                       heard=[(f["role"], f["line"]) for f in frames])
        _, question, question_source = utterance(choose(model, visible, seed, choices), choices)
    if last:
        question = f"В прошлый раз вы сказали «{last}» " + question
    say(4, question, voice=question_source)
    skill, idea = INTENTIONS[tech]
    replies = [idea, "Сейчас я хочу остановиться.", "Пока не знаю, пригодится ли мне это."]
    if model:
        own = dict(role="Клиент", state=client.copy(), request=REQUEST, last=last,
                   heard=[(f["role"], f["line"]) for f in frames])
        outcome, reply, reply_source = utterance(choose(model, own, seed, replies), replies)
    else:
        outcome = rng.choices([0,1,2], weights=[100-client["stress"],client["stress"]*.6,20])[0]
        reply = replies[outcome]
    say(4, reply, "Клиент", voice=reply_source)
    for i, f in enumerate(frames):
        f.update(id=i+1, start_ms=i*5000, end_ms=(i+1)*5000)
    accepted = outcome==0 and (not model or plan_evidence(tech,reply))
    status = "План не подтверждён текстом" if outcome==0 and not accepted else ["План","Остановка","Сомнение"][outcome]
    return frames, reply, dict(tech=tech, shared=share, skill=skill if accepted else None, outcome=status)

# These are tasks for the role, not lines for it to copy.
TASKS = [
    ["Уточни запрос, не угадывая ответ.", "Предложи выбрать позиции трёх образов.",
     "Спроси о наблюдаемом без толкования реплик заместителей.",
     "Спроси, что из сказанного заместителями подходит клиенту.", "Сверь впечатления и границы интерпретации."],
    ["Исследуй чувство в недавней ситуации.", "Заметь возможный уход от чувства без обвинения.",
     "Спроси об ожиданиях от тебя сейчас.", "Предложи осторожную гипотезу о повторяющемся ожидании.",
     "Спроси, насколько гипотеза откликается."],
    ["Согласуй цель и спроси о предыдущей пробе.", "Уточни автоматическую мысль в конкретный момент.",
     "Исследуй основания за и против мысли.", "Предложи сформулировать альтернативное объяснение.",
     "Согласуй проверяемый прогноз и действие, попроси обратную связь."],
    ["Установи контакт с текущим переживанием.", "Предложи заметить телесное ощущение сейчас.",
     "Спроси согласие на пробу прямого обращения.", "При согласии предложи выразить просьбу, иначе исследуй отказ.",
     "Спроси, как изменилось ощущение в контакте."],
    ["Уточни событие, затронувшее клиента.", "Уточни голос защищающейся части.",
     "Признай функцию защиты и спроси о потребности.", "Предложи ответ от взрослой части с учётом границ.",
     "Уточни применимость ответа к повседневности."],
    ["Согласуй цель разбора одного трудного разговора.", "Спроси об уязвимости перед событием.",
     "Уточни последовательность от события через импульс до последствий.", "Признай переживание и найди точку применения навыка.",
     "Предложи репетицию конкретной паузы и просьбы."]
]


def plan_evidence(tech, line):
    """Conservative text marker, not a judgement of clinical progress."""
    cues = ("останов|пауз|подожд", "ожида|подвед|жду", "спрош|провер|уточн",
            "плеч|ощущ|напряж|пауз", "защищ|нуж|потреб", "выдох|пауз|просьб|подожд")
    return bool(re.search(r"\b(я|мне|попробую|буду|смогу|могу|хочу|спрошу|уточню|проверю)\b",line.lower())
                and re.search(cues[tech],line.lower()))


def agent_dialogue(tech, client, prior, last, rng, model, seed, choose, previous_public, observe=None):
    """Run a bounded conversation. Keep unreported history on the client side."""
    phases = GUIDES[tech]["stages"]
    role = "Ведущая" if tech == 0 else "Терапевт"
    frames = []
    private_event = ({key: prior[key] for key in ("event","line","emotion","answer","perception")}
                     if prior else {"event":"Опоздание на встречу вызвало гнев."})
    skill, rehearsal = INTENTIONS[tech]
    if tech == 0:
        field = simulate(spread=(client["stress"]-50)/120+rng.uniform(-.12,.12))
        frames.append(dict(field[0], role="Клиент", line=REQUEST, phase=phases[0]))
        if observe:
            observe(frames[-1])

    def turn(actor, i, intentions, fallback, private):
        public = [(f["role"], f["line"]) for f in frames]
        view = dict(role=actor, request=REQUEST, heard=public, earlier=previous_public, **private)
        result = choose(model, view, seed+2*i+int(actor=="Клиент"), intentions)
        code, line, voice = utterance(result, fallback)
        if voice == "Запасная реплика":
            line = fallback[code]
        frames.append(dict(role=actor, line=line, phase=phases[i], voice=voice, intention=code))
        if observe:
            observe(frames[-1])
        return code

    outcome = "Сомнение"
    for i, task in enumerate(TASKS[tech]):
        if i == 2 and tech == 0:
            public_lines = [(f["role"], f["line"]) for f in frames]
            for f in waves(field[0],model,choose,seed,public_lines):
                frames.append(dict(f,phase=phases[i]))
                if observe:
                    observe(frames[-1])
        prompts = [task, "Уточни последнюю реплику, оставаясь в теме этапа.", "Предложи завершить без давления."]
        question = turn(role, i, prompts,
                        ["Что сейчас для вас самое важное?", "Что вы имеете в виду?", "Можем на этом остановиться."],
                        dict(method=METHODS[tech], phase=phases[i], task=task))
        if question == 2:
            outcome = "Остановка ведущим"
            break
        aim = rehearsal if i == 4 else "Ответь по существу от своего лица с опорой на свой опыт."
        code = turn("Клиент", i, [aim, "Заверши разговор.", "Вырази сомнение или несогласие."],
                    [rehearsal if i == 4 else "Мне трудно доверять, когда о чём-то договариваемся.",
                     "Хочу закончить на сегодня.", "Пока я в этом не уверен."],
                    dict(state=client.copy(), recent=private_event, last=last,
                         background="Энди, 25 лет. Злюсь при опозданиях, боюсь потерять контроль. "
                                    "Мне важно, чтобы рядом со мной семье было безопасно."))
        if code == 1:
            outcome = "Остановка"
            break
        if i == 4 and code == 0:
            outcome = "План" if plan_evidence(tech, frames[-1]["line"]) else "План не подтверждён текстом"
    for i, frame in enumerate(frames):
        frame.update(id=i+1, start_ms=i*5000, end_ms=(i+1)*5000)
    reply = next((f["line"] for f in reversed(frames) if f["role"]=="Клиент"), None)
    return frames, reply, dict(tech=tech, skill=skill if outcome=="План" else None,
                               shared=None, outcome=outcome, autonomous=True)
