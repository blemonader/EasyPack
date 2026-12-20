"""Desktop review and history panels. All project-provided strings are plain text."""
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget)
from .project import journal, clear_journal


def text(value, style="caption"):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setText(value)
    label.setObjectName(style)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return label


def action(title, callback, primary=False):
    button = QPushButton(title)
    button.setAutoDefault(False)
    if primary:
        button.setObjectName("purple")
    button.clicked.connect(callback)
    return button


class ReviewDialog(QDialog):
    def __init__(self, parent, plan, inspection, fixes):
        super().__init__(parent)
        self.setWindowTitle("EasyPack  ·  构建预检")
        self.resize(660, 530)
        self.inspection = inspection
        self.choice = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(text("构建预检    /    " + plan.name, "headline"))
        layout.addWidget(text(f"{plan.target.entry}    ·    {plan.version}    ·    " +
                              ("安装包 EXE" if plan.setup else "便携 ZIP"), "muted"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 12, 2)
        rows.setSpacing(7)
        for line in inspection.splitlines():
            if not line.strip():
                continue
            warn = any(k in line for k in ("核对", "可能", "遗漏", "未覆盖", "已有同名", "硬编码", "未发现"))
            info = any(k in line for k in ("预计", "暂无", "按需下载", "请确认", "没有可筛选"))
            rows.addWidget(text(("!   " if warn else "") + line, "note" if warn else "info" if info else "checkRow"))
        rows.addStretch()
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        footer = QHBoxLayout()
        footer.addWidget(action("返回修改", self.reject))
        footer.addStretch()
        if fixes:
            footer.addWidget(action(f"补充 {len(fixes)} 项并复检", lambda: self.choose("fix")))
        footer.addWidget(action("继续打包", lambda: self.choose("build"), True))
        layout.addLayout(footer)

    def choose(self, choice):
        self.choice = choice
        self.accept()


class HistoryDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("EasyPack  ·  构建历史")
        self.resize(870, 530)
        self.project = None
        self.records = journal()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        layout.addWidget(text("构建历史", "headline"))
        layout.addWidget(text("本机最近 50 次构建，重新载入项目后仍需确认配置。", "muted"))
        search = QLineEdit()
        search.setPlaceholderText("搜索应用、版本、状态或路径")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        self.table = table = QTableWidget(len(self.records), 6)
        table.setHorizontalHeaderLabels(["应用 / 版本", "时间", "状态", "格式", "耗时", "体积"])
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(38)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, r in enumerate(self.records):
            values = (r["name"] + "  " + r["version"], r["when"], r["state"], r["format"],
                      f'{r["seconds"]:.1f} s', f'{r["size"]/1048576:.2f} MiB' if r["size"] else "—")
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                if j == 2:
                    item.setForeground(QColor({"成功":"#09755c", "失败":"#bc3448"}.get(value, "#616983")))
                table.setItem(i, j, item)
        layout.addWidget(table, 1)
        self.detail = text("", "muted")
        layout.addWidget(self.detail)
        row = QHBoxLayout()
        row.addWidget(action("清空记录", self.clear))
        row.addStretch()
        row.addWidget(action("关闭", self.reject))
        self.open = action("打开产物目录", self.reveal)
        self.again = action("重新载入项目", self.reload, True)
        row.addWidget(self.open)
        row.addWidget(self.again)
        layout.addLayout(row)
        table.itemSelectionChanged.connect(self.changed)
        search.textChanged.connect(self.filter)
        self.filter("")

    def filter(self, query):
        self.table.clearSelection()
        first = None
        for i, record in enumerate(self.records):
            match = query.casefold() in " ".join(map(str, record.values())).casefold()
            self.table.setRowHidden(i, not match)
            if first is None and match:
                first = i
        if first is not None:
            self.table.selectRow(first)
        self.changed()

    def changed(self):
        rows = self.table.selectionModel().selectedRows()
        r = self.records[rows[0].row()] if rows else None
        self.selected = r
        self.detail.setText((r["result"] or r["root"]) if r else "没有匹配的构建记录")
        self.open.setEnabled(bool(r and r["result"]))
        self.again.setEnabled(bool(r))

    def reveal(self):
        folder = Path(self.selected["result"]).parent
        if folder.is_absolute() and folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        else:
            self.detail.setText("产物目录已移动或不存在")

    def reload(self):
        self.project = Path(self.selected["root"])
        self.accept()

    def clear(self):
        if QMessageBox.question(self, "清空构建历史", "清空本机记录？项目和产物将保留。",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            try:
                clear_journal()
            except OSError as exc:
                QMessageBox.warning(self, "清空失败", str(exc))
                return
            self.records.clear()
            self.table.setRowCount(0)
            self.filter("")
