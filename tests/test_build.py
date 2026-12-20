import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path

from easypack.build import Plan, build, HOST, NSIS
from easypack.scan import Target


class BuildTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        root = self.base / "待打包 demo"
        root.mkdir()
        (root / "app.exe").write_bytes(b"MZtest")
        self.plan = Plan(root, Target("exe", Path("app.exe"), "已有程序"),
                         "示例 Desktop", "0.1.0", self.base / "out", False)

    def test_filters_and_no_clobber(self):
        root = self.plan.root
        for name in (".git/config", ".env", "private.pem", "secrets.json",
                     "node_modules/pkg/package.json", "data/page.html", "lib.dll"):
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("demo")
        first = build(self.plan)
        second = build(self.plan)
        self.assertNotEqual(first, second)
        with zipfile.ZipFile(first) as z:
            self.assertEqual(sorted(z.namelist()), ["示例 Desktop/app.exe",
                             "示例 Desktop/data/page.html", "示例 Desktop/lib.dll"])

    def test_invalid_plans(self):
        for kw in ({"name": "CON"}, {"name": ".."}, {"name": "$INSTDIR"},
                   {"version": "1.2\nName"}, {"output": self.plan.root / "dist"},
                   {"target": Target("exe", Path("../outside.exe"), "")}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                build(replace(self.plan, **kw))

    def test_failure_cleans_temp(self):
        (self.plan.root / "app.exe").write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            build(self.plan)
        self.assertFalse(list(self.plan.output.iterdir()))

    @unittest.skipUnless(NSIS.is_file() and HOST.is_file(), "run windows/prepare.ps1")
    def test_static_installer(self):
        (self.plan.root / "index.html").write_text("<h1>Hi</h1>")
        setup = build(replace(self.plan, setup=True, target=Target("web", Path("index.html"), "")))
        self.assertEqual(setup.read_bytes()[:2], b"MZ")

    @unittest.skipUnless(NSIS.is_file(), "run windows/prepare.ps1")
    def test_unsafe_nsis_path(self):
        (self.plan.root / "$bad.txt").touch()
        with self.assertRaises(ValueError):
            build(replace(self.plan, setup=True))
