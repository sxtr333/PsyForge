"""Loopback-only studio. Each completed experiment is an immutable JSON replay."""
import argparse
import sqlite3
import zlib
import shutil
from contextlib import closing
from urllib.request import urlopen
import json
import os
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from psyforge.pf6.client_map import build_map, DATA, ROOT
from .model import trajectory
from . import studies, blind, patterns, jobs, actors, scale_status
from .protocols import GUIDES

STATIC = Path(__file__).parent / "static"
ARCHIVE = Path(os.environ.get("PF_STUDIO_HOME", ROOT / "runs" / "studio"))


def models():
    try:
        with urlopen("http://127.0.0.1:11434/api/tags",timeout=3) as response:
            return {item["name"]:item["digest"] for item in json.load(response)["models"]
                    if "cloud" not in item["name"].lower()}
    except (OSError,ValueError,TypeError,KeyError):
        return {}


queue=jobs.Queue(ARCHIVE,models)


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


def attach_prior(settings, body):
    if body.get("parent"):
        from .discovery import continuation
        if settings.get("order")!="discover":
            raise ValueError("Уберите ссылку на родительскую серию")
        with closing(studies.open_study(ARCHIVE/"series", body["parent"])) as db:
            studies.integrity(db)
            settings["prior"]=continuation(studies.manifest(db))


def save(run):
    key = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    run.update(id=key, date=datetime.now().strftime("%d.%m.%Y · %H:%M"))
    tmp = ARCHIVE / (key + ".tmp")
    tmp.write_bytes(encode(run))
    tmp.rename(tmp.with_suffix(".json"))
    return run


