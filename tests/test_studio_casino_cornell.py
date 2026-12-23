import unittest
from tools import studio_casino_cornell as adapter
from tools import studio_casino as c


class Cornell(unittest.TestCase):
    def setUp(self):
        self.people={w:dict(meta=dict(personality={"svo":"proself",
                     "big-five":dict.fromkeys(c.TRAITS,3)})) for w in ("speaker_a","speaker_b")}
        self.info={"pair":dict(meta=dict(participant_info={
            f"mturk_agent_{i}":dict(value2issue=dict(High="Food",Medium="Water",Low="Firewood"))
            for i in [1,2]}))}
        self.rows=[{"id":i,"conversation_id":"pair","text":"Never copy this",
                    "reply-to":i-1 if i else None,"speaker":("speaker_a","speaker_b")[i%2],
                    "meta":{"annotations":label,"speaker_internal_id":f"mturk_agent_{1+i%2}"}}
                   for i,label in enumerate(["","small-talk","other-need, self-need",None,None])]
        self.rows[3]["meta"]["data"]="service"
        self.rows[4]["meta"]["issue2youget"]={}

    def run_sample(self):
        return adapter.normalize(self.people,self.info,self.rows[::-1],"fixed")

    def test_isolation_and_order(self):
        pairs, stats=self.run_sample()
        self.assertEqual(stats["system"],2)
        self.assertEqual(pairs[0]["speakers"][0]["self_need"],[False,True])
        self.assertNotIn("speaker_a",str(pairs))
        self.assertNotIn("Never copy this",str(pairs))
        self.assertEqual((pairs,stats),self.run_sample())

    def test_filters(self):
        self.people["speaker_a"]["meta"]["personality"]["svo"]="unclassified"
        self.assertEqual(self.run_sample()[1]["unclassified"],1)
        self.rows[0]["meta"]["annotations"]=None
        self.assertEqual(self.run_sample()[1]["partial"],1)
        for t in self.rows:
            t["meta"]["annotations"]=None
        self.assertEqual(self.run_sample()[1]["unannotated"],1)

    def test_bad_chain_or_release(self):
        self.rows[1]["reply-to"]=42
        with self.assertRaises(ValueError):
            self.run_sample()
        with self.assertRaises(ValueError):
            adapter.extract(b"","fixed")
