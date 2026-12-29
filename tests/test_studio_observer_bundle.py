import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
from tools import studio_observer_bundle as kit


class PortableKit(TestCase):
    def test_broken_guide(self):
        for bad in (b'[a](../missing.md)',b'python3 -m tools.studio_missing --help'):
            with self.assertRaises(ValueError):
                kit.check_guide({'docs/a.md':bad})

    def test_kit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch('builtins.print'):
                kit.build(root/'dist')
            with ZipFile(root/'dist/PsyForge-Observers.zip') as z:
                names=[p.split('/',1)[1] for p in z.namelist()]
                self.assertIsNone(z.testzip())
                for tool in ('chronology','overlap','acts','second_review','action_errors'):
                    self.assertIn('tools/studio_'+tool+'.py',names)
                self.assertFalse(any(p.startswith('runs/') or p.endswith(('.sqlite','.tgz')) for p in names))
                self.assertEqual(sum(p.endswith('.csv') for p in names),3)
