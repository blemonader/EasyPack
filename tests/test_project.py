from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch
from easypack.build import Plan, bundle_files
from easypack.project import (save_project, load_project, journal, record, clear_journal, CONFIG)
from easypack.scan import scan
from easypack.selection import Selection


class ProjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "demo"
        self.root.mkdir()
        (self.root / "main.py").write_text("import yaml")
        (self.root / "requirements.txt").write_text("PyYAML\nPillow")
        self.report = scan(self.root)
        self.p = Plan(self.root, self.report.targets[0], "Demo", "1.0", self.base / "out", setup=False,
                      verify=True, remote="https://private.invalid/api", selection=Selection(("PyYAML", "Pillow"), (0,)))

    def test_private_fields_omitted_and_selection_portable(self):
        save_project(self.p, True)
        body = (self.root / CONFIG).read_text()
        for key in ["private", "verify", "output", "Pillow", "mysql_dir", "remote"]:
            self.assertNotIn(key, body)
        self.assertNotIn(self.root / CONFIG, bundle_files(self.root))
        item, target, selection, _ = load_project(self.report)
        self.assertEqual(selection, self.p.selection)
        self.assertEqual(target, self.p.target)
        self.assertTrue(item["extras"]["infer"])
        (self.root / "requirements.txt").write_text("Pillow")
        with self.assertRaisesRegex(ValueError, "清单"):
            load_project(self.report)

    def test_no_traversal_or_unrelated_overwrite(self):
        path = self.root / CONFIG
        path.write_text("not ours")
        with self.assertRaises(ValueError):
            save_project(self.p)
        self.assertEqual(path.read_text(), "not ours")
        path.unlink()
        save_project(self.p)
        data = json.loads(path.read_text())
        path.write_text(json.dumps(data | {"entry": "../file"}))
        with self.assertRaises(ValueError):
            load_project(self.report)
        with self.assertRaises(ValueError):
            save_project(replace(self.p, icon=self.base / "outside.ico"))

    def test_journal_bounds_and_clear(self):
        with patch("easypack.tools.HOME", self.base):
            for n in range(51):
                record(self.p, "已取消", n)
            self.assertEqual(len(journal()), 50)
            self.assertEqual(journal()[0]["seconds"], 50)
            self.assertNotIn("private", str(journal()))
            clear_journal()
            self.assertEqual(journal(), [])
