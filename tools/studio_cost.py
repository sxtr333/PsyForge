"""Reconstruct local Studio dialogue requests and price them offline, without API keys."""
import argparse
from collections import Counter
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from psyforge.studio import actors, replay, studies

PRICING = 'https://api-docs.deepseek.com/quick_start/pricing/'
# USD per million tokens, off-peak. Peak multiplier is two.
RATES = {
    'deepseek-flash': dict(miss=.15, hit=.003, output=.60),
    'deepseek-v4-pro': dict(miss=.66, hit=.022, output=1.98),
}
TOKENIZERS = {
    'deepseek-flash': ('DeepSeek-V4.1-Flash', 'c90dfa01249db1be4245780a052ede752e1361c612ac6d08e2bdada7d599476b'),
    'deepseek-v4-pro': ('DeepSeek-V4-Pro', '8f9f37ca37fdc4f5fd36d5cf4d3b0e8392edb4e894fd10cc0d70b4957c8633cf'),
}
CHAT_OVERHEAD = 8
OUTPUT_CAP = 240


def price(model, inputs, outputs, cached=0, peak=False):
    if not 0 <= cached <= inputs or outputs < 0:
        raise ValueError('Некорректное число токенов')
    r=RATES[model]
    total=(inputs-cached)*r['miss']+cached*r['hit']+outputs*r['output']
    return total*(2 if peak else 1)/1_000_000


def count_tokens(path, expected):
    from tokenizers import Tokenizer
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError('Контрольная сумма словаря не совпала')
    tokenizer=Tokenizer.from_str(data.decode())
    tokenizer.no_truncation()
    tokenizer.no_padding()
    @lru_cache(maxsize=256)
    def count(s):
        return len(tokenizer.encode(s,add_special_tokens=False).ids)
    return count


def messages(role,task,view,codes,reply):
    # A hypothetical JSON-mode adaptation of the Ollama schema. No hidden reasoning.
    system=(actors.SYSTEM+'\nВерни только JSON. Пример: {"line":"Можно уточнить?",'
            '"mood":"интерес","code":'+actors.canonical(codes[0])+'}. Допустимые mood: '+
            actors.canonical(actors.MOODS)+'. Для code выбери одно из действий в запросе.')
    prompt=actors.canonical(dict(роль=role,задача=task,известно=view,действия=codes))
    output=actors.canonical(dict(line=reply['line'],mood=reply['feeling'],code=reply['intent']))
    return system,prompt,output


class Meter:
    def __init__(self,count):
        self.count=count
        self.seen=set()
        self.tally=Counter()

    def add(self,role,task,view,codes,reply):
        self.tally['draws']+=1
        if reply['draw'] in self.seen:
            return
        self.seen.add(reply['draw'])
        n=reply['attempt']
        if type(n)!=int or not 1<=n<=3:
            raise ValueError('Некорректный счётчик попыток')
        system,prompt,output=messages(role,task,view,codes,reply)
        incoming=self.count(system)+self.count(prompt)+CHAT_OVERHEAD
        outgoing=self.count(output)
        self.tally.update(unique=1,retries=n-1,requests=n,inputs=n*incoming,outputs=n*outgoing,
                          retry_outputs=(n-1)*outgoing,successful_inputs=incoming,successful_outputs=outgoing)


def measure(path,counters):
    meters={name:Meter(counter) for name,counter in counters.items()}
    ask=actors.Interview.ask

    def track(actor,role,task,view,codes,seed):
        answer=ask(actor,role,task,view,codes,seed)
        for meter in meters.values():
            meter.add(role,task,view,codes,answer)
        return answer

    # CLI only. Lookup requires an archived answer and the transport is also disabled.
    with closing(studies.open_study(path.parent,path.stem)) as db:
        manifest=studies.manifest(db)
        studies.integrity(db)
        with patch.object(actors.Interview,'ask',track), patch.object(
                actors,'request',side_effect=RuntimeError('Генерация запрещена')):
            check=replay.reproduce(db)
    if check['generated'] or any(m.tally['unique']!=check['unique_draws'] or
                                 m.tally['draws']!=check['replays'] for m in meters.values()):
        raise ValueError('Не совпало число воспроизведённых решений')
    return dict(id=manifest['id'],fingerprint=manifest['fingerprint'],version=manifest['version'],
                model=manifest['model'],episodes=manifest['totals']['episodes'],
                meetings=manifest['totals']['meetings'],paired_validation=manifest['params']['repeats'],
                estimates={k:dict(m.tally) for k,m in meters.items()})


def estimate(model,tally):
    inputs,outputs=tally['inputs'],tally['outputs']
    off=price(model,inputs,outputs)
    return dict(**tally,off_peak_usd=off,peak_usd=2*off,
                with_half_input_cached_off_peak_usd=price(model,inputs,outputs,inputs//2),
                with_1000_extra_output_per_call_off_peak_usd=price(model,inputs,outputs+1000*tally['requests']),
                with_240_output_per_call_off_peak_usd=price(model,inputs,OUTPUT_CAP*tally['requests']))


def summary(records):
    if len({r['id'] for r in records})!=len(records) or not records:
        raise ValueError('Требуются различные серии')
    combined={}
    for model in RATES:
        counts=Counter()
        for r in records:
            counts.update(r['estimates'][model])
        combined[model]=estimate(model,counts)
    return dict(records=records,combined=combined,pricing=PRICING,prices_as_of='2026-12-22',
                peak_multiplier=2,off_peak_rates_per_million=RATES,chat_overhead=CHAT_OVERHEAD,
                estimated_not_billed=True,tokenizers={k:dict(repo='deepseek-ai/'+name,sha256=stamp)
                                                    for k,(name,stamp) in TOKENIZERS.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tokenizers',type=Path,help='Каталог файлов DeepSeek-V4.1-Flash.json и DeepSeek-V4-Pro.json')
    parser.add_argument('archives',type=Path,nargs='+')
    opts=parser.parse_args()
    counters={k:count_tokens(opts.tokenizers/(name+'.json'),stamp) for k,(name,stamp) in TOKENIZERS.items()}
    print(json.dumps(summary([measure(p,counters) for p in opts.archives]),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
