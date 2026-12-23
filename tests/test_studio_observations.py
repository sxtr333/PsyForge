import json
import shutil
import subprocess
import unittest

from tools import studio_final_turn as last
from tools import studio_coding_controls as coding
from tools import studio_observation_audit as audit


class FinalChoices(unittest.TestCase):
    def test_prompts_exclude_ratings_and_final_response(self):
        for seed,(texts,labels) in last.load():
            for key,view in texts.items():
                self.assertEqual(set(view),{'ситуация','ранее','ответ'})
                self.assertIn(len(view['ранее']),(0,2))
                self.assertNotIn(key,str(last.request(view)))
                self.assertIn(labels[key],last.ACTIONS)
        chat=[dict(line='вопрос',intent='Уточнить',draw='q'),dict(line='ответ'),
              dict(line='предложение',intent='Предложить решение',draw='p'),dict(line='будущее')]
        root=dict(branches=[dict(episodes=[dict(event='событие',exchange=chat)])])
        texts,labels=last.inputs(root)
        self.assertEqual(texts['p'],dict(ситуация='событие',ранее=['вопрос','ответ'],ответ='предложение'))
        chat[-2]['intent']='Уйти'
        chat[-1]['line']='изменено'
        self.assertEqual(texts,last.inputs(root)[0])
        self.assertNotEqual(labels,last.inputs(root)[1])

    def test_last_turn_replays_and_detects_changes(self):
        raw=last.parse((last.DOCS/'final-turn-blind.json').read_bytes())
        key='2ef58215c84911c79649d0b123a150aa2a52db6e33524c6e636a860de6b6796a'
        result=last.evaluate(raw,key)
        self.assertEqual(result,last.parse((last.DOCS/'final-turn-score.json').read_bytes()))
        self.assertEqual(sum(r['rated'] for r in result['results'].values()),69)
        next(iter(raw['answers']['73101'].values()))['prompt']='changed'
        with self.assertRaises(ValueError):
            last.evaluate(raw,key)
        with self.assertRaises(ValueError):
            last.evaluate(raw,last.sha(last.encode(raw)))

    def test_predefined_controls(self):
        examples=list(coding.examples())
        self.assertEqual(len(examples),20)
        for expected,text in examples:
            body=coding.payload('A',text)
            self.assertEqual(body,last.request(dict(ситуация='Собеседник ждёт ответа Энди.',ранее=[],ответ=text)))
            for variant in ('B','C'):
                named=coding.payload(variant,text)
                self.assertEqual(named['format']['properties']['code']['enum'],list(last.CODES))
                self.assertEqual(last.parse(named['prompt'])['ответ'],text)
        report=last.parse((last.DOCS/'coding-controls.json').read_bytes())
        self.assertEqual(coding.evaluate(report['rows']),report['summary'])


@unittest.skipUnless(shutil.which('node'),'Node needed for the browser calculation')
class Observations(unittest.TestCase):
    def test_archives(self):
        self.assertEqual(audit.audit(),json.loads((last.DOCS/'observations.json').read_bytes()))

    def test_denominators_and_hit_conditions(self):
        script="""
        import assert from 'node:assert/strict'
        import {observations,behaviorPanel,decisionLines} from './psyforge/studio/static/observations.js'
        const base={event:'Мать просит не звонить ей до вечера.',who:'Мать',anchor:'D02',action:'Настаивать',
          inner:{defense:'уход'},counterpart:{encounters:1},phase:'до',after:{stress:60,rejection:49},
          interval:{immediate:66},before:{stress:50,rejection:50},trust:[55,50],memories:[],frames:[],
          exchange:[{line:'<img>',intent:'Настаивать'},{},{line:'<script>',intent:'Поддержать'},{}]}
        const b={...base,phase:'курс',action:'Уточнить',counterpart:{encounters:2},trust:[50,51],
          before:{stress:60,rejection:49},after:{stress:70,rejection:50},memories:[{revision:'новое',day:0}],
          exchange:[{intent:'Уточнить',line:'да'},{}]}
        const c={...b,phase:'после',memories:[{revision:null}],trust:[51,51],after:{stress:60,rejection:48}}
        const d={...base,action:'Взять паузу',exchange:[{intent:'Взять паузу'},{}]}
        const f={...base,event:'Сотрудник отклонил просьбу о выходе.',who:'Сотрудник',
          exchange:[{intent:'Настаивать'},{},{intent:'Признать ошибку'},{}]}
        const events=[base,b,c,d,f,{...f,action:'Уточнить',exchange:[{intent:'Уточнить'},{},{intent:'Уточнить'},{}]},
          {...base,action:'Уточнить',exchange:b.exchange}, {...b,action:'Взять паузу',exchange:d.exchange}]
        const result=observations(events,7)
        for(const [name,[totals]] of Object.entries(result.summary)){
          assert.ok(totals.hits>0,name+' positive')
          assert.ok(totals.n>totals.hits,name+' negative')
        }
        assert.equal(result.rows[2].signals.persist,true)
        assert.deepEqual(result.rows[2].references,[0,1])
        assert.equal(result.rows[0].signals.relations,null)
        assert.equal(result.rows[1].signals.belief,true)
        assert.equal(result.rows[2].signals.belief,false)
        assert.equal(result.rows[0].signals.parents,true)
        assert.equal(result.rows[0].signals.boundaries,true)
        assert.equal(result.rows[0].signals.responsibility,false)
        assert.equal(result.rows[0].signals.risk,true)
        assert.deepEqual(observations(events,0),observations([base],0))
        const run={version:8,count:8,autonomous:true,branches:Array(8).fill({episodes:events,name:'test'})}
        const html=behaviorPanel(run,0,0,'parents')+decisionLines(0,0,base,'insight')
        assert.ok(!html.includes('<script>')&&!html.includes('<img>')&&html.includes('&lt;script&gt;'))
        assert.ok(!html.includes('reviewLast'))
        assert.equal(behaviorPanel({...run,version:6},0,0,'parents'),'')
        """
        p=subprocess.run(['node','--input-type=module','-e',script],cwd=audit.ROOT,text=True,capture_output=True)
        self.assertEqual(p.returncode,0,p.stderr)
