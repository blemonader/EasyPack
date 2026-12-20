import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox
from easypack.ui import Window, application, ReviewDialog
from easypack.build import HOST, NSIS


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def wait(self, w):
        end = time.monotonic() + 35
        while w.task and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.01)
        self.assertIsNone(w.task)

    @unittest.skipUnless(HOST.is_file() and NSIS.is_file(), "run windows/prepare.ps1")
    def test_sample_both_formats(self):
        with tempfile.TemporaryDirectory() as out, patch("easypack.tools.HOME", Path(out)), patch.object(
                QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
                    QMessageBox, "warning") as warning:
            window = Window()
            window.setAttribute(Qt.WA_DontShowOnScreen)
            window.show()
            self.addCleanup(window.close)
            self.assertFalse(window.go.isEnabled())
            window.example.click()
            self.wait(window)
            window.output.setText(out)
            self.assertTrue(window.go.isEnabled())
            self.assertEqual(window.targets.currentData().kind, "web")
            for button, suffix in ((window.zip, ".zip"), (window.setup, ".exe")):
                button.click()
                window.go.click()
                self.wait(window)
                self.assertFalse(warning.called, window.logs.toPlainText())
                self.assertTrue(window.result.is_file())
                self.assertEqual(window.result.suffix, suffix)
                self.assertIn(window.result.name, window.status.text())

    def test_dependency_dialog_filter_limit_and_cancel(self):
        from easypack.ui import DependencyDialog, Selection
        proposed = Selection(tuple("package" + str(i) for i in range(250)), (1, 70))
        dialog = DependencyDialog(None, proposed, False, 2)
        self.addCleanup(dialog.close)
        dialog.query.setText("package70")
        self.assertTrue(dialog.rows[1].isHidden())
        self.assertFalse(dialog.rows[70].isHidden())
        self.assertEqual(dialog.checked, (1, 70))
        dialog.mark(set(range(51)))
        self.assertFalse(dialog.apply.isEnabled())
        dialog.mark({3})
        dialog.reject()
        self.assertIsNone(dialog.selected)

    def test_automatic_picker_then_preview_and_change_entry(self):
        from easypack.ui import DependencyDialog
        from easypack.scan import scan

        def choose(dialog):
            self.assertEqual(dialog.checked, (249,))
            dialog.save()
            return dialog.result()

        with tempfile.TemporaryDirectory() as out, patch.object(DependencyDialog, "exec", choose), patch.object(
                ReviewDialog, "exec", autospec=True) as info, patch.object(QMessageBox, "warning") as warning:
            root = Path(out) / "project"
            root.mkdir()
            (root / "app.py").write_text("import yaml")
            (root / "main.py").write_text("import yaml")
            (root / "requirements.txt").write_text("unused\n" * 249 + "PyYAML>=6")
            window = Window()
            window.setAttribute(Qt.WA_DontShowOnScreen)
            window.show()
            self.addCleanup(window.close)
            window.loaded(scan(root))
            window.output.setText(out)
            window.start_build(True)
            self.wait(window)
            self.assertFalse(warning.called, window.logs.toPlainText())
            info.assert_called_once()
            self.assertIn("手动筛选 1 / 250", window.logs.toPlainText())
            self.assertEqual(window.selection.chosen, (249,))
            window.targets.setCurrentIndex(1)
            self.assertIsNone(window.selection)

    def test_cancel_preflight_from_log_before_any_build(self):
        from easypack.scan import scan
        with tempfile.TemporaryDirectory() as out, patch.object(ReviewDialog, "exec", autospec=True) as info, patch.object(
                QMessageBox, "warning") as warning:
            root = Path(out) / "project"
            root.mkdir()
            (root / "main.py").write_text("print('not run')")
            window = Window()
            window.setAttribute(Qt.WA_DontShowOnScreen)
            window.show()
            self.addCleanup(window.close)
            window.loaded(scan(root))
            window.output.setText(str(Path(out) / "build"))
            window.start_build(True)
            self.assertTrue(window.stop_button.isVisible())
            window.log_stop.click()
            self.wait(window)
            self.assertIn("已停止", window.status.text())
            info.assert_not_called()
            warning.assert_not_called()
            self.assertFalse((Path(out) / "build").exists())

    def test_database_choices_match_backend(self):
        from easypack.options import Options
        for mode, expected in ((None, 3), ("node", 2), ("flask", 3), ("fastapi", 3)):
            dialog = Options(None, Path.cwd(), mode, {})
            self.addCleanup(dialog.close)
            self.assertEqual(dialog.db.isEnabled(), bool(mode))
            self.assertEqual(dialog.db.count(), expected)
            if mode == "node":
                self.assertEqual(dialog.db.findData("mysql"), -1)
                dialog.db.setCurrentIndex(dialog.db.findData("sqlite"))
                self.assertEqual(dialog.values()["database"], "sqlite")
                self.assertIn("EASYPACK_DB_PATH", dialog.hint.text())

    def test_save_fix_reopen_and_history(self):
        from easypack.panels import HistoryDialog
        from easypack.project import record, journal
        from easypack.build import Plan

        previews = []
        def fix(review):
            previews.append(review.inspection)
            review.choice = "fix" if len(previews) == 1 else ""

        with tempfile.TemporaryDirectory() as out, patch("easypack.tools.HOME", Path(out)), patch.object(
                QMessageBox, "question", return_value=QMessageBox.Yes), patch.object(
                QMessageBox, "warning") as warning, patch.object(ReviewDialog, "exec", fix):
            root = Path(out) / "source"
            root.mkdir()
            (root / "main.py").write_text("import yaml")
            window = Window()
            window.setAttribute(Qt.WA_DontShowOnScreen)
            window.show()
            self.addCleanup(window.close)
            window.output.setText(out)
            window.analyze(root)
            self.wait(window)
            window.name.setText("Persisted")
            window.start_build(True)
            self.wait(window)
            self.assertEqual(len(previews), 2)
            self.assertIn("本次手动补充：PyYAML", previews[-1])
            window.save.click()
            self.wait(window)
            self.assertTrue((root / "easypack.json").is_file(), window.logs.toPlainText())
            window.name.setText("Other")
            window.analyze(root)
            self.wait(window)
            self.assertFalse(warning.called, window.logs.toPlainText())
            self.assertEqual(window.name.text(), "Persisted")
            self.assertEqual(window.added, {"PyYAML"})
            self.assertEqual(journal(), [])
            plan = Plan(root, window.targets.currentData(), "Persisted", "1.0", Path(out), False)
            record(plan, "失败", 10)
            dialog = HistoryDialog(window)
            self.assertTrue(dialog.again.isEnabled())
            self.assertFalse(dialog.open.isEnabled())
            dialog.filter("unmatched")
            self.assertFalse(dialog.again.isEnabled())
            dialog.clear()
            self.assertEqual(journal(), [])
            dialog.close()
