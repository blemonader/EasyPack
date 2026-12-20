"""Per-user tool cache. Mirrors can change, expected tool bytes cannot."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit
from zipfile import ZipFile

from .scan import linked

HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "EasyPack"
CACHE = HOME / "tools"
PYPATH = "python/3.12.10/python.3.12.10.nupkg"
NODEPATH = "v22.22.0/node-v22.22.0-win-x64.zip"
GCC_URL = "https://github.com/skeeto/w64devkit/releases/download/v1.23.0/w64devkit-1.23.0.zip"
DEFAULT = {
    "python": "https://mirrors.huaweicloud.com/artifactory/api/nuget/v3/nuget-remote/" + PYPATH,
    "node": "https://registry.npmmirror.com/-/binary/node/" + NODEPATH,
    "cpp": GCC_URL,
    "pip": "https://pypi.tuna.tsinghua.edu.cn/simple",
    "npm": "https://registry.npmmirror.com",
}
OFFICIAL = dict(python="https://api.nuget.org/v3-flatcontainer/" + PYPATH,
                node="https://nodejs.org/dist/" + NODEPATH, cpp=GCC_URL,
                pip="https://pypi.org/simple", npm="https://registry.npmjs.org")

# path relative to extracted archive, official SHA-256
PACKS = {
    "python": ("tools/python.exe", "0eb85c2dfccccf1b17352de4c397f69194035b7d37149eacc16f1147d93de3b8"),
    "node": ("node-v22.22.0-win-x64/node.exe", "c97fa376d2becdc8863fcd3ca2dd9a83a9f3468ee7ccf7a6d076ec66a645c77a"),
    "cpp": ("w64devkit/bin/g++.exe", "5c7dce6762be3e0dba648a9317790444c0e2f1ef3e677315c115727d7a549539"),
}


def check_sources(values):
    for key in DEFAULT:
        value = values[key]
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.fragment or parsed.query or any(c.isspace() for c in value)):
            raise ValueError(f"{key} 需要 HTTPS 地址，请勿包含密码、查询串或空格。")
    return values


def sources():
    path = HOME / "sources.json"
    if path.is_file():
        try:
            return check_sources(DEFAULT | json.loads(path.read_text(encoding="utf8")))
        except (OSError, ValueError, TypeError, AttributeError):
            raise ValueError("工具链下载源配置异常，请打开工具链设置恢复默认。")
    return DEFAULT.copy()


def save_sources(values):
    check_sources(values)
    HOME.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=HOME, delete=False, encoding="utf8") as f:
        json.dump(values, f, indent=2)
    Path(f.name).replace(HOME / "sources.json")


def urls(name):
    custom = sources()[name]
    yield custom
    if custom == DEFAULT[name] and custom != OFFICIAL[name]:
        yield OFFICIAL[name]


def cached(name):
    rel, digest = PACKS[name]
    return CACHE / (name + "-" + digest[:12]) / rel


def local(name):
    from .build import tool
    try:
        path = Path(tool(Path(PACKS[name][0]).name))
    except ValueError:
        return None
    if name == "node" and not (path.parent / "node_modules/npm/bin/npm-cli.js").exists():
        return None
    return path


def fetch(name, temp, log):
    archive = temp / (name + ".zip")
    for url in urls(name):
        started = time.monotonic()
        log(f"下载 {name} · {urlsplit(url).hostname}")
        digest = hashlib.sha256()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "EasyPack/0.5"})
            with urllib.request.urlopen(req, timeout=25) as resp, archive.open("wb") as out:
                if urlsplit(resp.url).scheme != "https":
                    raise ValueError("下载地址发生不安全的重定向。")
                size = 0
                while chunk := resp.read(262144):
                    out.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                    if size > 350 * 1048576:
                        raise ValueError("工具包体积超限。")
                    if size % (4 * 1048576) == 0:
                        log(f"已下载 {size // 1048576} MB · {size/1048576/max(.01, time.monotonic()-started):.1f} MB/s")
        except OSError as exc:
            log(f"下载失败：{exc}")
            continue
        if digest.hexdigest() != PACKS[name][1]:
            raise ValueError(f"{name} 校验失败，已拒绝使用，请检查镜像文件版本。")
        return archive
    raise RuntimeError(f"无法下载 {name}，请检查网络或在工具链设置中更换下载地址。")


def ensure(name, temp, log, managed=False):
    path = None if managed else local(name)
    if path:
        log(f"本机工具 · {path}")
        return path
    path = cached(name)
    if path.is_file():
        log(f"复用工具 · {path}")
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    archive = fetch(name, temp, log)
    dest = CACHE / (name + "-" + PACKS[name][1][:12])
    unpack = Path(tempfile.mkdtemp(dir=CACHE, prefix=".extract-"))
    try:
        with ZipFile(archive) as src:
            src.extractall(unpack)
        if not (unpack / PACKS[name][0]).is_file():
            raise ValueError("工具包结构异常。")
        try:
            for attempt in range(10):
                try:
                    unpack.rename(dest)
                    break
                except PermissionError:
                    if attempt == 9:
                        raise
                    time.sleep(.3)
        except FileExistsError:
            if not path.is_file():
                raise RuntimeError(f"缓存不完整，请检查 {dest}")
    finally:
        if unpack.exists():
            shutil.rmtree(unpack, ignore_errors=True)
    log(f"校验完成 · {path.name}")
    return path


def requirements(root, entry):
    for folder in [entry.parent, *entry.parent.parents]:
        if not folder.is_relative_to(root):
            break
        for name in ("requirements-build.txt", "requirements.txt"):
            file = folder / name
            if file.is_file() and not linked(file):
                return file
    return None


def dependencies(file):
    if file is None:
        return []
    if file.stat().st_size > 128000:
        raise ValueError("依赖清单过大，请提供精简的 requirements-build.txt。")
    return [s for s in file.read_text(encoding="utf-8-sig").splitlines()
            if s.strip() and not s.lstrip().startswith("#")]


def python_env(root, entry, tmp, log, packages=(), managed=False, inferred=(), selection=None):
    """Never run PyInstaller from the user's global site-packages."""
    from .build import run
    manifest = requirements(root, entry)
    lines = dependencies(manifest)
    if selection is not None:
        lines = selection.lines(lines)
        manifest = tmp / "selected.txt"
        manifest.write_text("\n".join(lines) + "\n", encoding="utf8")
        log(f"已筛选 {len(lines)} / {len(selection.entries)} 项，仅修改本次临时清单。")
    if len(lines) > 50:
        raise ValueError(f"检测到 {len(lines)} 项依赖，已中止。请在入口旁提供精简的 requirements-build.txt。")
    base = ensure("python", tmp, log, managed)
    env = tmp / "venv"
    log("创建独立 Python 构建环境，不继承全局包。")
    run([base, "-I", "-m", "venv", "--without-pip", env], tmp, log)
    python = env / "Scripts/python.exe"
    requested = ["pyinstaller==6.16.0", "setuptools<81", *packages]
    if inferred:
        from .preflight import KNOWN
        if not set(inferred).issubset(KNOWN.values()):
            raise ValueError("仅允许加入预检清单中的已知依赖。")
        requested.extend(inferred)
    if manifest:
        log(f"{manifest.name} · {len(lines)} 项直接依赖")
        requested += ["-r", manifest]
    elif not packages:
        # Never guess arbitrary package names from imports.
        text = entry.read_text(encoding="utf-8-sig", errors="replace")
        for qt in ("PySide6", "PyQt6", "PyQt5"):
            if re.search(r"^\s*(?:import|from)\s+" + qt + r"\b", text, re.M):
                requested.append(qt)
    for index in urls("pip"):
        try:
            log(f"安装隔离依赖 · {urlsplit(index).hostname}")
            run([base, "-I", "-m", "pip", "--isolated", "--python", python,
                 "install", "--disable-pip-version-check", "--no-input", "--retries", "1",
                 "--timeout", "25", "--index-url", index, *requested], tmp, log)
            break
        except RuntimeError as exc:
            failure = exc
    else:
        raise failure
    run([python, "-I", "-c",
         "import importlib.metadata as m; n=len(list(m.distributions())); "
         "print('Installed packages:',n); "
         "assert n<=120,'Too many packages: provide requirements-build.txt'"], tmp, log)
    return python
