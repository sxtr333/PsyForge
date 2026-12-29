"""Verify published counts without access to a model or private prompt contents."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from tools.studio_symbols import WINDOWS
from tools.studio_scale import DIGEST, require, ROOT
from psyforge.studio.actors import DEFAULT

DOCS = ROOT/"docs/studio/v7"


def check_window(data, window):
    low, high = WINDOWS[window]
    require((data["window"],data["seed"],data["model"],data["digest"]) ==
            (window,92600,DEFAULT,DIGEST),"Модель или окно")
    rows = data["rows"]
    keys = [(r["visit"], r["choice"]) for r in rows]
    require(keys == sorted(set(keys)) and all(low<=v<=high and c in (2,3) for v,c in keys),"Пары")
    require(all(c==2 or (v,2) in keys for v,c in keys),"Пропуск второго выбора")
    require(len(rows)==data["pairs"] and data["visits"]==len(set(v for v,_ in keys)),"Количество")
    require(len({r[a]["draw"] for r in rows for a in ("original","list")}) == 2*len(rows),"Повтор")
    for r in rows:
        require(r["archive"]["draw"]==r["original"]["draw"],"Ключ исходного ответа")
        for arm in ("archive","original","list"):
            x=r[arm]
            require(x["previous_with_end"]==(x["previous"] and x["code_end"]) and
                    x["stopped"]==(x["code_end"] or x["text_stop"]) and
                    not (x["named_choice"] and x["code_end"]), "Признаки")
    for a in ("original","list"):
        total={k:sum(r[a][k] for r in rows) for k in
               ("previous","previous_with_end","stopped","code_end","text_stop","named_choice","retry")}
        require(data["totals"][a]==(total if rows else {}),"Итог")
    for k in ("previous","previous_with_end","stopped","named_choice"):
        lost=sum(r["original"][k] and not r["list"][k] for r in rows)
        gained=sum(not r["original"][k] and r["list"][k] for r in rows)
        require(data["changes"][k]==dict(lost=lost,gained=gained),"Изменение")
    for k in ("code","text"):
        require(data[k+"_differences"]==sum(not r["same_"+k] for r in rows),"Повтор")


def verify():
    def load(key):
        return json.loads((DOCS/("symbols-"+key+".json")).read_bytes())
    manifest=(DOCS/"symbols-plan.sha256").read_text().splitlines()
    allowed=["docs/studio/v7/symbols-plan.md","tools/studio_symbols.py",
             "docs/studio/v7/symbols-order-plan.md","tools/studio_symbols_order.py"]
    require(len(manifest)==len(allowed),"Нет файла")
    for expected,line in zip(allowed,manifest):
        digest,path=line.split()
        require(path==expected and sha256((ROOT/path).read_bytes()).hexdigest()==digest,"Фиксация")
    early, late, order = (load(k) for k in ("early","late","order"))
    course=load("course")
    counts=course["counts"]
    require(course["training_seed"]==92600 and not course["training_complete"] and
            course["generated"]==0 and course["unique"]==course["replayed"],"Исходная ветка")
    require(counts["meetings"]==36==sum(counts.get(k,0) for k in
            ("client_code","text_only","facilitator","not_stopped")),"Проверка остановок")
    require(0<=counts["at_symbol_selection"]<=36-counts["not_stopped"],"Выбор образов")
    check_window(early,"early")
    check_window(late,"late")
    rows = order["rows"]
    require(len(rows)==order["pairs"]==early["pairs"],"Число строк")
    for r,base in zip(rows,early["rows"]):
        require((r["visit"],r["choice"])==(base["visit"],base["choice"]) and
                r["list"]["stamp"]==base["list"]["stamp"] and
                base["list"]["draw"]==r["list"]["draw"]==r["repeat"]["draw"]!=r["reverse"]["draw"],
                "Связь с первым опытом")
    for arm in ("list","repeat","reverse"):
        require(dict(Counter(r[arm]["intent"] for r in rows))==order["frequencies"][arm],"Частоты")
        require({k:sum(r[arm][k] for r in rows) for k in early["totals"]["list"]}==order["totals"][arm],
                "Порядок")
    for pair in ("list_repeat","list_reverse","repeat_reverse"):
        a,b=pair.split("_")
        require(order["changes"][pair]==dict(code=sum(r[a]["intent"]!=r[b]["intent"] for r in rows),
                    text=sum(r[a]["text_stamp"]!=r[b]["text_stamp"] for r in rows)), "Расхождения")
    return dict(early=early["pairs"],late=late["pairs"],order=len(rows))


if __name__=="__main__":
    print(verify())
