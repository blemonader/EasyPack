"""Optional real toolchain smoke test using generated fixtures only."""
from dataclasses import replace
import tempfile
import zipfile
import subprocess
from pathlib import Path
from easypack.scan import scan
from easypack.preflight import Check, inspect_plan
from easypack.build import Plan, build


def smoke():
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        for kind, files in {
            "npm": {"package.json": '{"scripts":{"build":"node build.js"},"devDependencies":{"vite":"*"}}',
                    "build.js": "const fs=require('fs');fs.mkdirSync('dist');fs.writeFileSync('dist/index.html','ok')"},
            "cpp": {"main.cpp": '#include <cstdio>\nint main(){ puts("ok"); }'},
            "py": {"main.py": 'from packaging.version import Version\nassert Version("1.0")\nprint("ok")',
                   "requirements.txt": "numpy==2.3.2\n" * 249 + "packaging>=23\n"},
        }.items():
            root = base / ("sample " + kind)
            root.mkdir()
            (root / "node_modules").mkdir()
            for name, data in files.items():
                (root / name).write_text(data)
            report = scan(root)
            assert report.targets[0].kind == kind
            p = Plan(root, report.targets[0], "Demo", "1.0", base / kind, False, console=True)
            if kind == "py":
                selection, _, _ = inspect_plan(Check(p))
                assert selection.chosen == (249,)
                p = replace(p, selection=selection)
            with zipfile.ZipFile(build(p)) as archive:
                archive.extractall(base / kind)
            app = base / kind / "Demo"
            if kind == "npm":
                assert (app / "www/index.html").read_text() == "ok"
            else:
                assert subprocess.check_output([app / "Demo.exe"], timeout=20).strip() == b"ok"
            if kind == "py":
                assert (root / "requirements.txt").read_text() == files["requirements.txt"]
                assert not list(app.rglob("numpy*"))
            print(kind, "passed")


if __name__ == "__main__":
    smoke()
