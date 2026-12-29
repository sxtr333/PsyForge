from collections import Counter
from pathlib import Path
import unittest
from tools import studio_ballots as b
from tools import studio_ballots_verify as audit
from tests.test_studio_ballots_verify import events


def split(rows):
    votes=[b.Vote(u,c,g,t,y,'example') for u,g,t,c,y in rows]
    return b.partition(votes,Counter())


class Votes(unittest.TestCase):
    def test_earlier_only(self):
        rows=list(events())
        _,inputs,labels=split(rows)
        self.assertEqual(inputs,[audit.extract(rows)[1][0][0]])
        self.assertEqual(labels[0]['y'],1)
        rows[-2]=(*rows[-2][:-1],-1)
        _,changed,answers=split(reversed(rows[:-1]))
        self.assertEqual(inputs,changed)
        self.assertEqual(answers[0]['y'],0)
        self.assertEqual(split(rows+[rows[-2]])[1],[])

    def test_election_outcome_is_ignored(self):
        def parsed(value):
            return list(b.parse([b'E\t'+value,b'U\t2\tZ',b'V\t0\t3\t2006-03-04 12:00:00\tY'],Counter()))
        self.assertEqual(parsed(b'1'),parsed(b'0'))

    def test_case_rule(self):
        rows=[b'E\t1',b'U\t2\tCandidate',b'V\t1\t4\t2007-07-09 13:14:00\tAlice_A']
        v=list(b.parse(audit.normalized(rows),Counter()))[0]
        self.assertEqual(v.match,audit.match_key(b'alice a',b'candidate',v.at))
        archive=[b'SRC:Alice A',b'TGT:Candidate',b'VOT:1',b'DAT:13:14, 9 July 2007']
        self.assertEqual(audit.secondary(audit.normalized(archive),[(v.match,1)])['match'],1)
        self.assertEqual(b.crosscheck(archive,[dict(match=v.match,raw=1)])['missing'],1)

    def test_public_audit(self):
        report=audit.load(audit.DOCS/'ballots.json',audit.SCORE)
        verify=audit.load(audit.DOCS/'ballots-audit.json')
        self.assertEqual(verify['forecast'],report['forecast'])
        self.assertEqual(verify['score'],audit.SCORE)
        audit.compare(verify['primary'],report['comparisons']['history']['candidate'])
        self.assertEqual(sum(verify['normalized'].values()),report['n'])
        self.assertEqual(report['crosscheck']['missing'],346)
        self.assertFalse(report['advantage'])
        self.assertGreater(verify['primary']['interval'][1],0)
        self.assertEqual(b.version(),report['version'])
