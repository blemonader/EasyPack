"""Publish the bundled snapshot once. Existing user data always wins."""
import os
from pathlib import Path
import shutil
import sys
import tempfile


def initialize(install=None, db=None):
    root = install or Path(sys.executable).resolve().parents[1]
    target = db or Path(os.environ["EASYPACK_DB_PATH"])
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            path = Path(temp.name)
        try:
            shutil.copyfile(root / "Database/seed.sqlite3", path)
            try:
                # On Windows rename fails if another instance won the race.
                path.rename(target)
            except FileExistsError:
                pass
        finally:
            path.unlink(missing_ok=True)
    os.environ["DATABASE_URL"] = "sqlite:///" + target.as_posix()
