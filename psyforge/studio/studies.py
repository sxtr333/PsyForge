"""One portable SQLite file per completed experiment. Never regenerate exports."""
import csv
import hashlib
import io
import json
import random
import sqlite3
import statistics
import tempfile
import uuid
import zlib
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path

from psyforge.pf6.client_map import DATA
from .model import METHODS, VERSION, trajectory, paired, summarize, audit

PARTS = ("training","validation","neutral")
ENDPOINTS = ("demands","withdrawals","strain","ruptures")
PHASES = ("до","курс","после")
HEADER = ("partition","seed","branch","episode","day","phase","actor","scenario","load",
          "technique","plan_origin","action","stress_before","stress_immediate","stress_after",
          "trust_before","trust_after","distrust","source","prior_episode","reaction","delay")
SCHEMA = """
CREATE TABLE manifest (body TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TABLE recordings (partition TEXT, seed INTEGER, digest TEXT NOT NULL, payload BLOB NOT NULL,
                         PRIMARY KEY(partition,seed));
CREATE TABLE observations (partition TEXT, seed INTEGER, branch INTEGER, episode INTEGER, day INTEGER,
 phase TEXT, actor TEXT, scenario INTEGER, load INTEGER, technique INTEGER, plan_origin INTEGER,
 action TEXT, stress_before INTEGER, stress_immediate INTEGER, stress_after INTEGER,
 trust_before INTEGER, trust_after INTEGER, distrust INTEGER, source TEXT,
 prior_episode INTEGER, reaction INTEGER, delay INTEGER, PRIMARY KEY(partition,seed,branch,episode));
CREATE INDEX timeline ON observations(partition,branch,phase,action);
"""


