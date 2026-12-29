from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree as ET
from tools import studio_bc3 as b, studio_bc3_verify as verify


class Letters(TestCase):
    def xml(self):
        source,labels=ET.Element('root'),ET.Element('root')
        for k in 'ab':
            t=ET.SubElement(source,'thread')
            ET.SubElement(t,'listno').text=k
            doc=ET.SubElement(t,'DOC')
            ET.SubElement(doc,'From').text='hidden'
            ET.SubElement(doc,'Received').text='Mon Jan  1 23:00:00 -0200 2024'
            text=ET.SubElement(doc,'Text')
            for i in ('1.1','1.2'):
                ET.SubElement(text,'Sent',id=i).text='hidden text'
        for k in 'ba':
            t=ET.SubElement(labels,'thread')
            ET.SubElement(t,'listno').text=k
            for i in range(3):
                r=ET.SubElement(t,'annotation')
                ET.SubElement(r,'desc').text=str(i)
                z=ET.SubElement(r,'labels')
                if k=='a' and i<2:
                    ET.SubElement(z,'req',id='1.1')
                    ET.SubElement(z,'req',id='1.2')
        return source,labels

    def test_reordered_threads_and_repeated_sentences(self):
        records,stats=b.parse(*self.xml())
        self.assertEqual(stats['included'],2)
        self.assertEqual([r.votes for r in records],[(2,0,0),(0,0,0)])
        self.assertEqual(records[0].time.astimezone(timezone.utc).day,2)
        self.assertNotIn('hidden',json.dumps(b.analyze(records)))
        self.assertNotIn('hidden',repr(records))

    def test_ambiguous_records_excluded(self):
        x,y=self.xml()
        ET.SubElement(x[0].find('DOC/Text'),'Sent',id='1.1')
        ET.SubElement(y[0].find('annotation/labels'),'req',id='missing')
        rows,stats=b.parse(x,y)
        self.assertEqual((len(rows),stats['ambiguous'],stats['unknown'],stats['excluded']),(0,1,1,2))

    def test_bad_alignment_and_duplicate_rater(self):
        x,y=self.xml()
        y[0].findall('annotation/desc')[1].text='0'
        with self.assertRaises(ValueError):
            b.parse(x,y)
        y.remove(y[0])
        with self.assertRaises(ValueError):
            b.parse(x,y)
        with self.assertRaises(ValueError):
            b.review([b'not xml',b'not xml'])

    def test_chronology(self):
        start=datetime(2024,1,1,tzinfo=timezone.utc)
        def msg(person,thread,hour):
            return b.Message(person,thread,start+timedelta(hours=hour),(1,0,0))
        background=[msg('other','outside',i) for i in range(10)]
        records=background+[msg('other','topic',30),msg('target','topic',1),
                            msg('target','topic',2),msg('target','topic',24),
                            msg('target','topic',48),msg('other','outside',49)]
        cases,_=b.select(records)
        self.assertEqual(len(cases),1)
        h,p,target=cases[0]
        self.assertEqual(h,[records[12],records[13]])
        self.assertEqual(target,records[14])
        self.assertEqual(p,background)
        self.assertEqual(b.select(records+[records[12]])[0],[])
        self.assertEqual(b.select(records+[target])[0],[])
        self.assertEqual(b.select(records[1:])[0],[])
        self.assertEqual(b.select([v for v in records if v!=records[10]])[0],[])

    def test_positive_agreement(self):
        self.assertIsNone(b.concordance([0,0])['positive'])
        d=b.concordance([0,1,2,3])
        self.assertEqual(d['unanimous'],.5)
        self.assertAlmostEqual(d['positive'],4/6)

    def test_minimum_and_brier(self):
        d=datetime(2024,1,1,tzinfo=timezone.utc)
        def m(i):
            return b.Message('actor',str(i),d,(i%2*2,0,0))
        cases=[([m(i)]*2,[m(0),m(1)]*5,m(i)) for i in range(10)]
        r=b.compare(cases,0,2)
        self.assertAlmostEqual(r['base'],.25)
        self.assertAlmostEqual(r['personal'],1/9)
        self.assertIsNone(b.compare(cases,0,3))
        self.assertIsNone(b.compare(cases[:-1],0,2))
        self.assertIsNone(b.compare(cases[:1]*10,0,1))

    def test_release_and_recheck(self):
        docs=Path('docs/studio/v7')
        r=json.loads((docs/'bc3.json').read_bytes())
        check=json.loads((docs/'bc3-verify.json').read_bytes())
        self.assertEqual(b.sha256(Path(b.__file__).read_bytes()).hexdigest(),r['code'])
        self.assertEqual(b.sha256((docs/'bc3-plan.md').read_bytes()).hexdigest(),b.PLAN)
        self.assertEqual(r['plan'],b.PLAN)
        self.assertTrue(check['numeric_match'])
        self.assertEqual(check['matching_titles'],r['quality']['threads'])
        for zone,section in r['chronology'].items():
            audit=check['chronology'][zone]
            self.assertEqual(audit['eligible'],section['eligible'])
            for code in b.CODES:
                self.assertAlmostEqual(audit['majority'][code]['delta'],section['scores'][code]['2']['delta'])
        with self.assertRaises(ValueError):
            verify.audit([b'not the source'])
