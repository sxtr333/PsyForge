"""Статическая страница и записи для полной части локального пилота."""
import argparse, html, json
from pathlib import Path
if __package__:
    from . import pilot as p
else:
    import pilot as p
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
def report(path):
    cfg=read(path/"plan.json")
    if cfg!=p.plan(): raise ValueError("Несовместимый план")
    meta=read(path/"progress.json")
    rows=[json.loads(line) for line in (path/"turns.jsonl").read_text(encoding="utf-8").splitlines()]
    if meta["state"] not in ("COMPLETE","PARTIAL") or len(rows)!=meta["reserved"] or not 0<len(rows)<=p.LIMIT:
        raise ValueError("Незавершённый журнал")
    if [r["call"] for r in rows]!=list(range(1,len(rows)+1)): raise ValueError("call")
    lookup={(r["seed"],r["arm"],r["week"]):r for r in rows}
    keys={(s,a,w) for s in p.SEEDS for a in p.ARMS for w in range(1,9)}
    if len(lookup)!=len(rows) or not set(lookup)<=keys: raise ValueError("invalid turn key")
    directory=path/"report"
    directory.mkdir(exist_ok=False)
    totals=[]
    details=[]
    for seed in p.SEEDS:
        score={}
        branches={a:[] for a in p.ARMS}
        for a in p.ARMS:
            history=[]
            hits=0
            log=[]
            for t,j in enumerate(p.deck(seed)):
                r=lookup.get((seed,a,t+1))
                if not r or "error" in r: break
                x=r["response"]
                if r["event_id"]!=j or r["request_sha"]!=p.digest(p.request(p.load_profile(),a,seed,t,j,history)) or x!=json.loads(r["raw"],object_pairs_hook=p.unique):
                    raise ValueError("history or response")
                actor,event,target=p.TASKS[j]
                match=int(target==x["action"])
                if match!=r["match"]: raise ValueError("match")
                if t>=4: hits+=match
                history.append(dict(event=event,line=x["line"],note=x["note"]))
                log.append(f'<p>{t+1}. {actor} · {event}<br><b>{html.escape(x["line"])}</b> · {p.GUIDE[x["action"]]} · {match}<br><small>{html.escape(x["note"])}</small></p>')
                poses=[[-2.45,-.66,68,"интерес"],[0,.43,-60,"ожидание"],[2.48,-1.2,-52,"спокойствие"]]
                post={"listen":[0,.75,-72,"ожидание"],"ask":[-.7,.16,-64,"интерес"],"agree":[-.5,-.4,-80,"спокойствие"],"respect":[.24,.85,-67,"спокойствие"],"defer":[.68,.7,25,"ожидание"]}[x["action"]]
                branches[a].extend([dict(speaker="Собеседник",line=f"{t+1} · {actor} · {event}",poses=poses),dict(speaker="Роман",line=x["line"],poses=[poses[0],post,poses[2]])])
            details.append(f'<details><summary>{seed} · {a} · {len(history)} из 8</summary>{"".join(log)}</details>')
            if len(history)==8: score[a]=hits/4
        if len(score)==3:
            totals.append(score)
            p.save(directory/f"scene-{seed}.json",dict(roles=["Собеседник","Роман","Ведущий"],branches={a:branches[a] for a in ("A","B")},seed=seed))
    if len(totals)!=meta["valid"]: raise ValueError("denominator")
    text=f"""<!doctype html><html lang="ru"><meta charset="utf-8"><title>PF4 · Роман</title>
<style>body{{margin:4vw auto;max-width:780px;padding:20px;font:17px/1.5 system-ui;color:#162638}}summary{{cursor:pointer;padding:12px 0;border-bottom:1px solid #ddd}}meter{{width:55%;margin:0 12px}}small{{color:#485868}}</style>
<h1>Роман · локальный пилот</h1><p>{len(totals)} из 4 троек пригодны для сравнения. {len(rows)} вызовов. Доли совпадений кода действия с ключом за ходы 5–8. Четыре события повторяются в разном порядке. Согласованность кода с репликой требует отдельной проверки.</p>"""
    if totals:
        for a,title in zip(p.ARMS,["Описание","Две точки зрения","Если — то"]):
            q=sum(s[a] for s in totals)/len(totals)
            text+=f'<p>{a} · {title} <meter value="{q}"></meter> {q:.1%}</p>'
    else: text+="<p>Полных троек нет. Сравнение невозможно.</p>"
    text+="<p>Пилот вымышленного диалога. Оценивать терапию по этим долям нельзя.</p>"+"".join(details)+"</html>"
    (directory/"index.html").write_text(text,encoding="utf-8")
    return len(totals)
if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("path",type=Path)
    print("Полных троек",report(cli.parse_args().path))

