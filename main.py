import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()

import sys
import tempfile
from pathlib import Path

from easypack.ui import Window, application
from easypack.build import BASE, Plan
from easypack.jobs import supervised
from easypack.preflight import Check
from threading import Event
from easypack.scan import scan


def check_example(window):
    """Exercise bundled resources and compiler without installing anything."""
    report = scan(BASE / "examples" / "hello")
    window.loaded(report)
    with tempfile.TemporaryDirectory() as temp:
        plan = Plan(report.root, window.targets.currentData(), "Demo", "1.0", Path(temp))
        source = Path(temp) / "project"
        source.mkdir()
        (source / "main.py").write_text("from PIL import Image")
        (source / "requirements.txt").write_text("unused\n" * 249 + "Pillow>=10")
        python = Plan(source, scan(source).targets[0], "Test", "1.0", Path(temp), False)
        result = supervised(Check(python), lambda _: None, Event())
        if result[0].chosen != (249,):
            return 1
        return 0 if supervised(plan, lambda _: None, Event()).is_file() else 1


if __name__ == "__main__":
    app = application()
    window = Window()
    if sys.argv[1:] == ["--check-example"]:
        try:
            code = check_example(window)
        except Exception:
            code = 1
        raise SystemExit(code)
    window.show()
    raise SystemExit(app.exec())