def raw(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def sources(ai=False):
    base = Path(__file__).parent
    paths = [base/name for name in ("model.py","life.py","protocols.py","protocols_base.py","space.py","blind.py","studies.py")]
    if ai:
        paths.extend(base/name for name in ("actors.py","mind.py","course.py","plan_check.py","empathy.py"))
    paths.extend(base/name for name in ("discovery.py","patterns.py"))
    paths.extend([base.parent/"pf6"/"field.py", DATA/"document.json"])
    return {f.name:digest(f.read_bytes()) for f in paths}


def metrics(events):
    return dict(demands=sum(e["action"]=="Настаивать" for e in events),
                withdrawals=sum(e["action"]=="Уйти" for e in events),
                strain=sum(e["after"]["stress"] for e in events),
                ruptures=sum(e["counterpart"]["response_code"]==3 for e in events))


def verify_run(run, neutral=False):
    """Raise before committing a mismatched or contaminated trajectory."""
    branches=run["branches"]
    if [b["name"] for b in branches]!=METHODS or any(len(b["episodes"])!=run["count"] for b in branches):
        raise ValueError("Неполная серия")
    for day, group in enumerate(zip(*(b["episodes"] for b in branches))):
        for i,e in enumerate(group):
            for k in ("date","phase","load","event","who","exposure"):
                if e[k]!=group[-1][k]:
                    raise ValueError("Разные внешние события")
            prev=branches[i]["episodes"]
            if e["before"]!=(prev[day-1]["after"] if day else group[-1]["before"]):
                raise ValueError("Разрыв состояния")
            if e["prior"] is not None:
                j=e["prior"]
                if not 0<=j<day or prev[j]["answer"]!=e["memory"] or prev[j]["who"]!=e["who"]:
                    raise ValueError("Недостоверная ссылка на память")
            if (i==7 or e["phase"]!="курс") and e["frames"]:
                raise ValueError("Встреча за пределами курса")
            if run.get("version")==8:
                from .plan_check import verify_transfer
                verify_transfer(e,prev,day,run["transfer"])
                if e["session"]["tech"]==0 and e["frames"]:
                    from .empathy import waves
                    list(waves(e["frames"],verify=True))
            if run.get("version",0)>=6:
                turns=e["exchange"]
                if len(turns) not in (2,4) or turns[0]["line"]!=e["line"] or turns[-1]["line"]!=e["answer"]:
                    raise ValueError("Разрыв диалога")
                if any(m["day"]>=day for m in e["memories"]):
                    raise ValueError("Недоступная память")
                if any(t["voice"]!="Ollama" or len(t["draw"])!=64 for t in turns):
                    raise ValueError("Отсутствует источник реплики")
                if any(f.get("voice")!="Ollama" for f in e["frames"] if f.get("line")!=run["request"]):
                    raise ValueError("Отсутствует источник встречи")
            if neutral or e["phase"]=="до":
                if any(e[k]!=group[-1][k] for k in ("action","line","answer","after","trust")):
                    raise ValueError("Нарушена эквивалентность контрольных условий")


def rows(part,run):
    for i,b in enumerate(run["branches"]):
        for j,e in enumerate(b["episodes"],1):
            s=e["session"]
            yield (part,run["seed"],i,j,e["date"],e["phase"],e["who"],e["exposure"],e["load"],
                   s["tech"] if e["frames"] else None,
                   s["remembered"]["day"]+1 if s["remembered"] else None,e["action"],
                   e["before"]["stress"],e["interval"]["immediate"],e["after"]["stress"],
                   *e["trust"],e["after"]["distrust"],e["anchor"],
                   None if e["prior"] is None else e["prior"]+1,e["counterpart"]["response_code"],e["interval"]["days"])


def interval(differences):
    """Exploratory paired bootstrap. Never resample events within a life."""
    rng=random.Random(938)
    n=len(differences)
    out={"mean":round(statistics.mean(differences),3),"n":n,"bounds":None}
    if n>=10:
        values=sorted(sum(rng.choices(differences,k=n))/n for _ in range(1000))
        out["bounds"]=[round(values[24],3),round(values[974],3)]
    return out


def configure(body):
    def number(key,default,low,high):
        value=body.get(key,default)
        if isinstance(value,bool) or not str(value).isascii() or not str(value).lstrip("-").isdigit():
            raise ValueError("Проверьте числовые параметры")
        v=int(value)
        if not low<=v<=high:
            raise ValueError("Параметр вне диапазона")
        return v
    plan=dict(baseline=number("baseline",0,0,99),followup=number("followup",0,0,99),
              cadence=number("cadence",1,1,20))
    if plan["baseline"]+plan["followup"]>=int(body["count"]):
        raise ValueError("Оставьте хотя бы один эпизод для курса")
    return plan


def create(root, params, progress=None, actor=None, key=None, *, replay_version=None, replay_manifest=None):
    """Only publish a series after every arm, index and digest is complete."""
    root.mkdir(exist_ok=True, parents=True)
    key=key or uuid.uuid4().hex
    if len(key)!=32 or any(ch not in "abcdef0123456789" for ch in key) or (root/(key+".sqlite")).exists():
        raise ValueError("Недопустимый или занятый номер серии")
    with tempfile.TemporaryDirectory(dir=root) as folder:
        path=Path(folder)/"experiment.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA)
            with db:
                report=calculate(db,key,params,progress,actor,replay_version,replay_manifest)
                data=raw(report)
                db.execute("INSERT INTO manifest VALUES (?,?)",(data.decode(),digest(data)))
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                raise ValueError("Ошибка проверки SQLite")
        path.rename(root/(key+".sqlite"))
    return report


def calculate(db,key,params,progress,actor=None,replay_version=None,replay_manifest=None):
    plan=configure(params)
    seed,count,repeats,variant=(int(params[k]) for k in ("seed","count","repeats","variant"))
    endpoint=params.get("endpoint","demands")
    if endpoint not in ENDPOINTS:
        raise ValueError("Неизвестный показатель")
    objective=params.get("window","курс")
    if objective not in ("курс","после") or (objective=="после" and not plan["followup"]):
        raise ValueError("Для проверки после курса задайте период наблюдения")
    config=dict(seed=seed,count=count,repeats=repeats,variant=variant,endpoint=endpoint,window=objective,**plan)
    order=params.get("order","auto")
    if order not in ("auto","discover") and not(actor and order=="adaptive"):
        if not isinstance(order,str) or not 1<=len(order)<=6 or any(k not in "012345" for k in order):
            raise ValueError("Некорректная последовательность")
    config["order"]=order
    if params.get("prior"):
        if order!="discover":
            raise ValueError("Ссылка на предыдущую серию допустима только при поиске")
        config["prior"]=params["prior"]
    engine_sources=sources(bool(actor))
    # Historical commitments include the hashes of the original engine. Use those
    # only for checking the frozen plan, never to identify the installed sources.
    commitment_sources=engine_sources
    if replay_manifest is not None:
        if replay_manifest["params"]!=params or replay_manifest["version"]!=replay_version:
            raise ValueError("Не совпадают условия воспроизведения")
        commitment_sources=replay_manifest["sources"]
    if order=="discover":
        from . import discovery
        discovery.validate(config,actor.digest if actor else None,commitment_sources)
    first=seed+repeats
    from .mind import matched_lives
    from .actors import VERSION as AI_VERSION
    if actor and replay_version==6:
        from .v6_mind import matched_lives
        AI_VERSION=6
    elif actor and replay_version==7:
        from functools import partial
        matched_lives=partial(matched_lives,legacy=True)
        AI_VERSION=7
    elif replay_version not in (None,AI_VERSION if actor else VERSION):
        raise ValueError("Нет движка для этой версии")
    scores=[0]*8
    groups=[[Counter() for _ in range(6)] for _ in range(2)]
    stops=Counter()
    casts=Counter()
    totals_by_technique=Counter()
    draws=set()
    run_engine=trajectory
    if actor:
        from functools import partial
        run_engine=partial(matched_lives,actor)
        config.update(local="agents",model=actor.model)
    indices=[]
    comparisons=[]
    phase_counts=[{} for _ in METHODS]
    sample=[]
    totals=Counter()
    def partition(part,base,combination):
        for k in range(repeats):
            if actor:
                actor.emit(dict(part=part,seed=base+k,done=len(indices),total=3*repeats))
            options={"adaptive":True} if actor and order=="adaptive" and part!="training" else {}
            run=run_engine(base+k,count,variant,combination=combination,**options,
                           enable_transfer=part!="neutral",**plan)
            verify_run(run,part=="neutral")
            data=raw(run)
            stamp=digest(data)
            indices.append([part,base+k,stamp])
            db.execute("INSERT INTO recordings VALUES (?,?,?,?)",(part,base+k,stamp,zlib.compress(data,3)))
            db.executemany("INSERT INTO observations VALUES ("+",".join("?"*len(HEADER))+")",rows(part,run))
            totals["episodes"]+=8*count
            measured=[]
            for i,b in enumerate(run["branches"]):
                es=b["episodes"]
                totals["meetings"]+=sum(bool(e["frames"]) for e in es)
                for e in es:
                    if e["frames"]:
                        totals_by_technique[str(e["session"]["tech"])]+=1
                        if actor:
                            stops.update(f["stop_reason"] for f in e["frames"] if "stop_reason" in f)
                            if e["session"].get("cast"):
                                casts[" · ".join(e["session"]["cast"])]+=1
                            if part=="training" and i<6:
                                slot=groups[int(e["before"]["stress"]>=50)][i]
                                slot["sum"]+=metrics([e])[endpoint]
                                slot["count"]+=1
                    if actor:
                        for f in e["frames"]+e["exchange"]:
                            if "draw" in f:
                                draws.add(f["draw"])
                                totals["agent_lines"]+=1
                window=[e for e in es if e["phase"]==objective]
                value=metrics(window)[endpoint]
                if part=="training":
                    scores[i]+=value
                if part=="validation":
                    measured.append(value/len(window))
                    for phase in PHASES:
                        subset=[e for e in es if e["phase"]==phase]
                        if subset:
                            phase_counts[i].setdefault(phase,Counter()).update(metrics(subset)|{"n":len(subset)})
            if measured:
                comparisons.append(measured)
                diffs=[j+1 for j,row in enumerate(zip(*(b["episodes"] for b in run["branches"])))
                       if len({e["action"] for e in row})>1]
                sample.append(dict(seed=base+k,first=diffs[0] if diffs else None,differences=len(diffs)))
            if progress:
                progress(dict(part=part,done=len(indices),total=3*repeats))
            yield run

    training=summarize(partition("training",seed,(1,2,5)))
    ranking=sorted(range(6),key=lambda i:(scores[i],i))
    extra={}
    if order=="discover":
        frozen=discovery.freeze(db,config,indices,actor.digest if actor else None,commitment_sources)
        candidate=frozen["plan"]["candidate"]
        extra["discovery"]=frozen
        if progress:
            progress(dict(commitment=frozen["commitment"],hypothesis=candidate))
    elif order=="adaptive":
        candidate=[]
        for g in groups:
            # Empty strata use the overall ranking, and ties keep the recorded order.
            eligible=[i for i in ranking if g[i]["count"]]
            candidate.append(min(eligible,key=lambda i:g[i]["sum"]/g[i]["count"]) if eligible else ranking[0])
    else:
        candidate=ranking[:2] if order=="auto" else list(map(int,order))
    validation,pairs=paired(partition("validation",first,candidate))
    for _ in partition("neutral",first,candidate):
        pass
    if order=="discover":
        extra["directions"]=discovery.followups(comparisons)
    if sources(bool(actor))!=engine_sources:
        raise ValueError("Движок изменился во время серии")
    estimates=[interval([r[i]-r[-1] for r in comparisons]) for i in range(8)]
    contrasts=[dict(method=i,**interval([r[6]-r[i] for r in comparisons])) for i in dict.fromkeys(candidate)]
    return dict(id=key,date=datetime.now().astimezone().isoformat(timespec="seconds"),
                version=AI_VERSION if actor else VERSION,params=config,sources=engine_sources,**extra,
                model=actor.model if actor else None,model_digest=actor.digest if actor else None,
                unique_draws=len(draws),stops=dict(stops),casts=dict(casts),strata=groups if order=="adaptive" else None,
                training_scores=scores[:6],techniques=dict(totals_by_technique),methods=METHODS,training=training,
                validation=validation,pairs=pairs,first=first,candidate=candidate,indices=indices,
                sample=sample,contrasts=contrasts,estimates=estimates,phases=phase_counts,totals=totals,
                probe=None if actor else audit(first,repeats,variant),neutral_checked=repeats,
                fingerprint=digest(raw(indices)),units="paired seeds",synthetic=True)


def open_study(root,key):
    if len(key)!=32 or any(ch not in "abcdef0123456789" for ch in key):
        raise FileNotFoundError
    path=root/(key+".sqlite")
    if not path.is_file():
        raise FileNotFoundError
    return sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)


