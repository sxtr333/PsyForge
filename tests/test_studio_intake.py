from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import studio_intake as intake, studio_memory_control as control
from tests.test_studio_raters import mark

h=intake.h
r=intake.raters
DESIGN=dict(mode='basic',synthetic=True,development=2,test=2)


def demo(root):
    intake.template(root,True)
    key=intake.freeze(root,DESIGN)
    (root/intake.FUTURE).write_bytes((root/'пример.csv').read_bytes())
    intake.attach(root,key)
    job=r.prepare(root,['one','two','three'])
    mark(root,'first',{'e2':'Уточнить','e3':'Уйти'})
    mark(root,'second',{'e2':'Уточнить','e3':'Отказаться'})
    review=r.adjudicate(root,job)
    mark(root,'adjudication',{'e3':'Уйти'})
    r.finish(root,job,review)
    return key


class Intake(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)/'custodian'
        self.out=Path(td.name)/'operator'

    def test_isolated_blind_pipeline(self):
        c,p=self.root,self.out
        key=demo(c)
        with patch('sys.argv',['run','seal',str(c)]):
            checksum=h.main()
        self.assertEqual(intake.export(c,key,checksum,p),checksum)
        self.assertEqual({f.name for f in p.iterdir()},{'receipt.json','input.json'})
        self.assertEqual(p.stat().st_mode & 0o077,0)
        data,public=h.read(p/'input.json'),h.read(p/'receipt.json')
        for f in p.iterdir():
            self.assertEqual(f.stat().st_mode & 0o077,0)
        for word in ('какая помощь','Прервал','УЧЕБНЫЙ','nonce','наблюдения'):
            self.assertNotIn(word,str((data,public)))
        with self.assertRaises(FileExistsError):
            intake.export(c,key,checksum,p)
        with self.assertRaises(ValueError):
            intake.export(c,key,checksum,c/'unsafe')
        def api(endpoint,body=None):
            if endpoint=='tags':
                return dict(models=[dict(name=h.basic.MODEL,digest='fake')])
            if endpoint=='version':
                return dict(version='fake')
            self.assertEqual(endpoint,'generate')
            self.assertNotIn('какая помощь',str(body))
            return dict(done=True,done_reason='stop',prompt_eval_count=50,model=h.basic.MODEL,response='{"code":0}')
        plan=h.register(data,public,checksum,api)
        reg=h.digest(plan)
        proof=control.lock(data,public,checksum,plan,reg)
        record=h.predict(data,public,checksum,plan,reg,api)
        scores=control.score(data,h.read(c/'labels.json'),h.documents(c),DESIGN,h.read(c/'private.json')['nonce'],
                            checksum,plan,reg,record,h.digest(record),proof,h.digest(proof))
        self.assertEqual(scores['assessment'],'synthetic')
        self.assertEqual(scores['comparisons']['resolved']['previous']['n'],2)
        labels=h.read(c/'labels.json')
        labels['first']['actions']['e2']='Уйти'
        (c/'labels.json').write_bytes(h.encode(labels))
        with self.assertRaises(ValueError):
            intake.export(c,key,checksum,p.parent/'other')

    def test_import_has_no_dependency_on_future(self):
        results=[]
        for i in range(2):
            c=self.root.parent/str(i)
            intake.template(c,True)
            key=intake.freeze(c,DESIGN)
            rows=[['e2','Наблюдение '+str(i)],['e3','Другое наблюдение']]
            (c/intake.FUTURE).write_bytes(intake.table(intake.NEXT,rows))
            stamp=intake.attach(c,key)
            results.append((key,(c/'input.json').read_bytes(),stamp))
        self.assertEqual(results[0][:2],results[1][:2])
        self.assertNotEqual(results[0][-1],results[1][-1])

    def test_bad_rows_do_not_publish(self):
        c=self.root
        intake.template(c,True)
        rows=[row for _,row in intake.read_table((c/intake.HISTORY).read_bytes(),intake.HEAD)]
        for field,value in [(0,'Обучение'),(1,'e1'),(4,'3'),(5,'История'),(7,'Уточнить')]:
            copy=[row[:] for row in rows]
            copy[-1][field]=value
            (c/intake.HISTORY).write_bytes(intake.table(intake.HEAD,copy))
            with self.assertRaises(ValueError):
                intake.freeze(c,DESIGN)
        for field,value in [(2,'F0'),(3,'s0')]:
            copy=[row[:] for row in rows]
            for row in copy[-3:]:
                row[field]=value
            (c/intake.HISTORY).write_bytes(intake.table(intake.HEAD,copy))
            with self.assertRaises(ValueError):
                intake.freeze(c,DESIGN)
        for a,b in zip(rows[-3:],rows[:3]):
            a[6]=b[6].upper()
            a[4]=str(int(a[4])+20)
        (c/intake.HISTORY).write_bytes(intake.table(intake.HEAD,rows))
        with self.assertRaisesRegex(ValueError,'Повтор текста'):
            intake.freeze(c,DESIGN)
        self.assertFalse((c/'input.json').exists())

    def test_failed_attachment_allows_correction(self):
        c=self.root
        intake.template(c,True)
        with self.assertRaises(ValueError):
            intake.freeze(c,DESIGN|dict(synthetic=False))
        with self.assertRaises(ValueError):
            intake.freeze(c,DESIGN|dict(test=3))
        key=intake.freeze(c,DESIGN)
        for case,text in [('e2','Повтор'),('e9','Чужая'),('e3','')]:
            (c/intake.FUTURE).write_bytes(intake.table(intake.NEXT,[['e2','Первый'],[case,text]]))
            with self.assertRaises(ValueError):
                intake.attach(c,key)
        self.assertFalse((c/'evidence.json').exists())
        (c/intake.FUTURE).write_bytes((c/'пример.csv').read_bytes())
        for name in ('input.json',intake.HISTORY,'protocol.txt','intake.json'):
            path=c/name
            original=path.read_bytes()
            path.write_bytes(original.replace(b'5',b'7') if name.endswith('.json') else original+b'!')
            with self.assertRaises(ValueError):
                intake.attach(c,key)
            path.write_bytes(original)
        self.assertEqual(intake.attach(c,key),r.snapshot(c)[0])
        with self.assertRaises(FileExistsError):
            intake.attach(c,key)

    def test_published_qwen_on_demo(self):
        report=h.read(intake.PROTOCOL.with_name('intake-demo.json'))
        self.assertEqual(h.digest(report),'e9f85ad38c32f60efdb62d662f0b47aaf1a63ad23da072e310a977a026b704c7')
        key=demo(self.root)
        self.assertEqual(h.digest(report['intake']),key)
        receipt,plan,forecast,proof=[report[k] for k in ('receipt','plan','forecast','memory-lock')]
        data=h.read(self.root/'input.json')
        args=[data,h.read(self.root/'labels.json'),h.documents(self.root),receipt['design'],
              report['private']['nonce'],h.digest(receipt),plan,h.digest(plan),forecast,h.digest(forecast)]
        self.assertEqual(h.score(*args),report['score'])
        self.assertEqual(control.score(*args,proof,h.digest(proof)),report['memory-score'])
        self.assertEqual(report['score']['assessment'],'synthetic')
        self.assertIsNone(report['score']['primary_beats_base'])
        self.assertEqual(report['score']['result']['brier'],.875)
        self.assertEqual(report['memory-score']['comparisons']['resolved']['personal']['interval'],[-.375,.125])
