from contextlib import closing
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from psyforge.studio import actors, course, jobs, mind
from tests.test_studio_agents import fake


class LivePreview(unittest.TestCase):
    def test_only_public_geometry(self):
        frames=[]
        def capture(event):
            if 'live' in event:
                frames.append(event['live'])
        with patch.object(actors,'request',side_effect=fake), closing(
                jobs.LiveInterview(':memory:',actors.DEFAULT,'fake',capture)) as agent:
            scene=course.stage(['Скрытый А','Скрытый Б','Скрытый В'],0)
            initial=sorted((p['x'],p['z']) for p in scene.values())
            course.movement(agent,scene,5,[],lambda frame: None)
            self.assertGreaterEqual(len(frames),6)
            self.assertNotIn('Скрытый',json.dumps(frames,ensure_ascii=False))
            for f in frames:
                self.assertEqual(set(f),{'stage','role','line','feeling','places','marker'})
                self.assertEqual(f['stage'],'field')
                self.assertIn(f['role'],f['places'])
                self.assertEqual(set(f['marker']),{'x','z'})
                self.assertTrue(all(set(v)=={'x','z'} for v in f['places'].values()))
            self.assertEqual(sorted((p['x'],p['z']) for p in frames[0]['places'].values()),initial)
            self.assertEqual(frames[0]['places'],frames[2]['places'])
            self.assertNotEqual(frames[0]['places'],frames[3]['places'])
            agent.ask('Клиент','тест',{'собеседник':'Мать','воспоминание':'Скрытый текст'},mind.ACTIONS,100)
            self.assertEqual(frames[-1]['stage'],'life')
            self.assertEqual(frames[-1]['peer'],'Мать')
            self.assertNotIn('Скрытый',str(frames[-1]))

    def test_queue_snapshot_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            q=jobs.Queue(root,lambda:{actors.DEFAULT:'test'})
            reached=threading.Event()
            gate=threading.Event()
            def generate(payload):
                if q.live and q.live['stage']=='field':
                    reached.set()
                    gate.wait(6)
                return fake(payload)
            with patch.object(actors,'request',side_effect=generate):
                task=q.start(dict(seed=77,repeats=1,count=1,variant=0,baseline=0,followup=0,
                                  cadence=1,enable_transfer=True))
                key=task['id']
                try:
                    self.assertTrue(reached.wait(6))
                    preview=q.get(key)['live']
                    self.assertEqual(preview['stage'],'field')
                    preview['places'].clear()
                    self.assertEqual(len(q.get(key)['live']['places']),3)
                    self.assertNotIn('live',q.control(key,'pause'))
                finally:
                    gate.set()
                    q.thread.join(10)
                self.assertEqual(q.get(key)['state'],'paused')
                self.assertNotIn('live',json.loads(q.path(key).read_bytes()))
                q.control(key,'resume')
                q.thread.join(15)
                final=q.get(key)
                self.assertEqual(final['state'],'done',final.get('error'))
                self.assertGreater(final['reused'],0)
                self.assertNotIn('live',final)

    def test_series_no_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            q=jobs.Queue(Path(tmp),lambda:{})
            q.root.mkdir()
            q.active='a'*32
            q.live={'line':'private'}
            jobs.persist(q.path(q.active),dict(state='running',series=True))
            self.assertNotIn('live',q.get(q.active))
