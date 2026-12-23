"""Longitudinal P-01 simulation. All transitions below are explicit modelling assumptions."""
from .actors import VERSION
from .life import calendar, SCENES, PEOPLE, ANCHORS, reconstruct, contact
from .model import clip
from .course import session, REQUEST, METHODS

ACTIONS=("Уточнить","Настаивать","Взять паузу","Уйти","Признать ошибку","Предложить решение",
         "Обозначить границу","Поддержать","Отказаться","Другое")
REACTIONS=("Сотрудничать","Возразить","Отложить","Прервать разговор","Предложить альтернативу",
           "Принять границу","Выразить обиду","Иное")
FACETS={
    "safety":("Чтобы быть в безопасности, нужно всё контролировать",["D02","D07"]),
    "rejection":("Отказ означает, что меня отвергают",["D05","D06"]),
    "repair":("После ошибки можно восстановить контакт",["D03","D07"]),
}
SOCIAL={
    "Отец":"Плохо переношу упрёки. Говорю коротко и могу менять тему.",
    "Мать":"Беспокоюсь и предлагаю помощь. Стараюсь сохранить своё время.",
    "Коллега":"Отвечаю за свою часть работы. Ценю взаимность.",
    "Сотрудник":"Отвечаю за расписание и договорённости. Ограничен правилами.",
    "Наставник":"Предпочитаю обсуждать разногласия прямо, готов выслушать.",
}
EXTRA={
    "Отец":[("предлагает провести выходной вдвоём.","D06"),("просит помочь с ремонтом.","D02"),
            ("признаёт, что перепутал время встречи.","D06"),("спрашивает о планах на год.","D07"),
            ("говорит, что ему неприятна резкость Энди.","D03")],
    "Мать":[("хочет познакомиться с друзьями Энди.","D02"),("отменяет поездку из-за усталости.","D06"),
            ("благодарит Энди за внимание.","D02"),("просит вернуть одолженную вещь.","D03"),
            ("говорит, что сама справится со своими делами.","D07")],
    "Наставник":[("предлагает Энди самому назначить следующую встречу.","D07"),("признаёт неточность в своих словах.","D05"),
                 ("просит привести пример собственной ошибки.","D03"),("отмечает старания Энди.","D07"),
                 ("спрашивает, почему Энди перестал отвечать.","D03")],
    "Коллега":[("предлагает совместный проект.","D07"),("публично хвалит вклад Энди.","D03"),
               ("занимает место, которое выбрал Энди.","D05"),("приглашает на общий ужин.","D02"),
               ("рассказывает об ошибке в своей части работы.","D03")],
    "Сотрудник":[("возвращает документы на доработку.","D05"),("просит подождать в очереди.","D06"),
                 ("предлагает выбрать другое время.","D07"),("признаёт потерю заявки.","D05"),
                 ("помогает разобраться с непонятным правилом.","D07")],
}
EVENTS=[(row[0],row[1],row[-1]) for row in SCENES]+[
    (name+" "+text,name,anchor) for name,rows in EXTRA.items() for text,anchor in rows]
TRUST=(3,-9,0,-4,4,3,1,3,-1,0)
IMPACT=(-5,5,1,9,-2,-3,6,0)

# Each row describes a possible conflict for one topic, not a diagnosis.
# Indices refer to needs, values and defences in the simulated profile.
TOPICS={
    "D02":(0,0,0,"решить самому","остаться близким"),
    "D03":(1,1,1,"получить признание","самому отвечать за свою часть"),
    "D05":(1,0,2,"добиться ясности","сохранить контакт"),
    "D06":(2,1,0,"убедиться, что близкие рядом","не зависеть от их доступности"),
    "D07":(0,2,2,"самому выбирать условия","сохранить опору для семьи"),
}
MEANING=("Я счёл, что контакт возможен.", "Мне осталось неясно, чего ждать.",
         "Мне показалось, что контакт под угрозой.")


def imprint(tension, reaction, feeling):
    """Signed subjective impression. The observed exchange remains unchanged."""
    bias=2 if feeling in ("стыд","тревога","раздражение","вина","недоверие") else (
        -2 if feeling in ("облегчение","теплота","интерес") else 0)
    pressure=max(-9,min(9,round(IMPACT[reaction]+(tension-50)/16+bias)))
    return dict(pressure=pressure, interpretation=MEANING[0 if pressure<=-2 else 2 if pressure>=2 else 1])


