import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import tempfile
from tools.studio_cycle_audit import verify
from psyforge.studio import studies, actors, discovery
from tests.test_studio_agents import PLAN,fake


class Audit(unittest.TestCase):
    def test_compare_to_parent_and_control(self):
        with tempfile.TemporaryDirectory() as work, patch('psyforge.studio.actors.request',side_effect=fake), closing(actors.Interview(':memory:', actors.DEFAULT, 'test')) as actor:
            root=Path(work)
            p=PLAN|dict(order='discover')
            for n in (1,2):
                r=studies.create(root,p,actor=actor)
                job=dict(state='done',result=r['id'],digest=actor.digest,sources=r['sources'],
                         commitment=r["discovery"]["commitment"],updated=r['date'],frozen_at=r['date'],seconds=2)
                with closing(studies.open_study(root,r['id'])) as db:
                    report,proof=verify(db,root,job)
                    self.assertEqual(proof['generated'],0)
                    self.assertEqual(proof['by_seed'][0]['seed'],p['seed']+1)
                    self.assertEqual(report['discovery']['plan']['cycle'],n)
                    with self.assertRaises(ValueError):
                        verify(db,root,job|dict(commitment='tampered'))
                p.update(seed=r['first']+1,prior=discovery.continuation(r))
