"""Custodian-only, two-stage intake for observations in the basic holdout design."""
import argparse
import csv
import io
import os
from pathlib import Path
import re
import unicodedata

from tools import studio_holdout as h, studio_raters as raters
from tools.studio_trajectories import ACTIONS, require, token

HISTORY='истории.csv'
FUTURE='наблюдения.csv'
HEAD=['Группа','Случай','Семья','Человек','День','Этап','Ситуация','Действие']
NEXT=['Случай','Наблюдаемый поступок']
GROUP={'Обучение':'development','Проверка':'test'}
PROTOCOL=Path(__file__).resolve().parents[1]/'docs/studio/v7/intake-plan.md'


def create(path,body):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(body)


def table(header,rows):
    stream=io.StringIO(newline='')
    writer=csv.writer(stream,delimiter=';')
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8-sig')


def read_table(raw,header):
    rows=csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),delimiter=';',strict=True)
    require(next(rows,None)==header,'Проверьте заголовок и разделитель CSV')
    for row in rows:
        require(len(row)==len(header) and all('\x00' not in s for s in row),
                f'Неверное число полей или нулевой байт, строка {rows.line_num}')
        yield rows.line_num,[s.strip() for s in row]


def template(root,demo):
    root.mkdir(mode=0o700)
    rows=[]
    if demo:
        for i,who in enumerate(('Коллега','Друг','Сосед','Наставник')):
            prefix=['Обучение' if i<2 else 'Проверка',f'e{i}',f'f{i}',f's{i}']
            rows.extend([prefix+[1,'История',who+' задержался на встречу.','Уточнить'],
                         prefix+[3,'История',who+' отказался обсуждать сроки.','Взять паузу'],
                         prefix+[5,'Цель',who+' просит об услуге.', ['Поддержать','Отказаться','',''][i]]])
        for name in h.DOCS:
            text='УЧЕБНЫЙ ПРИМЕР. '+name
            if name=='codebook':
                text+=' Оцените первое действие, при сомнении отметьте нехватку данных.'
            create(root/(name+'.txt'),text.encode())
        create(root/'пример.csv',table(NEXT,[['e2','Спросил, какая помощь нужна.'],
                                             ['e3','Прервал разговор и ушёл.']]))
    create(root/HISTORY,table(HEAD,rows))


def normalize(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())


def histories(raw,docs,design):
    data={name:docs[name] for name in ('source','permission','codebook')}
    data.update(development=[],test=[])
    people={}
    signatures=set()
    for no,(group,case,family,subject,day,stage,event,action) in read_table(raw,HEAD):
        err=f'Проверьте поля истории в строке {no}'
        require(group in GROUP and re.fullmatch('[0-9]{1,6}',day) and 3<=len(event)<=180,err)
        for value in (case,family,subject):
            token(value)
        part=GROUP[group]
        row=people.setdefault(case,dict(id=case,family=family,subject=subject,history=[],part=part))
        require((row['family'],row['subject'],row['part'])==(family,subject,part) and 'day' not in row,err)
        step=dict(day=int(day),event=event)
        require(not row['history'] or step['day']>row['history'][-1]['day'],f'Нарушена хронология, строка {no}')
        if stage=='История':
            require(action in ACTIONS and len(row['history'])<6,err)
            row['history'].append(dict(step,action=action))
            continue
        require(stage=='Цель' and len(row['history'])>=2,err)
        if part=='test':
            require(not action,f'Целевой ответ проверки должен быть пуст, строка {no}')
        else:
            require(action in ACTIONS,err)
            step['action']=action
        row.update(step)
        signature=(tuple((normalize(r['event']),r['action']) for r in row['history']),normalize(event))
        require(signature not in signatures,f'Повтор текста траектории и действий, строка {no}')
        signatures.add(signature)
        data[part].append({k:v for k,v in row.items() if k!='part'})
    require(all('day' in r for r in people.values()),'Нужна одна целевая ситуация для каждого случая')
    require(design['mode']=='basic' and type(design['synthetic']) is bool)
    for part in ('development','test'):
        require(type(design[part]) is int and len(data[part])==design[part],'Размер не совпал с планом')
    h.check_input(data,'basic')
    return data