def manifest(db):
    value,stamp=db.execute("SELECT body,sha FROM manifest").fetchone()
    if digest(value.encode())!=stamp:
        raise ValueError("Изменён паспорт")
    return json.loads(value)


def listing(root):
    result=[]
    for f in sorted(root.glob("*.sqlite"),key=lambda x:x.stat().st_mtime,reverse=True):
        try:
            with closing(open_study(root,f.stem)) as db:
                m=manifest(db)
                result.append({k:m.get(k) for k in ("id","date","params","version","model","candidate")})
        except (sqlite3.Error,ValueError,TypeError,KeyError,FileNotFoundError):
            result.append(dict(id=f.stem,invalid=True))
    return result


def recording(db,part,seed):
    row=db.execute("SELECT digest,payload FROM recordings WHERE partition=? AND seed=?",(part,seed)).fetchone()
    if not row:
        raise FileNotFoundError
    data=zlib.decompress(row[1])
    if digest(data)!=row[0]:
        raise ValueError("Изменена запись")
    return data


def integrity(db):
    m=manifest(db)
    if digest(raw(m["indices"]))!=m["fingerprint"]:
        raise ValueError("Ошибка паспорта")
    n=0
    for part,seed,stamp in m["indices"]:
        data=recording(db,part,seed)
        if digest(data)!=stamp:
            raise ValueError("Запись не соответствует паспорту")
        run=json.loads(data)
        verify_run(run,part=="neutral")
        expected=list(rows(part,run))
        actual=db.execute("SELECT * FROM observations WHERE partition=? AND seed=? ORDER BY branch,episode",(part,seed)).fetchall()
        if actual!=expected:
            raise ValueError("Нарушена целостность таблицы событий")
        n+=len(actual)
    if (n!=m["totals"]["episodes"] or n!=db.execute("SELECT count(*) FROM observations").fetchone()[0]
        or len(m["indices"])!=db.execute("SELECT count(*) FROM recordings").fetchone()[0]):
        raise ValueError("Неверное количество записей")
    from . import discovery
    discovery.check(db,m)
    return dict(events=n, recordings=len(m["indices"]), same_code=m["sources"]==sources(bool(m.get("model"))))


def download(db,part,fmt):
    if fmt=="jsonl":
        for seed, in db.execute("SELECT seed FROM recordings WHERE partition=? ORDER BY seed",(part,)):
            yield recording(db,part,seed)+b"\n"
    else:
        stream=io.StringIO()
        out=csv.writer(stream)
        out.writerow(HEADER)
        yield stream.getvalue().encode("utf-8-sig")
        for record in db.execute("SELECT * FROM observations WHERE partition=? ORDER BY seed,branch,episode",(part,)):
            stream.seek(0)
            stream.truncate()
            out.writerow(record)
            yield stream.getvalue().encode()
