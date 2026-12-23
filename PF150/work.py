"""Таймер и журнал одной сессии. Работу агента планирует /loop в Cursor."""
from pathlib import Path
import argparse, datetime, time, json, os, hashlib, fcntl
KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
OUT = ROOT / "runs/pf150-current"
OLD = ROOT / "runs/pf4-20261213-182300/local"
SPAN = 150*60
def read(p):
    return json.loads(p.read_text(encoding="utf-8"))
def save(p,obj):
    tmp = p.with_name(p.name+"."+os.urandom(6).hex()+".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(p)
def check():
    for line in (KIT/"SHA256SUMS").read_text().splitlines():
        sha,name = line.split("  ",1)
        if hashlib.sha256((KIT/name).read_bytes()).hexdigest()!=sha:
            raise SystemExit("Повреждён файл комплекта "+name)
    print("ТЗ PF4.5 и комплект PF150 проверены.")
    for name in ("PF4/pilot.py","PF_STATE.md","start-psyforge.sh",OLD/"turns.jsonl",OLD/"progress.json"):
        print("OK" if (ROOT/name).is_file() else "Проверить путь",name)
    if not (ROOT/"start-psyforge.sh").is_file(): raise SystemExit("Положи PF150 в корень проекта рядом со start-psyforge.sh")
    print("Вставь в локальный Agent Cursor:\n"+(KIT/"PROMPT.txt").read_text())
def secure():
    if OUT.parent.is_symlink() or OUT.is_symlink() or not OUT.resolve().is_relative_to(ROOT): raise SystemExit("Проверь каталог runs")
def status():
    secure()
    st=read(OUT/"clock.json")
    now=time.time()
    left=st["end"]-now
    if (OUT/"STOP").exists() or (OUT/"FINISHED").exists() or left<=0 or now<st["start"]-10: return "STOP",0
    return ("FINAL" if left<=900 else "WORK"),int(left)
def human(t):
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("cmd",choices=["check","start","status","note","stop","finish"])
    parser.add_argument("text",nargs="?",default="")
    a=parser.parse_args()
    if a.cmd=="check": return check()
    secure()
    if a.cmd=="start":
        if not (ROOT/"start-psyforge.sh").exists(): raise SystemExit("Неверный корень")
        if OUT.exists() and not (OUT/"clock.json").is_file() and any(OUT.iterdir()): raise SystemExit("Чужой каталог результатов")
        OUT.mkdir(exist_ok=True,parents=True)
        with (OUT/"clock.lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            if not (OUT/"clock.json").exists():
                t=time.time()
                save(OUT/"clock.json",dict(start=t,end=t+SPAN,deadline=human(t+SPAN)))
    if not (OUT/"clock.json").is_file(): raise SystemExit("Сначала start в Cursor")
    if a.cmd=="stop": (OUT/"STOP").touch()
    if a.cmd=="finish":
        if not (OUT/"RESULT.md").is_file(): raise SystemExit("Нет RESULT.md")
        (OUT/"FINISHED").touch()
    stage,left=status()
    if a.cmd=="note" and a.text.strip() and stage!="STOP":
        with (OUT/"worklog.jsonl").open("a",encoding="utf-8") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            f.write(json.dumps([human(time.time()),a.text],ensure_ascii=False)+"\n")
    print(stage, "Осталось",left//60,"мин",left%60,"с. Конец",read(OUT/"clock.json")["deadline"])
    print("OUT",OUT)
    log=OUT/"worklog.jsonl"
    if log.is_file(): print(*log.read_text().splitlines()[-4:],sep="\n")
    for filename in ["diagnosis.json","local-v11/progress.json"]:
        if (OUT/filename).is_file(): print(filename,(OUT/filename).read_text()[:750])
if __name__=="__main__": main()

