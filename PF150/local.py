"""Воспроизводимый мини-пилот. Сеть только для команды run и только на 127.0.0.1."""
import argparse, importlib.util, hashlib, json, time, fcntl, copy
from collections import Counter
import work as w
source=w.ROOT/"PF4/pilot.py"
if hashlib.sha256(source.read_bytes()).hexdigest()!="01e0d94d13c751fdef60c414ecd764a938b5d5c5f4c3dc8f9ad7f5bc8cfaf92d":
    raise SystemExit("Локальная версия PF4/pilot.py отличается. Сначала проверь совместимость.")
spec=importlib.util.spec_from_file_location("pf4_original",source)
p=importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
SEEDS=(48001,48002)
def why(raw,t):
    if not isinstance(raw,str): return "unknown"
    try: x=json.loads(raw,object_pairs_hook=p.unique)
    except json.JSONDecodeError: return "json"
    except ValueError: return "duplicate_key"
    if not isinstance(x,dict) or set(x)!={"action","note","line"}: return "schema"
    if x["action"] not in p.ACTS: return "action"
    if any(not isinstance(x[k],str) for k in ("line","note")): return "type"
    if any(len(x[k])>160 for k in ("line","note")): return "length"
    if any(ord(ch)<32 for k in ("line","note") for ch in x[k]): return "control_char"
    if not x["line"].strip(): return "line_empty"
    if t<4 and not x["note"].strip(): return "note_missing"
    if t>=4 and x["note"].strip(): return "note_extra"
    return "unknown_metadata"
def diagnose(old):
    rows=[json.loads(line) for line in (old/"turns.jsonl").read_text().splitlines() if line.strip()]
    meta=w.read(old/"progress.json")
    used=meta.get("reserved")
    ids=[r.get("call") for r in rows]
    valid=type(used) is int and len(rows)<=used<=96 and ids==list(range(1,len(rows)+1))
    errors=[{"call":r.get("call"),"seed":r.get("seed"),"arm":r.get("arm"),"week":r.get("week"),
             "cause":why(r.get("raw"),r["week"]-1) if type(r.get("week")) is int else "unknown"}
            for r in rows if r.get("match") is None or r.get("error")]
    return dict(rows=len(rows),accepted=len(rows)-len(errors),reserved=used,previous_state=meta.get("state"),
                safe_to_budget=valid,causes=dict(Counter(r["cause"] for r in errors)),errors=errors,
                previous_hash=p.digest([meta,rows]))
def request(profile,a,seed,t,j,h,attempt):
    q=p.request(profile,a,seed,t,j,h)
    q["format"]=copy.deepcopy(q["format"])
    props=q["format"]["properties"]
    props["note"]=({"type":"string","minLength":1,"maxLength":160} if t<4 else {"type":"string","enum":[""]})
    props["line"].update(minLength=1,maxLength=160)
    guide="Сейчас упражнение. Обязательно дай непустую короткую note до 100 символов." if t<4 else 'Сейчас проверка. Поле note должно быть ровно пустой строкой "".'
    q["messages"][0]["content"]+=" "+guide
    if attempt==2:
        q["messages"][0]["content"]+=" Исправь только формат. Требуется один объект из трёх полей action, line, note. Не используй переносы внутри строк."
    q["options"]["num_predict"]=256
    return q
