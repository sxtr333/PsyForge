# Frozen for deterministic replay of Studio 6 recordings.
"""Client-selected symbolic casts, private simultaneous movement and longitudinal sessions."""
import math
import re
from copy import deepcopy
from .protocols import TASKS, GUIDES, INTENTIONS, METHODS, plan_evidence
from .space import positions
from psyforge.pf6.field import REQUEST

CASTS = [
    ("Изначальный запрос","Видение","Выздоровление"),
    ("Я в детстве","Отец","Мать"),
    ("Страх","Вина","Ответственность"),
    ("Я сегодня","Близость","Граница"),
    ("Гнев","Забота","Выбор"),
]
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
    names=CASTS[cast]
    return {name:dict(x=x,z=z,look=names[(i+1)%3]) for i,(name,(x,z)) in enumerate(zip(names,SLOTS[layout]))}


def movement(actor, scene, seed, public, emit):
    mind={k:dict(feel="пока неизвестно",memory=[]) for k in scene}
    token=dict(x=1.1,z=.48)
    names=list(scene)
    for wave in range(3):
        places=positions(scene)
        proposals={}
        for i,name in enumerate(names):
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
            emit(dict(**f, wave=wave+1, figures=deepcopy(scene), state=deepcopy(mind), markerPos=token,
                      intended=MOVES[code],action="Стоять" if blocked else MOVES[code],
                      fromPos=old,marker="Ощущение, названное агентом"))
        if all(f["code"]==2 for f in proposals.values()):
            return


def asks_to_stop(line):
    text=line.lower().replace("ё","е")
    return bool(re.search(r"\b(не (?:хочу|готов|могу|буду) (?:сейчас )?продолжа\w*|"
                          r"(?:хочу|прошу|давайте|лучше) (?:на этом |сейчас )?(?:законч\w*|останов\w*|прер\w*|отлож\w*|сдела\w* перерыв)|"
                          r"(?:до следующей встречи|в следующий раз|мне нужен перерыв|мне нужна пауза)|"
                          r"(?:хочу|давайте) (?:сдела\w* )?паузу|стоп)\b",text))


def session(actor, tech, seed, personal, previous):
    phases=GUIDES[tech]["stages"]
    role="Ведущая" if tech==0 else "Терапевт"
    frames,public=[],[]
    state={}
    cast=layout=None
    outcome="Сомнение"
    skill,idea=INTENTIONS[tech]
    # Only public words from earlier visits go to the facilitator.
    history=[dict(подход=METHODS[p["tech"]], слова=p["words"]) for p in previous[-2:]]
    last=next((p for p in reversed(previous) if p["tech"]==tech),None)
    review=FOLLOW_UP[tech] if last else "Согласуй цель встречи, уточни готовность."
    if previous and previous[-1]["stopped"]:
        review="Сначала уточни, хочет ли клиент продолжить после прерывания. Допусти отказ."
    def emit(f):
        public.append((f["role"],f["line"]))
        if "feeling" in f:
            state[f["role"]]=f["feeling"]
        frames.append(dict(**f,id=len(frames)+1,phase=phases[i],start_ms=len(frames)*5000,
                           end_ms=(len(frames)+1)*5000,emotions=state.copy()))
    i=0
    if not tech:
        emit(dict(role="Клиент",line=REQUEST,voice="Сценарий"))
    for i,goal in enumerate(TASKS[tech]):
        if not tech and i==2:
            movement(actor,stage(cast,layout),seed,public,emit)
        if i==0:
            goal=review+" "+goal
        elif public[-1][0]=="Клиент" and frames[-1].get("intent")=="Сомнение":
            goal="Клиент выразил сомнение. Уточни его и дай возможность отказаться. "+goal
        if not tech and i==1:
            goal="Спроси, какие три образа клиент хочет увидеть и как расположить их."
        common=dict(запрос=REQUEST, прошлые_встречи=history, разговор=public[-8:])
        view=dict(**common, подход=METHODS[tech], этап=phases[i])
        if last:
            view["последний_контакт_метода"]=last["words"][-2:]
        f=actor.ask(role,"Ты ведёшь вымышленную встречу. "+goal+" Задай один конкретный вопрос, избегай общих формул. Не придумывай ответ клиента.",
                    view,["Продолжить","Уточнить","Завершить"],seed+2*i)
        emit(f)
        if f["code"]==2:
            outcome="Остановка ведущим"
            break
        options=["Ответить","Завершить","Сомнение"]
        task="Ты Энди. Говори от себя. Учитывай свой опыт, можешь не раскрывать его."
        if i==4:
            task+=" Если хочешь, сформулируй свой план на будущее. Вариант для обсуждения — "+idea
        if tech==0 and i==1:
            task+=" Выбери один комплект образов и назови его. Можно отказаться."
            options=[" / ".join(c) for c in CASTS]+["Завершить"]
        own=dict(**personal, разговор=public[-8:],прошлые_встречи=history)
        reply=actor.ask("Клиент",task,own,options,seed+2*i+1)
        emit(reply)
        if reply["intent"]=="Завершить" or asks_to_stop(reply["line"]):
            frames[-1]["stop_reason"]="код" if reply["intent"]=="Завершить" else "слова клиента"
            outcome="Остановка"
            break
        if not tech and i==1:
            cast=reply["code"]
            pos=actor.ask("Клиент","Ты Энди. Скажи, какой из вариантов расположения ты выбираешь и кто к кому ближе.",dict(образы=CASTS[cast],слова=reply["line"]),LAYOUTS,seed+11)
            layout=pos["code"]
            emit(dict(**pos,figures=stage(cast,layout),state={},markerPos=dict(x=1.1,z=.48)))
            if asks_to_stop(pos["line"]):
                frames[-1]["stop_reason"]="слова клиента"
                outcome="Остановка"
                break
        if i==4 and reply["code"]==0:
            outcome="План" if plan_evidence(tech,reply["line"]) else "План не подтверждён текстом"
    last_line=next((f["line"] for f in reversed(frames) if f["role"]=="Клиент" and "draw" in f),None)
    previous.append(dict(tech=tech,words=public[-4:],stopped=outcome.startswith("Остановка")))
    return frames,last_line,dict(tech=tech,skill=skill if outcome=="План" else None,
                                 autonomous=True,shared=None,reported=None,outcome=outcome,
                                 review=review,cast=CASTS[cast] if cast is not None else None,
                                 layout=LAYOUTS[layout] if layout is not None else None)
