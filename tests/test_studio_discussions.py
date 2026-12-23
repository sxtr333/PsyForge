import io
import unittest
from unittest.mock import patch
from tools import studio_discussions as d


INDEX=b'rev_id\tcomment\tyear\tlogged_in\tns\tsample\tsplit\n'
def records(*rows):
    return io.BytesIO(INDEX+b''.join(('%s\tprivate\t%d\t%s\tarticle\t%s\ttrain\n'%r).encode() for r in rows))


def rows(*items):
    header=b'rev_id\ttimestamp\tuser_id\tbot\tadmin\tcomment\tuser_text\n'
    return io.BytesIO(header+b''.join(('%s\t%s\t%d\t%d\t%d\tprivate\tprivate\n'%r).encode() for r in items))


class Discussions(unittest.TestCase):
    def test_sample(self):
        chosen,counts=d.select(records((1,2003,True,'blocked'),(2,2002,True,'random'),
                                        (3,2001,False,'random'),(4,2005,True,'random')))
        self.assertEqual(chosen,{b'2':('article',2002)})
        self.assertEqual(counts,dict(all=4,random=3,selected=1))
        with self.assertRaises(ValueError):
            d.select(records((1,2003,True,'random'),(1,2003,False,'blocked')))

    def test_filters_and_no_names(self):
        place=('article',2003)
        chosen={str(i).encode():place for i in range(1,8)}
        cases=[(1,20030101000000,0,0,0),(2,20030101000001,34,1,0),
               (3,20030101000002,49,0,1),(4,20040101000003,7778,0,0),
               (5,20030101000004,7009,0,0),(6,20030101000005,7009,0,0),
               (9,20030101000006,83,0,0)]
        seen={}
        d.collect(rows(*cases),place,chosen,seen)
        report=d.aggregate(chosen,seen)
        self.assertEqual(report['rows'],dict(anonymous=1,bot=1,admin=1,mismatch=1,missing=1,usable=2))
        self.assertEqual(report['one_day'],1)
        self.assertEqual(report['accounts'],1)
        self.assertNotIn('private',str(seen))
        self.assertNotIn('7009',str(report))
        with self.assertRaises(ValueError):
            d.collect(rows(*cases),place,chosen,seen)

    def test_integral_decimal_account_keys(self):
        place=('article',2003)
        chosen={b'1':place}
        line=rows((1,20030101000000,537,0,0)).read()
        for value in (b'537',b'537.0'):
            records={}
            d.collect(io.BytesIO(line.replace(b'537',value)),place,chosen,records)
            self.assertEqual(records[b'1'][0],537)
        with self.assertRaises(ValueError):
            d.collect(io.BytesIO(line.replace(b'537',b'537.9')),place,chosen,{})

    def test_temporal_order_is_utc(self):
        place=('article',2002)
        chosen={str(i).encode():place for i in range(1,5)}
        events=[(2,'2002-02-10T00:00:00+02:00',1111,0,0),
                (4,'2002-02-09T15:00:00Z',1111,0,0),
                (3,'2002-02-08T17:34:12Z',1111,0,0)]
        for order in [events,events[::-1]]:
            seen={}
            d.collect(rows(*order),place,chosen,seen)
            self.assertEqual(d.aggregate(chosen,seen)['two_days'],1)
            d.collect(rows((1,20020211153018,1111,0,0)),place,chosen,seen)
            result=d.aggregate(chosen,seen)
            self.assertEqual(result['at_least_three'],1)
            self.assertFalse(result['enough_for_annotation_check'])

    def test_reject_modified_download_before_opening(self):
        with patch.object(d.subprocess,'check_output',return_value=b'wrong'),patch.object(d.tarfile,'open') as op:
            with self.assertRaises(ValueError):
                d.stream(('article',2001),{}, {})
            op.assert_not_called()

    def test_published_selection(self):
        report=d.json.loads((d.DOCS/'discussions.json').read_bytes())
        self.assertEqual(report['plan'],d.sha256((d.DOCS/'discussions-plan.md').read_bytes()).hexdigest())
        self.assertEqual(report['index'],d.INDEX)
        self.assertEqual(set(report['archives']),{str(v[0]) for place,v in d.ARCHIVES.items()
                                                 if place!=('user',2001)})
        summary=report['summary']
        self.assertEqual(report['selection'],dict(all=115864,random=37492,selected=627))
        self.assertEqual(sum(summary['rows'].values()),627)
        self.assertEqual(summary['rows'],dict(usable=616,missing=2,anonymous=9))
        self.assertEqual(summary['accounts'],summary['one_day']+summary['two_days']+summary['at_least_three'])
        self.assertEqual(summary['at_least_three'],27)
        self.assertFalse(summary['enough_for_annotation_check'])
