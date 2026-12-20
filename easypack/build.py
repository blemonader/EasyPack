"""Only run after the user approves a build plan."""
from __future__ import annotations

import ctypes
from contextlib import nullcontext
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .scan import Target, linked
from . import extras
from .selection import Selection
from .database import validate_database
from .deploy import validate_mode, prepare_api
from .tools import ensure, python_env, sources

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
TOOLS = BASE / "tools"
NSIS = TOOLS / "nsis-3.13" / "Bin" / "makensis.exe"
HOST = TOOLS / "web" / "WebHost.exe"
OMIT = {"easypack.json", "node_modules", "__pycache__", "venv", "easypack-output", "id_rsa", "id_ed25519",
        "credentials.json", "secrets.json", "desktop.ini", "thumbs.db", "uninstall.exe"}
PRIVATE = {".key", ".pem", ".pfx", ".p12", ".jks", ".kdbx", ".log"}
Log = Callable[[str], None]


@dataclass(frozen=True)
class Plan:
    root: Path
    target: Target
    name: str
    version: str
    output: Path
    setup: bool = True
    shortcut: bool = True
    console: bool = False
    managed: bool = False
    mode: str = "front"
    backend: Path | None = None
    remote: str = ""
    database: str = "none"
    seed: Path | None = None
    mysql_dir: Path | None = None
    assets: tuple[Path, ...] = ()
    icon: Path | None = None
    verify: bool = False
    inferred: tuple[str, ...] = ()
    selection: Selection | None = None

    def validate(self):
        if not re.fullmatch(r"[\w][\w .-]{0,55}", self.name) or self.name.endswith((".", " ")):
            raise ValueError("名称限 1–56 个中英文、数字、空格、点、短横线或下划线，以文字、数字或下划线开头。")
        if re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", self.name.split(".")[0]):
            raise ValueError("此名称为 Windows 保留设备名。")
        if not re.fullmatch(r"\d{1,5}(\.\d{1,5}){1,3}", self.version, re.ASCII):
            raise ValueError("请输入数字版本，如 1.0.0。")
        root = self.root.resolve(strict=True)
        if not root.is_dir() or root == root.parent or root == Path.home():
            raise ValueError("请选择具体项目目录。")
        entry = self.target.entry
        if entry.is_absolute() or ".." in entry.parts or entry.drive:
            raise ValueError("入口必须在项目目录内。")
        path = root / entry
        if not path.is_file() or not path.resolve().is_relative_to(root) or any(
                linked(root / p) for p in (entry, *entry.parents)):
            raise ValueError("入口文件不存在、为链接或超出项目目录。")
        validate_mode(self)
        validate_database(self)
        extras.validate(self)
        if self.output.resolve().is_relative_to(root):
            raise ValueError("请选择项目外的输出目录，避免重复打包。")
        if self.setup and not NSIS.is_file():
            raise ValueError("缺少 NSIS，请运行 windows/prepare.ps1 或选择 ZIP。")
        if self.target.kind in ("web", "npm") and not HOST.is_file():
            raise ValueError("缺少 WebView2 模板，请运行 windows/prepare.ps1。")


def bundle_files(root: Path):
    """Do not follow reparse points. Exclude dot files and common credentials."""
    for item in sorted(root.iterdir()):
        if (item.name.startswith(".") or item.name.lower() in OMIT
                or item.suffix.lower() in PRIVATE or linked(item)):
            continue
        if item.is_dir():
            yield from bundle_files(item)
        elif item.is_file():
            yield item


def copy_tree(src: Path, dest: Path, *, web=False):
    if linked(src):
        raise ValueError("发布目录不能是符号链接或联接点。")
    for item in bundle_files(src):
        if web and (item.suffix.lower() in (".db",".sql",".sqlite",".sqlite3",".py",".pyc")
                    or item.name.lower().endswith(("-wal", "-shm", "-journal"))):
            continue
        out = dest / item.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, out)


def tool(name: str) -> str:
    for folder in os.get_exec_path():
        if Path(folder).is_absolute():
            path = Path(folder) / name
            if path.is_file() and "WindowsApps" not in path.parts:
                return str(path)
    raise ValueError(f"找不到 {name}，请安装并添加到 PATH，重启 EasyPack。")


