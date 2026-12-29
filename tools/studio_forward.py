"""Record a prospective forecast before observations exist. Offline custody only."""
import argparse
from collections import Counter
from pathlib import Path
from tools import studio_holdout as h, studio_memory_control as memory, studio_screen as screen
from tools.studio_holdout import digest, read, write, require, sha, fields, ACTIONS
from tools import studio_intake as intake, studio_raters as raters

PLAN='368686383a82c52eaab1a9a37e20473990be08202e0972e0fe4cea2ba928d8da'
INPUT={'input.json','forward.json'}
PROGRAM=Path(__file__)


def versions():
    require(sha((memory.PROTOCOL.parent/'forward-plan.md').read_bytes())==PLAN)
    files=[PROGRAM,raters.FORM,memory.PROTOCOL,intake.PROTOCOL,screen.PLAN,
           screen.PLAN.with_name('screen-followup.md')]
    files.extend(Path(m.__file__) for m in (intake,raters,screen,screen.change,memory))
    return dict(h.sources(),**{p.name:sha(p.read_bytes()) for p in files})


def clean(folder,names):
    require(not folder.is_symlink() and {p.name for p in folder.iterdir()}==names)
    require(all(p.is_file() and not p.is_symlink() and p.stat().st_nlink==1 for p in folder.iterdir()))


def checked(path,key):
    obj=read(path)
    require(digest(obj)==key)
    return obj


def validate(data,ticket):
    fields(ticket,'stage design inputs documents intake plan programs controls')
    require(ticket['stage']=='forward-v1' and ticket['plan']==PLAN and ticket['programs']==versions())
    require(ticket['inputs']==digest(data))
    design=ticket['design']
    fields(design,'mode development test synthetic')
    fields(ticket['documents'],'source permission codebook protocol')
    require(type(design['synthetic']) is bool)
    h.check_input(data,design['mode'])
    screen.change.check_rows(data)
    for k in h.DOCS:
        h.hex64(ticket['documents'][k])
        if k!='protocol':
            require(ticket['documents'][k]==data[k])
    if ticket['intake'] is not None:
        h.hex64(ticket['intake'])
        require(design['mode']=='basic')
    for part in ('development','test'):
        require(type(design[part]) is int and len(data[part])==design[part])
        for row in data[part]:
            require(not any(screen.flags(text) for _,text in screen.fields(row)))
    require(ticket['controls']==digest(memory.controls(data)))
    return h.ENGINES[design['mode']]


def custody(c,key,*,empty):
    data,design=read(c/'input.json'),read(c/'design.json')
    names={'input.json','design.json',*(k+'.txt' for k in h.DOCS)}
    if key is not None:
        original,proof=intake.prepare(c,design)
        require(digest(original)==digest(data) and digest(proof)==key)
        checked(c/'intake.json',key)
        names.update((intake.HISTORY,intake.FUTURE,'intake.json'))
        if empty:
            blank=intake.table(intake.NEXT,[[r['id'],''] for r in data['test']])
            require((c/intake.FUTURE).read_bytes()==blank)
    ticket=dict(stage='forward-v1',design=design,inputs=digest(data),documents=h.documents(c),
                intake=key,plan=PLAN,programs=versions(),controls=digest(memory.controls(data)))
    validate(data,ticket)
    if empty:
        clean(c,names)
    return data,ticket


def export(c,p,key=None):
    require(not p.resolve().is_relative_to(c.resolve()))
    data,ticket=custody(c,key,empty=True)
    p.mkdir(mode=0o700)
    write(p/'input.json',data)
    return write(p/'forward.json',ticket)


def plan(data,ticket,api):
    engine=validate(data,ticket)
    return dict(stage='forward-v1',ticket=digest(ticket),model=engine.plan(data,api),
                rule='paired-brier-upper95-and-worst-leave-one-out-below-zero')


def register(p,ticket,api=h.basic.local):
    h.hex64(ticket)
    inputs=h.OperatorFiles(p,INPUT)
    obj=plan(inputs.load('input'),inputs.load('forward',ticket),api)
    return inputs.save('forward-plan.json',obj)


def predict(p,ticket,registration,api=h.basic.local):
    h.hex64(ticket)
    h.hex64(registration)
    inputs=h.OperatorFiles(p,INPUT|{'forward-plan.json'})
    data=inputs.load('input')
    public=inputs.load('forward',ticket)
    locked=inputs.load('forward-plan',registration)
    require(digest(plan(data,public,api))==registration)
    engine=h.ENGINES[public['design']['mode']]
    result=engine.forecast(data,locked['model'],api)
    require(digest(plan(data,public,api))==registration)
    return inputs.save('forward-prediction.json',dict(registration=registration,forecast=result))


def acknowledge(c,ticket,registration,prediction,key=None):
    _,public=custody(c,key,empty=True)
    require(digest(public)==ticket)
    for token in (registration,prediction):
        h.hex64(token)
    return write(c/'forward-ack.json',dict(public=public,registration=registration,prediction=prediction))


