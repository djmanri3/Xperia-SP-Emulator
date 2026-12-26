import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from backend.resolution import apply, fit


class ResolutionTests(unittest.TestCase):
    def test_browser_sizes(self):
        self.assertEqual(fit(1280,720), (1280,720))
        self.assertEqual(fit(1920,1080), (1440,810))
        self.assertEqual(fit(1080,1920), (1080,1920))
        self.assertEqual(fit(390,844), (640,1385))
        self.assertEqual(fit(640,1), (1440,576))
        for value in (0,-1,None,True,1.5,'100; echo',32769):
            with self.assertRaises(ValueError):
                fit(value,720)

    def test_override_and_recovery(self):
        for legacy,cmd in [(True,('am','display-size')),(False,('wm','size'))]:
            with TemporaryDirectory() as tmp:
                directory=Path(tmp)
                adb=Mock(return_value='')
                apply(adb,legacy,directory,None)
                adb.assert_not_called()
                apply(adb,legacy,directory,(1280,720))
                adb.assert_called_once_with('shell',*cmd,'1280x720',timeout=12)
                adb.return_value='Error: service unavailable'
                with self.assertRaises(RuntimeError):
                    apply(adb,legacy,directory,None)
                adb.return_value=''
                apply(adb,legacy,directory,None)
                adb.assert_called_with('shell',*cmd,'reset',timeout=12)
                self.assertEqual(list(directory.iterdir()),[])
