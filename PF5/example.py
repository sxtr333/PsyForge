"""Исполняемый контракт S01. Только авторские строки. Нет HTTP, модели, загрузки P-01 или записи в старый проект."""
import hashlib, json, math, sys
from pathlib import Path
DATA=json.loads((Path(__file__).parent/"data/workshop.json").read_text(encoding="utf-8"))
C=DATA["chapters"][0]
def digest(o):
    return hashlib.sha256(json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def play(method="A",decision="ask",later="contact",role="commitment",pos=(1.5,0),consent=True,accept=True,channel=True,return_ok=True):
    if method not in ("A","B") or decision not in ("ask","hold","pause","finish") or later not in ("contact","wait"):
        raise ValueError("unavailable intent")
    if any(type(v)!=bool for v in (consent,accept,channel,return_ok)): raise ValueError("consent")
    tape=[]
    def add(kind,actor,line,parents=(),**kwargs):
        idx=len(tape)+1
        if any(not (0<n<idx) for n in parents): raise ValueError("causal reference")
        row=dict(id=idx,kind=kind,actor=actor,line=line,source="authored",parents=list(parents),**kwargs)
        tape.append(row)
        return idx
    add("world","system",C["setup"],world_id="W1")
    add("speech","client",C["opening"])
    proposal=add("offer","guide","Можно поставить две фигуры. Ты сам решаешь, брать ли их и как назвать.")
    assigned=False
    if consent:
        if role not in C["roles"] or role=="self": raise ValueError("role")
        choice=add("nominate","client","Пусть будут «Я сейчас» и «"+DATA["roles"][role]+"».",[proposal],roles=["self",role])
        assigned=accept
        if accept:
            x,z=pos
            if not all(type(v) in (float,int) and math.isfinite(v) for v in (x,z)) or abs(x)>3 or abs(z)>2 or math.hypot(x,z)<.85:
                raise ValueError("placement")
            place=add("assign","system","Роли приняты.",[choice],cast={"f1":"self","f2":role},xz={"f1":[0,0],"f2":[x,z]})
            add("observation","f2",f"Расстояние между фигурами — {math.hypot(x,z):.1f} м.",[place],role=role)
        else:
            add("decline","f2","Я пропущу эту роль.",[choice])
    else:
        add("decline","client","Давайте без фигур.",[proposal])
    fork_at=len(tape)
    q=add("question","guide",C[method],condition=method)
    text={"ask":"Скажите, что произошло? Я хочу услышать объяснение.","hold":"Я пока не готов считать, что знаю причину.","pause":"Сделаем паузу. Я сам скажу, когда продолжить.","finish":"На сегодня я закончу."}
    answer=add("decision","client",text[decision],[q],action=decision)
    if decision=="ask":
        add("answer","guide","Я опоздала. Мне стоило предупредить. Точной причины сейчас не назову.",[answer],topic="acknowledged")
    if assigned:
        add("release","system","Роли сняты.",[answer],cast={})
    add("close","system","Пауза." if decision=="pause" else "Встреча окончена.",[answer])
    world=add("world","system",C["outside"],world_id="W2",channel=channel)
    action=add("outside_decision","client","Прошу сообщить, когда ждать уточнения." if later=="contact" else "Я пока подожду.",[world],action=later)
    if later=="contact" and channel: add("receipt","staff","Запрос получен. Время пока не подтверждено.",[action])
    if later=="contact" and not channel: add("undelivered","system","Канал недоступен. Запрос не доставлен.",[action,world])
    resume=return_ok and decision not in ("finish","pause")
    if resume:
        permission=add("consent","client","Можно вернуться к моей фразе с прошлой встречи.",[answer])
        next_event=add("world","system","Следующая встреча.",world_id="W3")
        add("recall","guide",C["recall"],[next_event,answer,permission],quote_ref=answer,quote=tape[answer-1]["line"])
    else:
        add("world","system","Следующая встреча доступна только по новому согласию.",world_id="W3")
    result=dict(schema="pf5.fixture/1",case_id=DATA["case_id"],origin="authored",chapter="S01",method=method,
        prefix_count=fork_at,prefix_sha=digest(tape[:fork_at]),events=tape,
        outcome=dict(question=decision=="ask",receipt=later=="contact" and channel,recall=resume))
    result["sha"]=digest(result)
    return result

def view(run,index):
    # Возвращает только уже произошедшие события. Никакого будущего summary.
    if type(index)!=int or not 1<=index<=len(run["events"]): raise ValueError("index")
    return json.loads(json.dumps(run["events"][:index]))

def survey():
    # 2 x 4 x 2 x 2 x 3 = 96 комбинаций. Это тест пространства состояний.
    rows=[]
    for method in ("A","B"):
        for decision in ("ask","hold","pause","finish"):
            for later in ("wait","contact"):
                for pos in ((1.5,0),(-1.2,1.0)):
                    for consent,accept in ((True,True),(True,False),(False,False)):
                        rows.append(play(method,decision,later,pos=pos,consent=consent,accept=accept))
    return rows
if __name__=="__main__":
    if len(sys.argv)>1:
        dest=Path(sys.argv[1])
        dest.mkdir(exist_ok=False,parents=True)
        for name,run in {"a":play(),"b":play("B","hold","wait"),"a_other":play("A","ask","wait"),"refusal":play(consent=False),"stop":play(decision="finish"),"closed_channel":play(channel=False)}.items():
            (dest/(name+".json")).write_text(json.dumps(run,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("S01 ·",len(survey()),"комбинаций проверочного набора. Живых генераций 0.")