def strength(e, date):
    age=date-e["date"]
    if age<=0:
        return 0
    charge=abs(e["inner"]["imprint"]["pressure"])
    return 2**(-age/(21+4*charge))


def recall(events, who, card, date):
    """Reappraisal uses only later, still accessible encounters before today."""
    ranked=[]
    for i,e in enumerate(events):
        if e["who"]!=who and e["anchor"]!=card:
            continue
        weight=strength(e,date)
        if weight<.2:
            continue
        charge=abs(e["inner"]["imprint"]["pressure"])
        score=(35*(e["who"]==who)+24*(card==e["anchor"])+4*charge)*weight
        ranked.append((score,i,weight))
    result=[]
    for score,i,weight in sorted(ranked,reverse=True)[:3]:
        e=events[i]
        imprint_then=e["inner"]["imprint"]
        pressure=imprint_then["pressure"]
        revision=evidence=None
        for j in range(len(events)-1,i,-1):
            later=events[j]
            if later["who"]!=e["who"] or later["date"]<=e["date"] or strength(later,date)<.2:
                continue
            second=later["inner"]["imprint"]["pressure"]
            if abs(pressure)>=2 and abs(second)>=2 and pressure*second<0:
                revision=("Позже я почувствовал больше близости. Возможно, я поторопился с выводом."
                          if pressure>0 else "Позже разговор дался мне труднее. Возможно, я был слишком уверен.")
                evidence=j
                pressure=(pressure+second)/2
            break
        result.append(dict(day=i,age=date-e["date"],event=e["event"],action=e["action"],
            response=e["answer"],mood=e["emotion"],interpretation=imprint_then["interpretation"],
            revision=revision,evidence=evidence,pressure=round(weight*pressure,2),strength=round(weight,3),
            match=e["who"]==who,topic=e["anchor"]==card,score=round(score,2)))
    return result


def appraisal(profile, state, item, anchor, memories):
    """Mood, competing motives and defensive impulse enter the role prompt before any choice."""
    need,value,defense,want,other=TOPICS[anchor]
    effect=round(sum(m["pressure"] for m in memories)/len(memories)) if memories else 0
    tension=clip(.43*state["stress"]+.18*state["safety"]+.12*state["rejection"]+
                 item["load"]*.68+item["noise"]-.15*state["regulate"]+effect)
    threat=clip(.5*tension+.3*state["distrust"]+.2*state["rejection"])
    initiative=clip(.45*state["repair"]+.3*state["autonomy"]+.25*(100-state["distrust"]))
    perception=("Боюсь, что меня отвергнут." if threat>initiative+7 else
                "Думаю, что мы сможем договориться." if threat<initiative-7 else
                "Пока не понимаю, можно ли положиться на собеседника.")
    conflict="Хочу "+want+" и одновременно "+other+"."
    feeling=("тревога и злость" if tension>=65 else "интерес и сомнение" if tension>=32
             else "облегчение и настороженность")
    protection=profile["defenses"][defense] if threat>=initiative else "явного импульса нет"
    return dict(tension=tension,perception=perception,conflict=conflict,feeling=feeling,
                need=profile["needs"][need],value=profile["values"][value],defense=protection,
                threat=threat,initiative=initiative,recall_delta=effect)


def adjust(state, action, reaction, immediate, stress, repeated):
    # Short term and slowly changing variables have different time scales.
    strain=IMPACT[reaction]
    short={"stress":stress,"distrust":state["distrust"]*.96+2+strain,
           "autonomy":state["autonomy"]*.95+2.5+(3 if action in (5,6,8) else -2 if action in (1,3) else 0)}
    for k,codes in (("pause",(2,)),("check",(0,)),("insight",(4,)),("regulate",(2,6)),
                    ("empathy",(7,)),("accountability",(4,)),("negotiation",(5,6))):
        short[k]=state[k]*.96+(5 if action in codes else 0)
    short.update(safety=state["safety"]*.98+1+(immediate-50)/16,
                 rejection=state["rejection"]*.97+1.5+strain*.45,
                 repair=state["repair"]*.98+1+(-strain*.6 if repeated else 0))
    return {k:clip(v) for k,v in short.items()}


