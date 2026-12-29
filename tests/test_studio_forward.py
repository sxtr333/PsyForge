from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from tools import studio_forward as f
from tools.studio_forward import h, intake, screen, raters
from tests.test_studio_raters import demo,mark,fixture


def finalize(c,ack,decisions):
    scan=h.write(c/'screen.json',screen.snapshot(c))
    jobs=screen.prepare(c,scan,['a','b','c'])
    for role in ['first','second']:
        mark(c,role,decisions[role]['actions'])
    review=raters.adjudicate(c,jobs)
    if decisions['adjudication']['actions']:
        mark(c,'adjudication',decisions['adjudication']['actions'])
    marks=raters.finish(c,jobs,review)
    return f.seal(c,ack,scan,jobs,review,marks)


def start_csv(c):
    intake.template(c,True)
    (c/'пример.csv').unlink()
    return intake.freeze(c,dict(mode='basic',synthetic=True,development=2,test=2))


def finish_csv(c,ack,key):
    (c/intake.FUTURE).write_bytes(intake.table(intake.NEXT,[
        ['e2','Спросил, какая помощь нужна.'],['e3','Прервал разговор и ушёл.']]))
    intake.attach(c,key)
    actions={'e2':'Уточнить','e3':'Уйти'}
    votes=dict(first=actions,second=dict(actions,e2='Поддержать'),adjudication={'e2':'Уточнить'})
    return finalize(c,ack,{k:dict(actions=v) for k,v in votes.items()})


