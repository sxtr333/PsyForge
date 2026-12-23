"""One-step paired intervention on the two recorded memory channels of the client."""
from collections import Counter
import argparse
from tools import studio_intentions as exp
from tools.studio_intentions import (actors, course, replay, local, DOCS, ROOT, MODEL, sha, save, encode,
                                     require, parse, Path, closing, deepcopy, patch, reproduce)
from psyforge.studio.mind import ACTIONS

PLAN='bb9b5a479fb3e1657d95b9f9cfa6953d87967b55d76187d23e26cd49484402ba'
FIXED='4d5a583eb373f92f2a6a2aab404185db2a81e30c87144208c63fc24bfdc8633a'
ECHO='что_я_сказал_на_встрече'
PLAN_FIELD='варианты_действий_из_опыта'


def inputs():
    require(sha((DOCS/'intentions-echo-plan.md').read_bytes())==PLAN)
    record=parse((DOCS/'intentions-fixed.json').read_bytes())
    original=exp.verify(record,FIXED)
    by_key={r['key']:r for r in original}
    cases=[by_key[r['pair']] for r in exp.output(original,record) if r['arm']=='B' and r['outcome']=='plan']
    require(sorted((r['method'],r['episode']) for r in cases)==[(2,5),(2,17)] and
            len({r['record'] for r in cases})==1)
    run=parse((ROOT/'runs/studio'/(cases[0]['record']+'.json')).read_bytes())
    require(run['seed']==74520)
    requests={}
    ask=actors.Interview.ask
    def capture(self,role,task,view,codes,seed):
        result=ask(self,role,task,view,codes,seed)
        if role=='Клиент' and list(codes)==list(ACTIONS):
            requests[result['draw']]=deepcopy(dict(task=task,view=view,codes=list(codes),seed=seed))
        return result
    with patch.object(actors.Interview,'ask',capture):
        require(reproduce(run)['created']==0)
    rows=[]
    for r in sorted(cases,key=lambda x:x['episode']):
        e=run['branches'][2]['episodes'][r['episode']-1]
        answer=e['exchange'][0]
        request=requests[answer['draw']]
        v=request['view']
        require(v[PLAN_FIELD]==[] and v[ECHO][-1]['words']==r['line'] and v[ECHO][-1]['day']==r['episode']-1)
        plan=record['answers'][r['key']]['B']
        rows.append(dict(episode=r['episode'],old={k:answer[k] for k in replay.ANSWER_KEYS},
                         request=request,plan=plan,digest=r['digest']))
    return rows


def variant(row,arm,step):
    require(arm in ('A','B','C','D') and step in range(5))
    req=deepcopy(row['request'])
    req['seed']+=10007*step
    view=req['view']
    plan=row['plan']
    if arm in ('B','C'):
        view[ECHO][-1].update(words=plan['line'],feeling=plan['feeling'])
    if arm=='D':
        view[ECHO].pop()
        if not view[ECHO]:
            del view[ECHO]
    if arm in ('C','D'):
        view[PLAN_FIELD]=[plan['line']]
    return req


def identity(rows):
    return dict(plan=PLAN,pairs=FIXED,inputs=sha(encode(rows)),program=sha(Path(__file__).read_bytes()),
                model=MODEL,digest=rows[0]['digest'])


def put(db,frame):
    require(set(frame)==set(replay.ANSWER_KEYS) and frame['role']=='Клиент' and frame['voice']=='Ollama'
            and frame['code'] in range(len(ACTIONS)) and frame['intent']==ACTIONS[frame['code']]
            and actors.clean(frame['line'])==frame['line'] and frame['feeling'] in actors.MOODS)
    data=actors.canonical(frame)
    key=frame['draw']
    db.execute('INSERT OR IGNORE INTO choices VALUES (?,?,?)',(key,data,actors.sha(key+data)))


def execute(rows,actor):
    outputs=[]
    for row in rows:
        for i in range(5):
            answers={a:actor.ask('Клиент',**variant(row,a,i)) for a in 'ABCD'}
            if not i:
                require(answers['A']==row['old'])
            outputs.append(dict(episode=row['episode'],step=i,answers=answers))
    return outputs


def predict(folder):
    rows=inputs()
    stamp=identity(rows)
    require([m['digest'] for m in local('tags')['models'] if m['name']==MODEL]==[stamp['digest']])
    stamp['runtime']=local('version')['version']
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    save(folder/'config.json',stamp)
    with closing(actors.Interview(folder/'choices.sqlite',MODEL,stamp['digest'])) as actor:
        for r in rows:
            put(actor.db,r['old'])
        actor.db.commit()
        return dict(stamp=stamp,results=execute(rows,actor))


def verify(data,key):
    require(sha(encode(data))==key)
    rows=inputs()
    require(data['stamp']==dict(**identity(rows),runtime=data['stamp']['runtime']))
    actor=actors.Interview(':memory:',MODEL,data['stamp']['digest'])
    with closing(actor.db) as store:
        for result in data['results']:
            for frame in result['answers'].values():
                put(store,frame)
        actor.db=replay.Lookup(store)
        actor.ready=True
        require(execute(rows,actor)==data['results'] and actor.reused==40 and actor.created==0)
    return rows


def blind(data,rows):
    events={r['episode']:r['request']['view']['ситуация'] for r in rows}
    return sorted([dict(id=sha(encode([v['draw'],PLAN]))[:12],event=events[r['episode']],line=v['line'])
                   for r in data['results'] for v in r['answers'].values()],key=lambda r:r['id'])


def compare(data,key):
    result={}
    for episode in (5,17):
        pairs=[r['answers'] for r in data['results'] if r['episode']==episode]
        result[str(episode)]=dict(
            decisions={a:dict(Counter(p[a]['intent'] for p in pairs)) for a in 'ABCD'},
            contrasts={a+b:{k:sum(p[a][k]!=p[b][k] for p in pairs) for k in ('line','code')}
                       for a,b in ('AB','BC','CD','AC')})
    return dict(fixed=key,per_episode=result)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--predict',type=Path)
    args.add_argument('--score')
    opts=args.parse_args()
    file=DOCS/'intention-echo-fixed.json'
    if opts.predict:
        print(save(file,predict(opts.predict)))
    elif opts.score:
        data=parse(file.read_bytes())
        rows=verify(data,opts.score)
        result=compare(data,opts.score)
        print(save(DOCS/'intention-echo-blind.json',blind(data,rows)))
        print(save(DOCS/'intention-echo-score.json',result),result)
    else:
        print(identity(inputs()))
