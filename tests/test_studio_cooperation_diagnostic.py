import json
from unittest import TestCase
from tools.studio_cooperation_diagnostic import decompose, diagnostic


class CooperationDiagnostics(TestCase):
    def test_constant_forecast(self):
        result=decompose([(0.25,1),(0.25,0)])
        self.assertAlmostEqual(result["brier"],0.3125)
        self.assertEqual(result["bias"],-0.25)
        self.assertEqual(result["squared_bias"],0.0625)
        self.assertEqual(result["calibration"],0.0625)
        self.assertEqual(result["uncertainty"],0.25)
        for k in ("variance","minus_twice_covariance","resolution","bin_residual"):
            self.assertEqual(result[k],0)

    def test_perfect_and_reversed(self):
        for pairs,loss,cross in [([(0,0),(1,1)],0,-0.5), ([(0,1),(1,0)],1,0.5)]:
            result=decompose(pairs)
            self.assertEqual(result["brier"],loss)
            self.assertEqual(result["calibration"],loss)
            self.assertEqual(result["resolution"],0.25)
            self.assertEqual(result["minus_twice_covariance"],cross)

    def test_grouping_is_not_exact_without_residual(self):
        x=decompose([(0.4,0),(0.5,1)])
        self.assertAlmostEqual(x["calibration"],0.0025)
        self.assertAlmostEqual(x["bin_residual"],-0.0475)
        self.assertAlmostEqual(x["brier"],0.205)

    def test_drop_whole_session_and_suppress_small_strata(self):
        rows=[dict(session=g, y=1, history=p, personal=0.5,
                   frequency=0.5, situation=0.5, count=4)
              for g,p in [("private-a",1),("private-b",0),("private-b",0)]]
        report=diagnostic(rows)
        self.assertNotIn("private",json.dumps(report))
        self.assertEqual(report["strata"],{})
        self.assertEqual(report["leave_one_out"]["personal"]["brier"],
                         dict(low=-0.25,high=0.75,opposite=1))
        self.assertAlmostEqual(report["differences"]["personal"]["brier"],2/3-0.25)

    def test_participant_weighted_contributions(self):
        rows=[dict(session=g,y=i%2,count=i,history=i/10,personal=i/9,
                   frequency=0.42,situation=0.65)
              for g in range(10) for i in range(10)]
        d=diagnostic(rows)
        self.assertEqual([v["n"] for v in d["strata"].values()],[40,20,40])
        self.assertAlmostEqual(sum(v["contribution"] for v in d["strata"].values()),
                               d["differences"]["personal"]["brier"])

    def test_invalid_inputs(self):
        for pairs in ([],[(1.1,0)],[(0.2,2)],[(float("nan"),1)]):
            with self.assertRaises(ValueError):
                decompose(pairs)
        with self.assertRaises(ValueError):
            diagnostic([dict(session=1)])