class Forward(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c=Path(tmp.name)/'C'
        self.p=Path(tmp.name)/'P'
        self.version='local'

    def api(self,path,payload=None):
        if path=='tags':
            return dict(models=[dict(name=m,digest=m) for m in h.panel.MODELS])
        if path=='version':
            return dict(version=self.version)
        self.assertFalse((self.c/'evidence.json').exists())
        return dict(done=True,done_reason='stop',prompt_eval_count=50,model=payload['model'],response='{"code":1}')

    def begin(self,key=None):
        ticket=f.export(self.c,self.p,key)
        self.assertEqual({p.name for p in self.p.iterdir()},f.INPUT)
        reg=f.register(self.p,ticket,self.api)
        pred=f.predict(self.p,ticket,reg,self.api)
        ack=f.acknowledge(self.c,ticket,reg,pred,key)
        self.assertFalse((self.c/'forward-prediction.json').exists())
        return ack

    def test_csv_replay_and_tamper(self):
        c,p=self.c,self.p
        key=start_csv(c)
        ack=self.begin(key)
        sealed=finish_csv(c,ack,key)
        report=f.evaluate(c,p,sealed)
        self.assertEqual(report['assessment'],'synthetic')
        self.assertFalse(report['timing_verified'])
        self.assertEqual(set(report['memory']),{'previous','transition','personal'})
        self.assertNotIn('Спросил',str(report))
        for file in [c/'first.json',c/'adjudication.json',c/'review.json',c/'input.json',
                     c/'evidence.json',c/'labels.json',c/'forward-ack.json',c/'forward-seal.json',
                     p/'forward-prediction.json',p/'forward-plan.json',p/'forward.json']:
            raw=file.read_bytes()
            file.write_bytes(b'{}')
            with self.subTest(file=file), self.assertRaises((ValueError,KeyError)):
                f.evaluate(c,p,sealed)
            file.write_bytes(raw)
        for name in [intake.HISTORY,intake.FUTURE,'protocol.txt','first.html']:
            path=c/name
            raw=path.read_bytes()
            path.write_bytes(raw+b' ')
            with self.subTest(name=name), self.assertRaises(ValueError):
                f.evaluate(c,p,sealed)
            path.write_bytes(raw)

    def test_panel(self):
        c=self.c
        c.mkdir()
        demo(c,'panel')
        evidence=(c/'evidence.json').read_bytes()
        (c/'evidence.json').unlink()
        ack=self.begin()
        (c/'evidence.json').write_bytes(evidence)
        sealed=finalize(c,ack,fixture('panel')[1])
        r=f.evaluate(c,self.p,sealed)
        self.assertEqual(r['result']['primary'],h.basic.MODEL+'/central')
        self.assertEqual(set(r['result']['results']),{m+'/' +a for m in h.panel.MODELS for a in h.panel.ARMS})

    def test_preexisting_observation(self):
        key=start_csv(self.c)
        future=self.c/intake.FUTURE
        future.write_bytes(future.read_bytes()+b' ')
        with self.assertRaises(ValueError):
            f.export(self.c,self.p,key)
        self.assertFalse(self.p.exists())

    def test_substitution_and_late_ack(self):
        c,p=self.c,self.p
        key=start_csv(c)
        ticket=f.export(c,p,key)
        reg=f.register(p,ticket,self.api)
        self.version='changed'
        with self.assertRaises(ValueError):
            f.predict(p,ticket,reg,self.api)
        self.version='local'
        h.write(p/'leak.json',{})
        with self.assertRaises(ValueError):
            f.predict(p,ticket,reg,self.api)
        (p/'leak.json').unlink()
        pred=f.predict(p,ticket,reg,self.api)
        h.write(c/'evidence.json',{})
        with self.assertRaises(ValueError):
            f.acknowledge(c,ticket,reg,pred,key)

    def test_replaced_valid_forecast_rejected(self):
        key=start_csv(self.c)
        ack=self.begin(key)
        seal=finish_csv(self.c,ack,key)
        path=self.p/'forward-prediction.json'
        record=h.read(path)
        record['forecast']['predictions']['e2']=0
        path.write_bytes(h.encode(record))
        with self.assertRaises(ValueError):
            f.evaluate(self.c,self.p,seal)

    def test_forecast_with_no_recorded_ack_cannot_be_scored(self):
        key=start_csv(self.c)
        ticket=f.export(self.c,self.p,key)
        registration=f.register(self.p,ticket,self.api)
        f.predict(self.p,ticket,registration,self.api)
        with self.assertRaises(FileNotFoundError):
            finish_csv(self.c,'a'*64,key)

    def test_symlink_and_extra_file(self):
        key=start_csv(self.c)
        ticket=f.export(self.c,self.p,key)
        path=self.p/'input.json'
        path.unlink()
        path.symlink_to(self.c/'input.json')
        with self.assertRaises(ValueError):
            f.register(self.p,ticket,self.api)

    def test_fixture_summary_only(self):
        report=h.read(Path(f.__file__).resolve().parents[1]/'docs/studio/v7/forward-demo.json')
        self.assertEqual(h.digest(report),'60f5c220823f24fe47443f2e1093188949e6d670127db728afcf9e1d10ac2341')
        self.assertEqual(report['assessment'],'synthetic')
        self.assertIsNone(report['primary_beats_base'])
        self.assertFalse(report['provenance_verified'] or report['timing_verified'])
        self.assertNotIn('labels',report['result'])

    def test_registration_stale_input(self):
        key=start_csv(self.c)
        ticket=f.export(self.c,self.p,key)
        def changing(path,payload=None):
            with (self.p/'input.json').open('ab') as fp:
                fp.write(b' ')
            return self.api(path,payload)
        with self.assertRaises(ValueError):
            f.register(self.p,ticket,changing)
        self.assertFalse((self.p/'forward-plan.json').exists())

    def test_last_call_changes_folder(self):
        key=start_csv(self.c)
        ticket=f.export(self.c,self.p,key)
        reg=f.register(self.p,ticket,self.api)
        generated=False
        def changing(path,payload=None):
            nonlocal generated
            if path=='generate':
                generated=True
            if generated and path=='version':
                (self.p/'evidence.json').touch(exist_ok=True)
            return self.api(path,payload)
        with self.assertRaises(ValueError):
            f.predict(self.p,ticket,reg,changing)
        self.assertTrue(generated)
        self.assertFalse((self.p/'forward-prediction.json').exists())