def matched_lives(actor, seed, count, variant=0, combination=(1,2,5), enable_transfer=True,
                  baseline=0,followup=0,cadence=1,events=EVENTS,adaptive=False,probe=False,enable_recall=True,*,legacy=False):
    if not (1<=count<=100 and 0<=baseline and 0<=followup and baseline+followup<count and 1<=cadence<=20):
        raise ValueError("Проверьте календарь")
    if not combination or any(type(c)!=int or not 0<=c<6 for c in combination) or variant not in (-1,0,1):
        raise ValueError("Проверьте реконструкцию и методы")
    profile=dict(**reconstruct(variant),beliefs=FACETS,values=["близость","самостоятельность","безопасность семьи"],
                 defenses=["уход","отрицание","давление"],contacts=SOCIAL)
    start=dict(stress=48+variant*12,pause=12,check=10,regulate=10,insight=8,
               distrust=profile["distrust"],autonomy=profile["autonomy"],empathy=22,
               accountability=20,negotiation=20,safety=56+variant*10,rejection=54+variant*13,repair=48-variant*12)
    dates=calendar(seed,count,events)
    branches=[]
    for index,name in enumerate(METHODS):
        if probe and index!=7:
            continue
        state=start.copy()
        people={p:contact(p) for p in PEOPLE}
        episodes,meetings,plans=[],[],[]
        prev_visit=None
        reflections=[]
        for d,item in enumerate(dates):
            date=item["date"]
            prng=seed*1009%1000000000+d*127
            phase="до" if d<baseline else "после" if d>=count-followup else "курс"
            actor.emit(dict(method=index,branch=name,day=d,count=count,date=date,phase=phase))
            frames,experience=[],None
            s=dict(tech=7,skill=None,shared=False,outcome="Без встречи",reported=None)
            if index!=7 and phase=="курс" and (d-baseline)%cadence==0:
                tech=combination[len(meetings)%len(combination)] if index==6 else index
                if index==6 and adaptive and len(combination)==2:
                    tech=combination[int(state["stress"]>=50)]
                recent=[(e["event"],e["line"],e["answer"],e["emotion"]) for e in episodes[-3:]]
                trials=[] if prev_visit is None else [
                    dict(day=j, **{k:episodes[j][k] for k in ("event","action","line","answer","emotion")})
                    for j in range(max(prev_visit,d-8),d)]
                personal=dict(недавний_опыт=recent, состояние=state, потребности=profile["needs"],
                              ценности=profile["values"],опасения=[v[0] for k,v in FACETS.items() if state[k]>=55],
                              фон="Энди, 25 лет. Злюсь при задержках, опасаюсь потерять контроль.", проба=trials)
                frames,experience,s=session(actor,tech,prng,personal,meetings,**({"legacy":True} if legacy else {}))
                if s["skill"]:
                    plans.append(dict(day=d,date=date,skill=s["skill"],line=experience))
            s.update(visit=len(meetings) if frames else None,previous_visit=prev_visit)
            if frames:
                prev_visit=d
                spoken=[f["line"] for f in frames if f["role"]=="Клиент" and f.get("draw")]
                if spoken and enable_transfer:
                    reflections.append(dict(day=d,date=date,words=spoken[-1],feeling=frames[-1]["feeling"]))
            event,who,anchor=events[item["index"]]
            other=people[who]
            memories=recall(episodes,who,anchor,date) if enable_recall else []
            prev=next((m["day"] for m in memories if m["match"]),None)
            inner=appraisal(profile,state,item,anchor,memories)
            tension,perception=inner["tension"],inner["perception"]
            conflict,before_feeling=inner["conflict"],inner["feeling"]
            active=[p for p in plans if date-p["date"]<=42][-3:] if enable_transfer else []
            if s["outcome"].startswith("Остановка"):
                active=[]
            remembered=active[-1] if active else None
            memory=episodes[prev]["answer"] if prev is not None else ANCHORS[anchor]
            own=dict(ситуация=event, собеседник=who, восприятие=perception, воспоминание=memory,
                     чувства=before_feeling, конфликт=conflict, напряжение=tension, состояние=state,
                     воспоминания=[dict(тогда=m["event"],ответ=m["response"],впечатление=m["interpretation"],
                                        сейчас=m["revision"]) for m in memories],
                     защитный_импульс=inner["defense"],важно_сейчас=inner["need"],ценю=inner["value"],
                     варианты_действий_из_опыта=[p["line"] for p in active],
                     ожидания=profile["label"], потребности=profile["needs"],ценности=profile["values"],
                     убеждения={v[0]:state[k] for k,v in FACETS.items()})
            echoes=[m for m in reflections if date-m["date"]<=28][-2:]
            if echoes:
                own["что_я_сказал_на_встрече"]=echoes
            client=actor.ask("Клиент","Ты Энди, 25 лет, вне кабинета. Ответь прямо собеседнику в этой ситуации. "
                "Выбери свои слова, можешь поступить неожиданно. Числа отражают силу переживания от 0 до 100.",own,ACTIONS,prng+61)
            a=client["code"]
            if probe:
                return client
            public=dict(ситуация=event, услышано=client["line"], цель=other["goal"], стиль=SOCIAL[who],
                        доверие=other["trust"],настроение=other["emotion"], разговоры=other["history"][-4:])
            reply=actor.ask(who,"Ты собеседник Энди. Ответь ему от своего лица с учётом собственных интересов.",public,REACTIONS,prng+62)
            exchange=[client,reply]
            if reply["code"] in (1,4,6) and a!=3:
                follow=dict(own,моя_реплика=client["line"],услышано=reply["line"])
                second=actor.ask("Клиент","Ты Энди. Собеседник ответил. Продолжи диалог, можешь пересмотреть своё решение.",follow,ACTIONS,prng+63)
                closing=dict(public,мой_ответ=reply["line"],продолжение=second["line"])
                reply=actor.ask(who,"Скажи, чем для тебя заканчивается этот разговор.",closing,REACTIONS,prng+64)
                exchange.extend([second,reply])
            b=reply["code"]
            trust=other["trust"]
            last_action=exchange[-2]["code"]
            other["trust"]=clip(trust+(TRUST[a]+TRUST[last_action])/2-(2 if b in (3,6) else 0))
            counterpart=dict(goal=other["goal"],before=other["emotion"],after=reply["feeling"],heard=client["line"],
                             encounters=1+sum(e["who"]==who for e in episodes),response_code=b)
            other["emotion"]=reply["feeling"]
            other["history"].extend((x["line"],y["line"]) for x,y in zip(exchange[::2],exchange[1::2]))
            immediate=clip(.52*tension+.48*state["stress"]+IMPACT[b])
            background=clip(start["stress"]+item["background"])
            stress=clip(background+(immediate-background)*(.82**item["gap"]))
            after=adjust(state,last_action,b,immediate,stress,counterpart["encounters"]>1)
            inner.update(imprint=imprint(tension,b,exchange[-2]["feeling"]),recall_enabled=enable_recall,
                         final_action=ACTIONS[last_action],response=REACTIONS[b])
            cue=remembered["skill"] if remembered else None
            s.update(cue=cue,remembered=remembered,aligned=(a==0 if cue=="check" else a==2 if cue=="pause" else None))
            episodes.append(dict(date=date,phase=phase,event=event,who=who,anchor=anchor,exposure=item["index"],
                inner=inner,perception=perception,memory=memory,emotion=client["feeling"],initial_feeling=before_feeling,
                tension=tension,conflict=conflict,before=state,after=after,experience=experience,frames=frames,
                session=s,prior=prev,card=anchor if prev is None else None,load=item["load"],memories=memories,
                reflections=echoes,plans=active,action=ACTIONS[a],line=client["line"],answer=reply["line"],trust=[trust,other["trust"]],
                counterpart=counterpart,voice=client["voice"],response_voice=reply["voice"],exchange=exchange,
                interval=dict(days=item["gap"],immediate=immediate,baseline=background,background=item["background"])))
            state=after
        branches.append(dict(name=name,episodes=episodes))
    return dict(seed=seed,count=count,variant=variant,version=7 if legacy else VERSION,model=actor.model,model_digest=actor.digest,
                autonomous=True,profile=profile,combination=list(combination),request=REQUEST,branches=branches,
                transfer=enable_transfer,adaptive=adaptive,plan=dict(baseline=baseline,followup=followup,cadence=cadence))
