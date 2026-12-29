from copy import deepcopy
import gzip
import json
from pathlib import Path
import random
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import studio_bargaining as b

HEADER = ('anon_item_id,anon_thread_id,anon_byr_id,anon_slr_id,src_cre_dt,fdbk_score_src,'
          'fdbk_pstv_src,offr_type_id,status_id,offr_price,src_cre_date,response_time,'
          'slr_hist,byr_hist,any_mssg,byr_us')


def row(buyer, thread, date, kind=2, status=7):
    return f'1,{thread},{buyer},5,0,0,0,{kind},{status},0,{date},0,0,0,0,0'


def series(buyer=100):
    return [row(buyer,1,'30dec2012 20:00:00'),
            row(buyer,2,'31dec2012 23:57:00'),
            row(buyer,3,'02jan2013 01:00:00',status='masked')]


class Recount(TestCase):
    def test_published(self):
        raw=json.loads((b.DOCS/'bargaining.json').read_bytes())
        self.assertEqual(b.PLAN,b.checksum(b.DOCS/'bargaining-plan.md'))
        self.assertEqual(raw,b.report(raw['totals'],raw['independent_mod100']))
        self.assertFalse(raw['accuracy_evaluated'])
        changed=deepcopy(raw['totals'])
        changed['sample']['late']+=1
        with self.assertRaises(ValueError):
            b.report(changed,raw['independent_mod100'])
        changed=deepcopy(raw['totals'])
        changed['all']['buyers']-=1
        with self.assertRaises(ValueError):
            b.report(changed,raw['independent_mod100'])

    def test_archive_identity(self):
        with self.assertRaises(ValueError):
            b.reproduce(Path(__file__))


@skipUnless(shutil.which('gzip') and shutil.which('g++'),'requires gzip and C++17')
class Timeline(TestCase):
    @classmethod
    def setUpClass(cls):
        work=TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.binary=Path(work.name)/'scan'
        cls.data=Path(work.name)/'demo.gz'
        b.compile_tool(cls.binary)

    def run_rows(self,rows):
        random.Random(211).shuffle(rows)
        with gzip.open(self.data,'wt') as f:
            print(HEADER,*rows,sep='\n',file=f)
        data=b.scan(self.binary,self.data)
        check=b.verify.summarize(b.verify.accounts(self.data))
        b.report(data,check)
        return data['all']

    def test_limit_and_next_are_distinct(self):
        early=series()+[row(100,1,'30dec2012 20:01:00',1),row(100,2,'01jan2013 00:00:00',1)]
        late=series(200)+[row(200,1,'31dec2012 23:58:00',1),row(200,2,'03jan2013 02:00:00',1)]
        g=self.run_rows(early+late)
        self.assertEqual([g[k] for k in ('eligible','linked','late','equal','after','affected')],[2,4,3,1,2,2])
        self.assertEqual((g['after_next'],g['beyond_cut']),(2,2))
        self.assertEqual(self.run_rows(early+late+[row(100,3,'03jan2013 05:00:00',1)]),g)

    def test_ties_or_intervening(self):
        for extra in (row(100,1,'30dec2012 20:00:00',0),
                      row(100,1,'30dec2012 20:05:00',0),
                      row(100,1,'30dec2012 20:10:00',1)):
            g=self.run_rows(series()+[row(100,1,'30dec2012 20:10:00',1),extra])
            self.assertEqual((g['unknown'],g['linked']),(2,0))

    def test_screening(self):
        rows=series()+[row(100,11,'02jan2013 01:00:00')]
        rows+=series(200)+[row(200,10,'31dec2012 01:00:00')]
        rows+=series(300)[1:]+series(400)[:2]+series(500)
        g=self.run_rows(rows)
        self.assertEqual([g[k] for k in ('buyers','ambiguous','few_days','repeated','eligible')],[4,1,1,1,1])

    def test_last_six(self):
        rows=[row(100,i,f'0{i}dec2012 01:00:00') for i in range(1,8)]
        rows+=[row(100,1,'02dec2012 01:00:00',1),series()[-1]]
        g=self.run_rows(rows)
        self.assertEqual((g['affected'],g['affected6'],g['at_next']),(1,0,1))
