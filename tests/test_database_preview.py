import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from easypack.database import database_preview, prepare_database, validate_database


class DatabasePreviewTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.p = SimpleNamespace(name="Demo", database="sqlite", mode="node", seed=self.root / "seed.db")

    def test_readonly_seed_and_existing_data(self):
        with closing(sqlite3.connect(self.p.seed)) as db:
            db.executescript("CREATE TABLE hidden(data); INSERT INTO hidden VALUES ('private_value');")
        user = self.root / "EasyPackApps/Demo/app.sqlite3"
        user.parent.mkdir(parents=True)
        user.write_bytes(b"leave me alone")
        before = self.p.seed.read_bytes()
        with patch.dict("os.environ", LOCALAPPDATA=str(self.root)):
            text = "\n".join(database_preview(self.p))
        self.assertIn("1 张用户表", text)
        self.assertIn("已有同名", text)
        self.assertNotIn("hidden", text)
        self.assertNotIn("private_value", text)
        self.assertEqual(self.p.seed.read_bytes(), before)
        self.assertEqual(user.read_bytes(), b"leave me alone")

    def test_bad_seeds_and_no_sql_execution(self):
        self.p.seed.write_bytes(b"plain text")
        with self.assertRaisesRegex(ValueError, "SQLite"):
            database_preview(self.p)
        self.p.seed = self.root / "seed.sql"
        for invalid in (b"\xff", b" ", b"\0"):
            self.p.seed.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, "SQL"):
                database_preview(self.p)
        self.p.seed.write_text("This is deliberately invalid SQL")
        self.assertIn("不会执行", "\n".join(database_preview(self.p)))

    def test_mysql_footprint_uses_staged_files_only(self):
        p = self.p
        p.database = "mysql"
        p.seed = None
        with self.assertRaisesRegex(ValueError, "Node.js"):
            validate_database(p)
        p.mode = "flask"
        p.mysql_dir = self.root / "mysql"
        for name in ("LICENSE", "bin/mysqld.exe", "bin/core.dll", "share/english/errmsg.sys",
                     "bin/debug.dll", "data/private.ibd", "my.ini", "bin/mysqlrouter.dll"):
            file = p.mysql_dir / name
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_text("test")
        text = "\n".join(database_preview(p))
        self.assertIn("运行文件 4 个", text)
        out = self.root / "out"
        out.mkdir()
        prepare_database(p, out, lambda _: None)
        self.assertEqual(sorted(f.name for f in out.rglob("*") if f.is_file()),
                         ["LICENSE", "core.dll", "errmsg.sys", "mysqld.exe"])
