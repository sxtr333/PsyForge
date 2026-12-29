from collections import Counter
from decimal import Decimal
from pathlib import Path
import json
from unittest import TestCase

from tools import studio_meeting as study, studio_meeting_verify as verify


def turn(t,who='A',tag='qy',duration=1):
    return study.Turn(Decimal(t),Decimal(t)+Decimal(duration),who,tag)


def sequence():
    turns=[]
    for i,who in enumerate(['A','A','B','B','B','B']):
        kind='qy' if i<4 else 'qw'
        turns.extend([turn(3*i,'Q',kind),turn(3*i+1,who,'s^aa' if i in (0,2,3) else 's')])
    turns.extend([turn(1199,'Q'),turn(1200,'A','s^aa'),turn(1201,'Q'),turn(1202,'A','s')])
    return turns


class MeetingTest(TestCase):
    def test_tag_boundaries(self):
        self.assertIsNone(study.question('qy|s'))
        self.assertEqual(study.question('s.qy^x'),'closed')
        self.assertEqual(study.question('s|qw'),'open')
        self.assertIsNone(study.question('qrr'))
        self.assertIsNone(study.outcome(''))
        for v in ('s^aap','s|s^aa','s.aa','s^ar','b'):
            self.assertEqual(study.outcome(v),0)
        self.assertEqual(study.outcome('s^aa|s'),1)

    def test_adjacent_turns(self):
        for stream in [[turn(0),turn(1)], [turn(0),turn(7,'B')],
                       [turn(0,'D','s',10),turn(1),turn(2,'B')],
                       [turn(0),turn(1,'B'),turn(1,'C')],
                       [turn(0),turn(0,'D'),turn(1,'B')]]:
            self.assertFalse(list(study.exchanges(stream)))
        self.assertEqual(len(list(study.exchanges([turn(6,'B'),turn(0)]))),1)

    def test_forecast_invariant_to_label_and_later_speech(self):
        stream=sequence()
        x,labels=study.predictions({'group':stream},Counter())
        self.assertEqual(labels,['s^aa'])
        self.assertEqual(x[0]['p'],dict(base=.5,personal=.5,context=.75,full=4/6))
        stream[-3]=turn(1200,'A','s')
        other,new=study.predictions({'group':stream[:-2]},Counter())
        self.assertNotEqual(labels,new)
        self.assertEqual(x,other)
        stream[-3]=turn(1200,'A','')
        counted=Counter()
        data,missing=study.predictions({'group':stream},counted)
        self.assertEqual(data,x)
        self.assertEqual(missing,[''])
        report=study.score(data,missing,{},study.commitment(data,{}),counted)
        self.assertEqual(report['status'],'insufficient')
        self.assertEqual(counted['test_missing'],1)

    def test_history_limit_and_minimum(self):
        old=[('A','open',1)]*3
        personal=[('A','closed',0)]*6
        others=[('B',k,0) for k in study.KINDS for _ in range(2)]
        self.assertIsNone(study.estimate(personal+others[:-1],'A','open'))
        self.assertIsNone(study.estimate(personal[:1]+others,'A','closed'))
        self.assertEqual(study.estimate(old+personal+others,'A','open'),
                         study.estimate(personal+others,'A','open'))

    def test_boundary_and_modified_forecast(self):
        stream=sequence()
        stream.extend([turn(1196,'Q'),turn(1197,'A','s^aa',4)])
        counts=Counter()
        data,labels=study.predictions({'m':stream},counts)
        self.assertEqual(counts['boundary'],1)
        self.assertEqual(data[0]['time'],'1202')
        lock=study.commitment(data,{})
        data[0]['p']['full']=.8
        with self.assertRaises(ValueError):
            study.score(data,labels,{},lock,counts)
        for fn in (verify.audit,lambda r:study.read_turns(r,Counter())):
            with self.assertRaises(ValueError):
                fn(b'not the source')

    def test_release(self):
        docs=Path('docs/studio/v7')
        a,b=[json.loads((docs/(k+'.json')).read_bytes()) for k in ('meeting','meeting-verify')]
        self.assertEqual(a['version'],study.version())
        self.assertEqual(a['version']['archive'],b['archive'])
        self.assertEqual(a['version']['plan'],b['plan'])
        self.assertEqual(a['status'],'exploratory')
        for left,right in [('n','n'),('meetings','meetings'),('respondents','speakers'),('eligible','forecasts')]:
            self.assertEqual(a[left],b[right])
        for left,right in [('bad_time','invalid_time'),('turns','acts'),('history_missing','missing_train'),
                           ('test_missing','missing_test')]:
            self.assertEqual(a['counts'][left],b[right])
        for name,model in a['overall']['models'].items():
            self.assertEqual(model['matrix'],b['models'][name]['matrix'])
            self.assertAlmostEqual(model['brier'],b['models'][name]['brier'])
            for kind,g in a['by_kind'].items():
                other=b['questions'][kind]
                self.assertEqual(g['n'],other['n'])
                self.assertAlmostEqual(g['observed'],other['observed'])
                self.assertAlmostEqual(g['models'][name]['predicted'],other['predicted'][name])
        for key,c in a['comparisons'].items():
            ref=b['comparisons'][key.replace('-','_')]
            self.assertAlmostEqual(c['delta'],ref['delta'])
            for grouping in ('meeting','speaker'):
                for u,v in zip(c['without_one_'+grouping],ref[grouping],strict=True):
                    self.assertAlmostEqual(u,v)
