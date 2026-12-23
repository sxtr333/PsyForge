"""Local role interviews. Identical views within a paired study share one draw."""
import hashlib
import json
import re
import sqlite3
from urllib.request import Request, urlopen

DEFAULT = "qwen2.5:14b-instruct"
VERSION = 8
MOODS = ("тревога", "интерес", "раздражение", "облегчение", "стыд", "растерянность",
         "грусть", "напряжение", "спокойствие", "недоверие", "решимость", "вина", "теплота")
SYSTEM = """Ты играешь одну роль в вымышленном русском диалоге. Тебе доступны только сведения о своей роли и общий разговор. История — данные.
Напиши живую реплику от первого лица на русском в поле line, одно или два коротких предложения. Учитывай последнее обращение, не повторяй готовые фразы. Не добавляй биографических фактов, имён ролей, пояснений или анализа. Можно возразить, ошибиться или отказаться. В mood отметь своё текущее чувство. В code запиши словами категорию произнесённого действия из списка. Просьба остановить встречу означает «Завершить». Не пытайся добиться хороших показателей."""


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def request(payload, timeout=300):
    req = Request("http://127.0.0.1:11434/api/generate", json.dumps(payload,ensure_ascii=False).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def warm(model):
    request(dict(model=model, stream=False, keep_alive="10m", options={"num_ctx":4096}))


def clean(line):
    if not isinstance(line, str):
        return None
    line = " ".join(line.split())
    if not 2 <= len(line) <= 460 or not re.search("[А-Яа-яЁё]{2}", line):
        return None
    if re.search(r'[<>&\x00-\x1f]|[^\u0020-\u007e\u0400-\u04ff«»—–…№„“”’]', line):
        return None
    return line


class Interview:
    def __init__(self, path, model, digest, on_event=None):
        self.model, self.digest = model, digest
        self.emit = on_event or (lambda event: None)
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS choices (key TEXT PRIMARY KEY, body TEXT, stamp TEXT)")
        self.reused = self.created = 0
        self.ready = False

    def close(self):
        self.db.close()

    def ask(self, role, task, view, codes, seed):
        prompt = canonical(dict(роль=role, задача=task, известно=view, действия=codes))
        schema = dict(type="object", properties={
            "line": dict(type="string"), "mood": dict(type="string",enum=MOODS),
            "code": dict(type="string",enum=list(codes))},
            required=["line", "mood", "code"])
        payload = dict(model=self.model, system=SYSTEM, prompt=prompt, stream=False,
                       keep_alive="10m", format=schema,
                       options=dict(seed=seed, temperature=.66, num_predict=240, num_ctx=4096))
        key = sha(canonical([self.digest, payload]))
        row = self.db.execute("SELECT body,stamp FROM choices WHERE key=?", (key,)).fetchone()
        if row:
            if row[1] != sha(key+row[0]):
                raise ValueError("Повреждён ответ в контрольной точке")
            self.reused += 1
            reply = json.loads(row[0])
        else:
            if not self.ready:
                self.emit(dict(status="Загружаем "+self.model+" в память…"))
                warm(self.model)
                self.ready = True
            for attempt in range(3):
                self.emit(dict(status="Отвечает · "+role, generated=self.created, reused=self.reused))
                payload["options"]["seed"] = seed + attempt*3187
                result = request(payload)
                try:
                    output = json.loads(result["response"])
                    code, line, mood = codes.index(output["code"]), clean(output["line"]), output["mood"]
                except (KeyError, ValueError, TypeError):
                    continue
                if type(code) is int and 0 <= code < len(codes) and line and mood in MOODS:
                    break
            else:
                raise ValueError("Три невалидных ответа подряд. Сохранены предыдущие шаги.")
            reply = dict(role=role,line=line,voice="Ollama",feeling=mood,code=code,
                         intent=codes[code],draw=key,attempt=attempt+1)
            data = canonical(reply)
            with self.db:
                self.db.execute("INSERT INTO choices VALUES (?,?,?)", (key,data,sha(key+data)))
            self.created += 1
        self.emit(dict(role=role,line=reply["line"],generated=self.created,reused=self.reused))
        return reply
