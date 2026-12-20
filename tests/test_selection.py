import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from easypack.build import Plan
from easypack.preflight import Check, inspect_plan, preflight
from easypack.scan import scan
from easypack.selection import reachable
from easypack.tools import python_env


class SelectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "project"
        self.root.mkdir()
        (self.root / "main.py").write_text("from lib import ui\nraise AssertionError()")
        (self.root / "server.py").write_text("from flask import Flask\napp = Flask(__name__)")
        (self.root / "scratch.py").write_text("import numpy, cv2")
        lib = self.root / "lib"
        lib.mkdir()
        (lib / "__init__.py").write_text("import yaml")
        (lib / "ui.py").write_text("from .image import load\nfrom importlib import import_module\nimport_module('plugin')")
        (lib / "image.py").write_text("from PIL import Image\nfrom . import ui")
        self.report = scan(self.root)
        self.plan = Plan(self.root, self.report.targets[0], "Demo", "1.0", self.folder / "out", False)
        self.manifest = self.root / "requirements.txt"
        self.original = "# project\n" + "numpy==2\n" * 248 + 'pillow>=10 ; python_version >= "3.10"\nPyYAML==6.0.2  # config\n'
        self.manifest.write_text(self.original)

    def test_reachable_only_and_cycles(self):
        self.assertEqual(self.plan.target.entry, Path("main.py"))
        self.assertEqual(reachable(Path("main.py"), self.report), (["PIL", "plugin", "yaml"], True, 4))

    def test_pick_from_250_and_preserve_constraints(self):
        selection, dynamic, count = inspect_plan(Check(self.plan))
        self.assertEqual((selection.chosen, dynamic, count), ((248, 249), True, 4))
        plan = replace(self.plan, selection=selection)
        self.assertEqual(inspect_plan(Check(plan))[1], ())
        with patch("easypack.tools.ensure", return_value="python"), patch("easypack.build.run") as run:
            python_env(self.root, self.root / "main.py", self.folder, lambda _: None, selection=selection)
        manifest = self.folder / "selected.txt"
        self.assertIn(manifest, run.call_args_list[1].args[0])
        self.assertEqual(manifest.read_text().splitlines(), self.original.splitlines()[-2:])
        self.assertEqual(self.manifest.read_text(), self.original)
        self.assertFalse(plan.output.exists())

    def test_stale_or_oversized_selection_fails_before_download(self):
        selection = inspect_plan(Check(self.plan))[0]
        with patch("easypack.tools.ensure") as download:
            with self.assertRaisesRegex(ValueError, "50"):
                python_env(self.root, self.root / "main.py", self.folder, print,
                           selection=replace(selection, chosen=tuple(range(51))))
            self.manifest.write_text("flask")
            with self.assertRaisesRegex(ValueError, "更改"):
                python_env(self.root, self.root / "main.py", self.folder, print, selection=selection)
            download.assert_not_called()

    def test_special_pip_input_not_rewritten(self):
        for spec in ("-r sub.txt", "--index-url https://example.org", "test @ https://example.org/wheel"):
            self.manifest.write_text("Pillow\n" + spec)
            with self.assertRaisesRegex(ValueError, "不能自动裁剪"):
                inspect_plan(Check(self.plan, edit=True))

    def test_inaccessible_output_stops_at_drive_root(self):
        with patch.object(Path, "exists", return_value=False), self.assertRaisesRegex(ValueError, "输出盘"):
            preflight(self.plan, self.report)
