"""Static suggestions only. Import names are never used as arbitrary pip commands."""
import ast
import re
import shutil
from .database import database_preview
from .selection import reachable, choices
from dataclasses import dataclass
from pathlib import Path
from .tools import dependencies, requirements
from .diagnostics import environment, python_metadata, source_warnings

KNOWN = {
    "PIL":"Pillow", "sklearn":"scikit-learn", "cv2":"opencv-python",
    "yaml":"PyYAML", "bs4":"beautifulsoup4", "dotenv":"python-dotenv",
    "pymysql":"PyMySQL", "sqlalchemy":"SQLAlchemy", "requests":"requests",
    "numpy":"numpy", "pandas":"pandas", "matplotlib":"matplotlib", "scipy":"scipy",
    "openpyxl":"openpyxl", "pydantic":"pydantic", "httpx":"httpx",
    "PySide6":"PySide6", "PyQt5":"PyQt5", "PyQt6":"PyQt6",
    "pydantic_settings":"pydantic-settings", "aiohttp":"aiohttp",
    "docx":"python-docx", "pptx":"python-pptx", "fitz":"PyMuPDF", "jwt":"PyJWT",
    "dateutil":"python-dateutil", "psutil":"psutil", "rich":"rich", "jinja2":"Jinja2",
    "lxml":"lxml", "selenium":"selenium", "cryptography":"cryptography", "packaging":"packaging",
    "serial":"pyserial", "flask_sqlalchemy":"Flask-SQLAlchemy",
    "fastapi":"fastapi", "flask":"Flask", "uvicorn":"uvicorn",
}


def inspect_dependencies(plan, report):
    src = plan.backend or plan.target.entry
    refs, dynamic, count = reachable(src, report)
    manifest = requirements(plan.root, plan.root / src)
    declared = dependencies(manifest)
    if plan.selection:
        declared = plan.selection.lines(declared)
    if len(declared) > 50:
        raise ValueError(f"有 {len(declared)} 项直接依赖，请提供精简的 requirements-build.txt。")
    exact = {}
    names = set()
    for line in declared:
        name = re.match(r"\s*([\w.-]+)(?:\[[^]]+\])?", line)
        if not name:
            continue
        key = name[1].lower().replace("_", "-")
        names.add(key)
        pin = re.fullmatch(r"\s*==\s*([\w.+-]+)\s*", line[name.end():])
        if pin and exact.setdefault(key, pin[1]) != pin[1]:
            raise ValueError("依赖清单中存在冲突版本：" + key)
    known = {KNOWN[s] for s in refs if s in KNOWN}
    known.difference_update({"Flask", "fastapi", "uvicorn"} if plan.backend else set())
    if plan.database == "mysql":
        known.discard("PyMySQL")
    suggestions = sorted(x for x in known if x.lower().replace("_", "-") not in names)
    lines = [f"追踪 {count} 个源文件，第三方导入候选 {len(refs)} 项，清单声明 {len(declared)} 项。"]
    if suggestions:
        lines.append("建议核对或补充：" + "、".join(suggestions))
    unknown = [s for s in refs if s not in KNOWN]
    if unknown:
        lines.append("需手工确认包名：" + "、".join(unknown[:15]))
    if dynamic:
        lines.append("发现动态导入，静态分析可能遗漏运行时依赖。")
    lines += python_metadata(plan, src, refs, names, KNOWN)
    lines += source_warnings(plan.root / src)
    return lines, tuple(suggestions)


