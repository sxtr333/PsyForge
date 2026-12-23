import unittest
from tools import studio_trajectories as t


def sample():
    def row(i):
        history=[dict(day=j,event=f'Ситуация {i} {j}',action=t.ACTIONS[j]) for j in (1,2)]
        return dict(id=str(i),subject=f's{i}',family=f'g{i}',history=history,day=3,event=f'Запрос {i}')
    return dict(source='1'*64,permission='2'*64,codebook='3'*64,
                development=[dict(row(i),action=t.ACTIONS[0]) for i in range(2)],
                test=[row(i) for i in (2,3)])


class TrajectoryTest(unittest.TestCase):
    def api(self,path,payload=None):
        if path=='tags':
            return dict(models=[dict(name=t.MODEL,digest='abc')])
        if path=='version':
            return dict(version='local')
        self.assertNotIn('subject',payload['prompt'])
        self.assertNotIn('family',payload['prompt'])
        return dict(done=True,done_reason='stop',prompt_eval_count=50,model=t.MODEL,response='{"code":1}')

    def test_leakage(self):
        for change in (dict(day=2),dict(family='g0'),dict(subject='s1'),dict(action='Уйти')):
            data=sample()
            data['test'][1].update(change)
            with self.assertRaises(ValueError):
                t.plan(data,self.api)

    def test_score(self):
        data=sample()
        plan=t.plan(data,self.api)
        forecast=t.forecast(data,plan,self.api)
        key=t.sha(t.encode(forecast))
        labels=dict(first=dict(rater='a',actions={'2':'Настаивать','3':'Уйти'}),
                    second=dict(rater='b',actions={'2':'Настаивать','3':'Настаивать'}),
                    adjudication=dict(rater='c',actions={'3':'Настаивать'}))
        result=t.score(forecast,key,labels)
        self.assertEqual((result['brier'],result['baseline'],result['agreement']),(.5,2,.5))
        self.assertEqual(result['interval'],[-1.5,-1.5])
        self.assertNotIn('Запрос',str(result))
        labels['adjudication']['actions'].clear()
        with self.assertRaises(ValueError):
            t.score(forecast,key,labels)
        labels['adjudication']['actions']['3']='Настаивать'
        labels['first']['rater']='b'
        with self.assertRaises(ValueError):
            t.score(forecast,key,labels)
        labels['first']['rater']='a'
        forecast['predictions']['2']=0
        with self.assertRaises(ValueError):
            t.score(forecast,key,labels)
        data['test'][1]['event']='Новый запрос'
        with self.assertRaises(ValueError):
            t.forecast(data,plan,self.api)
