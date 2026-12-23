"""Private representative turns. Each wave is proposed from a common snapshot."""
import math
from copy import deepcopy
from .protocols_base import utterance

ROLES=("Изначальный запрос","Видение","Выздоровление")
ACTIONS=("Подойти","Отойти","Остановиться","Повернуться")
LINES=("Хочу подойти немного ближе.","Мне нужно больше места.","Пока останусь здесь.","Попробую посмотреть в другую сторону.")
EMOTIONS=("интерес","тревога","настороженность","сомнение")


def positions(scene):
    return {name:{k:body[k] for k in ("x","z")} for name,body in scene.items()}


def waves(opening, model, choose, seed, public):
    scene=deepcopy(opening["figures"])
    mental=deepcopy(opening["state"])
    for wave in range(3):
        visible=positions(scene)
        proposals={}
        for i,name in enumerate(ROLES):
            target=scene[name]["look"]
            private=dict(role=name, places=visible, gaze=target, own=mental[name],
                         task="Ты заместитель образа. Скажи только о своём ощущении и движении. "
                              "Не делай выводов о семье. Двигайся относительно того, на кого смотришь.",
                         spoken=public[-5:])
            choice,line,voice=utterance(choose(model,private,seed+20+wave*3+i,LINES),LINES)
            proposals[name]=(choice,line,voice,target)
        for name,(choice,line,voice,target) in proposals.items():
            body=scene[name]
            start=visible[name]
            x,z=start["x"],start["z"]
            nxt=dict(body)
            if choice in (0,1):
                vx,vz=visible[target]["x"]-x,visible[target]["z"]-z
                length=max(.001,math.hypot(vx,vz))
                k=(.38 if choice==0 else -.38)/length
                nxt.update(x=round(x+vx*k,3),z=round(z+vz*k,3))
            if choice==3:
                nxt["look"]=next(n for n in ROLES if n not in (name,target))
            blocked=(not (-.35<=nxt["x"]<=2.9 and -.35<=nxt["z"]<=2.25)
                     or any(math.hypot(nxt["x"]-p["x"],nxt["z"]-p["z"])<.72
                            for other,p in scene.items() if other!=name))
            if not blocked:
                scene[name]=nxt
            history=mental[name]["memory"]
            conflict="Не хватает свободного места" if blocked else (
                "Хочется сменить дистанцию" if history and history[-1]!=EMOTIONS[choice] else None)
            mental[name]=dict(feel=EMOTIONS[choice],memory=history+[EMOTIONS[choice]],conflict=conflict)
            public.append((name,line))
            yield dict(role=name,line=line,voice=voice,wave=wave+1,figures=deepcopy(scene),state=deepcopy(mental),
                       intended=ACTIONS[choice],action="Стоять" if blocked else ACTIONS[choice],
                       marker="Условная эмоция по коду движения")
        if all(v[0]==2 for v in proposals.values()):
            return
