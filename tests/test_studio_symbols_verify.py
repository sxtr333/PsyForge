import json
import unittest

from tools import studio_symbols_verify as v


class Check(unittest.TestCase):
    def test_report(self):
        self.assertEqual(v.verify()["early"],15)

    def test_tampering(self):
        for key in ("pairs","code_differences","visits"):
            data=json.loads((v.DOCS/"symbols-early.json").read_bytes())
            data[key]+=1
            with self.assertRaises(ValueError):
                v.check_window(data,"early")
        for key in ("lost","gained"):
            data=json.loads((v.DOCS/"symbols-early.json").read_bytes())
            data["changes"]["stopped"][key]+=1
            with self.assertRaises(ValueError):
                v.check_window(data,"early")
        data=json.loads((v.DOCS/"symbols-early.json").read_bytes())
        data["rows"][0]["visit"]=25
        with self.assertRaises(ValueError):
            v.check_window(data,"early")
