"""Custodian-only reconstruction of the response window, before independent coding."""
import argparse
from collections import Counter
from pathlib import Path

from tools import studio_holdout as h, studio_intake as intake, studio_overlap as overlap
from tools.studio_trajectories import ACTIONS, fields, require, token

DAY = 86400
PLAN = '718a5b0617e356f2d818d68232bfa60b9da8ed7c5d352b5ec3e2def5c14c100a'


def second(value):
    require(type(value) is int and 0 <= value < 100002 * DAY)
    return value


def selection(ledger,docs):
    """Select without any knowledge of test replies. No dropping incomplete people."""
    fields(ledger, 'design cutoff_day window people')
    design = ledger['design']
    fields(design, 'mode development test synthetic')
    require(design['mode'] == 'basic' and type(design['synthetic']) is bool)
    require(type(ledger['people']) is list)
    cutoff = second(ledger['cutoff_day']) * DAY
    width = second(ledger['window'])
    require(0 < cutoff <= 100000 * DAY and 0 < width <= DAY)
    rows, targets, seen = [], {}, set()
    for person in ledger['people']:
        fields(person, 'group case family subject events')
        group = person['group']
        require(group in intake.GROUP and type(person['events']) is list)
        test = intake.GROUP[group] == 'test'
        case, family, actor = [token(person[k]) for k in ('case','family','subject')]
        events = person['events']
        for event in events:
            require(type(event) is dict)
            past = second(event['at']) < cutoff
            fields(event, 'id at text' + (' response available action' if past else ''))
            key = token(event['id']).casefold()
            require(key not in seen and type(event['text']) is str and 3 <= len(event['text'].strip()) <= 180)
            seen.add(key)
        events = sorted(events, key=lambda e:e['at'])
        old = [e for e in events if e['at'] < cutoff]
        future = events[len(old):]
        require(len(old) >= (2 if test else 3) and bool(future) == test)
        require(len({e['at']//DAY for e in old}) == len(old))
        for i,e in enumerate(old):
            stop = old[i+1]['at'] if i+1 < len(old) else cutoff
            require(e['action'] in ACTIONS and e['at'] < second(e['response']) < e['at'] + width
                    and e['response'] <= second(e['available']) < stop,
                    'Время ответа или доступности записи нарушает порядок событий')
        if test:
            target = future[0]
            end = target['at'] + width
            if len(future) > 1:
                end = min(end, future[1]['at'])
            require(target['at'] < end and target['at']//DAY <= 100000, 'Неоднозначная цель')
            targets[case] = dict(actor=actor, trigger=target['id'], start=target['at'], end=end)
        else:
            target = old.pop()
        for e in [*old[-6:], target]:
            rows.append([group, case, family, actor, e['at']//DAY, 'Цель' if e is target else 'История',
                         e['text'], e.get('action','')])
    history = intake.table(intake.HEAD, rows)
    # The existing validator checks both group sizes, people, families and duplicates.
    intake.histories(history, docs, design)
    return history, targets, seen


def snapshot(root):
    require(h.sha(intake.PROTOCOL.with_name('chronology-plan.md').read_bytes()) == PLAN)
    ledger = h.read(root/'ledger.json')
    docs = h.documents(root)
    history, targets, seen = selection(ledger,docs)
    stamp = dict(plan=PLAN, runner=h.sha(Path(__file__).read_bytes()), ledger=h.digest(ledger),
                 documents=docs, history=h.sha(history), windows=h.digest(targets))
    return ledger['design'], history, targets, seen, stamp


def freeze(root):
    require(not any((root/name).exists() for name in ('stream.json','windows.json','audit.json',
            'linked.json','evidence.json','labels.json','input.json',intake.FUTURE)))
    design, history, _, _, stamp = snapshot(root)
    intake.create(root/intake.HISTORY, history)
    key = intake.freeze(root, design)
    return h.write(root/'windows.json', dict(stamp, intake=key))


def extract(targets, stream, seen):
    """Report one status per frozen case. No partial evidence leaves this stage."""
    require(type(stream) is dict and set(stream) <= set(targets))
    counts, evidence, ids = Counter(), {}, set(seen)
    for case,window in targets.items():
        if case not in stream:
            counts['missing'] += 1
            continue
        item = stream[case]
        fields(item, 'from until turns')
        start, end = window['start'], window['end']
        require(type(item['turns']) is list and second(item['from']) < second(item['until']))
        turns, faults = [], set()
        if item['from'] > start or item['until'] < end:
            faults.add('coverage')
        for turn in item['turns']:
            fields(turn, 'id actor trigger at text')
            key = token(turn['id']).casefold()
            require(key not in ids)
            ids.add(key)
            at = second(turn['at'])
            require(item['from'] <= at < item['until'])
            text = turn['text']
            require(type(text) is str and text.strip() and '\x00' not in text
                    and len(text.strip().splitlines()) == 1)
            if (token(turn['actor']),token(turn['trigger'])) != (window['actor'],window['trigger']):
                faults.add('link')
            if at <= start:
                faults.add('early')
            elif at < end:
                turns.append((at,text.strip()))
        if len({t for t,_ in turns}) != len(turns):
            faults.add('tie')
        if not turns:
            faults.add('absent')
        fragment = '\n'.join(s for _,s in sorted(turns))
        if len(fragment) > 4000:
            faults.add('length')
        status = next((k for k in ('coverage','link','early','tie','absent','length') if k in faults),'ok')
        counts[status] += 1
        if status == 'ok':
            evidence[case] = fragment
    return dict(total=len(targets), status=dict(counts)), evidence if len(evidence)==len(targets) else None


def inspect(root,key):
    design, history, targets, seen, stamp = snapshot(root)
    require((root/intake.HISTORY).read_bytes() == history)
    data, receipt = intake.prepare(root,design)
    require(h.digest(h.read(root/'design.json')) == h.digest(design)
            and h.digest(h.read(root/'input.json')) == h.digest(data)
            and h.digest(h.read(root/'intake.json')) == h.digest(receipt))
    stamp['intake'] = h.digest(receipt)
    require(h.digest(stamp) == key == h.digest(h.read(root/'windows.json')))
    stream = h.read(root/'stream.json')
    report, evidence = extract(targets, stream, seen)
    link = dict(windows=key, stream=h.digest(stream), audit=h.digest(report), evidence=h.digest(evidence))
    return report, evidence, link, stamp['intake']


def attach(root,key):
    report, evidence, link, intake_key = inspect(root,key)
    h.write(root/'audit.json',report)
    require(evidence is not None, 'Неполная серия. См. audit.json')
    with (root/intake.FUTURE).open('r+b') as file:
        require(file.read() == intake.table(intake.NEXT,[[case,''] for case in evidence]))
        file.seek(0)
        file.write(intake.table(intake.NEXT,evidence.items()))
        file.truncate()
    intake.attach(root,intake_key)
    require(h.read(root/'evidence.json') == evidence)
    return h.write(root/'linked.json',link)


def verify(root,key,linked):
    report, evidence, link, intake_key = inspect(root,key)
    require(evidence is not None and h.digest(link) == linked == h.digest(h.read(root/'linked.json'))
            and h.digest(h.read(root/'audit.json')) == link['audit']
            and (root/intake.FUTURE).read_bytes() == intake.table(intake.NEXT,evidence.items())
            and h.read(root/'evidence.json') == evidence)
    return intake_key


def export(root,key,linked,screen,assignments,review,receipt,destination,marks):
    intake_key = verify(root,key,linked)
    return overlap.export(root,screen,assignments,review,receipt,destination,marks=marks,intake=intake_key)


def example():
    people, stream = [], {}
    for i,who in enumerate(('Друг','Коллега','Сосед','Наставник')):
        case, actor = f'e{i}', f's{i}'
        events = []
        for day, text, action in [(1,' опоздал на встречу.','Уточнить'),
                                  (2,' попросил подождать.','Взять паузу'),
                                  (3,' просит помочь.',('Поддержать','Отказаться')[i%2])]:
            at = day * DAY + 5
            events.append(dict(id=f'p{i}_{day}', at=at, text=who+text, action=action,
                               response=at+30, available=at+50))
        if i >= 2:
            at = 5 * DAY - 10
            target = f'target{i}'
            events.extend([dict(id=target,at=at,text=who+' предложил перенести поездку.'),
                           dict(id=f'later{i}',at=at+50,text=who+' просит перезвонить.')])
            turns = [dict(id=f'r{i}_{j}',actor=actor,trigger=target,at=at+t,text=s)
                     for j,(t,s) in enumerate([(50,'Согласился с предложением.'),
                                              (20,'Спросил, на какое число.' if i==2 else 'Вышел из комнаты.'),
                                              (2,'Кивнул.')])]
            stream[case] = {'from':at,'until':at+60,'turns':turns}
        people.append(dict(group='Проверка' if i>=2 else 'Обучение', case=case, family=f'f{i}',
                           subject=actor, events=events))
    design = dict(mode='basic',synthetic=True,development=2,test=2)
    return dict(design=design,cutoff_day=4,window=60,people=people), stream


def demo(root):
    root.mkdir(mode=0o700)
    ledger, stream = example()
    for name in h.DOCS:
        text = 'УЧЕБНЫЙ ПРИМЕР. '+name
        if name == 'codebook':
            text += ' Выберите первое основное действие по фрагменту. При сомнении отметьте нехватку данных.'
        intake.create(root/(name+'.txt'),text.encode())
    h.write(root/'ledger.json',ledger)
    key = freeze(root)
    h.write(root/'stream.json',stream)
    linked = attach(root,key)
    verify(root,key,linked)
    return dict(synthetic=True,windows=key,linked=linked,audit=h.read(root/'audit.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest='stage',required=True)
    for step in ('demo','freeze','attach','verify','export'):
        p = stages.add_parser(step)
        p.add_argument('root',type=Path)
        if step in ('attach','verify','export'):
            p.add_argument('--key',required=True)
        if step in ('verify','export'):
            p.add_argument('--linked',required=True)
        if step == 'export':
            for k in ('screen','assignments','review','receipt','marks'):
                p.add_argument('--'+k,required=True)
            p.add_argument('--destination',type=Path,required=True)
    args = vars(parser.parse_args())
    run = dict(demo=demo,freeze=freeze,attach=attach,verify=verify,export=export)[args.pop('stage')]
    result = run(**args)
    print(h.encode(result).decode() if type(result) is dict else result)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        raise SystemExit('Передача остановлена. Проверьте этап, журнал, суммы и наличие audit.json.') from None
