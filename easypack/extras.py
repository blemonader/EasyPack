"""Explicit additions to an application, plus opt-in startup checks."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from .scan import linked


def validate(p):
    if p.icon and (not p.icon.is_file() or p.icon.suffix.lower() not in (".png", ".ico")):
        raise ValueError("请选择有效的 PNG 或 ICO 图标。")
    for item in p.assets:
        if (not item.parts or item.drive or item.is_absolute() or ".." in item.parts
                or any(x.startswith(".") or ":" in x for x in item.parts)
                or not (p.root / item).exists()
                or not (p.root / item).resolve().is_relative_to(p.root.resolve())
                or any(linked(p.root / part) for part in [item, *item.parents])):
            raise ValueError(f"额外资源必须是项目内的普通文件或目录：{item}")


def convert_icon(p, tmp):
    if p.icon:
        from PySide6.QtGui import QImage, QImageReader
        from PySide6.QtCore import Qt
        QImageReader.setAllocationLimit(64)
        image = QImage(str(p.icon))
        if image.isNull() or not image.scaled(256, 256, Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation).save(str(tmp / "icon.ico"), "ICO"):
            raise ValueError("无法读取或转换图标。")


def add_assets(p, tmp, exe):
    from .build import bundle_files, PRIVATE, OMIT
    if p.icon:
        shutil.copyfile(tmp / "icon.ico", exe.parent / "EasyPackApp.ico")
    for rel in p.assets:
        item = p.root / rel
        if item.suffix.lower() in PRIVATE or item.name.lower() in OMIT:
            raise ValueError("请勿包含密钥、日志或依赖目录。")
        for src in bundle_files(item) if item.is_dir() else [item]:
            dest = exe.parent / src.relative_to(p.root)
            if dest.exists() or dest.name.lower() == "uninstall.exe":
                raise ValueError("资源与已有文件冲突：" + src.name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)


def verify(p, tmp, exe, log):
    """Only launch with explicit consent. Never run the distributable installer."""
    log("正在验证暂存程序的启动状态。")
    web = p.target.kind in ("web", "npm")
    args = [str(exe)] + (["--easypack-verify", str(tmp / "probe")] if web else [])
    if getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        proc = subprocess.Popen(args, cwd=exe.parent, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    finally:
        if getattr(sys, "frozen", False):
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
    try:
        code = proc.wait(220 if web else 5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        if web:
            raise RuntimeError("网页启动验证超时。")
        log("进程保持运行 5 秒，已结束测试进程。")
        return
    if web:
        # Chromium keeps a lock briefly after the host window closes.
        import time
        probe = tmp / "probe"
        for _ in range(50):
            if not probe.exists():
                break
            try:
                shutil.rmtree(probe)
            except OSError:
                time.sleep(.2)
    if code:
        raise RuntimeError(f"启动验证失败，退出码 {code}，请检查运行库和服务配置。")
    log("启动检查完成。")
