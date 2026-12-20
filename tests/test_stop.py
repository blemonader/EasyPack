import json
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event, Thread
from easypack.jobs import supervised, Cancelled
from easypack.build import Plan
from easypack.scan import Target


class StopTest(unittest.TestCase):
    def test_kills_silent_grandchild_and_cleans_only_its_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "src"
            src.mkdir()
            (src / "node_modules").mkdir()
            out = root / "output"
            out.mkdir()
            (out / "keep.txt").touch()
            (src / "package.json").write_text(json.dumps({"scripts": {"build": "node demo.js"}}))
            (src / "demo.js").write_text("""
require('child_process').spawn(process.execPath,['-e',
"require('fs').writeFileSync('ready','1');setInterval(()=>require('fs').appendFileSync('pulse','x'),50)"],
{stdio:'inherit'});
setInterval(()=>{}, 60000);
""")
            event = Event()

            def trigger():
                until = time.monotonic() + 18
                while not (src / "pulse").exists() and time.monotonic() < until:
                    time.sleep(.05)
                event.set()

            thread = Thread(target=trigger, daemon=True)
            thread.start()
            plan = Plan(src, Target("npm", Path("package.json"), "demo"), "Demo", "1.0", out, False)
            with self.assertRaises(Cancelled):
                supervised(plan, print, event)
            data = (src / "pulse").read_bytes()
            time.sleep(.4)
            self.assertEqual((src / "pulse").read_bytes(), data)
            self.assertEqual([f.name for f in out.iterdir()], ["keep.txt"])
