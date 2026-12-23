"""Measure isolated, optional secondary inference without changing the Studio service."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen, Request

MODEL="qwen2.5:7b-instruct"


def serve(models,work,port):
    manifest=Path("manifests/registry.ollama.ai/library/qwen2.5/7b-instruct")
    target=work/"models"
    (target/manifest).parent.mkdir(parents=True)
    shutil.copyfile(models/manifest,target/manifest)
    info=json.loads((target/manifest).read_bytes())
    (target/"blobs").mkdir()
    for layer in [info["config"],*info["layers"]]:
        name=layer["digest"].replace(":","-")
        if "/" in name or not name.startswith("sha256-"):
            raise ValueError(name)
        (target/"blobs"/name).symlink_to((models/"blobs"/name).resolve(strict=True))
    env=dict(os.environ,HOME=str(work),OLLAMA_MODELS=str(target),OLLAMA_HOST=f"127.0.0.1:{port}",
             OLLAMA_VULKAN="1",CUDA_VISIBLE_DEVICES="-1",ROCR_VISIBLE_DEVICES="-1",
             VK_DRIVER_FILES="/usr/share/vulkan/icd.d/nouveau_icd.json",
             OLLAMA_NOPRUNE="1",OLLAMA_NO_CLOUD="1",OLLAMA_NUM_PARALLEL="1")
    with (work/"server.log").open("w") as log:
        return subprocess.Popen(["ollama","serve"],env=env,stdout=log,stderr=log)


def measure(models,port=0,review=None,worker=None):
    with socket.socket() as test:
        test.bind(("127.0.0.1",port))
        port=test.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        server=serve(models,work,port)
        try:
            def call(path,payload=None):
                if server.poll() is not None:
                    raise RuntimeError("Второй процесс не запущен")
                req=Request(f"http://127.0.0.1:{port}/api/"+path,
                            json.dumps(payload).encode() if payload else None,
                            {"Content-Type":"application/json"})
                with urlopen(req,timeout=240) as r:
                    return json.load(r)
            for _ in range(60):
                log=(work/"server.log").read_text()
                if server.poll() is not None or "inference compute" in log:
                    break
                time.sleep(.5)
            gpu=[s for s in log.splitlines() if "inference compute" in s]
            print(json.dumps(gpu),flush=True)
            if len(gpu)!=1 or "vulkan" not in gpu[0].lower() or not any(x in gpu[0] for x in ("1060","GP106")):
                raise RuntimeError("Не подтверждена изоляция GTX 1060")
            if worker is not None:
                return worker(call,gpu[0])
            if review:
                from contextlib import closing
                from psyforge.studio import studies
                from .studio_review import rows,classify,compare
                study,seed,folder=review
                folder.mkdir(parents=True,exist_ok=True)
                with closing(studies.open_study(study.parent,study.stem)) as db:
                    table=rows(db,seed)
                started=time.monotonic()
                marks={}
                for key,row in table.items():
                    path=folder/(key+".json")
                    if path.exists():
                        marks[key]=json.loads(path.read_bytes())
                    else:
                        marks.update(classify({key:row},port))
                        with path.open("x") as stream:
                            json.dump(marks[key],stream,ensure_ascii=False)
                        print(len(marks),len(table),round(time.monotonic()-started,2),flush=True)
                result=compare(table,marks)
                result.update(model=MODEL,marks=marks,seed=seed,study=study.stem)
                (folder/"review.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
                print(result["hits"],result["kappa"])
                return
            for text in ["Давайте уточним время встречи.", "Поговорим завтра, сейчас я устал.", "Я ошибся, простите."]:
                r=call("generate",dict(model=MODEL,stream=False,keep_alive="2m",
                   prompt="Опиши одним предложением действие говорящего в этой фразе. "+text,
                   options=dict(num_ctx=2048,num_predict=32,temperature=0)))
                m=call("ps")["models"][0]
                print(json.dumps(dict(gpu_bytes=m["size_vram"],total_bytes=m["size"],
                  tokens=r["eval_count"],tokens_second=round(1e9*r["eval_count"]/r["eval_duration"],2),
                  seconds=round(r["total_duration"]/1e9,2),response=r["response"]),ensure_ascii=False),flush=True)
        except Exception:
            print((work/"server.log").read_text()[-1600:])
            raise
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=30)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("models",type=Path)
    parser.add_argument("--review",nargs=3,metavar=("STUDY","SEED","OUT"))
    args=parser.parse_args()
    task=args.review
    measure(args.models,review=(Path(task[0]),int(task[1]),Path(task[2])) if task else None)
