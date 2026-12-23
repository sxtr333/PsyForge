import unittest
from tools import studio_dyads as d, studio_dyads_panel as panel


class Dyads(unittest.TestCase):
    def test_pairs_disjoint(self):
        tr,te=d.split()
        self.assertEqual(len(tr),len(te))
        self.assertEqual(len(set(tr+te)),64)
        self.assertEqual(sorted(tr+te),list(range(64)))

    def test_boundary(self):
        stress=[0,0,1,1,1,1,0,1]
        support=[0,0,0,0,1,1,0,0]
        self.assertEqual(d.features(stress[:6],support[:6]),(1,1,1,1,.2,.6))
        self.assertEqual(d.features(stress[:7],support[:7]),(1,0,0,0,2/6,4/6))

    def test_verified_totals_only(self):
        r=panel.data()
        a=r['primary']
        t=r['time']
        self.assertEqual(a['test_pairs']*42,a['intervals'])
        self.assertEqual(a['intervals'],t['change']['n']+t['stable']['n'])
        self.assertEqual(sum(a['primary'][k] for k in ('won','lost','tied')),32)
        self.assertAlmostEqual(a['models']['base']['brier']-a['models']['history']['brier'],a['primary']['gain'])
        self.assertLess(a['secondary']['no_stress_history']['ci'][0],0)
        self.assertGreater(a['secondary']['no_stress_history']['ci'][1],0)
        self.assertGreater(t['change']['history'],t['stable']['history'])
        src=panel.JS.read_text()
        self.assertEqual(panel.generated(src),src)
        self.assertNotIn('IKCB01',src)

    def test_change_forecast(self):
        from tools import studio_dyads_switch as switch
        tested=[]
        for train,test in switch.blocks():
            self.assertFalse(set(test)&set(train))
            self.assertEqual(len(train),56)
            tested.extend(test)
        self.assertEqual(sorted(tested),list(range(64)))
        self.assertEqual(switch.run_length([1,1,1]),3)
        self.assertEqual(switch.run_length([1,1,0,1]),1)
        t=panel.data()['transitions']
        self.assertEqual(t['onset']['n']+t['offset']['n'],64*42)
        self.assertEqual(sum(v>0 for v in t['folds']),4)
