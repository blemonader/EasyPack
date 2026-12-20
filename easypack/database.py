"""Stage only an explicitly selected seed and allow-listed server binaries."""
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from .scan import linked


def detect_server():
    base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "MySQL"
    return next((p for p in sorted(base.glob("MySQL Server *"), reverse=True)
                 if (p / "bin/mysqld.exe").is_file()), None)


def validate_database(p):
    if p.database == "none":
        if p.seed:
            raise ValueError("请先选择数据库类型。")
        return
    if p.database not in ("sqlite", "mysql") or p.mode not in ("fastapi", "flask", "node"):
        raise ValueError("数据库部署需要本地全栈模式。")
    if p.database == "mysql":
        if p.mode == "node":
            raise ValueError("Node.js 后端目前支持 SQLite 模板。独立 MySQL 需要 FastAPI 或 Flask。")
        if not p.mysql_dir or not (p.mysql_dir / "bin/mysqld.exe").is_file():
            raise ValueError("请指定带有 bin/mysqld.exe 的 MySQL Server 目录。")
        if not (p.mysql_dir / "LICENSE").is_file() or not (p.mysql_dir / "share/english/errmsg.sys").is_file():
            raise ValueError("MySQL Server 目录缺少 LICENSE 或 share/english/errmsg.sys。")
    if p.seed:
        kinds = (".sql",) if p.database == "mysql" else (".db", ".sqlite", ".sqlite3", ".sql")
        if not p.seed.is_file() or linked(p.seed) or p.seed.suffix.lower() not in kinds:
            raise ValueError("初始化文件无效，可选格式：" + "、".join(kinds))
        if p.seed.suffix.lower() == ".sql" and p.seed.stat().st_size > 8 * 1024**2:
            raise ValueError("初始化脚本最大 8 MB，请精简脚本。")


def sqlite_seed(src, target):
    with closing(sqlite3.connect(target)) as output:
        if src and src.suffix.lower() == ".sql":
            def authorize(action, *args):
                if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA):
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            output.set_authorizer(authorize)
            try:
                output.executescript(src.read_text(encoding="utf-8-sig"))
                output.commit()
            finally:
                output.set_authorizer(None)
        elif src:
            with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                source.backup(output)
        else:
            output.execute("PRAGMA user_version=0")
        if output.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("SQLite 完整性检查失败。")


def prepare_database(p, folder, log):
    if p.database == "none":
        return
    validate_database(p)
    data = folder / "Database"
    data.mkdir()
    if p.database == "sqlite":
        log("初始化 SQLite 模板并检查完整性。")
        sqlite_seed(p.seed, data / "seed.sqlite3")
        return
    log("复制 MySQL 运行文件，不复制任何现有数据、日志或配置。")
    source = p.mysql_dir
    for src in mysql_files(source):
        target = folder / "MySQL" / src.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    if not (folder / "MySQL/bin/mysqld.exe").is_file():
        raise ValueError("MySQL 可执行文件不可用。")
    if p.seed:
        (data / "init.sql").write_text(p.seed.read_text(encoding="utf-8-sig"), encoding="utf8")


def mysql_files(source):
    root = source.resolve()
    for pattern in ("LICENSE", "README", "bin/mysqld.exe", "bin/*.dll", "share/english/*",
                    "share/charsets/*", "share/*.txt"):
        for src in source.glob(pattern):
            if (not src.is_file() or linked(src) or not src.resolve().is_relative_to(root)
                    or "debug" in src.name.lower() or src.name.startswith("mysqlrouter")):
                continue
            yield src


def database_preview(p):
    """Inspect a seed without executing SQL or accessing an existing user database."""
    if p.database == "none":
        return []
    engine = "MySQL" if p.database == "mysql" else "SQLite"
    lines = [f"数据库 · {engine}，" + ("初始文件 " + p.seed.name if p.seed else "空库")]
    if p.seed:
        size = p.seed.stat().st_size
        if p.seed.suffix.lower() == ".sql":
            try:
                script = p.seed.read_text(encoding="utf-8-sig")
            except UnicodeError as exc:
                raise ValueError("请将初始化 SQL 另存为 UTF-8。") from exc
            if not script.strip() or "\x00" in script:
                raise ValueError("初始化 SQL 为空或含无效字符。")
            lines.append(f"SQL 脚本 {size / 1024:.1f} KiB，预检不会执行脚本。")
        else:
            if size == 0:
                raise ValueError("SQLite 模板为空。需要空库时请清除初始文件。")
            try:
                uri = p.seed.resolve().as_uri() + "?mode=ro&immutable=1"
                with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    tables = db.execute("SELECT count(*) FROM sqlite_master WHERE type='table' "
                                        "AND name NOT GLOB 'sqlite_*'").fetchone()[0]
            except sqlite3.Error as exc:
                raise ValueError("无法读取 SQLite 模板，请检查文件格式或导出未加密的副本。") from exc
            lines.append(f"SQLite 主文件 {size / 1024:.1f} KiB，包含 {tables} 张用户表。")
            if Path(str(p.seed) + "-wal").exists():
                lines.append("发现 WAL，主文件统计可能滞后。请关闭写入程序后再构建。")
        lines.append("请确认种子数据已脱敏，可随程序分发。")
    if p.database == "mysql":
        files = list(mysql_files(p.mysql_dir))
        if not all(p.mysql_dir / name in files for name in ("LICENSE", "bin/mysqld.exe", "share/english/errmsg.sys")):
            raise ValueError("MySQL 必需的运行文件不可用，请检查目录与链接。")
        size = sum(f.stat().st_size for f in files)
        lines.append(f"MySQL 运行文件 {len(files)} 个，压缩前约 {size / 1024**2:.1f} MiB。请核对分发许可。")
    relative = Path("EasyPackApps") / p.name / ("MySQL/data" if p.database == "mysql" else "app.sqlite3")
    lines.append("首次启动时初始化，保留已有数据。位置为 %LOCALAPPDATA%/" + relative.as_posix())
    local = os.environ.get("LOCALAPPDATA")
    if local and (Path(local) / relative).exists():
        lines.append("本机已有同名数据库。若这是另一个项目，请更换应用名称。")
    return lines
