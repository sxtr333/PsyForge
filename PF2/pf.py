"""PsyForge. Run from the repository root with python3 PF2/pf.py --help."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
BASE = KIT / "White"
LIVE = ROOT / "PsyForgeWhite"
DEFAULT = ROOT / "runs/demo42/session.json"
CACHE = ROOT / ".pf2-local"
CONFIG = ROOT / ".cursor/hooks.json"


def fail(message):
    raise SystemExit(message)


def find_godot():
    override = os.getenv("GODOT_BIN")
    if override:
        exe = shutil.which(os.path.expanduser(override))
        if exe:
            return str(Path(exe).resolve())
        fail("Проверь GODOT_BIN. Нужен путь к исполняемому файлу Godot 4.")
    for name in ("godot4", "godot"):
        exe = shutil.which(name)
        if exe:
            probe = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=8)
            if probe.returncode == 0 and probe.stdout.strip().startswith("4."):
                return str(Path(exe).resolve())
    found = set()
    for folder in (Path.home(), Path.home() / "Downloads", Path.home() / "Загрузки",
                   Path.home() / "Applications", Path.home() / ".local/bin",
                   Path.home() / "Desktop", ROOT, Path("/opt")):
        for pattern in ("Godot_v4*-stable_linux.x86_64", "Godot*/Godot_v4*-stable_linux.x86_64"):
            for p in folder.glob(pattern):
                if p.is_file() and os.access(p, os.X_OK) and not p.is_symlink() and re.fullmatch(
                        r"Godot_v4\.[0-9]+(?:\.[0-9]+)?-stable_linux\.x86_64", p.name):
                    found.add(str(p.resolve()))
    if len(found) == 1:
        return found.pop()
    if found:
        print("\n".join(sorted(found)))
    fail('Укажи свой файл командой export GODOT_BIN="/полный/путь/к/Godot" или открой PF2/White/project.godot через Import.')


def project(base=False):
    return BASE if base or not (LIVE / "project.godot").is_file() else LIVE


def session_file(path):
    p = Path(path).expanduser().resolve()
    if p.is_dir():
        p = p / "session.json"
    if not p.is_file():
        fail(f"Нет записи {p}. Для ручной студии используй python3 PF2/pf.py studio")
    return p


def once(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as f:
            f.write(content)
        print("Создан", path.relative_to(ROOT))
    except FileExistsError:
        if path.is_file() and not path.is_symlink() and path.read_bytes() == content:
            print("Уже есть", path.relative_to(ROOT))
        else:
            print("Сохранён существующий файл без изменений", path.relative_to(ROOT))


def setup(loop):
    cursor = ROOT / ".cursor"
    if cursor.is_symlink() or (cursor / "agents").is_symlink() or CACHE.is_symlink():
        fail("Обнаружена символическая ссылка. Автоматическая установка пропущена.")
    for src in sorted((KIT / "agents").glob("pf2-*.md")):
        once(cursor / "agents" / src.name, src.read_bytes())
    if loop:
        once(CONFIG, (KIT / "hooks.example.json").read_bytes())
        if CONFIG.is_symlink() or not CONFIG.is_file() or CONFIG.read_bytes() != (KIT / "hooks.example.json").read_bytes():
            print("Автопродолжение не установлено. Чужой hooks.json сохранён. Основное ТЗ работает отдельно.")
        else:
            print("Локальный цикл включается только сообщением с первой строкой PF2_START.")
    print("Открой новый локальный Agent в корне проекта. Запрос см. PF2/START.md.")


def doctor():
    print("Корень", ROOT)
    for name in ("PF_STATE.md", ".venv/bin/python", "psyforge", "PsyForge3D/project.godot",
                 "PsyForgeWhite/project.godot", "runs/demo42/session.json", "PF2/White/project.godot"):
        print("есть " if (ROOT / name).exists() else "нет  ", name)
    try:
        exe = find_godot()
        print("Godot", exe, subprocess.check_output([exe, "--version"], text=True, timeout=8).strip())
    except (SystemExit, OSError, subprocess.SubprocessError) as err:
        print(err)
    print("Каталог весов доступен", Path("/mnt/oldssd/ai/ollama/models").is_dir())
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=3)
    try:
        conn.request("GET", "/api/tags")
        result = conn.getresponse()
        if result.status != 200:
            print("Ollama", result.status)
            return
        tags = json.loads(result.read(1048576))["models"]
        print("Имена из Ollama. Перед запуском проверь локальность весов.")
        for model in tags:
            print(ascii(model["name"]), str(model.get("digest", ""))[:12])
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        print("Локальный список Ollama недоступен.")
    finally:
        conn.close()


def inspect_session(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    a, b = [data["branches"][k] for k in ("A", "B")]
    if not a or len(a) != len(b):
        raise ValueError("Разные размеры A/B")
    return len(a) * 2


def check(only_base=False):
    exe = find_godot()
    reports = []
    def test(name, cmd, expected, time_limit=90):
        print("Проверка", name, flush=True)
        started = time.monotonic()
        try:
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                               timeout=time_limit, errors="replace")
            log = r.stdout + "\n" + r.stderr
            good = r.returncode == 0 and all(m in log for m in expected) and not re.search(
                r"(?m)^\s*(?:SCRIPT ERROR|ERROR):", log)
            if name == "unittest":
                good = good and bool(re.search(r"Ran [1-9]\d* tests?\b", log))
            if not good:
                print(log[-2200:])
            else:
                print("OK", name, log.strip()[-200:])
        except (OSError, subprocess.TimeoutExpired) as e:
            print(e)
            good = False
        reports.append((name, good, round(time.monotonic()-started, 2)))

    for path in (BASE / "session.json", KIT / "reference/ten.json"):
        test("baseline/" + path.name, [exe, "--headless", "--path", str(BASE), "-s", "test.gd", "--",
             "--session=" + str(path)], ["OBJECTS OK", "REPLAY OK " + str(inspect_session(path))])
    if not only_base:
        py = ROOT / ".venv/bin/python"
        test("unittest", [str(py) if py.is_file() else sys.executable, "-m", "unittest",
             "discover", "-s", "tests"], ["OK"], 300)
        if not (LIVE / "verify_pf2.gd").is_file():
            reports.append(("Требуется PsyForgeWhite/verify_pf2.gd", False, 0))
        else:
            paths = [BASE / "session.json", KIT / "reference/ten.json"]
            if DEFAULT.is_file():
                paths.append(DEFAULT)
            for path in paths:
                test("live/" + str(path.relative_to(ROOT)),
                     [exe, "--headless", "--path", str(LIVE), "-s", "verify_pf2.gd", "--",
                      "--session=" + str(path)], ["PF2 REPLAY OK " + str(inspect_session(path))])
        if not (ROOT / "tools/pf2_accept.py").is_file():
            reports.append(("Требуется tools/pf2_accept.py", False, 0))
        else:
            test("accept", [str(py) if py.is_file() else sys.executable, "tools/pf2_accept.py",
                            "--offline"], ["PF2 OFFLINE OK"], 480)
    for name, ok, seconds in reports:
        print("PASS" if ok else "FAIL", name, seconds)
    if not all(row[1] for row in reports):
        raise SystemExit(1)


def capture(path, base=False):
    scene = project(base)
    if not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY"):
        fail("Нет графического сеанса. Для снимков запусти команду на рабочем столе Ubuntu.")
    dest = ROOT / "runs" / "pf2-captures"
    dest.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="ui-", dir=dest))
    sess = session_file(path)
    spatial = sess.parent / "spatial.json"
    for size in ("1152x720", "1920x1080"):
        cmd = [find_godot(), "--path", str(scene), "--resolution", size,
               "-s", "capture_pf2.gd", "--", "--session=" + str(sess),
               "--capture-dir=" + str(out), "--label=" + size]
        if spatial.is_file():
            cmd.append("--spatial=" + str(spatial.resolve()))
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=75)
        print(r.stdout, r.stderr)
        if r.returncode or "PF2 CAPTURE OK" not in r.stdout or "ERROR:" in r.stdout+r.stderr:
            fail("Ошибка захвата. Неполные файлы в " + str(out))
        for mode in ("studio","A","B","top"):
            png = (out / (size + "-" + mode + ".png")).read_bytes()
            dims = (int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big"))
            if png[:8] != b"\x89PNG\r\n\x1a\n" or min(dims) < 400:
                fail("Недопустимый PNG")
            print(mode, "фактический размер буфера", dims)
    print("Открой и сравни снимки", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("setup").add_argument("--loop", action="store_true")
    for mode in ("view", "studio", "capture", "check"):
        sub = subs.add_parser(mode)
        sub.add_argument("--base", action="store_true")
        if mode in ("view", "capture"):
            sub.add_argument("session", nargs="?", default=DEFAULT)
    for mode in ("doctor", "stop", "unhook"):
        subs.add_parser(mode)
    args = parser.parse_args()
    if args.cmd == "setup":
        setup(args.loop)
    elif args.cmd == "doctor":
        doctor()
    elif args.cmd == "check":
        check(args.base)
    elif args.cmd == "capture":
        capture(args.session, args.base)
    elif args.cmd in ("stop", "unhook"):
        if CACHE.is_symlink():
            fail("Ссылка .pf2-local не поддерживается.")
        (CACHE / "loop.json").unlink(missing_ok=True)
        print("Автопродолжения отключены. Запущенную задачу останавливает Stop в Cursor.")
        if args.cmd == "unhook" and CONFIG.is_file() and not CONFIG.is_symlink() and not CONFIG.parent.is_symlink():
            if CONFIG.read_bytes() == (KIT / "hooks.example.json").read_bytes():
                CONFIG.unlink()
                print("Снят обработчик PF2.")
            else:
                print("Чужая конфигурация сохранена.")
    else:
        scene = project(args.base)
        cmd = [find_godot(), "--path", str(scene)]
        if args.cmd == "view":
            cmd += ["--", "--session=" + str(session_file(args.session))]
        print("Открываю", scene, flush=True)
        raise SystemExit(subprocess.call(cmd, cwd=ROOT))


if __name__ == "__main__":
    main()
