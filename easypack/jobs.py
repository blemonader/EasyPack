"""One disposable Windows job per scan/build, including every child process."""
import ctypes
from ctypes import wintypes as wt
from contextlib import nullcontext
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time

from .build import build
from .scan import scan
from .preflight import Check, inspect_plan


class Cancelled(Exception):
    pass


class ProcessGroup:
    def __init__(self):
        api = self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateJobObjectW.argtypes = [wt.LPVOID, wt.LPCWSTR]
        api.CreateJobObjectW.restype = wt.HANDLE
        api.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        api.TerminateJobObject.argtypes = [wt.HANDLE, wt.UINT]
        api.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, wt.LPVOID, wt.DWORD]
        api.CloseHandle.argtypes = [wt.HANDLE]
        self.handle = api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on Windows x64. The limit
        # flags follow two LARGE_INTEGER time fields. Kill on last close.
        extended = ctypes.create_string_buffer(144)
        wt.DWORD.from_buffer(extended, 16).value = 0x2000
        if not api.SetInformationJobObject(self.handle, 9, extended, len(extended)):
            error = ctypes.WinError(ctypes.get_last_error())
            api.CloseHandle(self.handle)
            raise error

    def attach(self, child):
        if not self.api.AssignProcessToJobObject(self.handle, child.sentinel):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        self.api.TerminateJobObject(self.handle, 1)
        self.api.CloseHandle(self.handle)


def _worker(pipe):
    # The parent withholds the request until this process is in its Job Object.
    with pipe:
        try:
            work, scratch = pipe.recv()
            if isinstance(work, Path):
                result = scan(work)
                from .project import CONFIG, load_project
                if (result.root / CONFIG).is_file():
                    try:
                        result.config = load_project(result)
                    except (OSError, ValueError, TypeError, RecursionError) as exc:
                        result.notes.insert(0, f"配置未加载：{str(exc)[:120]}")
            elif isinstance(work, Check):
                result = inspect_plan(work)
            else:
                result = build(work, lambda line: pipe.send(("log", line)), scratch=scratch)
            pipe.send(("result", result))
        except Exception as exc:
            pipe.send(("error", str(exc) or type(exc).__name__))


def supervised(work, log, stop: Event, disk=None):
    if stop.is_set():
        raise Cancelled()
    space = nullcontext()
    if not isinstance(work, (Path, Check)):
        work.validate()
        out = work.output.resolve()
        out.mkdir(parents=True, exist_ok=True)
        space = TemporaryDirectory(prefix=".easypack-", dir=out, ignore_cleanup_errors=True)
    with space as scratch:
        context = get_context("spawn")
        parent, pipe = context.Pipe()
        child = context.Process(target=_worker, args=(pipe,))
        group = ProcessGroup()
        try:
            child.start()
            pipe.close()
            group.attach(child)
            parent.send((work, scratch))
            pending, last = [], time.monotonic()
            measured = 0
            while not stop.is_set():
                if disk and scratch and time.monotonic() - measured > 2:
                    import shutil
                    measured = time.monotonic()
                    try:
                        disk(shutil.disk_usage(scratch).free / 1024**3)
                    except OSError:
                        pass
                if not parent.poll(.06):
                    if pending and time.monotonic() - last >= .1:
                        log("\n".join(pending))
                        pending.clear()
                        last = time.monotonic()
                    if not child.is_alive() and not parent.poll():
                        raise RuntimeError("构建进程意外退出。")
                    continue
                try:
                    kind, value = parent.recv()
                except EOFError:
                    raise RuntimeError("后台任务意外退出，请查看最后一条构建日志。") from None
                if kind == "log":
                    pending.append(value)
                    if len(pending) < 100 and time.monotonic() - last < .1:
                        continue
                if pending:
                    log("\n".join(pending))
                    pending.clear()
                    last = time.monotonic()
                if kind == "error":
                    raise RuntimeError(value)
                if kind == "result":
                    return value
            raise Cancelled()
        finally:
            group.close()
            parent.close()
            pipe.close()
            if child.pid is not None:
                child.join(1)
                if child.is_alive():
                    child.kill()
                    child.join(1)
                if not child.is_alive():
                    child.close()