def perform(dest,diag,prior,invoke,active):
    if not diag["safe_to_budget"] or not diag["reserved"]<=prior<=96:
        raise ValueError("Нельзя подтвердить предшествующий расход")
    budget=min(72,96-prior)
    if dest.is_symlink(): raise ValueError("Некорректная папка вывода")
    if not active(): return "CLOCK_STOP"
    if budget<24: return "BUDGET_TOO_LOW"
    dest.mkdir(exist_ok=True)
    with (dest/"runner.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        tags=invoke("/api/tags")["models"]
        found=[m for m in tags if m["name"]==p.MODEL and m.get("digest") and not m.get("remote_host") and not m.get("remote_model")]
        if len(found)!=1: raise ValueError("Локальная Qwen не подтверждена. Ничего не скачиваю.")
        profile=p.load_profile()
        plan=dict(version="v1.1",seeds=list(SEEDS),arms=list(p.ARMS),deck={str(s):p.deck(s) for s in SEEDS},
                  previous=prior,cap=budget,previous_hash=diag["previous_hash"],model=p.MODEL,digest=found[0]["digest"],
                  profile_sha=p.digest(profile),code=hashlib.sha256(w.Path(__file__).read_bytes()).hexdigest(),
                  scoring="weeks 5-8, complete triples only",max_attempts=2)
        cfg=dest/"plan.json"
        if cfg.exists() and w.read(cfg)!=plan: raise ValueError("План или модель изменились. Расход не сбрасывать.")
        files=dest/"attempts"
        if not cfg.exists():
            if files.exists() or (dest/"progress.json").exists(): raise ValueError("Отсутствует исходный план")
            w.save(cfg,plan)
        files.mkdir(exist_ok=True)
        existing=sorted(files.glob("*.json"))
        if len(existing)>budget or [f.name for f in existing]!=[f"{i:03}.json" for i in range(1,len(existing)+1)]:
            raise ValueError("Нарушена нумерация")
        progress=dest/"progress.json"
        if progress.exists() and w.read(progress)["reserved"]>len(existing): raise ValueError("Утеряны резервы")
        rows=[]; results=[]; n=0
        def flush(state):
            w.save(progress,dict(state=state,reserved=max(n,len(existing)),previous=prior,cap=budget,valid=sum(r["valid"] for r in results),
                                 evaluated=len(results),accepted=sum(r["match"] is not None for r in rows)))
            w.save(dest/"results.json",results)
            w.save(dest/"turns.json",rows)
            return state
        for ix,seed in enumerate(SEEDS):
            if ix and len(existing)<=n and budget-n<24: return flush("PARTIAL_BUDGET")
            scores={}
            for arm in p.ARMS[ix:]+p.ARMS[:ix]:
                hist=[]; hits=0
                for t,j in enumerate(p.deck(seed)):
                    success=False
                    for attempt in (1,2):
                        req=request(profile,arm,seed,t,j,hist,attempt)
                        key=dict(seed=seed,arm=arm,week=t+1,event_id=j,attempt=attempt,request_sha=p.digest(req),call=n+1)
                        if n>=budget: return flush("PARTIAL_BUDGET")
                        file=files/f"{n+1:03}.json"
                        if n<len(existing):
                            item=w.read(file)
                            if not all(item.get(k)==v for k,v in key.items()): raise ValueError("Изменился контекст вызова")
                            if item.get("state")=="reserved": return flush("UNCERTAIN_DO_NOT_REPEAT")
                            n+=1
                        else:
                            if not active(): return flush("CLOCK_STOP")
                            item=dict(**key,state="reserved")
                            w.save(file,item)
                            n+=1
                            w.save(progress,dict(state="RUNNING",reserved=n,cap=budget,previous=prior))
                            started=time.monotonic()
                            try:
                                data=invoke("/api/chat",req)
                            except Exception as e:
                                item.update(transport_error=type(e).__name__)
                                w.save(file,item)
                                return flush("UNCERTAIN_DO_NOT_REPEAT")
                            raw=(data.get("message") or {}).get("content")
                            item.update(raw=raw,elapsed=round(time.monotonic()-started,3),
                                        model=data.get("model"),done=data.get("done"),done_reason=data.get("done_reason"))
                            try:
                                x=p.validate(data,t)
                                item.update(state="accepted",response=x)
                            except (KeyError,ValueError,TypeError,AttributeError) as e:
                                item.update(state="rejected",reason=why(raw,t),validation=str(e)[:90])
                            w.save(file,item)
                        if item.get("state")=="accepted":
                            x=p.validate(dict(done=item["done"],done_reason=item["done_reason"],model=item["model"],message={"content":item["raw"]}),t)
                            if item["response"]!=x: raise ValueError("Подмена ответа")
                            success=True
                            break
                        if item.get("state")!="rejected": raise ValueError("Статус попытки")
                    base=dict(**key,partner=p.TASKS[j][0],event=p.TASKS[j][1],raw=item["raw"])
                    if not success:
                        rows.append(dict(**base,match=None,error=item["reason"]))
                        break
                    hit=int(x["action"]==p.TASKS[j][2])
                    rows.append(dict(**base,response=x,match=hit))
                    hist.append(dict(event=p.TASKS[j][1],line=x["line"],note=x["note"]))
                    if t>=4: hits+=hit
                scores[arm]=hits/4 if len(hist)==8 else None
                if n>=len(existing): flush("RUNNING")
            results.append(dict(seed=seed,valid=None not in scores.values(),scores=scores))
            if n>=len(existing): flush("RUNNING")
        if n<len(existing): raise ValueError("Неучтённые попытки")
        return flush("COMPLETE" if all(r["valid"] for r in results) else "PARTIAL")
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("cmd",choices=["diagnose","run"])
    parser.add_argument("--prior",type=int)
    args=parser.parse_args()
    if w.status()[0]!="WORK": raise SystemExit("Время экспериментов истекло")
    diag=diagnose(w.OLD)
    w.save(w.OUT/"diagnosis.json",diag)
    print(p.dumps({k:v for k,v in diag.items() if k!="errors"}))
    if args.cmd=="run":
        if args.prior is None: raise SystemExit("Укажи подтверждённое суммарное число предыдущих резервов --prior N")
        print(perform(w.OUT/"local-v11",diag,args.prior,p.call,lambda:w.status()[0]=="WORK"))
if __name__=="__main__": main()

