from pathlib import Path
import tempfile
import unittest

from tools import studio_cooperation as c
from tools import studio_cooperation_score as scoring


def decisions():
    return [dict(User_ID=str(2*g+u),Experiment_number=g,Round_number=n,S=n,T=10,
                 Opponent_ID='pair',Action='D' if u else 'C',Opponent_Action='C' if u else 'D')
            for g in range(45) for n in range(1,11) for u in range(2)]


class Cooperation(unittest.TestCase):
    def test_extraction_never_sends_future_and_group(self):
        rows=decisions()
        items,hidden,summary=c.extract(rows)
        self.assertEqual((len(items),summary['development']),(60,30))
        self.assertEqual(set(items[0]),{'history','S','T'})
        self.assertEqual([x[0] for x in items[0]['history']],list(range(1,10)))
        rows[-1]['Action']=rows[-2]['Opponent_Action']='C'
        other,changed,_=c.extract(rows)
        self.assertEqual(items,other)
        self.assertNotEqual(hidden,changed)
        rows[-1]['Action']='D'
        with self.assertRaises(ValueError):
            c.extract(rows)
        with self.assertRaises(ValueError):
            c.extract(decisions()+[rows[0]])

    def test_blind_cache_and_seal(self):
        rows=decisions()
        visible,hidden,counts=c.extract(rows)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            folder=root/'blind'
            folder.mkdir()
            receipt=c.save(folder/'receipt',dict(plan=c.PLAN,source=c.SOURCE,counts=counts,
                script=c.sha(Path(c.__file__).read_bytes()),inputs=c.save(folder/'inputs',visible),
                labels=c.save(root/'labels',hidden)))
            requests=[]
            def api(command,payload=None):
                if command=='tags':
                    return dict(models=[dict(name='qwen2.5:14b-instruct',digest='a'*64)])
                if command=='version':
                    return dict(version='local')
                requests.append(payload)
                return dict(model=payload['model'],done=True,done_reason='stop',
                            prompt_eval_count=200,response='{"percent":50}')
            c.infer(folder,receipt,api)
            self.assertEqual(len(requests),3)
            key=c.sha((folder/'sealed').read_bytes())
            result=scoring.score(root,key,receipt)
            self.assertEqual(result['brier']['history'],.25)
            self.assertFalse(result['compared']['frequency']['superior'])
            self.assertNotIn('User_ID',str(result))
            (root/'labels').write_text('[]')
            with self.assertRaises(ValueError):
                scoring.score(root,key,receipt)

    def test_one_outlier_group_does_not_pass(self):
        result=scoring.estimate([(-1,1)]+[(0,1)]*29)
        self.assertFalse(result['superior'])
        self.assertEqual(result['leave_one_out'][1],0)
        self.assertTrue(scoring.estimate([(-.2,1)]*30)['superior'])
