"""Screen free-form trajectories for ordered event reuse before custody transfer."""
from itertools import combinations
from pathlib import Path
import argparse

from tools import studio_screen as s

PLAN = 'cc37e4673b60c032254c10610353ae4dbbe8f0605e2c940f78eb073df5508220'


def overlaps(data):
    # Keep one witness per repeated sequence, not a quadratic list of all pairs.
    seen = {}
    findings = []
    for part in ('development','test'):
        for index,row in enumerate(data[part],1):
            events = [s.words(item['event']) for item in [*row['history'],row]]
            here = {}
            for i,j in combinations(range(len(events)),2):
                a,b = events[i],events[j]
                if not a or not b or a == b:
                    continue
                here.setdefault((a,b),[part,index,i+1,j+1])
            for key,location in here.items():
                if key in seen:
                    findings.append([seen[key],location])
                else:
                    seen[key] = location
    return findings


def snapshot(root):
    s.require(s.sha(s.PLAN.with_name('overlap-plan.md').read_bytes()) == PLAN)
    state = s.snapshot(root)
    data = s.read(root/'input.json')
    s.require(s.raters.snapshot(root)[0] == state['snapshot'])
    return state,dict(version=3,plan=PLAN,program=s.sha(Path(__file__).read_bytes()),
                      screen=s.digest(state),overlaps=overlaps(data))


def scan(root):
    s.require(not any((root/name).exists() for name in (
        'assignments.json','screen.json','overlap.json','receipt.json','forecast.json')))
    state,extra = snapshot(root)
    s.write(root/'screen.json',state)
    key = s.write(root/'overlap.json',extra)
    s.require(not state['findings'] and not extra['overlaps'])
    return key


def verify(root,key):
    saved = s.read(root/'overlap.json')
    s.require(s.digest(saved) == key and saved == snapshot(root)[1] and not saved['overlaps'])
    s.verify(root,saved['screen'])
    return saved['screen']


def prepare(root,key,readers):
    return s.prepare(root,verify(root,key),readers)


def export(root,key,*args,**kwargs):
    return s.export(root,verify(root,key),*args,**kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    steps = parser.add_subparsers(dest='stage', required=True)
    for stage in ('scan','prepare','export'):
        p = steps.add_parser(stage)
        p.add_argument('folder',type=Path)
        if stage != 'scan':
            p.add_argument('--screen',required=True)
        if stage == 'prepare':
            p.add_argument('--raters',nargs=3,required=True)
        if stage == 'export':
            p.add_argument('--intake')
            for name in ('assignments','review','receipt','marks'):
                p.add_argument('--'+name,required=True)
            p.add_argument('--destination',type=Path,required=True)
    args = parser.parse_args()
    if args.stage == 'scan':
        return scan(args.folder)
    if args.stage == 'prepare':
        return prepare(args.folder,args.screen,args.raters)
    return export(args.folder,args.screen,args.assignments,args.review,args.receipt,args.destination,
                  marks=args.marks,intake=args.intake)


if __name__ == '__main__':
    try:
        print(main())
    except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError):
        raise SystemExit('Проверка не пройдена. Сверьте overlap.json, screen.json, файлы, этап и контрольные суммы.') from None
