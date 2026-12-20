"""Project-scoped build options and local recent project history."""
import json
import tempfile
from pathlib import Path
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QVBoxLayout)
from PySide6.QtCore import Qt
from .art import icon
from .database import detect_server
from . import tools


def history():
    try:
        rows = json.loads((tools.HOME / "recent.json").read_text(encoding="utf8"))
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("root"), str)]
    except (TypeError, ValueError, OSError):
        return []


def remember(p, infer):
    current = dict(root=str(p.root), name=p.name, version=p.version, target=str(p.target.entry),
                   mode=p.mode, backend=str(p.backend or ""), remote=p.remote if p.mode == "remote" else "",
                   setup=p.setup, output=str(p.output), console=p.console, shortcut=p.shortcut,
                   extras=dict(database=p.database, seed=str(p.seed or ""), mysql_dir=str(p.mysql_dir or ""),
                               icon=str(p.icon or ""), assets=list(map(str, p.assets)), infer=infer))
    rows = [current] + [r for r in history() if r["root"] != current["root"]][:9]
    tools.HOME.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(mode="w", delete=False, dir=tools.HOME, encoding="utf8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    Path(f.name).replace(tools.HOME / "recent.json")


class Options(QDialog):
    def __init__(self, parent, root, local, values):
        super().__init__(parent)
        self.setWindowTitle("数据库、资源与验证")
        self.resize(650, 570)
        self.root = root
        self.local = local
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(11)
        title = QLabel("数据库部署")
        title.setObjectName("title")
        layout.addWidget(title)
        form = QFormLayout()
        layout.addLayout(form)
        self.db = QComboBox()
        for title, key in [("应用自行管理", "none"), ("SQLite · 首次启动复制模板", "sqlite"),
                           ("MySQL · 随应用分发独立服务", "mysql")]:
            if key == "mysql" and local == "node":
                continue
            self.db.addItem(title, key)
        arrow = QLabel(self.db)
        arrow.setPixmap(icon("down", "#787d97").pixmap(16, 16))
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay = QHBoxLayout(self.db)
        overlay.setContentsMargins(0, 0, 8, 0)
        overlay.addStretch()
        overlay.addWidget(arrow)
        self.db.setEnabled(bool(local))
        form.addRow("数据库类型", self.db)

        def choose_row(text, field, fn):
            line = QHBoxLayout()
            line.addWidget(field, 1)
            field.setClearButtonEnabled(True)
            btn = QPushButton("浏览")
            btn.clicked.connect(fn)
            line.addWidget(btn)
            form.addRow(text, line)

        self.seed = QLineEdit(values.get("seed", ""))
        self.seed.setPlaceholderText("不选则初始化为空库")
        self.base = QLineEdit(values.get("mysql_dir") or str(detect_server() or ""))
        self.icon_path = QLineEdit(values.get("icon", ""))
        self.icon_path.setPlaceholderText("可选 PNG 或 ICO")
        choose_row("初始数据", self.seed, self.pick_seed)
        choose_row("MySQL 目录", self.base, self.pick_server)
        self.hint = QLabel()
        self.hint.setObjectName("info")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        def sync():
            mode = self.db.currentData()
            form.setRowVisible(1, bool(local) and mode != "none")
            form.setRowVisible(2, bool(local) and mode == "mysql")
            if local == "node":
                self.hint.setText("Node.js 支持 SQLite 模板。后端通过 process.env.EASYPACK_DB_PATH 读取数据库路径。"
                                  "首次启动才复制模板，升级保留数据。请确保模板已脱敏。" if mode == "sqlite" else
                                  "使用应用原有的数据逻辑。Node.js 可选 SQLite 模板，独立 MySQL 仅适用于 Python 后端。")
                return
            self.hint.setText({
                "none": "使用应用原有的数据逻辑，不附带数据库文件。",
                "sqlite": "支持现有 SQLite 文件或 UTF-8 SQL。首次启动才写入，升级保留数据。分发前请确认数据已脱敏。",
                "mysql": "将复制本机 MySQL Server 运行文件和许可。不会读取系统数据库。可选 UTF-8 建表与初始数据 SQL。分发前请核对 MySQL 许可。"
            }[mode] if local else "请先选择本地全栈和后端。Node.js 支持 SQLite，FastAPI 和 Flask 还支持独立 MySQL。")

        self.db.setCurrentIndex(max(0, self.db.findData(values.get("database"))) if local else 0)
        self.db.currentIndexChanged.connect(lambda *_: (self.seed.clear(), sync()))
        sync()
        icons = QFormLayout()
        layout.addLayout(icons)
        line = QHBoxLayout()
        line.addWidget(self.icon_path, 1)
        self.icon_path.setClearButtonEnabled(True)
        btn = QPushButton("浏览")
        btn.clicked.connect(self.pick_icon)
        line.addWidget(btn)
        icons.addRow("应用图标", line)
        layout.addWidget(QLabel("额外资源 · 保留项目相对路径，复制到主程序目录"))
        self.assets = QListWidget()
        self.assets.addItems(values.get("assets", []))
        layout.addWidget(self.assets, 1)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for text, fn in (("添加文件", self.files), ("添加目录", self.directory), ("移除选中", self.remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            buttons.addWidget(b)
        self.infer = QCheckBox("自动补充预检建议的已知 Python 包（打包前可核对）")
        self.infer.setChecked(values.get("infer", False))
        self.verify = QCheckBox("运行暂存程序做启动检查（仅用于可信项目）")
        self.verify.setChecked(values.get("verify", False))
        layout.addWidget(self.infer)
        layout.addWidget(self.verify)
        end = QHBoxLayout()
        end.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        end.addWidget(cancel)
        save = QPushButton("应用设置")
        save.setObjectName("purple")
        save.clicked.connect(self.accept)
        end.addWidget(save)
        layout.addLayout(end)

    def pick_seed(self):
        file, _ = QFileDialog.getOpenFileName(self, "初始数据", str(self.root),
            "SQL (*.sql)" if self.db.currentData() == "mysql" else "初始数据 (*.sql *.sqlite *.sqlite3 *.db)")
        if file:
            self.seed.setText(file)

    def pick_icon(self):
        file, _ = QFileDialog.getOpenFileName(self, "图标", str(self.root), "图标 (*.png *.ico)")
        if file:
            self.icon_path.setText(file)

    def pick_server(self):
        folder = QFileDialog.getExistingDirectory(self, "MySQL Server 根目录", self.base.text())
        if folder:
            self.base.setText(folder)

    def files(self):
        for file in QFileDialog.getOpenFileNames(self, "选择资源", str(self.root))[0]:
            self.add(file)

    def directory(self):
        folder = QFileDialog.getExistingDirectory(self, "选择资源文件夹", str(self.root))
        if folder:
            self.add(folder)

    def add(self, file):
        item = Path(file)
        if item == self.root or not item.is_relative_to(self.root):
            QMessageBox.warning(self, "资源位置", "请在项目目录内选择文件或子文件夹。")
            return
        rel = str(item.relative_to(self.root))
        if rel not in self.paths():
            self.assets.addItem(rel)

    def paths(self):
        return [self.assets.item(i).text() for i in range(self.assets.count())]

    def remove(self):
        if self.assets.currentRow() >= 0:
            self.assets.takeItem(self.assets.currentRow())

    def values(self):
        return dict(database=self.db.currentData(), seed=self.seed.text().strip(),
                    mysql_dir=self.base.text().strip(), icon=self.icon_path.text().strip(),
                    assets=self.paths(), infer=self.infer.isChecked(), verify=self.verify.isChecked())
