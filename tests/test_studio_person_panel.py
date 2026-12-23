import json
import unittest
from tools import studio_person_panel as p
from tests.test_studio_trajectories import sample


def example():
    data=sample()
    for i,r in enumerate(data['development']+data['test']):
        who=['Коллега','Друг','Сосед','Наставник'][i]
        r.update(who=who,topic='clarity',event=who+' спрашивает, почему вчера не было ответа.',
            profile=dict(day=0,needs=['выбор','ясность','поддержка'],values=['доверие','свобода','семья'],
                         defenses=['отдалиться','оправдаться','настоять'],initial=dict.fromkeys(p.KEYS,50)))
        r['history'][0].update(who=who,topic='clarity',action='Уточнить',
            event=who+' не пришёл вовремя.',reaction='Прервать разговор',mood='тревога')
        r['history'][1].update(who=who,topic='clarity',action='Предложить решение',
            event=who+' предложил обсудить опоздание.',reaction='Сотрудничать',mood='облегчение')
    return data


def decisions():
    return dict(first=dict(rater='a',actions={'2':'Уточнить','3':'Уйти'}),
                second=dict(rater='b',actions={'2':'Уточнить','3':'Настаивать'}),
                adjudication=dict(rater='c',actions={'3':'Настаивать'}))


class PersonPanel(unittest.TestCase):
    def api(self,path,payload=None):
        if path=='tags':
            return dict(models=[dict(name=m,digest=m) for m in p.MODELS])
        if path=='version':
            return dict(version='local')
        for s in ('Энди','P-01','family','subject','rater','Коллега'):
            self.assertNotIn(s,payload['prompt'])
        return dict(done=True,done_reason='stop',prompt_eval_count=50,model=payload['model'],response='{"code":1}')

    def test_memory_and_alternatives(self):
        r=example()['test'][0]
        c=p.context(r,'central')
        self.assertEqual(len(c['воспоминания']),2)
        self.assertTrue(any(x['сейчас'] for x in c['воспоминания']))
        self.assertGreater(p.context(r,'guarded')['состояние']['distrust'],c['состояние']['distrust'])
        self.assertLess(p.context(r,'trusting')['состояние']['distrust'],c['состояние']['distrust'])
        self.assertEqual(p.context(r,'no_recall')['воспоминания'],[])
        self.assertEqual(set(p.context(r,'situation')),{'ситуация','собеседник'})

    def test_reject_leaks(self):
        for item in [dict(action='Уйти'),dict(family='g0'),dict(day=1)]:
            data=example()
            data['test'][0].update(item)
            with self.assertRaises(ValueError):
                p.plan(data,self.api)
        data=example()
        data['test'][0]['profile']['day']=3
        with self.assertRaises(ValueError):
            p.plan(data,self.api)

    def test_seal(self):
        data=example()
        plan=p.plan(data,self.api)
        key=p.sha(p.encode(plan))
        record=p.forecast(data,plan,self.api)
        seal=p.sha(p.encode(record))
        report=p.score(record,seal,decisions(),key)
        self.assertEqual(len(report['results']),10)
        self.assertNotIn('Сосед',json.dumps(report,ensure_ascii=False))
        self.assertFalse(report['provenance_verified'])
        record['results'][plan['primary']]['2']=0
        with self.assertRaises(ValueError):
            p.score(record,seal,decisions(),key)
