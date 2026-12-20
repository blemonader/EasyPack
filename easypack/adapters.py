"""CMake executable and Node HTTP application adapters."""
import json
from pathlib import Path
import shutil
import sys

from .tools import ensure, urls, sources

NODE_RUNTIME = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "windows/service.cjs"


def cmake(p, source, tmp, folder, log):
    from .build import run, tool
    compiler = ensure("cpp", tmp, log, p.managed)
    make = next((c for c in (compiler.parent/"mingw32-make.exe", compiler.parent/"make.exe")
                 if c.is_file()), None)
    if not make:
        raise ValueError("未找到 MinGW Make，请在工具链勾选独立工具。")
    try:
        cmake_exe = Path(tool("cmake.exe"))
    except ValueError:
        python = ensure("python", tmp, log, p.managed)
        dest = tmp / "cmake-tools"
        for index in urls("pip"):
            try:
                run([python, "-I", "-m", "pip", "--isolated", "install", "--no-input",
                     "--disable-pip-version-check", "--index-url", index, "--only-binary=:all:",
                     "--target", dest, "cmake==3.31.6"], tmp, log)
                break
            except RuntimeError as exc:
                failure = exc
        else:
            raise failure
        cmake_exe = dest / "cmake/data/bin/cmake.exe"
    cache = tmp / "cmake-build"
    folder.mkdir()
    log("CMake · MinGW Release 多文件构建")
    run([cmake_exe, "-S", source.parent, "-B", cache, "-G", "MinGW Makefiles",
         "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_RUNTIME_OUTPUT_DIRECTORY=" + folder.as_posix(),
         "-DCMAKE_C_COMPILER=" + compiler.with_name("gcc.exe").as_posix(),
         "-DCMAKE_CXX_COMPILER=" + compiler.as_posix(), "-DCMAKE_MAKE_PROGRAM=" + make.as_posix(),
         "-DCMAKE_EXE_LINKER_FLAGS=-static-libgcc -static-libstdc++"], tmp, log)
    run([cmake_exe, "--build", cache, "--parallel", "2"], tmp, log)
    entries = list(folder.glob("*.exe"))
    if len(entries) != 1:
        raise ValueError("需要一个 CMake 可执行目标。多目标或自定义输出路径请先构建，再选择对应发布目录。")
    for dll in ("libwinpthread-1.dll", "libgcc_s_seh-1.dll", "libstdc++-6.dll"):
        if (compiler.parent / dll).is_file() and not (folder / dll).exists():
            shutil.copy2(compiler.parent / dll, folder / dll)
    return entries[0]


def node_backend(p, folder, tmp, log):
    from .build import bundle_files, run
    base = p.root / p.backend.parent
    service = folder / "Service"
    project = service / "app"
    executable = ensure("node", tmp, log, p.managed)
    log("复制 Node.js 服务源码及运行时。")
    for src in bundle_files(base):
        if (src.suffix.lower() in (".db", ".sqlite", ".sqlite3", ".sql", ".exe", ".py", ".map")
                or src.name.lower().endswith(("-wal", "-shm", "-journal"))):
            continue
        dest = project / src.relative_to(base)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
    manifest = json.loads((project / "package.json").read_text(encoding="utf-8-sig"))
    if manifest.get("dependencies") or manifest.get("optionalDependencies"):
        npm = executable.parent / "node_modules/npm/bin/npm-cli.js"
        command = "ci" if (project / "package-lock.json").exists() else "install"
        run([executable, npm, command, "--omit=dev", "--no-audit", "--no-fund",
             "--bin-links=false"], project, log, {"npm_config_registry": sources()["npm"]})
    shutil.copy2(executable, service / "node.exe")
    shutil.copy2(NODE_RUNTIME, service)
    for name in ("LICENSE", "LICENSE.txt", "LICENSE.rtf"):
        if (executable.parent / name).exists():
            shutil.copyfile(executable.parent / name, service / name)
    (service / "entry.txt").write_text(p.backend.name + "\n" + p.database, encoding="utf8")
    (folder / "api.txt").write_text("node", encoding="ascii")
