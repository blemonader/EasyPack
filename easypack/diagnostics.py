"""Non-executing diagnostics and conservative repair suggestions."""
import ast
import re
import shutil
import statistics
import tomllib
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from .project import journal
from .scan import linked
from .tools import cached, local


def missing_package(log):
    from .preflight import KNOWN
    matches = re.findall(r"No module named ['\"]?([A-Za-z_][\w]*)", log[-12000:], re.I)
    return KNOWN.get(matches[-1]) if matches else None


def python_metadata(plan, src, refs, names, known):
    """Read PEP 621 metadata as hints only. Never install an arbitrary project."""
    lines = []
    for folder in [src.parent, *src.parent.parents]:
        path = plan.root / folder / "pyproject.toml"
        if not path.is_file() or linked(path):
            continue
        if path.stat().st_size > 256 * 1024:
            lines.append("pyproject.toml 超过 256 KiB，已跳过。")
            break
        try:
            project = tomllib.loads(path.read_text(encoding="utf-8-sig")).get("project", {})
            requires = project.get("requires-python")
            if isinstance(requires, str):
                lines.append("项目要求 Python " + requires[:60] + "，请核对解释器版本。")
            deps = project.get("dependencies", [])
            if isinstance(deps, list) and deps:
                keys = {canonicalize_name(Requirement(dep).name) for dep in deps if isinstance(dep, str)}
                active = {canonicalize_name(known.get(n, n)) for n in refs}
                omitted = sorted((keys & active) - names)
                lines.append(f"pyproject.toml 声明 {len(keys)} 项，构建使用 requirements 清单。")
                if omitted:
                    lines.append("清单未覆盖的项目依赖：" + "、".join(omitted[:12]))
        except (AttributeError, InvalidRequirement, ValueError, RecursionError):
            lines.append("无法完整解析 pyproject.toml，请检查依赖声明。")
        break
    return lines


def source_warnings(entry):
    """Flag potential portability issues, never display literal strings."""
    if entry.stat().st_size > 4 * 1024**2:
        return []
    try:
        tree = ast.parse(entry.read_bytes())
    except (ValueError, SyntaxError):
        return []
    warnings = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        value = node.value
        if re.match(r"(?i)^(?:sqlite://+/)?(?:[a-z]:[/\\]|\\\\|/home/|/users/)", value):
            warnings.add(f"第 {node.lineno} 行可能写死本机路径，请改用相对路径或数据目录。")
        if re.match(r"(?i)^(?:mysql|postgres(?:ql)?)(?:\+\w+)?://", value):
            warnings.add(f"第 {node.lineno} 行可能写死数据库连接，请改用环境变量。")
        if len(warnings) >= 3:
            break
    return sorted(warnings)


def tool_report(name, managed):
    path = None if managed else local(name)
    label = {"node": "Node.js + npm", "python": "Python", "cpp": "MinGW g++"}[name]
    if path:
        return f"{label} · 本机 {path}"
    if cached(name).is_file():
        return f"{label} · 复用本地缓存"
    return f"{label} · 构建时按需下载并校验"


def estimates(p):
    recent = [r for r in journal() if r["state"] == "成功" and r["root"] == str(p.root)
              and r["kind"] == p.target.kind and r["format"] == ("EXE" if p.setup else "ZIP")
              and r.get("mode") == p.mode and r.get("db") == p.database
              and r.get("target") == str(p.target.entry)][:5]
    if recent:
        size = statistics.median(r["size"] for r in recent) / 1048576
        seconds = statistics.median(r["seconds"] for r in recent)
        return f"预计 {size:.1f} MiB · {seconds:.0f} 秒（参考最近 {len(recent)} 次相同入口和部署方式的中位数）"
    return "暂无相同构建记录，完成首次打包后可估算体积和耗时。"


def environment(p, tools):
    lines = [tool_report(name, p.managed) for name in tools]
    if p.target.kind == "cmake":
        lines.append("CMake · " + ("已找到" if shutil.which("cmake.exe") else "将通过 Python 下载"))
    if p.target.kind == "npm":
        folder = (p.root / p.target.entry).parent
        operation = ("复用 node_modules" if (folder / "node_modules").is_dir() else
                     "npm ci" if (folder / "package-lock.json").exists() else "npm install")
        lines.append(operation + " → npm run build → dist/index.html")
    if p.target.kind in ("web", "npm"):
        lines.append("目标电脑需具备 Microsoft Edge WebView2 运行时。")
    return [*lines, estimates(p)]
