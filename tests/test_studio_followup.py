import unittest
from unittest.mock import patch
from tools import studio_followup as f


class FollowUp(unittest.TestCase):
    @patch.object(f,'queue')
    def test_once_only(self,post):
        first=dict(params=f.SETTINGS,model="qwen2.5:14b-instruct",id=f.FIRST,state="done",series=True,digest='a')
        second=dict(first,id='second',params=dict(f.SETTINGS,seed=73020,prior=dict(parent=f.FIRST)))
        post.return_value=second
        self.assertEqual(f.next_cycle(first,[first]),second)
        self.assertEqual(post.call_args.args[0]['parent'],f.FIRST)
        self.assertEqual(post.call_args.args[0]['seed'],73020)
        self.assertEqual(f.next_cycle(first,[first,second]),second)
        for t in [dict(first,params=dict(f.SETTINGS,seed=73030)),dict(second,digest='b')]:
            with self.assertRaises(ValueError):
                f.next_cycle(first,[first,t])
        with self.assertRaises(ValueError):
            f.next_cycle(dict(first,state='paused'),[])
        post.assert_called_once()
