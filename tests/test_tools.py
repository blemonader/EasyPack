import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from easypack import tools


class ToolsTest(unittest.TestCase):
    def test_mirrors_and_user_settings(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tools, "HOME", Path(tmp)):
            self.assertEqual(len(list(tools.urls("python"))), 2)
            custom = tools.DEFAULT | {"python": "https://example.org/py.zip"}
            tools.save_sources(custom)
            self.assertEqual(list(tools.urls("python")), [custom["python"]])
            with self.assertRaises(ValueError):
                tools.save_sources(custom | {"pip": "http://bad.invalid/"})

    def test_wrong_archive_never_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            archive = temp / "bad.bin"
            archive.write_bytes(b"bad")
            with patch.object(tools, "CACHE", temp / "cache"), patch.object(
                    tools.urllib.request, "urlopen") as request:
                file = archive.open("rb")
                file.url = "https://example.org/test"
                request.return_value = file
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    tools.ensure("python", temp, print, True)
                self.assertFalse(tools.cached("python").exists())

    def test_oversized_manifest_no_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text("test\n" * 250)
            with patch.object(tools, "ensure") as download:
                with self.assertRaisesRegex(ValueError, "250"):
                    tools.python_env(root, root / "main.py", root, print)
                download.assert_not_called()
            (root / "requirements-build.txt").write_text("small")
            self.assertEqual(tools.dependencies(tools.requirements(root, root / "main.py")), ["small"])
