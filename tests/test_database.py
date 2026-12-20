import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from easypack.database import sqlite_seed
from windows.sqlite_runtime import initialize


class SnapshotTest(unittest.TestCase):
    def test_sql_snapshot_and_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ"):
            root = Path(tmp)
            (root/"Database").mkdir()
            seed = root/"Database/seed.sqlite3"
            sql = root/"start.sql"
            sql.write_text("CREATE TABLE t(n); INSERT INTO t VALUES(9);")
            sqlite_seed(sql, root/"existing.db")
            sqlite_seed(root/"existing.db", seed)
            live = root/"live.db"
            initialize(root, live)
            with closing(sqlite3.connect(live)) as db:
                self.assertEqual(db.execute("SELECT n FROM t").fetchone()[0], 9)
                db.execute("UPDATE t SET n=20")
                db.commit()
            initialize(root, live)
            with closing(sqlite3.connect(live)) as db:
                self.assertEqual(db.execute("SELECT n FROM t").fetchone()[0], 20)

    def test_disallow_external_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sql = root / "bad.sql"
            sql.write_text("ATTACH ':memory:' AS db;")
            with self.assertRaises(sqlite3.DatabaseError):
                sqlite_seed(sql, root / "seed.sqlite3")
