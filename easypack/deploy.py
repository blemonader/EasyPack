"""Adapters for a single local Python service or an existing HTTPS API."""
from pathlib import Path
import keyword
import sys
from urllib.parse import urlsplit

from .scan import linked
from .database import prepare_database
import shutil
from .tools import python_env

RUNTIME = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1])) / "windows/service.py"


def module_path(root, entry):
    base = entry.parent
    while base != root and (base / "__init__.py").is_file():
        base = base.parent
    parts = entry.relative_to(base).with_suffix("").parts
    if not all(part.isidentifier() and not keyword.iskeyword(part) for part in parts):
        raise ValueError("后端入口需要可导入的 Python 模块名。")
    return base, ".".join(parts)


def validate_mode(p):
    if p.mode == "front":
        return
    if p.target.kind not in ("npm", "web"):
        raise ValueError("联合部署需要选择网页或 npm 入口。")
    if p.mode == "remote":
        parsed = urlsplit(p.remote)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.query or parsed.fragment or "\\" in p.remote or any(c.isspace() for c in p.remote)):
            raise ValueError("远程服务请填写不含密码、查询串或片段的 HTTPS 地址。")
        _ = parsed.port
        return
    if p.mode == "node":
        entry = p.backend
        if (not entry or entry.drive or entry.is_absolute() or ".." in entry.parts
                or entry.suffix not in (".js",".mjs",".cjs") or not (p.root / entry).is_file()
                or any(linked(p.root / part) for part in [entry, *entry.parents])
                or not (p.root / entry.parent / "package.json").is_file()
                or p.target.entry.is_relative_to(entry.parent)
                or (p.target.kind == "web" and entry.is_relative_to(p.target.entry.parent))):
            raise ValueError("Node.js 后端需要独立目录、package.json 和同级 JS 入口。")
        return
    if p.mode not in ("fastapi", "flask") or not p.backend:
        raise ValueError("请选择 FastAPI 或 Flask 的入口文件。")
    entry = p.backend
    if (entry.drive or entry.is_absolute() or ".." in entry.parts or entry.suffix.lower() != ".py"
            or not (p.root / entry).is_file() or any(linked(p.root / part) for part in [entry, *entry.parents])
            or not (p.root / entry).resolve().is_relative_to(p.root.resolve())):
        raise ValueError("后端入口必须是项目内的 Python 源文件。")
    if p.target.kind == "web" and entry.is_relative_to(p.target.entry.parent):
        raise ValueError("请让 HTML 前端与后端使用独立目录，避免把服务端源码公开。")
    module_path(p.root, p.root / entry)


def prepare_api(p, folder, tmp, log):
    from .build import run
    if p.mode == "front":
        return
    if p.mode == "remote":
        (folder / "api.txt").write_text(p.remote.rstrip("/"), encoding="utf8")
        log("配置 HTTPS 远程服务，前端 /api 路径将保留。")
        return
    if p.mode == "node":
        from .adapters import node_backend
        prepare_database(p, folder, log)
        node_backend(p, folder, tmp, log)
        return
    entry = p.root / p.backend
    base, module = module_path(p.root, entry)
    log(f"构建本地 {p.mode} 后端 · {module}:app")
    packages = (("fastapi>=0.110,<1", "uvicorn>=0.30,<1") if p.mode == "fastapi"
                else ("Flask>=3,<4", "waitress>=3,<4"))
    prepare_database(p, folder, log)
    prelude = "database = None\n"
    if p.database == "mysql":
        packages += ("PyMySQL[rsa]>=1.1,<2",)
        shutil.copy2(RUNTIME.with_name("mysql_runtime.py"), tmp / "_ep_mysql.py")
        prelude = """import os, sys
from pathlib import Path
from _ep_mysql import PrivateServer
database = PrivateServer(Path(sys.executable).resolve().parents[1], os.environ["EASYPACK_DATA_DIR"])
database.start()
"""
    elif p.database == "sqlite":
        shutil.copy2(RUNTIME.with_name("sqlite_runtime.py"), tmp / "_ep_sqlite.py")
        prelude += "from _ep_sqlite import initialize\ninitialize()\n"
    python = python_env(p.root, entry, tmp, log, packages, p.managed, inferred=p.inferred, selection=p.selection)
    launcher = tmp / "service_runner.py"
    launcher.write_text(prelude + f"FRAMEWORK = {p.mode!r}\nfrom {module} import app\n" +
                        RUNTIME.read_text(encoding="utf8"), encoding="utf8")
    options = ["--collect-submodules", "uvicorn"] if p.mode == "fastapi" else []
    run([python, "-I", "-m", "PyInstaller", "--noconfirm", "--onedir", "--console",
         "--name", "Service", "--paths", base, "--distpath", folder, "--workpath",
         tmp / "server-work", "--specpath", tmp, *options, launcher], base, log)
    if not (folder / "Service" / "Service.exe").is_file():
        raise ValueError("后端构建未生成 Service.exe。")
    (folder / "api.txt").write_text("local", encoding="utf8")
