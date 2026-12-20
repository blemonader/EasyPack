"""Bounded, read-only discovery. Never import or run the selected project."""
from __future__ import annotations

import json
import os
import re
import stat
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

SKIP = {"node_modules", "__pycache__", "venv", "env", "site-packages", "build",
        "dist", "coverage", "target", "obj", "bin", "out", "easypack-output",
        "vendor", "test", "tests", "cmakefiles"}
PY_GUI = ("PyQt6", "PyQt5", "PySide6", "PySide2", "tkinter", "wxPython")
SERVERS = ("FastAPI", "Flask", "Django", "Express", "Koa", "NestJS", "MySQL", "PostgreSQL")


def linked(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def files(root: Path, notes: list[str]):
    todo = deque([(root, 0)])
    count = 0
    while todo:
        folder, depth = todo.popleft()
        try:
            with os.scandir(folder) as entries:
                for item in entries:
                    count += 1
                    if count > 12000:
                        notes.append("达到 12000 项扫描上限，建议选择具体子目录。")
                        return
                    if item.name.startswith(".") or item.name.lower() in SKIP:
                        continue
                    path = Path(item.path)
                    if linked(path):
                        continue
                    if item.is_dir() and depth < 4:
                        todo.append((path, depth + 1))
                    elif item.is_file():
                        yield path.relative_to(root)
        except OSError:
            notes.append(f"无法读取 {folder.name}")


@dataclass(frozen=True)
class Target:
    kind: str
    entry: Path
    label: str
    version: str = ""
    gui: bool = True

    def display(self):
        return f"{self.label}  ·  {self.entry.as_posix()}"


@dataclass
class Report:
    root: Path
    stack: list[str]
    targets: list[Target]
    notes: list[str]
    count: int
    services: list[Target] = field(default_factory=list)
    refs: dict = field(default_factory=dict)
    config: tuple | None = None


def scan(root: Path) -> Report:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("请选择项目文件夹。")
    notes, stack, targets = [], set(), []
    paths = sorted(files(root, notes), key=lambda p: (len(p.parts), str(p).lower()))
    manifests = set()
    python = []
    services = []
    refs = {}
    py_tags = {}
    for rel in paths:
        name, ext = rel.name.lower(), rel.suffix.lower()
        if name.endswith(".csproj"):
            stack.add(".NET")
        if name == "cmakelists.txt":
            stack.add("CMake")
            targets.append(Target("cmake", rel, "CMake 工程", gui=False))
        if ext in (".cpp", ".cc", ".cxx"):
            stack.add("C++")
        if ext in (".js", ".mjs", ".cjs"):
            stack.add("JavaScript")
        if ext in (".tsx", ".ts"):
            stack.add("TypeScript")
        if ext in (".sqlite", ".sqlite3"):
            stack.add("SQLite")
        if ext == ".exe" and len(rel.parts) == 1 and not re.search(
                r"setup|unins|installer", name):
            stack.add("Windows EXE")
            targets.append(Target("exe", rel, "已有程序"))
        if name not in ("package.json", "requirements.txt", "pyproject.toml") and (
                ext not in (".py", ".pyw", ".cpp", ".cc", ".cxx")):
            continue
        try:
            with (root / rel).open("rb") as f:
                data = f.read(262144).decode("utf-8-sig", "replace")
        except OSError:
            notes.append(f"跳过无法读取的 {rel}")
            continue
        if name == "package.json":
            manifests.add(rel.parent)
            stack.add("Node.js")
            try:
                pkg = json.loads(data)
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                build = pkg.get("scripts", {}).get("build")
            except (ValueError, TypeError, AttributeError):
                notes.append(f"{rel} 不是有效的 npm 清单。")
                continue
            for dep, tag in {"react":"React", "vue":"Vue", "vite":"Vite", "next":"Next.js",
                             "express":"Express", "koa":"Koa", "@nestjs/core":"NestJS",
                             "typescript":"TypeScript", "nuxt":"Nuxt", "electron":"Electron"}.items():
                if dep in deps:
                    stack.add(tag)
            if build and isinstance(build, str) and ("vite" in deps or "vue-cli-service" in build):
                targets.append(Target("npm", rel, "npm run build", str(pkg.get("version", ""))))
            elif not {"vue", "react", "vite", "next", "nuxt"}.intersection(deps):
                main = pkg.get("main")
                for possible in (main, "server.js", "app.js", "index.js", "server.cjs", "index.mjs"):
                    if not isinstance(possible, str) or len(possible) > 255:
                        continue
                    entry = Path(possible)
                    if (not entry.drive and len(entry.parts) == 1 and
                            entry.suffix in (".js", ".cjs", ".mjs") and rel.parent / entry in paths):
                        services.append(Target("node", rel.parent / entry, "Node.js"))
                        break
        elif ext in (".cpp", ".cc", ".cxx"):
            if re.search(r"\b(?:int|auto)\s+main\s*\(", data):
                targets.append(Target("cpp", rel, "C++ 单文件", gui=False))
        else:
            stack.add("Python")
            text = data if ext not in (".py", ".pyw") else "\n".join(
                re.findall(r"^\s*(?:from|import)\s+([^\n#]+)", data, re.M))
            tags = {tag for tag in (*PY_GUI, "FastAPI", "Flask", "Django", "SQLite", "MySQL", "PostgreSQL")
                    if re.search(r"\b" + tag + (r"3?" if tag == "SQLite" else "") + r"\b", text, re.I)}
            if re.search(r"\b(?:pymysql|mysqlclient)\b", text, re.I):
                tags.add("MySQL")
            stack.update(tags)
            py_tags.setdefault(rel.parent, set()).update(tags)
            if ext in (".py", ".pyw"):
                if len(refs) < 350:
                    from .selection import module_info
                    try:
                        refs[rel] = module_info(data)
                    except (SyntaxError, ValueError, RecursionError):
                        pass
                for framework in ("FastAPI", "Flask"):
                    if framework in tags and (name in ("main.py", "app.py", "server.py") or
                                              re.search(r"^app\s*(?::[^=]+)?=", data, re.M)):
                        services.append(Target(framework.lower(), rel, framework))
                python.append((rel, name in ("app.py", "main.py", "run.py", "__main__.py",
                                              "gui.py", "main.pyw") or "__main__" in data))
    for rel, probable in python:
        tags = set().union(*(py_tags.get(p, set()) for p in rel.parents))
        if (probable or len(python) == 1) and not any(t.entry == rel for t in services) and "Django" not in tags:
            gui = bool(tags.intersection(PY_GUI)) or rel.suffix.lower() == ".pyw"
            targets.append(Target("py", rel, "Python 应用", gui=gui))
    for rel in paths:
        if rel.name.lower() == "index.html":
            stack.add("HTML")
            if not manifests.intersection(rel.parents):
                targets.append(Target("web", rel, "静态网页"))
    if stack.intersection(SERVERS):
        notes.append("检测到后端依赖。外部数据库需单独配置。")
    if not targets:
        notes.append("未找到可构建入口。可手动指定 .py、.html、.cpp 或 .exe 文件。")
    order = ["npm", "web", "py", "cmake", "cpp", "exe"]
    targets.sort(key=lambda t: (len(t.entry.parts), order.index(t.kind), t.entry.name))
    return Report(root, sorted(stack), targets, notes, len(paths), services, refs)
