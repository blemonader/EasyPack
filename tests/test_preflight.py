from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
from easypack.build import Plan, build, BASE, HOST, NSIS
from easypack.scan import scan
from easypack.preflight import preflight, diagnose
from easypack.options import remember, history


class PreviewTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "src"
        self.root.mkdir()
        (self.root / "main.py").write_text("import numpy, os, local, cv2, random_other\\n__import__('x')".replace("\\n","\n"))
        (self.root / "local.py").touch()
        self.report = scan(self.root)
        self.plan = Plan(self.root, self.report.targets[0], "Demo", "1.0", self.folder / "out")

    def test_names(self):
        text, suggestions = preflight(self.plan, self.report)
        self.assertEqual(set(suggestions), {"numpy", "opencv-python"})
        self.assertIn("random_other", text)
        self.assertIn("动态", text)
        self.assertNotIn("local", text)
        self.assertIn("依赖", diagnose("failure", "ResolutionImpossible"))

    def test_conflict(self):
        (self.root / "requirements.txt").write_text("abc==1\nabc==2")
        with self.assertRaisesRegex(ValueError, "冲突"):
            preflight(self.plan, self.report)

    def test_no_unsafe_resources(self):
        for name in ("../bad", ".env", "."):
            with self.assertRaises(ValueError):
                replace(self.plan, assets=(Path(name),)).validate()

    def test_history_does_not_auto_execute(self):
        with patch("easypack.tools.HOME", self.folder):
            remember(replace(self.plan, verify=True), False)
            self.assertNotIn("verify", history()[0]["extras"])

    @skipUnless(HOST.exists() and NSIS.exists(), "prepare windows first")
    def test_icon_and_web(self):
        r = scan(BASE / "examples/hello")
        ico = BASE / "build/easypack.ico"
        if not ico.exists():
            self.skipTest("build the icon first")
        package = build(replace(self.plan, root=r.root, target=r.targets[0], icon=ico, verify=True))
        self.assertGreater(package.stat().st_size, 1024)
