from contextlib import closing
from unittest import TestCase
from unittest.mock import patch
import json

from psyforge.studio import actors, course
from tools import studio_symbols_order as order
from tests.test_studio_agents import fake


class Order(TestCase):
    def test_only_display_order_changes(self):
        seen=[]
        def capture(payload):
            if "prompt" in payload:
                seen.append(json.loads(payload["prompt"]))
            return fake(payload)
        options=[s for s in course.SYMBOLS if s!="Выбор"]+["Завершить"]
        item=(1,"Выбери образ",{"выбрано":["Выбор"]},options,145,None)
        with patch.object(actors,"request",side_effect=capture), closing(
                actors.Interview(":memory:",actors.DEFAULT,order.DIGEST)) as first, closing(
                actors.Interview(":memory:",actors.DEFAULT,order.DIGEST)) as second:
            result=order.study([item],first,second)
        self.assertEqual(len(seen),3)
        self.assertEqual(seen[0],seen[1])
        self.assertEqual([p["действия"] for p in seen],[options]*3)
        self.assertIn("доступны «Изначальный запрос»",seen[0]["задача"])
        self.assertIn("доступны «Забота»",seen[2]["задача"])
        self.assertEqual(result["changes"]["list_reverse"],dict(code=0,text=0))
