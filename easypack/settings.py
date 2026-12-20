"""Tool cache and mirror settings, separate from any selected project."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout, QHBoxLayout)
from PySide6.QtCore import Qt
from . import tools


class ToolDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("构建工具与下载源")
        self.resize(680, 530)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(14)
        heading = QLabel("缺失的工具会在构建时自动下载")
        heading.setObjectName("title")
        outer.addWidget(heading)
        status = QFormLayout()
        for name, title in (("python", "Python"), ("node", "Node.js + npm"), ("cpp", "C++ / g++")):
            installed = tools.local(name)
            cached = tools.cached(name)
            message = ("本机可用" if installed else "按需获取")
            if cached.exists():
                message = "本机与缓存均可用" if installed else "已缓存"
            text = QLabel(message)
            text.setObjectName("good" if installed or cached.exists() else "muted")
            text.setToolTip(str(installed or cached))
            status.addRow(title, text)
        outer.addLayout(status)
        self.managed = QCheckBox("本次运行优先使用 EasyPack 的独立工具，即使已有本机环境")
        outer.addWidget(self.managed)
        tip = QLabel("优先使用本机工具。切换镜像只更改下载地址，归档版本与校验值固定。"
                     "请使用可信的 HTTPS 地址。默认镜像不可用时可回退官方源。")
        tip.setWordWrap(True)
        tip.setObjectName("info")
        outer.addWidget(tip)
        self.edits = {}
        form = QFormLayout()
        form.setVerticalSpacing(9)
        for name, title in (("python", "Python 3.12.10"), ("node", "Node.js 22.22.0"),
                            ("cpp", "w64devkit 1.23"), ("pip", "PyPI 索引"), ("npm", "npm 仓库")):
            self.edits[name] = QLineEdit()
            form.addRow(title, self.edits[name])
        outer.addLayout(form)
        try:
            self.fill(tools.sources())
        except ValueError:
            self.fill(tools.DEFAULT)
        path = QLabel("缓存位置  " + str(tools.CACHE))
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        path.setObjectName("muted")
        outer.addWidget(path)
        row = QHBoxLayout()
        for text, action in (("恢复默认镜像", lambda: self.fill(tools.DEFAULT)),
                             ("使用官方源", lambda: self.fill(tools.OFFICIAL)),
                             ("取消", self.reject), ("保存", self.save)):
            if text == "取消":
                row.addStretch()
            button = QPushButton(text)
            button.clicked.connect(action)
            if text == "保存":
                button.setObjectName("purple")
            row.addWidget(button)
        outer.addLayout(row)

    def fill(self, values):
        for name, field in self.edits.items():
            field.setText(values[name])
            field.setCursorPosition(0)

    def save(self):
        try:
            tools.save_sources({key: edit.text().strip() for key, edit in self.edits.items()})
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "保存失败", str(exc))
            return
        self.accept()