def prepare(root,design):
    h.fields(design,'mode development test synthetic')
    docs=h.documents(root)
    for k in h.DOCS:
        (root/(k+'.txt')).read_text(encoding='utf-8')
    raw=(root/HISTORY).read_bytes()
    if not design['synthetic']:
        require(not (root/'пример.csv').exists() and
                not any((root/(k+'.txt')).read_text().startswith('УЧЕБНЫЙ ПРИМЕР') for k in h.DOCS),
                'Учебные материалы нельзя обозначать реальными')
    data=histories(raw,docs,design)
    receipt=dict(mode='basic',documents=docs,design=design,history=h.sha(raw),inputs=h.digest(data),
                 runner=h.sha(Path(__file__).read_bytes()),procedure=h.sha(PROTOCOL.read_bytes()))
    return data,receipt


def freeze(root,design):
    for name in (FUTURE,'input.json','intake.json','design.json','evidence.json','labels.json',
                 'assignments.json','forecast.json','receipt.json','private.json'):
        require(not (root/name).exists(),'Для нового набора нужна чистая папка хранения')
    data,receipt=prepare(root,design)
    blank=table(NEXT,[[r['id'],''] for r in data['test']])
    h.write(root/'input.json',data)
    h.write(root/'design.json',design)
    key=h.write(root/'intake.json',receipt)
    create(root/FUTURE,blank)
    return key


def attach(root,key):
    design=h.read(root/'design.json')
    data,receipt=prepare(root,design)
    require(h.digest(receipt)==key and h.digest(h.read(root/'intake.json'))==key
            and h.digest(h.read(root/'input.json'))==receipt['inputs'],'Входы или документы изменились')
    ids={r['id'] for r in data['test']}
    observations={}
    for no,(case,text) in read_table((root/FUTURE).read_bytes(),NEXT):
        require(case in ids and case not in observations and 0<len(text)<=4000,
                f'Лишний, повторный или неполный ответ, строка {no}')
        observations[case]=text
    require(set(observations)==ids,'Неполный набор наблюдений')
    h.write(root/'evidence.json',observations)
    return raters.snapshot(root)[0]


def export(root,key,receipt_key,destination):
    """Create a new two-file operator directory, never copy the custodian folder."""
    design=h.read(root/'design.json')
    data,intake=prepare(root,design)
    require(h.digest(intake)==key and h.digest(h.read(root/'intake.json'))==key
            and h.digest(h.read(root/'input.json'))==intake['inputs'],'Нарушена фиксация историй')
    public=h.receipt(data,h.read(root/'labels.json'),h.documents(root),design,
                     h.read(root/'private.json')['nonce'])
    require(h.digest(public)==receipt_key and h.digest(h.read(root/'receipt.json'))==receipt_key,
            'Квитанция не совпадает с исходами')
    require(not destination.resolve().is_relative_to(root.resolve()),
            'Папка оператора должна быть вне папки хранения')
    destination.mkdir(mode=0o700)
    h.write(destination/'input.json',data)
    return h.write(destination/'receipt.json',public)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    steps=parser.add_subparsers(dest='stage',required=True)
    for name in ('template','demo','freeze','attach','export'):
        p=steps.add_parser(name)
        p.add_argument('folder',type=Path)
        if name=='freeze':
            p.add_argument('--kind',choices=('synthetic','observed'),required=True)
            for k in ('development','test'):
                p.add_argument('--'+k,type=int,required=True)
        if name in ('attach','export'):
            p.add_argument('--key',required=True)
        if name=='export':
            p.add_argument('--receipt',required=True)
            p.add_argument('--destination',type=Path,required=True)
    args=parser.parse_args()
    if args.stage in ('template','demo'):
        template(args.folder,args.stage=='demo')
        print('Создан шаблон историй')
    elif args.stage=='freeze':
        print(freeze(args.folder,dict(mode='basic',development=args.development,
              test=args.test,synthetic=args.kind=='synthetic')))
    elif args.stage=='export':
        print(export(args.folder,args.key,args.receipt,args.destination))
    else:
        print(attach(args.folder,args.key))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,csv.Error,OSError) as exc:
        # Never echo an input row, private path or identifier on parsing errors.
        raise SystemExit(str(exc) if type(exc) is ValueError
                         else 'Проверьте файлы, права, формат UTF-8 и отсутствие прежних результатов.') from None
