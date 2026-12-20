from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
from zipfile import ZipFile
from unittest import TestCase, skipUnless
from easypack.scan import scan
from easypack.build import build, Plan, HOST
from easypack.deploy import module_path


class DeploymentTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        root = self.home / "src"
        ui = root / "ui"
        api = root / "api"
        ui.mkdir(parents=True)
        api.mkdir()
        (ui / "index.html").write_text("<b>Hello</b>")
        (api / "server.py").write_text("from flask import Flask\napp = Flask(__name__)\n")
        report = scan(root)
        self.assertEqual(report.services[0].kind, "flask")
        self.plan = Plan(root, report.targets[0], "Example", "1.0", self.home / "out",
                         setup=False, mode="flask", backend=report.services[0].entry)

    def test_entry_boundaries(self):
        self.plan.validate()
        for value in (None, Path("../external.py"), Path("ui/index.html")):
            with self.assertRaises(ValueError):
                replace(self.plan, backend=value).validate()

    def test_no_source_in_static_assets(self):
        (self.plan.root / "ui/backend.py").write_text("print(1)")
        with self.assertRaisesRegex(ValueError, "独立目录"):
            replace(self.plan, backend=Path("ui/backend.py")).validate()

    def test_forbid_credentials(self):
        for url in ("http://test.com", "https://u:p@test.com", "https://test.com/?x=1"):
            with self.assertRaises(ValueError):
                replace(self.plan, mode="remote", remote=url).validate()

    @skipUnless(HOST.is_file(), "run windows/prepare.ps1")
    def test_remote_archive(self):
        package = build(replace(self.plan, mode="remote", remote="https://example.com/v1/"))
        with ZipFile(package) as z:
            self.assertEqual(z.read("Example/api.txt"), b"https://example.com/v1")
            self.assertFalse(any("Service" in name or name.endswith(".py") for name in z.namelist()))

    def test_app_package(self):
        base = self.plan.root / "api"
        (base / "__init__.py").touch()
        self.assertEqual(module_path(self.plan.root, base / "server.py"),
                         (self.plan.root, "api.server"))
