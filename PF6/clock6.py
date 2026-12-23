"""Only manages deadline and journal. Does not launch Cursor."""
import argparse, datetime, time, fcntl, hashlib, json
from pathlib import Path
KIT=Path(__file__).resolve().parent
ROOT=KIT.parent
OUT=ROOT/"runs/pf6-first"
def secure():
    if OUT.parent.is_symlink() or OUT.is_symlink() or not OUT.resolve().is_relative_to(ROOT): raise SystemExit("Проверь каталог runs")
def state():
    secure()
    t=json.loads((OUT/"clock.json").read_text())
    left=int(t["end"]-time.time())
    stage="STOP" if left<=0 or left>10801 or (OUT/"STOP").exists() or (OUT/"FINISHED").exists() else ("FINAL" if left<=1200 else "WORK")
    return stage,left,t
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("cmd",choices=["check","start","status","note","finish","stop"])
    parser.add_argument("note",nargs="?",default="")
    a=parser.parse_args()
    if a.cmd=="check":
        for line in (KIT/"SHA256SUMS").read_text().splitlines():
            sha,name=line.split("  ",1)
            if hashlib.sha256((KIT/name).read_bytes()).hexdigest()!=sha: raise SystemExit("Повреждён файл "+name)
        print("PF6 KIT OK")
        for entry in ("start-psyforge.sh","psyforge","PsyForgeWhite","PF5"):
            print("OK" if (ROOT/entry).exists() else "Проверить путь",entry)
        print((KIT/"PROMPT.txt").read_text())
        return
    secure()
    clock=OUT/"clock.json"
    if a.cmd=="start":
        if not (ROOT/"start-psyforge.sh").is_file(): raise SystemExit("Проверь корень")
        OUT.mkdir(exist_ok=True,parents=True)
        with (OUT/"clock.lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            if not clock.exists():
                if any(p.name!="clock.lock" for p in OUT.iterdir()):raise SystemExit("Каталог уже занят, не сбрасывай таймер")
                now=time.time()
                tmp=OUT/"clock.tmp"
                tmp.write_text(json.dumps(dict(start=now,end=now+10800)))
                tmp.replace(clock)
    if not clock.exists():raise SystemExit("Сначала start в Cursor")
    if a.cmd=="stop":(OUT/"STOP").touch()
    if a.cmd=="finish":
        if not (OUT/"RESULT.md").is_file():raise SystemExit("Нет RESULT.md")
        (OUT/"FINISHED").touch()
    stage,left,t=state()
    log=OUT/"progress.jsonl"
    if a.cmd=="note" and a.note and stage!="STOP":
        with log.open("a",encoding="utf-8") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            f.write(json.dumps([int(time.time()),a.note],ensure_ascii=False)+"\n")
    print(stage,"| до",datetime.datetime.fromtimestamp(t["end"]).astimezone().isoformat(timespec="seconds"),"| осталось",max(0,left)//60,"мин |",OUT)
    if log.exists(): print(*log.read_text().splitlines()[-4:],sep="\n")
    if (OUT/"study"/"status.json").exists():print((OUT/"study"/"status.json").read_text()[:750])
if __name__=="__main__":main()
