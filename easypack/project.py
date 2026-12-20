"""Portable project settings and a bounded, local build journal."""
import hashlib
import json
import tempfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from . import tools
from .scan import linked, Target
from .selection import Selection, choices

CONFIG = "easypack.json"


def write_json(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf8") as f:
        tmp = Path(f.name)
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def fingerprint(entries):
    return hashlib.sha256("\n".join(entries).encode("utf8")).hexdigest()


def relative(root, value):
    if not isinstance(value, str) or len(value) > 500 or not value:
        raise ValueError("配置中的路径无效。")
    path = Path(value)
    if (not path.parts or path.drive or path.root or any(p.startswith(".") or ":" in p for p in path.parts)
            or any(linked(root / part) for part in (path, *path.parents))
            or not (root / path).resolve().is_relative_to(root.resolve())):
        raise ValueError("配置只能使用项目内的普通相对路径。")
    return path


def save_project(p, infer=False):
    cfg = p.root / CONFIG
    if cfg.is_symlink() or (cfg.exists() and linked(cfg)):
        raise ValueError("拒绝写入链接文件。")
    obj = dict(schema=1, name=p.name, version=p.version, kind=p.target.kind,
               entry=p.target.entry.as_posix(), setup=p.setup, shortcut=p.shortcut, console=p.console,
               mode=p.mode, backend=p.backend.as_posix() if p.backend else "", database=p.database,
               assets=[a.as_posix() for a in p.assets], infer=bool(infer))
    if p.inferred:
        obj["additions"] = list(p.inferred)
    for key in ("icon", "seed"):
        file = getattr(p, key)
        if file:
            if not file.is_relative_to(p.root):
                raise ValueError("要保存可移植配置，请将图标和初始数据放在项目目录内。")
            obj[key] = relative(p.root, file.relative_to(p.root).as_posix()).as_posix()
    if p.selection:
        obj["selection"] = dict(digest=fingerprint(p.selection.entries), rows=list(p.selection.chosen))
    if len(obj["assets"]) > 256 or len(json.dumps(obj, ensure_ascii=False, indent=2).encode("utf8")) >= 65536:
        raise ValueError("项目配置过大，请减少资源条目。")
    if cfg.exists():
        existing = read_config(cfg)
        if not {"kind", "entry", "mode", "version"} <= existing.keys():
            raise ValueError("已有同名文件不是 EasyPack 配置，未覆盖。")
    write_json(cfg, obj)


def read_config(path):
    if linked(path) or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("配置必须是小于 64 KiB 的普通文件。")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("无法识别配置版本。")
    return data


def load_project(report):
    root = report.root
    raw = read_config(root / CONFIG)
    if (not all(isinstance(raw.get(k), str) and len(raw[k]) <= 500 for k in
                ("name", "version", "kind", "entry", "mode", "database", "backend"))
            or not all(type(raw.get(k)) is bool for k in ("setup", "shortcut", "console", "infer"))
            or not isinstance(raw.get("assets"), list) or len(raw["assets"]) > 256):
        raise ValueError("配置字段缺失或格式错误。")
    entry = relative(root, raw["entry"])
    target = next((t for t in report.targets if t.entry == entry and t.kind == raw["kind"]), None)
    if target is None:
        kinds = {"py": (".py", ".pyw"), "exe": (".exe",), "cpp": (".cpp", ".cc", ".cxx"),
                 "web": (".html", ".htm")}
        if entry.suffix.lower() not in kinds.get(raw["kind"], ()) or not (root / entry).is_file():
            raise ValueError("原入口不存在或类型不匹配。")
        target = Target(raw["kind"], entry, "配置文件")
    mode = raw["mode"]
    db = raw["database"]
    backend = relative(root, raw["backend"]) if raw["backend"] else None
    if (mode not in ("front", "remote", "node", "fastapi", "flask")
            or (mode != "front" and target.kind not in ("web", "npm"))
            or db not in ("none", "sqlite", "mysql")
            or (db != "none" and (not backend or (db == "mysql" and mode == "node")))
            or bool(backend) != (mode in ("fastapi", "flask", "node"))
            or (backend and not any(s.kind == mode and s.entry == backend for s in report.services))):
        raise ValueError("部署模式、数据库或后端入口与当前项目不符。")
    extras = dict(infer=raw["infer"], database=db, assets=[str(relative(root, x)) for x in raw["assets"]])
    for key in ("seed", "icon"):
        if key in raw:
            extras[key] = str(root / relative(root, raw[key]))
    from .preflight import KNOWN
    additions = raw.get("additions", [])
    if not isinstance(additions, list) or len(additions) > 50 or any(
            not isinstance(x, str) or x not in KNOWN.values() for x in additions):
        raise ValueError("配置中存在未知补充依赖。")
    selection = None
    notice = []
    if "selection" in raw:
        spec = raw["selection"]
        if not isinstance(spec, dict) or not isinstance(spec.get("rows"), list):
            raise ValueError("依赖选择无效。")
        entries = tools.dependencies(tools.requirements(root, root / (backend or entry)))
        rows = spec["rows"]
        if (not entries or len(entries) > 3000 or len(rows) > 50 or any(type(i) is not int for i in rows)
                or rows != sorted(set(rows)) or spec.get("digest") != fingerprint(entries)
                or not choices(SimpleNamespace(backend=backend, target=target, mode=mode, database=db),
                               report, entries, {})):
            raise ValueError("依赖清单已改变或选择无效，请重新选择并保存。")
        selection = Selection(tuple(entries), tuple(rows))
        selection.lines(entries)
    if mode == "remote":
        notice.append("请补填远程地址")
    if db == "mysql":
        notice.append("请核对 MySQL 目录")
    item = dict(root=str(root), additions=additions, target=str(entry), name=raw["name"], version=raw["version"],
                setup=raw["setup"], console=raw["console"], shortcut=raw["shortcut"], extras=extras,
                mode=mode, backend=str(backend or ""))
    return item, target, selection, "，".join(notice)


def journal():
    try:
        path = tools.HOME / "builds.json"
        if path.stat().st_size > 1024**2:
            return []
        rows = json.loads(path.read_text(encoding="utf8"))
        return [r for r in rows if isinstance(r, dict) and all(isinstance(r.get(k), str)
                for k in ("name", "version", "root", "result", "state", "when", "format", "kind"))
                and all(type(r.get(k)) in (int, float) for k in ("seconds", "size"))][:50]
    except (OSError, TypeError, ValueError, RecursionError):
        return []


def record(plan, state, seconds, result=None):
    row = dict(name=plan.name, version=plan.version, root=str(plan.root), kind=plan.target.kind,
               target=str(plan.target.entry), mode=plan.mode, db=plan.database,
               format="EXE" if plan.setup else "ZIP", state=state, seconds=round(seconds, 1),
               when=datetime.now().strftime("%Y-%m-%d %H:%M"), result=str(result or ""),
               size=result.stat().st_size if result and result.is_file() else 0)
    write_json(tools.HOME / "builds.json", [row] + journal()[:49])


def clear_journal():
    (tools.HOME / "builds.json").unlink(missing_ok=True)