def outcome(c,ack,scan,jobs,review,marks):
    chain=checked(c/'forward-ack.json',ack)
    key=chain['public']['intake']
    data,public=custody(c,key,empty=False)
    require(digest(public)==digest(chain['public']))
    state=screen.verify(c,scan)
    require(state['snapshot']==read(c/'assignments.json')['snapshot'])
    labels=screen.check_labels(c,jobs,review)
    require(digest(labels)==marks)
    evidence=read(c/'evidence.json')
    source=None
    if key is not None:
        raw=(c/intake.FUTURE).read_bytes()
        rows=[row for _,row in intake.read_table(raw,intake.NEXT)]
        require(len(rows)==len(evidence) and dict(rows)==evidence)
        source=sha(raw)
    require(raters.snapshot(c)[0]==state['snapshot'])
    seal=dict(ack=ack,scan=scan,jobs=jobs,review=review,marks=marks,source=source,evidence=digest(evidence))
    return data,chain,labels,seal


def seal(c,ack,scan,jobs,review,marks):
    require(not any((c/n).exists() for n in ('forecast.json','forward-prediction.json','receipt.json')))
    return write(c/'forward-seal.json',outcome(c,ack,scan,jobs,review,marks)[3])


def evaluate(c,p,seal_key):
    locked=checked(c/'forward-seal.json',seal_key)
    data,chain,labels,proof=outcome(c,**{k:locked[k] for k in ('ack','scan','jobs','review','marks')})
    require(digest(proof)==seal_key)
    public=chain['public']
    design=public['design']
    clean(p,INPUT|{'forward-plan.json','forward-prediction.json'})
    checked(p/'forward.json',digest(public))
    checked(p/'input.json',digest(data))
    registration=checked(p/'forward-plan.json',chain['registration'])
    record=checked(p/'forward-prediction.json',chain['prediction'])
    require(record['registration']==chain['registration'])
    spec=registration['model']
    require(digest(plan(data,public,h.offline_api(spec,design['mode'])))==chain['registration'])
    forecast=record['forecast']
    require(digest(forecast['plan'])==digest(spec))
    require(forecast['base']==memory.distribution(Counter(r['action'] for r in data['development'])))
    if design['mode']=='panel':
        result=h.panel.score(forecast,digest(forecast),labels,digest(spec))
        for r in result['results'].values():
            r.pop('labels')
        primary=result['results'][spec['primary']]
        pred=forecast['results'][spec['primary']]
    else:
        primary=result=h.basic.score(forecast,digest(forecast),labels)
        primary.pop('labels')
        pred=forecast['predictions']
    truth,_=h.basic.check_labels(labels,pred)
    item=dict(plan=spec,base=forecast['base'],predictions=pred)
    sensitivity={r:h.basic.metrics(item,labels[r]['actions']) for r in ('first','second')}
    probs={k:memory.mix(forecast['base'],[int(i==v) for i in range(len(ACTIONS))]) for k,v in pred.items()}
    comparisons={k:memory.compare(probs,ref,truth,spec) for k,ref in memory.controls(data).items()}
    require(all(v['primary']==primary['brier'] for v in comparisons.values()))
    criterion=primary['interval'][1]<0 and primary['leave_one_out_max']<0
    status=('synthetic' if design['synthetic'] else
            'insufficient_outcome_variation' if len(set(truth.values()))<2 else 'requires_independent_review')
    return dict(stage='forward-v1',assessment=status,provenance_verified=False,timing_verified=False,
                seal=seal_key,prediction=chain['prediction'],registration=chain['registration'],
                numeric_criterion_met=criterion,primary_beats_base=None,result=result,
                labels_sensitivity=sensitivity,memory=comparisons)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    stages=parser.add_subparsers(dest='stage',required=True)
    for name,args in [('export','p'),('register','ticket'),('predict','ticket registration'),
                      ('acknowledge','ticket registration prediction'),('seal','ack scan jobs review marks'),
                      ('score','p seal')]:
        sub=stages.add_parser(name)
        sub.add_argument('root',type=Path)
        for field in args.split():
            sub.add_argument('--'+field,required=True,type=Path if field=='p' else str)
        if name in ('export','acknowledge'):
            sub.add_argument('--intake')
    a=parser.parse_args()
    if a.stage=='export':
        return export(a.root,a.p,a.intake)
    if a.stage=='register':
        return register(a.root,a.ticket)
    if a.stage=='predict':
        return predict(a.root,a.ticket,a.registration)
    if a.stage=='acknowledge':
        return acknowledge(a.root,a.ticket,a.registration,a.prediction,a.intake)
    if a.stage=='seal':
        return seal(a.root,a.ack,a.scan,a.jobs,a.review,a.marks)
    return write(a.root/'forward-score.json',evaluate(a.root,a.p,a.seal))


if __name__=='__main__':
    try:
        print(main())
    except (ValueError,KeyError,TypeError,AttributeError,OSError,IndexError):
        raise SystemExit('Проверьте этап, файлы, контрольные суммы и отсутствие данных будущего.') from None
