"""Runtime for a private MySQL instance. Never use a system service or data dir."""
from pathlib import Path
import atexit
import ctypes
import msvcrt
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import pymysql
from pymysql.constants import CLIENT


class PrivateServer:
    def __init__(self, install, state):
        self.install = Path(install)
        self.base = self.install / "MySQL"
        self.server = self.base / "bin/mysqld.exe"
        self.state = Path(state) / "MySQL"
        self.state.mkdir(exist_ok=True)
        self.data = self.state / "data"
        self.process = self.admin = None
        self.lock = open(self.state / "instance.lock", "a+b")
        try:
            msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.lock.close()
            raise RuntimeError("数据库已在使用，请先退出另一个窗口。")
        self.mutex = threading.Lock()
        self.job = None
        atexit.register(self.stop)

    def spawn(self, *args):
        flags = [str(self.server), "--no-defaults", "--basedir=" + str(self.base),
                 "--datadir=" + str(self.data), "--log-error=" + str(self.state / "mysql.log"),
                 "--secure-file-priv=NULL", "--skip-log-bin", "--local-infile=0",
                 "--mysqlx=OFF", "--innodb-buffer-pool-size=32M", "--innodb-redo-log-capacity=16M"]
        frozen = getattr(sys, "frozen", False)
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            proc = subprocess.Popen(flags + list(args), cwd=self.base, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            # Do not leave a private database running if its parent is killed.
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateJobObjectW.restype = ctypes.c_void_p
            if self.job is None:
                self.job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
            limits = ctypes.create_string_buffer(144)
            ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000
            if not (self.job.value and kernel.SetInformationJobObject(self.job, 9, limits, 144)
                    and kernel.AssignProcessToJobObject(self.job, ctypes.c_void_p(int(proc._handle)))):
                err = ctypes.WinError(ctypes.get_last_error())
                proc.kill()
                proc.wait()
                raise err
            return proc
        finally:
            if frozen:
                ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)

    def start(self):
        try:
            self._start()
        except BaseException:
            self.stop()
            raise

    def _start(self):
        owner = self.state / "owner.txt"
        if not self.data.exists():
            if owner.exists():
                raise RuntimeError("数据目录丢失，请先检查备份。")
            self.process = self.spawn("--initialize")
            if self.process.wait(timeout=120):
                raise RuntimeError("MySQL 初始化失败，请检查 " + str(self.state / "mysql.log"))
            self.process = None
            owner.write_text("EasyPack private database v1", encoding="ascii")
        if self.data.is_symlink() or self.data.resolve() != self.data.absolute() or not owner.is_file() or (
                owner.read_text(encoding="ascii") != "EasyPack private database v1"):
            raise RuntimeError("拒绝使用非本应用创建的 MySQL 数据目录。")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        password = secrets.token_hex(24)
        control = secrets.token_hex(24)
        options = dict(host="127.0.0.1", port=port, connect_timeout=2, read_timeout=10,
                       autocommit=True, charset="utf8mb4", local_infile=False)
        with tempfile.TemporaryDirectory(dir=self.state) as temp:
            init = Path(temp) / "first.sql"
            commands = ["CREATE DATABASE IF NOT EXISTS easypack CHARACTER SET utf8mb4;"]
            for user, key, grant in (("ep_user", password, "ALL PRIVILEGES ON easypack.*"),
                                     ("ep_stop", control, "SHUTDOWN ON *.*")):
                account = f"'{user}'@'127.0.0.1'"
                commands.extend([f"CREATE USER IF NOT EXISTS {account} IDENTIFIED BY '{key}';",
                                 f"ALTER USER {account} IDENTIFIED BY '{key}';",
                                 f"GRANT {grant} TO {account};"])
            init.write_text("\n".join(commands) + "\n", encoding="ascii")
            self.process = self.spawn("--bind-address=127.0.0.1", "--skip-name-resolve",
                                      f"--port={port}", "--init-file=" + str(init))
            deadline = time.monotonic() + 60
            while self.process.poll() is None and time.monotonic() < deadline:
                try:
                    self.admin = pymysql.connect(user="ep_stop", password=control, **options)
                    break
                except pymysql.MySQLError:
                    time.sleep(.25)
            if not self.admin:
                raise RuntimeError("无法启动应用专用 MySQL，请检查 " + str(self.state / "mysql.log"))
        marker = self.state / "initialized"
        pending = self.state / "seed-pending"
        if pending.exists():
            raise RuntimeError("上次 SQL 初始化未完成。请备份并检查数据库，避免重复导入。")
        with pymysql.connect(user="ep_user", password=password, database="easypack",
                             client_flag=CLIENT.MULTI_STATEMENTS, **options) as db:
            with db.cursor() as c:
                c.execute("SELECT 1")
                seed = self.install / "Database/init.sql"
                if not marker.exists():
                    if seed.exists():
                        pending.touch()
                        c.execute(seed.read_text(encoding="utf-8-sig"))
                        while c.nextset():
                            pass
                        pending.unlink()
                    marker.touch()
        os.environ.update(DB_HOST="127.0.0.1", DB_PORT=str(port), DB_USER="ep_user",
                          DB_PASSWORD=password, DB_NAME="easypack",
                          DATABASE_URL=f"mysql+pymysql://ep_user:{password}@127.0.0.1:{port}/easypack?charset=utf8mb4")

    def stop(self):
        with self.mutex:
            if self.lock.closed:
                return
            if self.process and self.process.poll() is None:
                if self.admin:
                    try:
                        with self.admin.cursor() as c:
                            c.execute("SHUTDOWN")
                    except pymysql.MySQLError:
                        pass
                try:
                    self.process.wait(timeout=10 if self.admin else 1)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(3)
            if self.admin:
                self.admin.close()
            if self.job:
                ctypes.windll.kernel32.CloseHandle(self.job)
            self.lock.close()
            atexit.unregister(self.stop)
