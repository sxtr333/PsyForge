import json
import shutil
import subprocess
import unittest
from pathlib import Path
from psyforge.studio.course_audit import ending


class Ending(unittest.TestCase):
    def test_six_reasons_and_termination(self):
        rows=[
            ("План","Я уточню, что случилось.","Ответить",None,"план","План отмечен"),
            ("План не подтверждён текстом","Я не хочу уточнять.","Ответить",None,"отрицание","Найдено отрицание"),
            ("План не подтверждён текстом","Я обдумаю это.","Ответить",None,"нет маркеров","План не распознан"),
            ("Сомнение","Я уточню, но не уверен.","Сомнение",None,"код сомнения","Код сомнения"),
            ("Остановка","Всё.","Завершить","код","остановка · код","Встреча прервана"),
            ("Остановка","Прошу паузу.","Ответить","слова клиента","остановка · слова клиента","Встреча прервана"),
            ("Остановка ведущим","Спасибо.","Завершить",None,"ведущий","Ведущий завершил встречу")]
        cases=[]
        for outcome,line,intent,stop,reason,title in rows:
            e=dict(session=dict(tech=2,outcome=outcome,course=dict(number=1)),
                   frames=[dict(line=line,intent=intent,stop_reason=stop)])
            self.assertEqual(ending(e),reason)
            cases.append([e,title])
        if shutil.which("node"):
            code="""import {decision} from './psyforge/studio/static/course7.js'
import fs from 'node:fs'
import assert from 'node:assert/strict'
for(const [e,title] of JSON.parse(fs.readFileSync(0,'utf-8')))assert.equal(decision(e)[0],title)
"""
            subprocess.run(['node','--input-type=module','-e',code],check=True,
                           cwd=Path(__file__).resolve().parents[1],input=json.dumps(cases),text=True)

    def test_expectation_requires_proposed_action(self):
        from psyforge.studio.plan_check import disputed
        from psyforge.studio.course import INTENTIONS
        cases=[]
        for text,expected in [(INTENTIONS[1][1],False),
                ('Я боюсь, что они подведут меня.',True),
                ('Я попробую замечать свои ожидания.',False),
                ('Я не буду проверять ожидания.',True),
                ('Я проверю почту. Я боюсь, что меня подведут.',True),
                ('Я боюсь, что если буду слишком доверчивым, меня снова подведут.',True)]:
            event=dict(session=dict(outcome='План',tech=1),frames=[dict(line=text)])
            self.assertEqual(disputed(event),expected)
            cases.append([event,expected])
        if shutil.which('node'):
            code="""import {disputed} from './psyforge/studio/static/course7.js'
import fs from 'node:fs'
import assert from 'node:assert/strict'
for(const [e,v] of JSON.parse(fs.readFileSync(0,'utf-8')))assert.equal(disputed(e),v)
"""
            subprocess.run(['node','--input-type=module','-e',code],check=True,
                           cwd=Path(__file__).resolve().parents[1],input=json.dumps(cases),text=True)
