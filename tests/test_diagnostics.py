import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from easypack.build import Plan
from easypack.project import record
from easypack.diagnostics import estimates, missing_package
from easypack.preflight import preflight, diagnose
from easypack.scan import scan


class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.root = self.home / "demo"
        self.root.mkdir()
        (self.root / "main.py").write_text(
            "from importlib import import_module\nimport_module('yaml')\ndb='mysql://secret:token@host/db'\n"
            "data=r'C:\\local\\db.sqlite3'\n")
        (self.root / "pyproject.toml").write_text('[project]\nrequires-python=">=3.11"\ndependencies=["PyYAML"]')
        self.report = scan(self.root)
        self.p = Plan(self.root, self.report.targets[0], "Demo", "1.0", self.home / "out", False)

    def test_metadata_dynamic_and_paths(self):
        msg, deps = preflight(self.p, self.report)
        self.assertEqual(deps, ("PyYAML",))
        self.assertIn(">=3.11", msg)
        self.assertIn("数据库连接", msg)
        self.assertIn("本机路径", msg)
        self.assertNotIn("secret", msg)
        self.assertNotIn("token", msg)

    def test_approved_repairs_only(self):
        msg = "ModuleNotFoundError: No module named 'PIL.Image'"
        self.assertEqual(missing_package(msg), "Pillow")
        self.assertIn("Pillow", diagnose("error", msg))
        self.assertIsNone(missing_package("No module named 'unknown_pkg'"))

    def test_estimates_derived_from_real_results(self):
        with patch("easypack.tools.HOME", self.home):
            self.assertIn("暂无", estimates(self.p))
            for time in (15, 10, 90):
                record(self.p, "成功", time, self.root / "main.py")
            record(self.p, "失败", 99)
            self.assertIn("15 秒", estimates(self.p))
