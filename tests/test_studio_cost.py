import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from psyforge.studio import studies, actors
from tools import studio_cost as cost
from tests.test_studio_agents import fake, PLAN


class CostTests(unittest.TestCase):
    def test_prices_and_hit_limits(self):
        self.assertAlmostEqual(cost.price('deepseek-flash',10**6,10**6),.75)
        self.assertAlmostEqual(cost.price('deepseek-v4-pro',10**6,10**6,500000,True),4.642)
        with self.assertRaises(ValueError):
            cost.price('deepseek-flash',10,1,11)

    def test_no_double_billing_or_identifiers(self):
        m=cost.Meter(len)
        reply=dict(line='Пример ответа',feeling='интерес',intent='Первый',draw='a',attempt=2)
        args=('Гость','Задание',{'секрет':'не выводить'},['Первый'],reply)
        m.add(*args)
        m.add(*args)
        system,prompt,answer=cost.messages(*args)
        self.assertEqual(m.tally['draws'],2)
        self.assertEqual(m.tally['unique'],1)
        self.assertEqual(m.tally['requests'],2)
        self.assertEqual(m.tally['inputs'],2*(len(system)+len(prompt)+cost.CHAT_OVERHEAD))
        self.assertEqual(m.tally['outputs'],2*len(answer))
        self.assertNotIn('секрет',str(m.tally))

    def test_offline_verified_replay_and_accounting(self):
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            with closing(actors.Interview(':memory:',actors.DEFAULT,'test')) as agent, patch.object(
                    actors,'request',side_effect=fake):
                r=studies.create(folder,PLAN,actor=agent)
            result=cost.measure(folder/(r['id']+'.sqlite'),{m:len for m in cost.RATES})
            combined=cost.summary([result])
            for row in combined['combined'].values():
                self.assertEqual(row['draws'],r['totals']['agent_lines'])
                self.assertEqual(row['unique'],r['unique_draws'])
                self.assertEqual(row['requests'],row['unique']+row['retries'])
                self.assertGreater(row['off_peak_usd'],0)
                self.assertEqual(row['peak_usd'],2*row['off_peak_usd'])
            with self.assertRaises(ValueError):
                cost.summary([result,result])
            self.assertNotIn('Энди',json.dumps(combined,ensure_ascii=False))
