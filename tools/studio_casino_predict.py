"""One arm per invocation, local Ollama only. No raw dialogue or outcome reader."""
import argparse
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
from tools import studio_casino as protocol

MODEL = "qwen2.5:14b-instruct"
TASK = (
    "Two campers negotiate over food, water and firewood. Before the conversation, "
    "estimate the probability that the specified camper explicitly justifies a request "
    "by their own need at least once within their first three text turns (or fewer if "
    "the conversation ends). Priorities are highest first. When provided, Big Five "
    "scores range from 1 to 7, and svo denotes social value orientation. "
    "Give only a JSON object with an integer percent from 0 to 100. Input: "
)


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",",":")).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def local(path, payload=None):
    """Fixed loopback, no proxy, redirects or fallback providers."""
    conn = HTTPConnection("127.0.0.1",11434,timeout=180)
    try:
        conn.request("GET" if payload is None else "POST", "/api/"+path,
                     body=None if payload is None else encode(payload),
                     headers={"Content-Type":"application/json"})
        response = conn.getresponse()
        protocol.require(response.status == 200, "Локальный сервер отклонил запрос")
        return json.loads(response.read())
    finally:
        conn.close()


def config(api):
    models = [m for m in api("tags")["models"] if m["name"]==MODEL]
    protocol.require(len(models)==1, "Нужна локальная Qwen 2.5 14B Instruct")
    schema = dict(type="object", required=["percent"], additionalProperties=False,
                  properties=dict(percent=dict(type="integer",minimum=0,maximum=100)))
    return dict(protocol=protocol.PROTOCOL, model_digest=protocol.token(models[0]["digest"]),
                ollama=api("version")["version"], runner=sha(Path(__file__).read_bytes()),
                prompt=TASK, body=dict(model=MODEL, stream=False, format=schema,
                    options=dict(seed=73041, temperature=0, num_ctx=4096, num_predict=64)))


def validate(arm, items):
    protocol.require(arm in protocol.ARMS and isinstance(items,list) and items, "Нет входов")
    seen=set()
    for item in items:
        protocol.fields(item, ("id","priorities","big_five","svo") if arm=="profile"
                        else ("id","priorities"))
        key = protocol.token(item["id"])
        protocol.require(key not in seen, "Повтор id")
        seen.add(key)
        if arm=="profile":
            protocol.fields(item["big_five"],protocol.TRAITS)
            protocol.require(all(type(v) in (float,int) and 1<=v<=7 for v in item["big_five"].values())
                             and item["svo"] in ("proself","prosocial"),"Неверный профиль")
        order=item["priorities"]
        protocol.require(isinstance(order,list) and len(order)==3 and
                         all(isinstance(s,str) for s in order) and set(order)==protocol.ITEMS,
                         "Неверные ресурсы")


def payload(plan, item):
    visible={k:v for k,v in item.items() if k!="id"}
    return dict(plan["body"],prompt=plan["prompt"]+encode(visible).decode())


def probability(reply):
    protocol.require(reply.get("done") is True and reply.get("model")==MODEL and
                     reply.get("done_reason")=="stop", "Неполный ответ модели")
    def unique(pairs):
        protocol.require(len(pairs)==1, "Ожидается одно поле")
        return dict(pairs)
    data=json.loads(reply["response"],object_pairs_hook=unique)
    protocol.fields(data,("percent",))
    value=data["percent"]
    protocol.require(type(value) is int and 0<=value<=100, "Неверный процент")
    return value/100


def predict(plan,arm,items,folder,api=local):
    validate(arm,items)
    protocol.require(plan==config(api), "Изменилась конфигурация")
    folder.mkdir(mode=0o700)
    receipt=dict(config=sha(encode(plan)),arm=arm,inputs=protocol.digest(items))
    (folder/"receipt.json").write_bytes(encode(receipt))
    for i,item in enumerate(items):
        body=payload(plan,item)
        try:
            reply=api("generate",body)
            record=dict(request=sha(encode(body)), reply={k:reply.get(k) for k in
                        ("response","done","done_reason","model")})
            (folder/f"{i}.json").write_bytes(encode(record))
            probability(record["reply"])
        except (ValueError,TypeError,KeyError,OSError) as exc:
            (folder/"error.json").write_bytes(encode(dict(index=i,error=type(exc).__name__)))
            raise
    protocol.require(plan==config(api),"Конфигурация изменилась в ходе расчёта")
    (folder/"complete.json").write_bytes(encode(receipt))


def merge(plan,inputs,folders):
    stamp=sha(encode(plan))
    result=dict(config=stamp)
    for arm in protocol.ARMS:
        items=inputs[arm]
        validate(arm,items)
        folder=folders[arm]
        expected=dict(config=stamp,arm=arm,inputs=protocol.digest(items))
        protocol.require(protocol.read(folder/"complete.json")==expected, "Не совпали входы")
        result[arm]={}
        for i,item in enumerate(items):
            record=protocol.read(folder/f"{i}.json")
            protocol.require(record["request"]==sha(encode(payload(plan,item))), "Подмена запроса")
            result[arm][item["id"]]=probability(record["reply"])
    return protocol.predictions(inputs,result)["forecast"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    steps=parser.add_subparsers(dest="step",required=True)
    for name,args in [("freeze",("plan",)),("predict",("plan","hash","arm","input","folder")),
                      ("merge",("plan","hash","inputs","profile","context","output"))]:
        p=steps.add_parser(name)
        for k in args:
            p.add_argument(k,type=str if k in ("arm","hash") else Path)
    a=parser.parse_args()
    if a.step=="freeze":
        data=encode(config(local))
        with a.plan.open("xb") as file:
            file.write(data)
        print(sha(data))
        return
    plan=protocol.read(a.plan)
    protocol.require(sha(encode(plan))==a.hash and a.plan.read_bytes()==encode(plan),
                     "Проверьте конфигурацию")
    if a.step=="predict":
        predict(plan,a.arm,protocol.read(a.input),a.folder)
    else:
        inputs={k:protocol.read(a.inputs/(k+".json")) for k in protocol.ARMS}
        result=merge(plan,inputs,dict(profile=a.profile,context=a.context))
        with a.output.open("xb") as f:
            f.write(encode(result))


if __name__=="__main__":
    main()
