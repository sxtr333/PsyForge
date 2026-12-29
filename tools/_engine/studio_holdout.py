"""Custodian-side lock and offline scoring for independent histories.

Only the de-identified input and public receipt go to the forecasting machine.
The custodian must retain the three receipts independently in chronological order.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import secrets

from tools import studio_person_panel as panel, studio_trajectories as basic
from tools.studio_trajectories import ACTIONS, fields, require, parse, encode, sha

ENGINES={'basic':basic,'panel':panel}
DOCS=('source','permission','codebook','protocol')
VERSION=1


def read(path):
    return parse(path.read_bytes())


def write(path,value):
    raw=encode(value)
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(raw)
    return sha(raw)


def digest(value):
    return sha(encode(value))


def hex64(value):
    require(type(value) is str and re.fullmatch('[a-f0-9]{64}',value))


def documents(root):
    hashes={}
    for name in DOCS:
        content=(root/(name+'.txt')).read_bytes()
        require(content.strip(),'Пустой документ')
        hashes[name]=sha(content)
    require(len(set(hashes.values()))==len(DOCS),'Повтор документа')
    return hashes


def check_input(data,mode):
    require(mode in ENGINES)
    ENGINES[mode].validate(data)
    for k in ('family','subject','id'):
        ids=[row[k].casefold() for part in ('development','test') for row in data[part]]
        require(len(set(ids))==len(ids),'Возможный повтор идентификатора')


def receipt(data,labels,docs,design,nonce):
    fields(design,'mode development test synthetic')
    fields(docs,'source permission codebook protocol')
    hex64(nonce)
    check_input(data,design['mode'])
    require(type(design['synthetic']) is bool)
    for k in ('development','test'):
        require(type(design[k]) is int and design[k]==len(data[k]),'Размер выборки не совпадает с заявленным')
    for k in DOCS:
        hex64(docs[k])
        if k!='protocol':
            require(docs[k]==data[k],'Контрольная сумма документа не совпала')
    basic.check_labels(labels,[row['id'] for row in data['test']])
    public=dict(version=VERSION,inputs=digest(data),documents=docs,design=design)
    return dict(**public,commitment=digest(dict(**public,nonce=nonce,labels=labels)))


def check_receipt(data,public,checksum):
    require(digest(public)==checksum,'Квитанция хранителя изменилась')
    fields(public,'version inputs documents design commitment')
    fields(public['documents'],'source permission codebook protocol')
    fields(public['design'],'mode development test synthetic')
    hex64(public['commitment'])
    require(public['version']==VERSION and public['inputs']==digest(data),'Изменились входы')
    mode=public['design']['mode']
    check_input(data,mode)
    for k in DOCS:
        hex64(public['documents'][k])
        if k!='protocol':
            require(public['documents'][k]==data[k])
    for k in ('development','test'):
        require(len(data[k])==public['design'][k])
    return ENGINES[mode]


def sources():
    path=Path(__file__)
    return {**panel.sources_digest(),path.name:sha(path.read_bytes())}


def register(data,public,checksum,api):
    engine=check_receipt(data,public,checksum)
    return dict(receipt=checksum,sources=sources(),model_plan=engine.plan(data,api),
                rule='paired-brier-upper95-and-worst-leave-one-out-below-zero',
                labels='two-independent-plus-adjudication',missing='reject')


def predict(data,public,checksum,plan,registration,api):
    require(digest(plan)==registration,'Подмена регистрации')
    require(register(data,public,checksum,api)==plan,'Изменились входы или расчёт')
    engine=ENGINES[public['design']['mode']]
    forecast=engine.forecast(data,plan['model_plan'],api)
    require(sources()==plan['sources'],'Версия изменилась во время выполнения')
    return dict(registration=registration,forecast=forecast)


def offline_api(spec,mode):
    """Rebuild the registered plan on the custodian machine without running Ollama."""
    models=spec['models'] if mode=='panel' else {basic.MODEL:spec['weights']}
    def recorded(endpoint):
        if endpoint=='tags':
            return dict(models=[dict(name=k,digest=v) for k,v in models.items()])
        require(endpoint=='version')
        return dict(version=spec['ollama'])
    return recorded


def score(data,labels,docs,design,nonce,checksum,plan,registration,record,key):
    public=receipt(data,labels,docs,design,nonce)
    require(digest(public)==checksum,'Исходы, разметка, документы или выборка изменились')
    require(digest(plan)==registration and record['registration']==registration,'Подмена регистрации')
    require(digest(record)==key,'Подмена прогноза')
    mode=design['mode']
    spec=plan['model_plan']
    require(plan==register(data,public,checksum,offline_api(spec,mode)),'Неверная версия или план')
    forecast=record['forecast']
    require(spec==forecast['plan'],'Другой план в прогнозе')
    counts=Counter(r['action'] for r in data['development'])
    require(forecast['base']==[counts[a]/len(data['development']) for a in ACTIONS],'Изменилась частотная база')
    if mode=='panel':
        result=panel.score(forecast,digest(forecast),labels,digest(spec))
        for arm in result['results'].values():
            arm.pop('labels')
        primary=result['results'][spec['primary']]
        pred=forecast['results'][spec['primary']]
    else:
        primary=result=basic.score(forecast,digest(forecast),labels)
        primary.pop('labels')
        pred=forecast['predictions']
    primary_record=dict(plan=spec,base=forecast['base'],predictions=pred)
    sensitivity={r:basic.metrics(primary_record,labels[r]['actions']) for r in ('first','second')}
    outcomes,_=basic.check_labels(labels,pred)
    multiple=len(set(outcomes.values()))>1
    criterion=primary['interval'][1]<0 and primary['leave_one_out_max']<0
    status=('synthetic' if design['synthetic'] else
            'insufficient_outcome_variation' if not multiple else 'requires_independent_review')
    return dict(receipt=checksum,registration=registration,forecast_key=key,
                assessment=status,provenance_verified=False,numeric_criterion_met=criterion,
                primary_beats_base=None,labels_sensitivity=sensitivity,result=result)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    stages=parser.add_subparsers(dest='stage',required=True)
    for name in ('seal','register','predict','score'):
        step=stages.add_parser(name)
        step.add_argument('folder',type=Path)
        if name!='seal':
            step.add_argument('--receipt',required=True)
        if name in ('predict','score'):
            step.add_argument('--registration',required=True)
        if name=='score':
            step.add_argument('--key',required=True)
    args=parser.parse_args()
    root=args.folder
    data=read(root/'input.json')
    if args.stage in ('seal','score'):
        labels=read(root/'labels.json')
        docs=documents(root)
        design=read(root/'design.json')
        if args.stage=='seal':
            nonce=secrets.token_hex(32)
            public=receipt(data,labels,docs,design,nonce)
            require(not (root/'receipt.json').exists(),'Квитанция уже создана')
            write(root/'private.json',dict(nonce=nonce))
            return write(root/'receipt.json',public)
        report=score(data,labels,docs,design,read(root/'private.json')['nonce'],args.receipt,
                     read(root/'plan.json'),args.registration,read(root/'forecast.json'),args.key)
        return write(root/'score.json',report)
    public=read(root/'receipt.json')
    for name in ('private.json','labels.json','source.txt','permission.txt','protocol.txt','codebook.txt'):
        require(not (root/name).exists(),'Для прогноза нужна отдельная папка без закрытых материалов')
    if args.stage=='register':
        return write(root/'plan.json',register(data,public,args.receipt,basic.local))
    require(not (root/'forecast.json').exists(),'Прогноз уже сохранён')
    output=predict(data,public,args.receipt,read(root/'plan.json'),args.registration,basic.local)
    return write(root/'forecast.json',output)


if __name__=='__main__':
    print(main())