class Handler(BaseHTTPRequestHandler):
    def send(self, value, mime="application/json", status=200):
        data = value if isinstance(value, bytes) else encode(value)
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def valid(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin", "http://" + host) == "http://" + host

    def study(self,name):
        pieces=name.split("/")
        key=pieces[1]
        with closing(studies.open_study(ARCHIVE/"series", key)) as db:
            report=studies.manifest(db)
            if len(pieces)==2:
                return self.send(dict(report,compatible=report["sources"]==studies.sources(bool(report.get("model")))))
            if pieces[2]=="patterns":
                return self.send(patterns.report(db))
            if pieces[2]=="check":
                return self.send(studies.integrity(db))
            if pieces[2]=="sqlite":
                path=ARCHIVE/"series"/(key+".sqlite")
                self.send_response(200)
                self.send_header("Content-Disposition",f'attachment; filename="psyforge-{key[:10]}.sqlite"')
                self.send_header("Content-Type","application/vnd.sqlite3")
                self.send_header("Content-Length",str(path.stat().st_size))
                self.end_headers()
                with path.open("rb") as src:
                    return shutil.copyfileobj(src,self.wfile)
            if len(pieces)!=4 or pieces[2] not in studies.PARTS:
                raise FileNotFoundError
            part,fmt=pieces[2:]
            if fmt in ("csv","jsonl"):
                self.send_response(200)
                self.send_header("Content-Disposition",f'attachment; filename="psyforge-{key[:10]}-{part}.{fmt}"')
                self.send_header("Content-Type","text/csv; charset=utf-8" if fmt=="csv" else "application/x-ndjson")
                self.end_headers()
                for line in studies.download(db,part,fmt):
                    self.wfile.write(line)
                return
            seed=int(fmt)
            run=json.loads(studies.recording(db,part,seed))
            run.update(id=name,date=report["date"][:10],study=key,partition=part)
            return self.send(run)

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        url = urlsplit(self.path)
        name = url.path[1:] or "index.html"
        if name == "data":
            files = sorted(ARCHIVE.glob("*.json"), reverse=True)
            return self.send(dict(files=[f.stem for f in files], profile=build_map(), guides=GUIDES,
                                  document=json.loads((DATA / "document.json").read_text())))
        if name.startswith("run/") and name[4:] in {f.stem for f in ARCHIVE.glob("*.json")}:
            return self.send((ARCHIVE / (name[4:] + ".json")).read_bytes())
        if name=="example-input":
            return self.send(blind.EXAMPLE)
        if name=="example-labels":
            return self.send(blind.LABELS)
        if name=="scale-status":
            return self.send(scale_status.snapshot(ARCHIVE/"scale10"))
        if name=="jobs":
            return self.send(queue.listing())
        if name in ("symbols-association.json","symbols-early.json","symbols-late.json","symbols-order.json","symbols-course.json","positions-blind.json","positions-score.json","forced-blind.json","forced-score.json",
                    "empathy-summary.json","empathy-archive.json","empathy-new.json","empathy-roles.json","deepseek-cost.json"):
            path=ROOT/"docs"/"studio"/"v7"/name
            if not path.is_file():
                return self.send({"error":"Сводка пока не опубликована"},status=404)
            return self.send(path.read_bytes())
        if name=="models":
            return self.send(models())
        if name=="studies":
            return self.send(studies.listing(ARCHIVE/"series"))
        if name.startswith("study/"):
            try:
                return self.study(name)
            except FileNotFoundError:
                return self.send({"error":"Запись не найдена"},status=404)
            except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
                return self.send({"error":"Не удалось проверить сохранённые данные"},status=422)
            except (BrokenPipeError,ConnectionResetError):
                return
        if name in ("index.html", "app.js", "workspace.js", "research.js", "fielddata.js", "fieldstudies.js", "learning.js", "blind.js", "map.js", "room.js", "atlas.css", "atlas.js", "inner.js", "observations.js", "course7.js", "discovery.js", "three.js", "style.css"):
            mime = {"html":"text/html","js":"text/javascript","css":"text/css"}[name.split(".")[-1]]
            return self.send((STATIC / name).read_bytes(), mime)
        self.send_error(404)

    def do_POST(self):
        if not self.valid() or self.headers.get("Content-Type") != "application/json":
            return self.send_error(403)
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= (256000 if self.path in ("/predict","/reveal") else 1024):
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body,dict):
                raise TypeError
            if self.path=="/jobs":
                try:
                    if "command" in body:
                        return self.send(queue.control(body["id"],body["command"]))
                    settings=parameters(body)
                    settings.update(studies.configure(body))
                    series=body.get("series") is True
                    if series:
                        for k in ("window","order","endpoint"):
                            settings[k]=body[k]
                        attach_prior(settings,body)
                    else:
                        settings["repeats"]=1
                        settings["enable_transfer"]=not body.get("neutral")
                    return self.send(queue.start(settings,series,body.get("model",actors.DEFAULT)))
                except (ValueError,OSError) as exc:
                    return self.send({"error":str(exc) or "Проверьте параметры расчёта"},status=400)
            if self.path in ("/predict","/reveal"):
                folder=ARCHIVE/"forecasts"
                try:
                    if self.path=="/reveal":
                        return self.send(blind.reveal(folder,body["key"],body["labels"]))
                    if set(body)-{"items","seed","draws","variant","model"}:
                        raise ValueError("Исходы принимаются только после прогноза")
                    name=body.get("model")
                    stamp=None
                    if name:
                        stamp=models().get(name)
                        if not stamp:
                            raise ValueError("Локальная модель недоступна")
                        if queue.active:
                            raise ValueError("Дождитесь окончания расчёта или поставьте его на паузу.")
                    forecast=blind.predict(**body,model_digest=stamp)
                    key=blind.seal(folder,forecast)
                    return self.send(dict(key=key,count=len(forecast["predictions"]),example=forecast["example"]))
                except ValueError as exc:
                    return self.send(dict(error=str(exc)),status=400)
                except (OSError,KeyError,TypeError):
                    return self.send(dict(error="Проверьте входные файлы и доступность модели"),status=400)
            opts = parameters(body)
            opts.update(studies.configure(body))
        except (ValueError, KeyError, TypeError, OverflowError):
            return self.send({"error":"Проверьте параметры. Между периодами до и после курса нужен хотя бы один эпизод."},status=400)
        if self.path not in ("/new","/live","/series","/calculate"):
            return self.send_error(404)
        stream = self.path in ("/live","/calculate")
        if stream:
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def emit(event):
            self.wfile.write(encode(event) + b"\n")
            self.wfile.flush()

        def fail(msg):
            error={"error":msg}
            return emit(error) if stream else self.send(error,status=400)

        if self.path in ("/series","/calculate"):
            for name in ("endpoint","window","order"):
                if name in body:
                    opts[name]=body[name]
            try:
                attach_prior(opts,body)
                result=studies.create(ARCHIVE/"series",opts,emit if stream else None)
                return emit({"result":result}) if stream else self.send(result)
            except (BrokenPipeError,ConnectionResetError):
                return
            except ValueError as exc:
                return fail(str(exc))
            except (sqlite3.Error,OSError,zlib.error):
                return fail("Не удалось записать серию. Проверьте свободное место.")
        opts.pop("repeats")
        model=None
        if body.get("local"):
            available=models()
            model=body.get("model") or os.environ.get("PF_LOCAL_MODEL","qwen2.5:14b-instruct")
            if not isinstance(model,str) or model not in available:
                return fail("Локальная модель недоступна. Проверьте Ollama и список установленных моделей.")

        try:
            if model:
                actors.warm(model)
            run = trajectory(**opts, model=model, enable_transfer=not body.get("neutral"),
                             autonomous=body.get("local") == "agents", observe=emit if stream else None)
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.log_error("Model request failed (%s)", type(exc).__name__)
            error = {"error":"Не удалось получить решение Ollama. Проверьте локальную модель. Запись не создана."}
            return emit(error) if stream else self.send(error,status=502)
        run["sources"]=studies.sources()
        if model:
            run["model_digest"]=available[model]
        result = save(run)
        if stream:
            return emit({"saved":result["id"]})
        self.send(result)


def parameters(body):
    keys=("seed","count","variant","repeats")
    if any(type(body[k]) not in (int,str) for k in keys):
        raise ValueError
    opts = {k:int(body[k]) for k in keys}
    for k,low,high in [("count",1,100),("seed",0,10**9),("variant",-1,1),("repeats",1,50)]:
        if not low <= opts[k] <= high:
            raise ValueError
    return opts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    ARCHIVE.mkdir(exist_ok=True, parents=True)
    if not any(ARCHIVE.glob("*.json")):
        save(trajectory())
    server = ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(url,flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
