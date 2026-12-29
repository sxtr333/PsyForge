"""Synthetic tests and a separate raw-table audit without NumPy or network access."""
from collections import defaultdict
from hashlib import sha256
import csv
import json
from math import exp, fsum, isclose
from pathlib import Path
import random
from tempfile import TemporaryDirectory
import unittest

from tools import studio_diary as d


REPORT = '12736c8a5d3710f6a786ee3b04434618ce747d6868742e33971f2af1c8a79a66'


def verify(root):
    """Replay against the registered artifacts, never print individual observations."""
    def check(ok):
        if not ok:
            raise ValueError('Diary verification failed')
    def read(path,key):
        raw = path.read_bytes()
        check(sha256(raw).hexdigest()==key)
        return json.loads(raw)
    def close(a,b):
        check(isclose(a,b,abs_tol=1e-10,rel_tol=1e-10))
    report = read(d.DOCS/'diary.json',REPORT)
    folder = root/'blind'
    rec = read(folder/'receipt.json',report['receipt'])
    sealed = read(folder/'forecasts.json',report['forecast'])
    check(sealed['receipt']==report['receipt'] and rec['protocol']==report['protocol'])
    check(sha256((root/'merged.csv').read_bytes()).hexdigest()==report['protocol']['source'])
    inputs = read(folder/'inputs.json',rec['inputs'])
    labels = read(root/'outcomes.json',rec['labels'])
    table = defaultdict(lambda:defaultdict(dict))
    ids = set()
    with (root/'merged.csv').open(encoding='utf-8-sig') as fh:
        for row in csv.DictReader(fh):
            uid,day = row['ID'],int(row['DiaryDay'])
            check((uid,day) not in ids)
            ids.add((uid,day))
            if row['Dropped']=='0' and day<21:
                table[row['Couple']][uid][day] = row['Conflict']
    ordered = []
    for cid,participants in table.items():
        check(len(participants)==2)
        people = [participants[k] for k in sorted(participants)]
        common = sorted(set.intersection(*(set(p) for p in people)))
        choices = [t for ix,t in enumerate(common) if ix>=3 and t>=14 and t-common[ix-1]==1]
        if not choices:
            continue
        end = max(choices)
        history = [[int(p[day]) for p in people] for day in common
                    if day<end and all(p[day]!='NA' for p in people)]
        goal = [int(p[end]) if p[end]!='NA' else None for p in people]
        order = sha256(f'psyforge-diary-20261226:{cid}'.encode()).hexdigest()
        ordered.append((order,history,goal))
    pairs = [[x,y] for _,x,y in sorted(ordered)]
    check(len(pairs)==70 and inputs['train']==pairs[:35] and
          [[h,t] for h,t in zip(inputs['test'],labels,strict=True)]==pairs[35:])

    def vector(x,j):
        old = [sum(v[:-1])/(len(v)-1) for v in zip(*x)]
        return [1,x[-1][j],old[j],x[-1][1-j],old[1-j],int(all(x[-1]))]
    def hypothesis(w,x):
        return 1/(1+exp(-sum(a*b for a,b in zip(w,x))))
    scenarios = []
    for name, fill in [('main',None),('zero',0),('one',1)]:
        model = sealed['models'][name]
        training = [(vector(h,j),fill if y is None else y) for h,ys in pairs[:35]
                    if fill is not None or None not in ys for j,y in enumerate(ys)]
        check(len(training)==model['n'])
        close(sum(y for _,y in training)/len(training),model['base'])
        for method in ('memory','joint'):
            w = model[method]
            for k in range(len(w)):
                gradient = fsum((hypothesis(w,x)-y)*x[k] for x,y in training)
                check(abs(gradient+(w[k] if k else 0))<1e-8)
        allrows = []
        for i,(history,ys) in enumerate(pairs[35:]):
            for j,v in enumerate(ys):
                x = vector(history,j)
                estimates = dict(base=model['base'],last=x[1],
                                 personal=sum(t[j] for t in history)/len(history),
                                 joint=hypothesis(model['joint'],x),memory=hypothesis(model['memory'],x))
                for key,p in estimates.items():
                    close(p,sealed['outputs'][name][i][j][key])
                if fill is not None or None not in ys:
                    allrows.append((estimates,v))
        if fill is None:
            main = allrows
        else:
            for target in (0,1):
                scenarios.append(fsum((p['joint']-(target if y is None else y))**2
                                    -(p['memory']-(target if y is None else y))**2 for p,y in allrows)/70)
    for v,expected in zip((min(scenarios),max(scenarios)),report['missing_bounds'],strict=True):
        close(v,expected)
    check(len(main)==report['n']==68)
    close(sum(y for _,y in main)/68,report['observed'])
    for key,m in report['models'].items():
        matrix = [[sum(y==act and (p[key]>=.5)==pred for p,y in main)
                   for pred in range(2)] for act in range(2)]
        check(matrix==m['matrix'])
        close(sum(matrix[i][i] for i in (0,1))/68,m['accuracy'])
        close(fsum(p[key] for p,_ in main)/68,m['predicted'])
        close(fsum((p[key]-y)**2 for p,y in main)/68,m['brier'])
        for change,group in [(True,'changed'),(False,'stable')]:
            subset = [(p[key]-y)**2 for p,y in main if (p['last']!=y)==change]
            check(len(subset)==report[group]['n'])
            close(fsum(subset)/len(subset),report[group]['brier'][key])
        if key=='joint':
            continue
        delta = [(p['joint']-p[key])*(p['joint']+p[key]-2*y) for p,y in main]
        pairwise = [sum(delta[i:i+2])*.5 for i in range(0,len(delta),2)]
        rng = random.Random(73046)
        sampled = sorted(fsum(pairwise[int(rng.random()*34)] for _ in range(34))/34 for _ in range(5000))
        worst = max(fsum(pairwise[:i]+pairwise[i+1:])/33 for i in range(34))
        result = report['comparisons'][key]
        close(fsum(pairwise)/34,result['delta'])
        close(worst,result['leave_one_out_max'])
        close(sampled[125],result['interval'][0])
        close(sampled[-126],result['interval'][1])
        check(result['advantage']==(max(worst,sampled[-126])<0))
    return 'OK: 70 eligible pairs, 34+34 complete, five forecasts, intervals and missingness'


