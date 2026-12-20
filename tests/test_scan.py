import tempfile
import unittest
from pathlib import Path
from easypack.scan import scan


class ScanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, name, content=""):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf8")

    def test_mixed_never_runs(self):
        self.put("ui/package.json", '{"dependencies":{"vue":"3","vite":"7"},"scripts":{"build":"exit 1"}}')
        self.put("ui/index.html")
        self.put("api/main.py", "from fastapi import FastAPI\nraise SystemExit()")
        self.put("api/requirements.txt", "pymysql")
        self.put("node_modules/bad/main.py", "import PyQt5")
        report = scan(self.root)
        self.assertEqual([t.kind for t in report.targets], ["npm"])
        self.assertTrue({"Vue", "FastAPI", "MySQL"} <= set(report.stack))
        self.assertNotIn("PyQt5", report.stack)
        self.assertIn("后端", report.notes[0])

    def test_native_and_pyqt(self):
        self.put("main.py", "from PyQt6.QtCore import Qt")
        self.put("game.cpp", "int main() {}")
        self.put("app.exe")
        self.put("setup.exe")
        targets = scan(self.root).targets
        self.assertEqual([t.kind for t in targets], ["py", "cpp", "exe"])
        self.assertTrue(targets[0].gui)

    def test_bad_manifest(self):
        self.put("package.json", "null")
        self.put(".git/app.exe")
        self.assertFalse(scan(self.root).targets)

    def test_static(self):
        self.put("index.html")
        self.put("dist/index.html")
        self.assertEqual(len(scan(self.root).targets), 1)
