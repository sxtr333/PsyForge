"""Opt-in local Cursor follow-ups. No network, child processes or prompt logging."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / ".pf2-local"
STATE = LOCAL / "loop.json"
PROGRESS = LOCAL / "progress.json"
FOLLOW = ("PF2_CONTINUE. Продолжи по PF2/SPEC.md, PF_STATE.md и фактическому diff. "
          "Устрани следующий проверяемый пробел, выполни проверки и запиши прогресс. "
          "Не повторяй сданное. Уважай остановку, лимиты и блокеры. Никаких внешних API, загрузок и push.")


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 16384:
        return {}
    obj = json.loads(path.read_text(encoding="utf-8"))
    return obj if isinstance(obj, dict) else {}


def save(info):
    LOCAL.mkdir(exist_ok=True, mode=0o700)
    tmp = LOCAL / ("loop-" + os.urandom(8).hex())
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(info, f)
    tmp.replace(STATE)


def handle(kind, event):
    allow = {"continue": True} if kind == "prompt" else {}
    cid = event.get("conversation_id")
    if not cid or LOCAL.is_symlink() or STATE.is_symlink():
        return allow
    digest = hashlib.sha256(cid.encode()).hexdigest()
    info = read(STATE)
    now = time.time()
    active = info.get("cid") == digest
    if kind == "prompt":
        text = event.get("prompt", "").strip()
        if text.partition("\n")[0].strip() == "PF2_START":
            save(dict(cid=digest, expires=now + 4*3600, started=now, count=0))
        elif active and text != FOLLOW:
            STATE.unlink(missing_ok=True)
        return allow
    if kind != "stop" or not active:
        return allow
    if (event.get("status") != "completed" or now >= info["expires"]
            or info["count"] >= 5 or event.get("loop_count", 0) >= 5):
        STATE.unlink(missing_ok=True)
        return {}
    if event.get("generation_id") and info.get("last") == event["generation_id"]:
        return {}
    data = read(PROGRESS)
    if not data or PROGRESS.stat().st_mtime < info["started"] - 0.01:
        return {}
    if data.get("status") != "WORKING" or not data.get("next"):
        STATE.unlink(missing_ok=True)
        return {}
    signature = hashlib.sha256(json.dumps([data.get(k) for k in (
        "phase", "passed", "issue", "next")], sort_keys=True).encode()).hexdigest()
    if signature == info.get("signature"):
        STATE.unlink(missing_ok=True)
        return {}
    info.update(count=info["count"]+1, signature=signature, last=event.get("generation_id"))
    save(info)
    return {"followup_message": FOLLOW}


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv)>1 else ""
    try:
        answer = handle(command, json.load(sys.stdin))
    except Exception:
        answer = {"continue": True} if command == "prompt" else {}
    print(json.dumps(answer, ensure_ascii=False))
