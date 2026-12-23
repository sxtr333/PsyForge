"""Fresh input only until the response receipt has been saved."""
import argparse
from pathlib import Path
from tools import studio_stop_reader as reader
from tools.studio_stop_reader import MODEL,DOCS,encode,sha,parse,save,require,local,payload,fields
from psyforge.studio import course

PLAN='20bc52736b24dfa47a43f5cf97e0b21d33780d8f158b2b09a710c242f2646ee3'
PROGRAM='baaffe785e08d73b00925c2613441db2a5c54197db8a9f2dd67856febeb7632f'
DIGEST='7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6'
LINES='c58013f91d595ec67873687bdb46f28fcb1c7726cc76fe7d57efc4e594a1018b'
TARGET='a666371e71cb46210c34b5c2200be3a52aa16659b1b92366cb3f680874bf84ac'


def read_input():
    raw=(DOCS/'stop-unseen.json').read_bytes()
    require(sha(raw)==LINES and sha((DOCS/'stop-unseen-plan.md').read_bytes())==PLAN)
    require(sha(Path(reader.__file__).read_bytes())==PROGRAM)
    lines=parse(raw)
    require(len(lines)==len(set(lines))==32 and all(type(r) is str for r in lines))
    return lines


def predict(cache,api=local):
    lines=read_input()
    stamp=dict(plan=PLAN,program=PROGRAM,lines=LINES,labels=TARGET,digest=DIGEST,
               runtime=api('version')['version'],model=MODEL,code=sha(Path(__file__).read_bytes()))
    require([m['digest'] for m in api('tags')['models'] if m['name']==MODEL]==[DIGEST])
    cache.mkdir(exist_ok=True,parents=True,mode=0o700)
    save(cache/'config.json',stamp)
    rows=[]
    for line in lines:
        responses=[]
        for i in [0,1]:
            body=payload(line,i)
            h=sha(encode(body))
            path=cache/(h+'.json')
            if not path.exists():
                result=api('generate',body)
                require(result.get('model')==MODEL and result['done'] and result['done_reason']=='stop' and
                        0<result['prompt_eval_count']<4000)
                data=parse(result['response'])
                fields(data,'answer')
                require(data['answer'] in reader.OPTIONS)
                save(path,data)
            answer=parse(path.read_bytes())['answer']
            require(answer in reader.OPTIONS)
            responses.append(dict(prompt=h,stop=answer=='Да'))
        rows.append(responses)
    return dict(identity=stamp,rows=rows)


def score(record,key):
    from tools.studio_stops import ENGINE,CHECKS
    require(sha(encode(record))==key and sha(Path(course.__file__).read_bytes())==ENGINE)
    meta=record['identity']
    require(meta==dict(plan=PLAN,program=PROGRAM,lines=LINES,labels=TARGET,digest=DIGEST,
                       runtime=meta['runtime'],model=MODEL,code=sha(Path(__file__).read_bytes())))
    lines=read_input()
    for line,row in zip(lines,record['rows'],strict=True):
        require(len(row)==2 and all(r['prompt']==sha(encode(payload(line,i))) and type(r['stop']) is bool
                                    for i,r in enumerate(row)))
    lab=(DOCS/'stop-answers.json').read_bytes()
    require(sha(lab)==TARGET)
    y=parse(lab)
    require(len(y)==32 and all(type(v) is bool for v in y))
    p,q=zip(*([r['stop'] for r in row] for row in record['rows']))
    agreed=[a==b for a,b in zip(p,q)]
    old={r['line'].strip().casefold() for name in CHECKS for r in parse((DOCS/f'stop-{name}.json').read_bytes())}
    def errors(values):
        failures=[i for i,(pred,true) in enumerate(zip(values,y,strict=True),1) if pred!=true]
        misses=sum(y[i-1] for i in failures)
        return dict(missed=misses,false_stop=len(failures)-misses,errors=failures)
    return dict(predictions=key,n=len(y),positive=sum(y),same_text=sum(s.strip().casefold() in old for s in lines),
                agreement=sum(agreed),agreed_wrong=sum(a and b!=c for a,b,c in zip(agreed,p,y)),
                direct=errors(p),reverse=errors(q),rule=errors(list(map(course.asks_to_stop,lines))))


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--predict',type=Path)
    args.add_argument('--score')
    opts=args.parse_args()
    file=DOCS/'stop-unseen-blind.json'
    if opts.predict:
        print(save(file,predict(opts.predict)))
    elif opts.score:
        r=score(parse(file.read_bytes()),opts.score)
        print(save(DOCS/'stop-unseen-score.json',r),r)
