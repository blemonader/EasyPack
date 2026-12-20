import tempfile
from pathlib import Path
from zipfile import ZipFile
import subprocess
from easypack.build import Plan, build
from easypack.scan import scan

with tempfile.TemporaryDirectory(dir=".scratch") as tmp:
    base = Path(tmp).resolve()
    cpp = base / "math app"
    cpp.mkdir()
    (cpp / "CMakeLists.txt").write_text("cmake_minimum_required(VERSION 3.15)\nproject(Test LANGUAGES CXX)\nadd_executable(Hello main.cpp extra.cpp)")
    (cpp / "main.cpp").write_text('#include <cstdio>\nint value(); int main(){printf("%d",value());}')
    (cpp / "extra.cpp").write_text("int value(){return 42;}")
    entry = scan(cpp).targets[0]
    assert entry.kind == "cmake"
    with ZipFile(build(Plan(cpp, entry, "Sample", "1.0", base / "output", False))) as z:
        z.extractall(base)
    assert subprocess.check_output([base / "Sample/Hello.exe"]) == b"42"
    print("CMake multi-source passed")
