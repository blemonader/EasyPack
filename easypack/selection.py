"""Explore reachable project modules and prepare immutable, opt-in pip selections."""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name


def module_info(text):
    refs = []
    dynamic = False
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            refs.extend((0, a.name) for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                refs.append((node.level, module))
            for alias in node.names:
                if alias.name != "*":
                    refs.append((node.level, ".".join(filter(None, (module, alias.name)))))
        elif isinstance(node, ast.Call):
            if (getattr(node.func, "id", "") in ("__import__", "import_module")
                    or getattr(node.func, "attr", "") == "import_module"):
                dynamic = True
                if node.args and isinstance(node.args[0], ast.Constant):
                    name = node.args[0].value
                    if isinstance(name, str) and all(p.isidentifier() for p in name.split(".")):
                        refs.append((0, name))
    return refs, dynamic


def reachable(entry, report):
    """Resolve package initializers and relative imports without importing user code."""
    root = entry.parent
    while root.parts and root / "__init__.py" in report.refs:
        root = root.parent
    pending = [entry]
    visited, external = set(), set()
    dynamic = False
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        if path not in report.refs:
            dynamic = True
            continue
        refs, indirect = report.refs[path]
        dynamic |= indirect
        for level, dotted in refs:
            if level > len(path.parents):
                dynamic = True
                continue
            parts = dotted.split(".")
            bases = (path.parents[level-1],) if level else (root, entry.parent)
            found = False
            for base in bases:
                cursor = base
                for part in parts:
                    cursor = cursor / part
                    init = cursor / "__init__.py"
                    file = cursor.with_suffix(".py")
                    if init in report.refs:
                        pending.append(init)
                        found = True
                    elif file in report.refs:
                        pending.append(file)
                        found = True
                        break
                if found:
                    break
            if not found and not level and parts[0] not in sys.stdlib_module_names:
                external.add(parts[0])
    return sorted(external), dynamic, len(visited)


@dataclass(frozen=True)
class Selection:
    entries: tuple[str, ...]
    chosen: tuple[int, ...]

    def lines(self, declared):
        if tuple(declared) != self.entries:
            raise ValueError("依赖清单已更改，请重新选择依赖。")
        if len(self.chosen) > 50 or any(i < 0 or i >= len(declared) for i in self.chosen):
            raise ValueError("最多选择 50 项直接依赖。")
        return [declared[i] for i in self.chosen]


def choices(plan, report, declared, known):
    refs, dynamic, count = reachable(plan.backend or plan.target.entry, report)
    expected = {canonicalize_name(known.get(n, n)) for n in refs}
    if plan.mode == "fastapi":
        expected.update(("fastapi", "uvicorn"))
    if plan.mode == "flask":
        expected.update(("flask", "waitress"))
    if plan.database == "mysql":
        expected.add("pymysql")
    matches = []
    for i, line in enumerate(declared):
        try:
            req = Requirement(re.split(r"\s+#", line, 1)[0].strip())
        except InvalidRequirement:
            return None
        if req.url:
            return None
        if canonicalize_name(req.name) in expected:
            matches.append(i)
    return Selection(tuple(declared), tuple(matches)), dynamic, count