def run(args, cwd: Path, log: Log, extra=None):
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"PYTHONHOME", "PYTHONPATH", "NSISDIR", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"} and not k.startswith("_PYI_")}
    env.update(extra or {})
    env["PATH"] = str(Path(args[0]).parent) + os.pathsep + env.get("PATH", "")
    env["PYTHONUTF8"] = "1"
    frozen = getattr(sys, "frozen", False)
    if frozen:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        proc = subprocess.Popen(list(map(str, args)), cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env, stdin=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    finally:
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
    with proc:
        for raw in proc.stdout:
            try:
                line = raw.decode("utf8")
            except UnicodeDecodeError:
                line = raw.decode("gb18030", "replace")
            if line.strip():
                log(line.rstrip()[-1800:])
    if proc.returncode:
        raise RuntimeError(f"{Path(args[0]).name} 返回 {proc.returncode}，请查看构建日志。")


def stage(p: Plan, tmp: Path, log: Log) -> Path:
    src = (p.root / p.target.entry).resolve()
    work = src.parent
    kind = p.target.kind
    folder = tmp / "payload"
    exe = folder / (p.name + ".exe")
    if kind == "exe":
        log("复制现有程序及其发布目录。")
        copy_tree(work, folder)
        exe = folder / src.name
    elif kind in ("npm", "web"):
        if kind == "npm":
            node = ensure("node", tmp, log, p.managed)
            npm = node.parent / "node_modules/npm/bin/npm-cli.js"
            if not npm.is_file():
                raise ValueError("未找到随 Node.js 安装的 npm-cli.js。")
            npm_env = {"npm_config_registry": sources()["npm"]}
            if not (work / "node_modules").is_dir():
                ci = (work / "package-lock.json").is_file()
                log("首次安装 npm 依赖。")
                run([node, npm, "ci" if ci else "install", "--no-audit", "--no-fund",
                     *([] if ci else ["--no-package-lock"])], work, log, npm_env)
            log("执行 npm run build。")
            index = work / "dist/index.html"
            before = index.stat().st_mtime_ns if index.is_file() else None
            run([node, npm, "run", "build"], work, log, npm_env)
            if not index.is_file() or index.stat().st_mtime_ns == before:
                raise ValueError("未生成新的 dist/index.html，请检查 build 脚本和输出目录。")
            src = index
        log("封装静态资源与 WebView2 桌面窗口。")
        copy_tree(src.parent, folder / "www", web=True)
        if not (folder / "www" / src.name).is_file():
            raise ValueError("网页入口被过滤规则排除。")
        for item in HOST.parent.iterdir():
            if item.is_file():
                shutil.copy2(item, exe if item == HOST else folder / item.name)
        (folder / "entry.txt").write_text(src.name, encoding="utf8")
        prepare_api(p, folder, tmp, log)
    elif kind == "py":
        python = python_env(p.root, src, tmp, log, managed=p.managed, inferred=p.inferred, selection=p.selection)
        log(f"使用 {python} 和 PyInstaller 构建目录版程序。")
        run([python, "-I", "-m", "PyInstaller", "--noconfirm", "--onedir",
             "--console" if p.console else "--windowed", "--name", p.name,
             *(["--icon", tmp / "icon.ico"] if p.icon else []),
             "--distpath", tmp / "dist", "--workpath", tmp / "work",
             "--specpath", tmp, src], work, log)
        (tmp / "dist" / p.name).rename(folder)
    elif kind == "cmake":
        from .adapters import cmake
        exe = cmake(p, src, tmp, folder, log)
    elif kind == "cpp":
        log("使用 g++ 编译单文件控制台程序。")
        folder.mkdir()
        run([ensure("cpp", tmp, log, p.managed), "-std=c++11", "-O2", "-static", src, "-o", exe], work, log)
    else:
        raise ValueError("暂不支持此入口。")
    if not exe.is_file():
        raise ValueError("构建结果中缺少主程序。")
    with exe.open("rb") as f:
        if f.read(2) != b"MZ":
            raise ValueError("主程序不是 Windows 可执行文件。")
    return exe


def installer(p: Plan, tmp: Path, exe: Path, files: list[Path], log: Log) -> Path:
    # The compiler only sees validated file names. No user-supplied NSIS code.
    def literal(path):
        s = str(path)
        if any(c in s for c in ('"', '\n', '\r', '$', '\x60')) or len(s) > 780:
            raise ValueError(f"安装脚本不支持此路径，请改名或使用 ZIP：{s}")
        return s

    paths = [f.relative_to(exe.parent) for f in files]
    dirs = sorted({d for path in paths for d in path.parents if d != Path(".")},
                  key=lambda d: (-len(d.parts), str(d)))
    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\EasyPack-" + p.name
    name, entry = p.name, literal(exe.name)
    if entry.lower() == "uninstall.exe":
        raise ValueError("请勿将卸载程序选作主程序。")
    lines = [
        'Unicode true', 'RequestExecutionLevel user', 'SetCompressor /SOLID lzma',
        f'Name "{name}"', 'OutFile "result.exe"',
        f'InstallDir "$LOCALAPPDATA\\Programs\\EasyPack\\{name}"',
        'Page instfiles', 'UninstPage uninstConfirm', 'UninstPage instfiles',
        'LoadLanguageFile "${NSISDIR}\\Contrib\\Language files\\SimpChinese.nlf"',
        'Function .onInit',
        f'MessageBox MB_OKCANCEL "将 {name} 安装到 $INSTDIR ？" /SD IDOK IDOK +2',
        'Abort', 'FunctionEnd',
        'Section', 'SetShellVarContext current', 'SetOutPath "$INSTDIR"',
        'File /r "payload\\*.*"',
        'WriteUninstaller "$INSTDIR\\Uninstall.exe"',
        f'WriteRegStr HKCU "{key}" "DisplayName" "{name}"',
        f'WriteRegStr HKCU "{key}" "DisplayVersion" "{p.version}"',
        f'WriteRegStr HKCU "{key}" "DisplayIcon" "$INSTDIR\\{entry}"',
        f"""WriteRegStr HKCU "{key}" "UninstallString" '"$INSTDIR\\Uninstall.exe"'""",
        f'CreateShortCut "$SMPROGRAMS\\{name}.lnk" "$INSTDIR\\{entry}"',
    ]
    if p.shortcut:
        lines.append(f'CreateShortCut "$DESKTOP\\{name}.lnk" "$INSTDIR\\{entry}"')
    if p.icon:
        lines.insert(3, 'Icon "icon.ico"')
        lines = [line + ' "" "$INSTDIR\\EasyPackApp.ico"' if line.startswith("CreateShortCut") else line for line in lines]
    lines += ['SectionEnd' , 'Section "Uninstall"', 'SetShellVarContext current',
              f'DeleteRegKey HKCU "{key}"', f'Delete "$SMPROGRAMS\\{name}.lnk"']
    if p.shortcut:
        lines.append(f'Delete "$DESKTOP\\{name}.lnk"')
    lines.extend(f'Delete "$INSTDIR\\{literal(path)}"' for path in paths)
    lines.extend(f'RMDir "$INSTDIR\\{literal(d)}"' for d in dirs)
    lines.extend(['Delete "$INSTDIR\\Uninstall.exe"', 'RMDir "$INSTDIR"', 'SectionEnd'])
    (tmp / "setup.nsi").write_text("\n".join(lines), encoding="utf-8-sig")
    run([NSIS, "/V2", "/NOCONFIG", "setup.nsi"], tmp, log)
    return tmp / "result.exe"


def build(p: Plan, log: Log = print, *, scratch=None) -> Path:
    p.validate()
    out = p.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    suffix = "-Setup.exe" if p.setup else "-Portable.zip"
    base = p.name + "-" + p.version
    space = nullcontext(scratch) if scratch else tempfile.TemporaryDirectory(prefix=".easypack-", dir=out)
    with space as scratch:
        tmp = Path(scratch)
        log("阶段 1/4 · 准备工具、依赖与图标")
        extras.convert_icon(p, tmp)
        exe = stage(p, tmp, log)
        log("阶段 2/4 · 收集资源与检查入口")
        extras.add_assets(p, tmp, exe)
        if p.verify:
            extras.verify(p, tmp, exe, log)
        log("阶段 3/4 · 生成分发文件")
        files = sorted(f for f in exe.parent.rglob("*") if f.is_file())
        log(f"检查完成，共 {len(files)} 个文件。")
        if p.setup:
            log("使用 NSIS 编译 Windows 安装包。")
            result = installer(p, tmp, exe, files, log)
        else:
            result = tmp / "result.zip"
            log("压缩便携版，并校验 ZIP。")
            with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as zip_out:
                for f in files:
                    zip_out.write(f, Path(p.name) / f.relative_to(exe.parent))
            with zipfile.ZipFile(result) as archive:
                if archive.testzip():
                    raise RuntimeError("ZIP 完整性校验失败。")
        if not result.is_file() or not result.stat().st_size:
            raise RuntimeError("未生成有效产物。")
        log("阶段 4/4 · 发布构建结果")
        for n in range(1, 10001):
            dest = out / (base + ("" if n == 1 else f" ({n})") + suffix)
            if not dest.exists():
                try:
                    result.rename(dest)
                    return dest
                except FileExistsError:
                    continue
        raise FileExistsError("输出目录中的同名版本过多。")
