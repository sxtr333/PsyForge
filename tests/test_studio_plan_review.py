from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tools.studio_plan_review import MODEL, review


class PlanReview(unittest.TestCase):
    def test_blind_dedup_and_resume(self):
        calls=[]
        def fake(path,request=None):
            if path=='tags':
                return dict(models=[dict(name=MODEL,digest='abc')])
            self.assertNotIn('secret',str(request))
            calls.append(request)
            return dict(done_reason='stop',model=MODEL,response='{"plan":1}')
        rows=[dict(line='Я позвоню завтра',accepted=v,reason='secret') for v in (False,True)]
        with TemporaryDirectory() as d:
            result=review(rows,Path(d),fake,'test')
            self.assertEqual(result['matrix'],[[0,1],[0,1]])
            self.assertEqual(result['unique'],1)
            self.assertEqual(review(rows,Path(d),fake,'test')['generated'],0)
            self.assertEqual(len(calls),1)
            next(Path(d).glob('*.json')).write_text('2')
            with self.assertRaises(ValueError):
                review(rows,Path(d),fake,'test')
