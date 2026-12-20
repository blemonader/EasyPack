"""Integration test on a disposable MySQL instance, never a system service."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import os
import pymysql
from easypack.database import prepare_database, detect_server
from windows.mysql_runtime import PrivateServer

with TemporaryDirectory(dir=".scratch") as tmp:
    state = Path(tmp).resolve()
    install = state / "app"
    install.mkdir()
    seed = state / "schema.sql"
    seed.write_text("CREATE TABLE counter(n INT); INSERT INTO counter VALUES (12);")
    p = SimpleNamespace(seed=seed, mode="fastapi", database="mysql", mysql_dir=detect_server())
    prepare_database(p, install, print)
    for n in (12, 13):
        instance = PrivateServer(install, state)
        try:
            instance.start()
            with pymysql.connect(host="127.0.0.1", port=int(os.environ["DB_PORT"]),
                                 user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                                 database="easypack", autocommit=True) as db:
                with db.cursor() as cur:
                    cur.execute("SELECT n FROM counter")
                    assert cur.fetchone() == (n,)
                    cur.execute("UPDATE counter SET n=n+1")
                    print("private instance row:", n)
        except Exception:
            err = state / "MySQL/mysql.log"
            if err.exists():
                for line in err.read_text(errors="replace").splitlines():
                    if "[ERROR]" in line and "password" not in line.lower():
                        print(line[:220])
            raise
        finally:
            instance.stop()
        assert instance.process.returncode == 0
    print("MySQL init, persistence and shutdown OK")
