"""Optional local HTTP integration check. Run with Flask and waitress available."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import urllib.request
import urllib.error

with tempfile.TemporaryDirectory() as tmp:
    runtime = Path("windows/service.py").read_text(encoding="utf8")
    script = Path(tmp) / "testapp.py"
    script.write_text("""from flask import Flask
app = Flask(__name__)
FRAMEWORK = "flask"
@app.get("/api/ping")
def ping():
    return "pong"
""" + runtime, encoding="utf8")
    token = secrets.token_urlsafe(24)
    with subprocess.Popen([sys.executable, "-I", script], cwd=tmp, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, env=dict(os.environ, EASYPACK_SESSION=token)) as child:
        try:
            port = int(child.stdout.readline().split()[1])
            path = f"http://127.0.0.1:{port}/api/ping"
            http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                http.open(path, timeout=3)
            except urllib.error.HTTPError as e:
                assert e.code == 403
            else:
                raise AssertionError("unauthorized call should be rejected")
            request = urllib.request.Request(path, headers={"X-EasyPack-Session": token})
            with http.open(request, timeout=3) as resp:
                assert resp.read() == b"pong"
            child.stdin.close()
            assert child.wait(4) == 0
            print("Flask proxy token and child shutdown passed")
        finally:
            if child.poll() is None:
                child.kill()
