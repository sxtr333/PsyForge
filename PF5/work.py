"""One PF5 clock, independent of PF150. No external process, network or automated access grants."""
import argparse, datetime, time, os, fcntl, hashlib, json
from pathlib import Path
kit=Path(__file__).resolve().parent
root=kit.parent
out=root/"runs/pf5-s01"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("cmd",choices=["check","start","status","note","finish","stop"])
    parser.add_argument("note",nargs="?",default="")
    a=parser.parse_args()
    if a.cmd=="check":
        for line in (kit/"SHA256SUMS").read_text().splitlines():
            sha,name=line.split("  ",1)
            if hashlib.sha256((kit/name).read_bytes()).hexdigest()!=sha: raise SystemExit("Повреждён файл "+name)
        print("PF5 KIT OK")
        for entry in ("start-psyforge.sh","psyforge/pf4/lab_launch.py","PsyForgeWhite/pf4_lab/lab_main.gd","tools/pf150_release.py"):
            print("OK" if (root/entry).is_file() else "Проверить путь",entry)
        print((kit/"PROMPT.txt").read_text())
        return
    if out.parent.is_symlink() or out.is_symlink() or not out.resolve().is_relative_to(root): raise SystemExit("Проверь каталог runs")
    clock=out/"clock.json"
    if a.cmd=="start":
        if not (root/"start-psyforge.sh").is_file(): raise SystemExit("Проверь корень")
        out.mkdir(exist_ok=True,parents=True)
        with (out/"clock.lock").open("a") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            if not clock.exists():
                if any(p.name!="clock.lock" for p in out.iterdir()):raise SystemExit("Каталог уже занят, не сбрасывай таймер")
                now=time.time()
                tmp=out/"clock.tmp"
                tmp.write_text(json.dumps(dict(start=now,end=now+9000)))
                tmp.replace(clock)
    if not clock.exists():raise SystemExit("Сначала start в Cursor")
    if a.cmd=="stop":(out/"STOP").touch()
    if a.cmd=="finish":
        if not (out/"RESULT.md").is_file():raise SystemExit("Нет RESULT.md")
        (out/"FINISHED").touch()
    t=json.loads(clock.read_text())
    left=int(t["end"]-time.time())
    stage="STOP" if left<=0 or left>9001 or (out/"STOP").exists() or (out/"FINISHED").exists() else ("FINAL" if left<=900 else "WORK")
    log=out/"progress.jsonl"
    if a.cmd=="note" and a.note and stage!="STOP":
        with log.open("a",encoding="utf-8") as f:
            fcntl.flock(f,fcntl.LOCK_EX)
            f.write(json.dumps([int(time.time()),a.note],ensure_ascii=False)+"\n")
    print(stage,"| до",datetime.datetime.fromtimestamp(t["end"]).astimezone().isoformat(timespec="seconds"),"| осталось",max(0,left)//60,"мин |",out)
    if log.exists(): print(*log.read_text().splitlines()[-4:],sep="\n")
if __name__=="__main__":main()

