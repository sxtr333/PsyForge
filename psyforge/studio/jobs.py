"""A durable queue for one local model. An interrupted job resumes from sealed draws."""
import json
from copy import deepcopy
import re
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .actors import DEFAULT, Interview
from . import mind, studies


class Paused(Exception):
    pass


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def persist(path, value):
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes(studies.raw(value))
    tmp.replace(path)


class LiveInterview(Interview):
    """Expose a public snapshot only after an answer has been committed."""
    peer = None
    lead = None

    def ask(self, role, task, view, codes, seed):
        reply = super().ask(role, task, view, codes, seed)
        frame = dict(role=role, line=reply['line'], feeling=reply['feeling'])
        if codes == mind.ACTIONS or codes == mind.REACTIONS:
            if codes == mind.ACTIONS and view.get('собеседник'):
                self.peer = view['собеседник']
            if codes == mind.REACTIONS:
                self.peer = role
            frame.update(stage='life', peer=self.peer)
        elif role.startswith('Участник ') and 'места' in view:
            # All participants in the wave see the same pre-movement positions.
            # Never attach their private views or the alias-to-role mapping.
            frame.update(stage='field',
                         places={n:dict(x=v['x'],z=v['z']) for n,v in view['места'].items()},
                         marker={k:view['метка'][k] for k in ('x','z')})
        else:
            if role != 'Клиент':
                self.lead = role
            frame.update(stage='meeting',peer=self.lead or 'Терапевт')
        self.emit({'live':frame})
        return reply


class Queue:
    def __init__(self, archive, models):
        self.archive=archive
        self.root=archive/"jobs"
        self.models=models
        self.lock=threading.RLock()
        self.thread=None
        self.active=None
        self.stop=threading.Event()
        self.recent=[]
        self.live=None
        self.loaded=studies.sources(True)

    def path(self, key):
        if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{32}',key):
            raise ValueError("Недопустимый номер")
        return self.root/(key+".json")

    def get(self, key):
        with self.lock:
            data=json.loads(self.path(key).read_bytes())
            if data["state"] in ("running","pausing") and key!=self.active:
                data["state"]="paused"
            if key==self.active:
                data["lines"]=self.recent.copy()
                if self.live and not data["series"]:
                    data["live"]=deepcopy(self.live)
            return data

    def listing(self):
        with self.lock:
            result=[]
            for path in self.root.glob("*.json"):
                try:
                    result.append(self.get(path.stem))
                except (KeyError,ValueError,OSError):
                    continue
            return sorted(result,key=lambda r:r["created"],reverse=True)

    def start(self, params, series=False, model=DEFAULT):
        if not isinstance(model,str) or model not in (DEFAULT,"qwen2.5:7b-instruct"):
            raise ValueError("Выберите локальную текстовую модель")
        digest=self.models().get(model)
        if not digest:
            raise ValueError("Указанная модель недоступна в Ollama")
        if series:
            if params.get("endpoint") not in studies.ENDPOINTS or params.get("window") not in ("курс","после"):
                raise ValueError("Проверьте показатель и период")
            if params["window"]=="после" and not params["followup"]:
                raise ValueError("Добавьте период наблюдения")
            if params["order"]=="discover":
                from . import discovery
                discovery.validate(params,digest,self.loaded)
            if not re.fullmatch(r"auto|adaptive|discover|[0-5]{1,6}",params["order"]):
                raise ValueError("Проверьте порядок")
        key=uuid.uuid4().hex
        self.root.mkdir(parents=True,exist_ok=True)
        task=dict(id=key,created=now(),model=model,digest=digest,params=params,series=series,
                  sources=self.loaded,generated=0,reused=0,done=0,total=params["repeats"]*3 if series else 1)
        return self.launch(task)

    def control(self, key, command):
        with self.lock:
            task=self.get(key)
            if command=="pause" and key==self.active:
                self.stop.set()
                task["state"]="pausing"
                task.pop("lines",None)
                task.pop("live",None)
                persist(self.path(key),task)
                return task
            if command=="resume" and task["state"] in ("paused","error"):
                if self.models().get(task["model"])!=task["digest"]:
                    raise ValueError("Для продолжения нужна исходная модель")
                return self.launch(task)
            raise ValueError("Расчёт уже запущен или завершён")

    def launch(self, task):
        with self.lock:
            if self.active:
                raise ValueError("Локальная модель занята. Завершите или приостановите текущий расчёт.")
            if task["sources"]!=self.loaded or self.loaded!=studies.sources(True):
                raise ValueError("Версия движка изменилась. Перезапустите сервер и создайте отдельный расчёт.")
            self.active=task["id"]
            self.stop.clear()
            self.recent=[]
            self.live=None
            task.update(state="running",status="Подготовка",error=None)
            persist(self.path(self.active),task)
            self.thread=threading.Thread(target=self.worker,args=(task,),daemon=True)
            self.thread.start()
            return task.copy()

    def worker(self, task):
        key=task["id"]
        path=self.path(key)
        cache=path.with_suffix(".sqlite")
        start=time.monotonic()
        elapsed=task.get("seconds",0)
        sequence=0
        def update(event):
            nonlocal sequence
            with self.lock:
                if self.stop.is_set():
                    raise Paused()
                if "live" in event:
                    sequence+=1
                    self.live=dict(event["live"], seq=sequence)
                    return
                if "method" in event and not task["series"]:
                    self.live=None
                    self.recent=[]
                    actor.peer=None
                    actor.lead="Ведущая" if event["method"]==0 else "Терапевт"
                if "line" in event:
                    self.recent=(self.recent+[dict(role=event["role"],line=event["line"])])[-6:]
                    return
                task["seconds"]=elapsed+int(time.monotonic()-start)
                if "commitment" in event:
                    if task.get("commitment") and task["commitment"]!=event["commitment"]:
                        raise ValueError("Гипотеза изменилась во время восстановления")
                    task.setdefault("frozen_at",now())
                if "part" in event and "seed" in event:
                    for field in ("method", "branch", "day", "date", "phase", "count"):
                        task.pop(field, None)
                task.update(event)
                persist(path,task)
        try:
            p=task["params"].copy()
            interview=Interview if task["series"] else LiveInterview
            with closing(interview(cache,task["model"],task["digest"],update)) as actor:
                if task["series"]:
                    if not (self.archive/"series"/(key+".sqlite")).exists():
                        studies.create(self.archive/"series",p,update,actor,key)
                    result=key
                else:
                    p.pop("repeats")
                    record=mind.matched_lives(actor,**p)
                    studies.verify_run(record,not p["enable_transfer"])
                    result=task["created"][:19].replace("-","").replace(":","").replace("T","-")+"-"+key[:12]
                    record.update(id=result,date=task["created"][:16].replace("T"," "),sources=task["sources"],
                                  unique_draws=actor.db.execute("SELECT COUNT(*) FROM choices").fetchone()[0])
                    persist(self.archive/(result+".json"),record)
                task.update(result=result,state="done",done=task["total"],status="Сохранено",
                            generated=actor.db.execute("SELECT COUNT(*) FROM choices").fetchone()[0])
        except Paused:
            task.update(state="paused",status="На паузе")
        except Exception as exc:
            task.update(state="error",status="Расчёт прерван",error=str(exc) if isinstance(exc,ValueError)
                        else type(exc).__name__+" · Проверьте Ollama и место на диске.")
        finally:
            with self.lock:
                try:
                    task["updated"]=now()
                    task["seconds"]=elapsed+int(time.monotonic()-start)
                    persist(path,task)
                finally:
                    self.live=None
                    self.active=None
