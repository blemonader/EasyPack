"""Choose project requirements for one entry, without editing the project."""
from dataclasses import replace
from html import escape
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout)


class DependencyDialog(QDialog):
    def __init__(self, parent, proposed, dynamic, count, current=None):
        super().__init__(parent)
        self.setWindowTitle("EasyPack  ·  筛选 Python 依赖")
        self.resize(640, 575)
        self.proposed = proposed
        self.selected = None
        matches = set(proposed.chosen)
        total = len(proposed.entries)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        title = QLabel("选择本次构建的直接依赖")
        title.setObjectName("title")
        heading.addWidget(title)
        heading.addStretch()
        self.counter = QLabel()
        self.counter.setObjectName("tag")
        heading.addWidget(self.counter)
        layout.addLayout(heading)
        detail = QLabel(f"清单共 {total} 项，已追踪 {count} 个源文件，匹配到 {len(matches)} 项。"
                        "保留原版本约束，间接依赖由 pip 解析。")
        detail.setWordWrap(True)
        detail.setObjectName("muted")
        layout.addWidget(detail)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText("搜索包名或版本，筛选不会清除已勾选项")
        layout.addWidget(self.query)
        self.items = QListWidget()
        self.items.setUniformItemSizes(True)
        self.items.setStyleSheet("QListWidget {background:white;border:1px solid #dddfea;border-radius:8px;padding:4px}"
                                 "QListWidget::item {padding:6px} QListWidget::item:selected {background:#eeeaff;color:#4333ae}")
        self.rows = {}
        for i in sorted(range(total), key=lambda index: index not in matches):
            spec = proposed.entries[i]
            item = QListWidgetItem(spec + ("     ·  匹配" if i in matches else ""))
            if i in matches:
                item.setForeground(QColor("#5742bf"))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setToolTip("<qt>" + escape(spec) + "</qt>")
            self.items.addItem(item)
            self.rows[i] = item
        layout.addWidget(self.items, 1)
        hint = QLabel(("存在动态导入或未解析的源码，请核对插件和运行时依赖。" if dynamic else
                       "静态分析可能遗漏插件、驱动或导入名不同的包，请核对。") +
                      "手动选择后暂停自动补充建议包，原清单不变。")
        hint.setWordWrap(True)
        hint.setObjectName("note")
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.apply = QPushButton("应用选择")
        self.apply.setObjectName("purple")
        actions = [("按匹配选择", lambda: self.mark(matches)), ("清空", lambda: self.mark(set()))]
        if total <= 50:
            actions.append(("恢复原清单", self.accept))
        for caption, callback in actions:
            button = QPushButton(caption)
            button.clicked.connect(callback)
            row.addWidget(button)
        row.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.apply.clicked.connect(self.save)
        row.addWidget(self.apply)
        layout.addLayout(row)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.items.itemChanged.connect(self.refresh)
        self.query.textChanged.connect(self.search)
        self.mark(set(current.chosen) if current and current.entries == proposed.entries else matches)

    def search(self, query):
        term = query.strip().casefold()
        for i, item in self.rows.items():
            item.setHidden(term not in self.proposed.entries[i].casefold())

    def mark(self, indices):
        self.items.blockSignals(True)
        for i, item in self.rows.items():
            item.setCheckState(Qt.Checked if i in indices else Qt.Unchecked)
        self.items.blockSignals(False)
        self.refresh()

    def refresh(self):
        self.checked = tuple(sorted(i for i, item in self.rows.items() if item.checkState() == Qt.Checked))
        n = len(self.checked)
        self.counter.setText(f"已选 {n} / 50" if n <= 50 else f"请再减少 {n - 50} 项")
        self.apply.setEnabled(n <= 50)

    def save(self):
        self.selected = replace(self.proposed, chosen=self.checked)
        self.accept()
