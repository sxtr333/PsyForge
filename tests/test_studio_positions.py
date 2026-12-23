import unittest

from tools import studio_positions as positions, studio_forced as forced
from tools.studio_empathy import encode, sha


class PositionControls(unittest.TestCase):
    def test_positions_ignore_symbol_names_and_input_order(self):
        templates=list(positions.templates())
        self.assertEqual(len(set(encode(x) for x in templates)),13)
        self.assertEqual(templates[0],{})
        for i in range(4):
            hidden=positions.course.stage(['first-secret','second-secret','third-secret'],i)
            view=positions.layout(dict(reversed(list(hidden.items()))))
            self.assertEqual(templates[1+3*i]['места'],view)
            self.assertNotIn('secret',positions.request(templates[1+3*i])['prompt'])

    def test_permutation_clusters_and_abstention(self):
        record=dict(seed=42,views=[1,2,3],actual=[0,1,2])
        single=positions.summary([record],[15,0,1,2],None)
        double=positions.summary([record,record],[15,0,1,2],0)
        self.assertEqual(single['null']['p'],double['null']['p'])
        self.assertEqual(double['spatial']['correct'],6)
        self.assertEqual(double['frequency']['wrong'],4)
        self.assertIsNone(double['empty']['precision'])
        self.assertEqual(double['empty']['abstain'],6)
        self.assertEqual(double['distinct'],3)
        self.assertIsNone(positions.summary([],[],None)['spatial']['accuracy'])

    def test_forced_choice_is_independent_of_label_draw(self):
        data=dict(answers=[dict(input=sha(encode(r)),code=0) for r in forced.requests()])
        key=sha(encode(data))
        a=forced.evaluate(data,key,42)
        self.assertEqual(a,forced.evaluate(data,key,42))
        self.assertNotEqual(a['targets'],forced.evaluate(data,key,43)['targets'])
        self.assertEqual(a['summary']['expected'],8)
        self.assertEqual(a['summary']['correct'],a['targets'].count(0))
        data['answers'][0]['code']=1
        with self.assertRaises(ValueError):
            forced.evaluate(data,key,42)
        data['answers'][0]['code']=3
        with self.assertRaises(ValueError):
            forced.evaluate(data,sha(encode(data)),42)
