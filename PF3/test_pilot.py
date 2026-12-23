import json
import unittest
from dataclasses import replace
from itertools import product

if __package__:
    from . import pilot as p
else:
    import pilot as p


class FamilyTest(unittest.TestCase):
    def test_reverse_repeat_and_no_mutable_shared_results(self):
        for seed in range(64):
            r = p.episode(seed)
            self.assertEqual(r, p.episode(seed, reverse=True))
            self.assertEqual(json.loads(json.dumps(r)), r)
            saved = r["days"][0]["B"].copy()
            r["days"][0]["A"]["ok"] = -1
            self.assertEqual(r["days"][0]["B"], saved)
            self.assertNotEqual(p.episode(seed), r)

    def test_only_final_day_counts(self):
        for seed in range(80):
            c = p._calendar(seed)
            r = p.episode(seed)
            self.assertEqual([x["day"] for x in r["days"]], [1, 2, 3])
            for role in "AB":
                for day, free in zip(r["days"], (c.free, c.free, c.later())):
                    t = day[role]
                    hour = int(t["choice"][:2])
                    self.assertIn(hour, p.HOURS)
                    self.assertEqual(t["ok"], int(hour in set(free[0]).intersection(free[1])))
                self.assertEqual(r[role.lower()], r["days"][-1][role]["ok"])

    def test_first_two_days_cannot_read_future(self):
        c = p._Calendar(((18,19),(18,20)), (18,18), 18, (0,20,18))
        alt = replace(c, change=(1,19,18))
        for key in "AB":
            self.assertEqual(p._run(c,key,True)[:2], p._run(alt,key,True)[:2])

    def test_unreported_availability_cannot_change_choice(self):
        c = p._Calendar(((18,19),(18,20)), (19,20), 21, (0,20,19))
        # Neither the answers to "21?" nor the reported preferences change.
        alt = replace(c, free=((18,19),(19,20)))
        for key in "AB":
            old, new = p._run(c,key,True)[0], p._run(alt,key,True)[0]
            self.assertEqual(old["line"],new["line"])
            self.assertEqual(old["choice"],new["choice"])

    def test_branch_specific_information_is_private(self):
        c = p._Calendar(((18,19),(18,20)), (18,18), 19, (0,20,18))
        alt = replace(c, preferred=(19,20))
        self.assertEqual(p._run(c,"A",True), p._run(alt,"A",True))
        self.assertNotEqual(p._run(c,"B",True), p._run(alt,"B",True))

    def test_swapping_family_names_does_not_change_results(self):
        for seed in range(64):
            c = p._calendar(seed)
            who, old, new = c.change
            swapped = p._Calendar(c.free[::-1], c.preferred[::-1], c.first, (1-who,old,new))
            for key, memory in product("AB", (True,False)):
                a = p._run(c,key,memory)
                b = p._run(swapped,key,memory)
                self.assertEqual([(t["choice"], t["ok"]) for t in a],
                                 [(t["choice"], t["ok"]) for t in b])

    def test_no_memory_removes_personal_evidence(self):
        for seed in range(100):
            r = p.episode(seed, memory=False)
            self.assertEqual(r["days"][-1]["A"], r["days"][-1]["B"])
            self.assertEqual(r["days"][0], p.episode(seed)["days"][0])
            self.assertEqual(r, p.episode(seed, memory=False,reverse=True))

    def test_always_solvable(self):
        for i in range(90):
            c = p._calendar(i)
            for free in (c.free, c.later()):
                self.assertTrue(set(free[0]) & set(free[1]))
                self.assertTrue(all(len(set(slots)) == 2 for slots in free))

    def test_bad_arguments(self):
        for bad in (-1, 0.1, False, "42", None):
            with self.assertRaises(ValueError):
                p.episode(bad)
        with self.assertRaises(ValueError):
            p.episode(1, memory=1)


if __name__ == "__main__":
    unittest.main()