def preflight(p, report):
    p.validate()
    dest = p.output.resolve()
    while not dest.exists():
        if dest.parent == dest:
            raise ValueError("输出盘或网络位置不可用，请更换输出目录。")
        dest = dest.parent
    if not dest.is_dir():
        raise ValueError("输出位置不是文件夹。")
    free = shutil.disk_usage(dest).free
    lines = [f"输出盘可用 {free/1024**3:.1f} GB"]
    if free < 100 * 1024**2:
        raise ValueError("输出盘可用空间不足 100 MB。")
    tools = []
    suggested = ()
    if p.target.kind == "py" or p.mode in ("fastapi", "flask"):
        entry = p.root / (p.backend or p.target.entry)
        try:
            if entry.stat().st_size > 4 * 1024**2:
                raise ValueError("入口文件超过 4 MB，请选择更小的启动脚本。")
            ast.parse(entry.read_bytes())
        except SyntaxError as exc:
            raise ValueError(f"Python 入口第 {exc.lineno} 行无法解析：{exc.msg}") from exc
        details, suggested = inspect_dependencies(p, report)
        lines += details
        tools.append("python")
    if p.target.kind == "npm" or p.mode == "node":
        tools.append("node")
    if p.target.kind in ("cpp", "cmake"):
        tools.append("cpp")
    lines += environment(p, tools)
    lines += database_preview(p)
    if p.assets or p.icon:
        lines.append(f"额外资源 {len(p.assets)} 项" + ("，使用自定义图标" if p.icon else ""))
    return "\n".join(lines), suggested


def diagnose(message, log):
    from .diagnostics import missing_package
    missing = missing_package(log + "\n" + message)
    if missing:
        return f"缺少 {missing}。可点击「补充 {missing}」并重新预检，或将它写入 requirements-build.txt。"
    text = (log[-8000:] + "\n" + message).lower()
    for pattern, hint in (
        ("too many packages", "间接依赖超过 120 项，请筛选 Python 依赖并排查大型框架。"),
        ("no module named", "在入口旁的 requirements-build.txt 中声明缺少的发行包，检查导入名与包名是否相同。"),
        ("resolutionimpossible", "不同依赖的版本范围冲突，请检查重复的版本限制。"),
        ("no matching distribution", "请检查包版本是否支持当前 Python 版本和 Windows x64。"),
        ("econnreset", "连接中断，可在工具链中更换镜像后重试。"),
        ("timed out", "网络或服务超时。检查镜像可达性及后端启动日志。"),
        ("permission", "检查输出文件是否正被占用，或换用当前用户可写目录。"),
        ("winerror 5", "检查程序是否仍在运行、目录是否有写入权限。"),
        ("cannot find module", "检查 package.json 和 npm 依赖是否齐全。"),
        ("no space left", "磁盘空间不足。请检查输出目录和临时文件夹。"),
        ("failed to execute script", "程序启动异常，请检查动态依赖、资源路径与后端配置。"),
    ):
        if pattern in text:
            return hint
    return ""


@dataclass(frozen=True)
class Check:
    plan: object
    preview: bool = False
    edit: bool = False
    persist: bool = False
    infer: bool = False


def inspect_plan(check):
    from .scan import scan
    plan = check.plan
    plan.validate()
    if check.persist:
        from .project import save_project
        if plan.selection:
            manifest = requirements(plan.root, plan.root / (plan.backend or plan.target.entry))
            plan.selection.lines(dependencies(manifest))
        save_project(plan, check.infer)
        return None
    report = None
    if plan.target.kind == "py" or plan.mode in ("fastapi", "flask"):
        report = scan(plan.root)
        src = plan.backend or plan.target.entry
        declared = dependencies(requirements(plan.root, plan.root / src))
        if check.edit or (len(declared) > 50 and plan.selection is None):
            if not declared:
                text, suggested = preflight(plan, report)
                return "没有可筛选的依赖清单。可在入口旁添加 requirements-build.txt。\n" + text, suggested
            if len(declared) > 3000:
                raise ValueError("依赖清单超过 3000 行，请另备 requirements-build.txt。")
            found = choices(plan, report, declared, KNOWN)
            if not found:
                raise ValueError("清单含嵌套引用、网址或特殊 pip 参数，不能自动裁剪。请另备 requirements-build.txt。")
            return found
    return preflight(plan, report)
