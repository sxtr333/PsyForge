"""Local PsyForge milestone log and optional Cursor hooks. Standard library only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from datetime import datetime
import fcntl

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
PRIVATE = ROOT / ".pf3-local"
DB = PRIVATE / "state.json"
CONF = ROOT / ".cursor/hooks.json"
MILESTONES = dict(C1="Оценка objects", C2="Серия 20+20",
                  C3="Три дня и память", C4="Сравнение в Godot",
                  C5="Проверка Qwen", C6="Ревью и запуск")
FOLLOW = ("PF3_CONTINUE. Прочитай PF3/SPRINT.md и вывод python3 PF3/drive.py status. "
          "Продолжай незакрытые задачи в рамках исходного поручения. Сначала проверь активные "
          "задачи и текущие файлы, не дублируй исполнителей. Сдай следующий проверяемый результат. "
          "Соблюдай лимиты и явную остановку. Никаких внешних API приложения, загрузок или push.")
COMMANDS = {"beforeSubmitPrompt": [{"command": "python3 -I PF3/drive.py prompt", "timeout": 4}],
            "stop": [{"command": "python3 -I PF3/drive.py end", "timeout": 4, "loop_limit": 8}]}


def write(path, data):
    if path.is_symlink():
        raise ValueError(f"Недопустимая ссылка {path}")
    tmp = path.with_name(path.name + "." + os.urandom(6).hex())
    with tmp.open("xb") as f:
        f.write(data)
    tmp.replace(path)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def setup(autoloop):
    if CONF.parent.is_symlink() or CONF.is_symlink() or (CONF.parent / "agents").is_symlink():
        raise ValueError("Ссылки .cursor не поддерживаются.")
    folder = CONF.parent / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    for p in sorted((KIT / "agents").glob("pf3-*.md")):
        dest = folder / p.name
        if not dest.exists() and not dest.is_symlink():
            with dest.open("xb") as f:
                f.write(p.read_bytes())
        elif dest.is_symlink() or dest.read_bytes() != p.read_bytes():
            print("Оставлена ваша версия", dest.name)
    print("Профили PF3 подготовлены. Код приложения и модели не изменены.")
    if not autoloop:
        return
    original = CONF.read_bytes() if CONF.is_file() else None
    try:
        cfg = json.loads(original) if original is not None else {"version": 1, "hooks": {}}
    except ValueError:
        print("hooks.json сохранён, работа без автопродолжений.")
        return
    if not isinstance(cfg, dict) or cfg.get("version") != 1 or not isinstance(cfg.get("hooks"), dict):
        print("Неизвестный формат hooks. Работа без автопродолжений.")
        return
    hooks = cfg["hooks"]
    if all(isinstance(hooks.get(k), list) and v[0] in hooks[k] for k, v in COMMANDS.items()):
        print("Автопродолжения PF3 уже установлены.")
        return
    # Merge only with the exact previous PF2 configuration or an empty hook map.
    pf2 = {"beforeSubmitPrompt": [{"command": "python3 -I PF2/loop.py prompt", "timeout": 4}],
           "stop": [{"command": "python3 -I PF2/loop.py stop", "timeout": 4, "loop_limit": 5}]}
    if hooks and hooks != pf2:
        print("Существующие нестандартные hooks сохранены. Автопродолжения PF3 не установлены.")
        return
    for key, items in COMMANDS.items():
        hooks.setdefault(key, []).extend(items)
    updated = encode(cfg)
    # Back up before installation, and restore only if the installed file still matches.
    write(PRIVATE / "hooks-backup.json", encode(dict(previous=original.hex() if original is not None else None,
                                                      installed=hashlib.sha256(updated).hexdigest())))
    write(CONF, updated)
    print("Установлен PF3_GO. До 8 продолжений за 4 часа, только в отмеченном чате.")


def unhook():
    bak = PRIVATE / "hooks-backup.json"
    if not bak.is_file() or bak.is_symlink() or not CONF.is_file() or CONF.is_symlink() or CONF.parent.is_symlink():
        return
    meta = json.loads(bak.read_bytes())
    if hashlib.sha256(CONF.read_bytes()).hexdigest() != meta["installed"]:
        print("Конфигурация менялась. Сохранена текущая версия.")
        return
    if meta["previous"] is None:
        CONF.unlink()
    else:
        write(CONF, bytes.fromhex(meta["previous"]))
    bak.unlink()
    print("Прежние настройки восстановлены.")


def load():
    if DB.is_symlink():
        raise ValueError("Ссылка на журнал не поддерживается.")
    if DB.is_file():
        return json.loads(DB.read_text(encoding="utf-8"))
    return {"gates": {}, "phase": "IDLE", "active": False, "calls": 0, "events": []}


def hook(state, kind, event):
    cid = event.get("conversation_id")
    default = {"continue": True} if kind == "prompt" else {}
    if not cid:
        return default
    ident = hashlib.sha256(cid.encode()).hexdigest()
    active = state.get("active") and state.get("owner") == ident
    now = time.time()
    if kind == "prompt":
        text = event.get("prompt", "").strip()
        if text.partition("\n")[0].strip() == "PF3_GO":
            # Never erase checkpoints or request counters when recovering a chat.
            if state.get("phase") == "DONE":
                return default
            if state.get("active") and state.get("owner") != ident and state.get("until",0)>now:
                return default
            state.update(owner=ident, phase="WORKING", active=True, count=0,
                         until=now+4*3600, last=None, previous=None)
        elif active and text != FOLLOW:
            state.update(active=False)
        return default
    if not active:
        return {}
    if (event.get("status") != "completed" or state.get("phase") != "WORKING"
            or state.get("until", 0) <= now or state.get("count", 0) >= 8
            or event.get("loop_count", 0) >= 8):
        state["active"] = False
        return {}
    gen = event.get("generation_id")
    if gen and state.get("last") == gen:
        return {}
    sig = hashlib.sha256(encode(state["gates"])).hexdigest()
    if sig == state.get("previous") or all(state["gates"].get(key, {}).get("status")=="PASS" for key in MILESTONES):
        state.update(active=False)
        return {}
    state.update(count=state["count"] + 1, last=gen, previous=sig)
    return {"followup_message": FOLLOW}


def fingerprint(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def proof(name):
    p = Path(name).resolve(strict=True)
    rel = p.relative_to(ROOT)
    if rel.parts[0] not in ("runs", "docs") or p.name.startswith(".") or not p.is_file() or not p.stat().st_size:
        raise ValueError("Ожидается непустой артефакт в runs/ или docs/.")
    return dict(file=str(rel), sha256=fingerprint(p))


def fresh(row):
    try:
        return proof(ROOT/row["file"])["sha256"] == row["sha256"]
    except (ValueError, KeyError, OSError):
        return False


def command(state, args):
    c = args.mode
    if c == "setup":
        setup(args.loop)
    elif c == "status":
        print("Статус", state["phase"], "| Автопродолжения",state.get("count",0),"/ 8",
              "| Локальные попытки",state["calls"],"/ 96")
        enabled = state.get("active") and state.get("until",0)>time.time()
        print("Автопродолжение до", datetime.fromtimestamp(state["until"]).strftime("%H:%M:%S")) if enabled else print("Автопродолжения не активны")
        for code, name in MILESTONES.items():
            row = state["gates"].get(code, {})
            print(code, name, "·", row.get("status","TODO") if not row or fresh(row) else "STALE",
                  row.get("file",""),row.get("note",""))
    elif c == "mark":
        row = dict(status=args.verdict, note=args.note, **proof(args.file))
        state["gates"][args.gate] = row
        print(args.gate, args.verdict, row["file"])
    elif c == "reserve":
        if args.n < 1 or state["calls"]+args.n > 96:
            raise ValueError("Лимит локальных генераций. Дополнительный запрос запрещён.")
        state["calls"] += args.n
        print("Учтено", state["calls"], "из 96")
    elif c in ("stop","unhook"):
        state.update(active=False)
        if c=="unhook":
            unhook()
        print("Автопродолжения PF3 отключены. Для остановки текущего хода нажми Stop в Cursor.")
    elif c == "finish":
        if args.result=="DONE" and not all(state["gates"].get(k,{}).get("status")=="PASS"
                and fresh(state["gates"][k]) for k in MILESTONES):
            raise ValueError("DONE требует шести актуальных подтверждений.")
        state.update(phase=args.result,active=False)
        print(args.result)
    elif c == "begin":
        if state["phase"]!="DONE":
            state["phase"]="WORKING"
        print(state["phase"])


def main():
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="mode",required=True)
    for mode in ("status","prompt","end","stop","unhook","begin"):
        subs.add_parser(mode)
    subs.add_parser("setup").add_argument("--loop",action="store_true")
    sub = subs.add_parser("mark")
    sub.add_argument("gate",choices=MILESTONES)
    sub.add_argument("verdict",choices=("WORKING","PASS","BLOCKED","FAIL"))
    sub.add_argument("file")
    sub.add_argument("--note",default="")
    subs.add_parser("reserve").add_argument("n",type=int)
    subs.add_parser("finish").add_argument("result",choices=("DONE","BLOCKED","PARTIAL","STOPPED"))
    args=parser.parse_args()
    is_hook=args.mode in ("prompt","end")
    event = json.load(sys.stdin) if is_hook else None
    lock=PRIVATE/"lock"
    if PRIVATE.is_symlink() or lock.is_symlink():
        raise ValueError("Ссылка вместо каталога состояния.")
    PRIVATE.mkdir(exist_ok=True,mode=0o700)
    with lock.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        state=load()
        before=encode(state)
        if is_hook:
            result=hook(state,args.mode,event)
        else:
            command(state,args)
        if encode(state)!=before:
            write(DB,encode(state))
        if is_hook:
            print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    try:
        main()
    except Exception as e:
        if len(sys.argv)>1 and sys.argv[1] in ("prompt","end"):
            print('{"continue":true}' if sys.argv[1]=="prompt" else '{}')
        else:
            raise SystemExit(str(e))
