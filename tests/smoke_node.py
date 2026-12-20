"""Exercise a packaged Node service with SQLite on first launch and upgrade."""
import os
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from zipfile import ZipFile

from easypack.build import build, Plan
from easypack.scan import scan


def request(folder, target):
    env = dict(os.environ, EASYPACK_SESSION="test", EASYPACK_DB_PATH=str(target))
    with subprocess.Popen([folder / "node.exe", folder / "service.cjs"], stdout=subprocess.PIPE,
                          stdin=subprocess.PIPE, env=env, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        try:
            port = int(proc.stdout.readline().split()[1])
            req = Request(f"http://127.0.0.1:{port}/api/ok", headers={"X-EasyPack-Session":"test"})
            with build_opener(ProxyHandler({})).open(req, timeout=3) as resp:
                assert resp.read() == b"/api/ok"
            proc.stdin.close()
            assert proc.wait(timeout=5) == 0
        finally:
            if proc.poll() is None:
                proc.kill()


with tempfile.TemporaryDirectory(dir=".scratch") as tmp:
    base = Path(tmp).resolve()
    root = base / "node demo"
    ui, service = root / "frontend", root / "api"
    ui.mkdir(parents=True)
    service.mkdir()
    (ui/"index.html").write_text("<p>checking</p><script>fetch('/api/ok')</script>")
    (service/"package.json").write_text('{"main":"app.js"}')
    (service/".env").write_text("TEST=must-not-be-packaged")
    (service/"dev.sqlite3-wal").write_text("private")
    (ui/"dev.db-shm").write_text("private")
    seed = service / "initial.sql"
    seed.write_text("CREATE TABLE scores(n); INSERT INTO scores VALUES (10);")
    (service/"app.js").write_text("""
const fs = require('node:fs')
const db = process.env.EASYPACK_DB_PATH
if (!fs.existsSync(db) || !process.env.DATABASE_URL.startsWith('sqlite:///')) throw Error('no database')
module.exports=(req,res)=>res.end(req.url)
""")
    report = scan(root)
    assert report.services[0].kind == "node"
    p = Plan(root, report.targets[0], "NodeTest", "1.0", base / "out", False, mode="node",
             backend=report.services[0].entry, database="sqlite", seed=seed, verify=True)
    with ZipFile(build(p)) as z:
        assert not any(item.endswith((".env", "-wal", "-shm", ".sql")) for item in z.namelist())
        z.extractall(base)
    folder = base / "NodeTest/Service"
    target = base / "app.sqlite3"
    request(folder, target)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT n FROM scores").fetchone()[0] == 10
        db.execute("UPDATE scores SET n=42")
        db.commit()
    request(folder, target)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT n FROM scores").fetchone()[0] == 42
    assert not list(base.glob(".seed-*"))
    print("Node API + SQLite first launch and persistence passed")