def sample():
    return [dict(ID=str(j),Couple='p',Dropped='0',DiaryDay=str(t),Conflict=str((t+j)%2))
            for t in (0,1,4,18,19,20,21,22) for j in (0,1)]


class DiaryTest(unittest.TestCase):
    def test_cutoff_and_no_outcome_in_features(self):
        rows = sample()
        selected, _ = d.select(rows)
        raw, goals, _ = selected[0]
        self.assertEqual(len(raw),5)
        for row in rows:
            if int(row['DiaryDay'])>=20:
                row['Conflict']=str(1-int(row['Conflict']))
        other = d.select(rows)[0][0]
        self.assertEqual(raw,other[0])
        self.assertNotEqual(goals,other[1])
        self.assertEqual(d.features(raw,0),d.features(other[0],0))

    def test_calendar_gap_and_missing_history(self):
        rows = [r for r in sample() if r['DiaryDay']!='19']
        self.assertEqual(d.select(rows)[0],[])
        rows = sample()
        rows[0]['Conflict']='NA'
        past,_,missing = d.select(rows)[0][0]
        self.assertEqual((len(past),missing),(4,1))
        self.assertEqual(list(d.targets([[1,0],[1,None]],None)),[(0,0,1),(0,1,0)])
        self.assertEqual(list(d.targets([[1,0],[1,None]],0))[-1],(1,1,0))

    def test_bad_ids_and_duplicates(self):
        rows = sample()
        with self.assertRaises(ValueError):
            d.select(rows+rows[:1])
        rows[0]['Couple']='q'
        with self.assertRaises(ValueError):
            d.select(rows)
        with self.assertRaises(ValueError):
            d.select([r for r in sample() if r['ID']=='0'])

    def test_symmetry_and_interaction(self):
        h = [[0,1],[1,1],[1,0]]
        w = dict(memory=[0,1,0],joint=[0,1,0,0,0,1],base=.1)
        p = d.predict(w,h,0)
        self.assertEqual(p,d.predict(w,[v[::-1] for v in h],1))
        self.assertEqual(p['personal'],2/3)
        changed = d.predict(w,h[:2]+[[1,1]],0)
        self.assertEqual(p['memory'],changed['memory'])
        self.assertLess(p['joint'],changed['joint'])

    def test_report_and_pairwise_comparisons(self):
        result = d.checked(d.DOCS/'diary.json',REPORT)
        self.assertEqual(result['protocol'],d.protocol())
        self.assertTrue(result['exploratory'])
        self.assertFalse(result['comparisons']['memory']['advantage'])
        self.assertEqual(result['models']['joint']['matrix'],[[59,0],[9,0]])
        x = d.interval([-.1,-.2,-.3])
        self.assertAlmostEqual(x['leave_one_out_max'],-.15)
        self.assertTrue(x['advantage'])

    def test_reject_changed_record(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'artifact'
            key = d.write(path,dict(experiment=True))
            path.write_text('{}')
            with self.assertRaises(ValueError):
                d.checked(path,key)

    def test_no_hidden_future_needed_for_fitting(self):
        try:
            import numpy
        except ImportError:
            self.skipTest('Training requires NumPy')
        with TemporaryDirectory() as folder:
            root = Path(folder)
            blind = root/'blind'
            blind.mkdir()
            histories = [[[0,1],[1,0],[j%2,(j//2)%2]] for j in range(35)]
            targets = [[1,0]]*34+[[None,1]]
            data = dict(train=list(zip(histories,targets)),test=histories)
            inputs = d.write(blind/'inputs.json', data)
            receipt = d.write(blind/'receipt.json',dict(protocol=d.protocol(),
                              counts={},inputs=inputs,labels=d.digest(targets)))
            forecast = d.estimate(blind,receipt)
            self.assertFalse((root/'outcomes.json').exists())
            key = d.write(root/'outcomes.json',targets)
            self.assertEqual(key,d.digest(targets))
            result = d.score(root,receipt,forecast)
            self.assertEqual(result['n'],68)
            (root/'outcomes.json').write_text('[]')
            with self.assertRaises(ValueError):
                d.score(root,receipt,forecast)


if __name__=='__main__':
    unittest.main()
