from __future__ import annotations

import re
import time
from dataclasses import replace
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMenu
from .preflight import Check, diagnose
from .selection import Selection
from .dependency_dialog import DependencyDialog
from .options import history, remember, Options
from threading import Event
from .jobs import Cancelled, supervised
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QSize
from PySide6.QtGui import QIcon, QDesktopServices, QPalette, QColor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QVBoxLayout, QWidget,
)

from . import __version__
from .art import render, icon, LOGO, ART
from .build import BASE, Plan
from .scan import Report, Target
from .style import STYLE
from .panels import ReviewDialog, HistoryDialog
from .diagnostics import missing_package
from .project import CONFIG, record
from .settings import ToolDialog


def row(gap=10):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    layout.setContentsMargins(0, 0, 0, 0)
    return layout


def column(parent=None, gap=10, pad=0):
    layout = QVBoxLayout(parent)
    layout.setSpacing(gap)
    layout.setContentsMargins(pad, pad, pad, pad)
    return layout


def box(style):
    w = QFrame()
    w.setObjectName(style)
    return w


def label(text, style="caption", center=False, wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    w.setWordWrap(wrap)
    if center:
        w.setAlignment(Qt.AlignCenter)
    return w


def button(text, slot=None, style="", symbol="", color="#6452d6"):
    w = QPushButton(text)
    w.setCursor(Qt.PointingHandCursor)
    if symbol:
        w.setIcon(icon(symbol, color))
        w.setIconSize(QSize(18, 18))
        if text:
            w.setText(" " + text)
        else:
            w.setFixedWidth(42)
    w.setObjectName(style)
    if slot:
        w.clicked.connect(slot)
    return w


def title(number, text):
    r = row()
    num = label(number, "eyebrow", True)
    num.setFixedSize(30, 26)
    r.addWidget(num)
    r.addWidget(label(text, "title"))
    r.addStretch()
    return r


def rule():
    line = box("line")
    line.setFixedHeight(1)
    return line


class Task(QThread):
    message = Signal(str)
    disk = Signal(float)

    def __init__(self, job):
        super().__init__()
        self.job = job
        self.stop = Event()
        self.cancelled = False
        self.result = None
        self.error = ""

    def run(self):
        try:
            self.result = supervised(self.job, self.message.emit, self.stop, self.disk.emit)
        except Cancelled:
            self.cancelled = True
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EasyPack  ·  轻装")
        self.setWindowIcon(QIcon(render(LOGO, 48, 48)))
        self.setAcceptDrops(True)
        self.resize(1060, 818)
        self.added = set()
        self.repair_pkg = None
        self.free = self.rate = ""
        self.setMinimumSize(900, 550)
        self.setObjectName("main")
        self.exit_when_done = False
        self.extra = {}
        self.restore = None
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.elapsed)
        self.report = self.task = self.result = self.selection = None
        self.dialog = QDialog(self)
        self.dialog.setWindowTitle("EasyPack  ·  构建日志")
        self.dialog.resize(740, 440)
        self.logs = QPlainTextEdit()
        self.logs.setMaximumBlockCount(3000)
        self.logs.setReadOnly(True)
        logs_layout = column(self.dialog)
        logs_layout.addWidget(self.logs)
        self.log_stop = button("强制停止本次任务", self.cancel)
        self.log_stop.hide()
        logs_layout.addWidget(self.log_stop)
        main = column(self, gap=0)
        top = box("top")
        bar = row(11)
        top.setLayout(bar)
        bar.setContentsMargins(30, 15, 30, 15)
        logo = label("")
        logo.setPixmap(render(LOGO, 39, 39))
        bar.addWidget(logo)
        bar.addWidget(label("EasyPack", "brand"))
        bar.addWidget(label("v" + __version__, "tag"))
        bar.addStretch()
        self.example = button("体验示例", lambda: self.analyze(BASE / "examples/hello"), "quiet", "play")
        self.stop_button = button("强制停止", self.cancel)
        self.stop_button.setStyleSheet("QPushButton{color:#b82336;background:#fff2f3;border-color:#efb8c1;}")
        self.stop_button.hide()
        bar.addWidget(self.stop_button)
        self.managed = False
        self.settings = button("工具链", self.open_tools, symbol="gear")
        self.stack_example = button("全栈示例", lambda: self.analyze(BASE / "examples/fullstack"), "quiet", "cube")
        self.history = button("最近项目", self.recent, symbol="folder")
        self.archive = button("构建历史", self.history_dialog, "nav", "clock")
        self.history.setObjectName("nav")
        self.settings.setObjectName("nav")
        bar.addWidget(self.history)
        bar.addWidget(self.archive)
        bar.addWidget(self.settings)
        bar.addWidget(button("构建日志", self.show_logs, "nav", "log"))
        main.addWidget(top)

        area = QScrollArea()
        area.setFrameShape(QFrame.NoFrame)
        area.setWidgetResizable(True)
        area.setStyleSheet("QScrollArea{background:transparent}")
        body = QWidget()
        body.setObjectName("main")
        area.setWidget(body)
        self.panels = body
        pair = row(20)
        pair.setContentsMargins(28, 23, 28, 10)
        body.setLayout(pair)
        left, right = box("panel"), box("panel")
        pair.addWidget(left, 43)
        pair.addWidget(right, 57)
        self.project_panel(column(left, 16, 23))
        self.config_panel(column(right, 14, 23))
        main.addWidget(area, 1)

        self.monitor = box("monitor")
        dash = column(self.monitor, 9, 14)
        caption = row()
        self.stage_label = label("等待构建", "monitorHead")
        self.metrics = label("READY", "monitorMeta")
        caption.addWidget(self.stage_label)
        caption.addStretch()
        caption.addWidget(self.metrics)
        dash.addLayout(caption)
        flow = row(8)
        self.stages = ["准备与编译", "资源与验证", "生成分发包", "发布产物"]
        self.steps = [label("", center=True) for _ in self.stages]
        for step in self.steps:
            flow.addWidget(step, 1)
        dash.addLayout(flow)
        self.draw_steps()
        strip = row()
        strip.setContentsMargins(28, 0, 28, 0)
        strip.addWidget(self.monitor)
        main.addLayout(strip)
        bottom = row(10)
        bottom.setContentsMargins(32, 9, 32, 17)
        self.status = label("选择一个文件夹开始分析", "muted")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bottom.addWidget(self.status, 1)
        self.open_folder = button("打开输出目录", self.reveal, "quiet", "folder")
        self.open_folder.hide()
        self.fix = button("", self.repair, "quiet")
        self.retry = button("重新预检", lambda: self.start_build(True), "quiet")
        self.fix.hide()
        self.retry.hide()
        bottom.addWidget(self.fix)
        bottom.addWidget(self.retry)
        bottom.addWidget(self.open_folder)
        bottom.addWidget(label("Windows  ·  x64", "muted"))
        main.addLayout(bottom)
        self.busy = QProgressBar()
        self.busy.setRange(0, 4)
        self.busy.setTextVisible(False)
        self.busy.setFixedHeight(4)
        self.busy.hide()
        main.addWidget(self.busy)
        self.sync()

    def project_panel(self, layout):
        header = title("01", "项目分析")
        self.replace = button("更换项目", self.pick, "quiet", "folder")
        self.replace.hide()
        header.addWidget(self.replace)
        layout.addLayout(header)
        self.pages = QStackedWidget()
        self.drop = box("drop")
        center = column(self.drop, 9, 14)
        center.addStretch(2)
        art = label("", center=True)
        art.setPixmap(render(ART, 239, 136))
        center.addWidget(art)
        center.addWidget(label("拖入项目文件夹", "headline", True))
        center.addWidget(label("自动识别技术栈，查找可打包入口", "muted", True))
        center.addSpacing(11)
        center.addWidget(button("选择文件夹", self.pick, "purple", "folder", "white"),
                         alignment=Qt.AlignHCenter)
        center.addStretch(2)
        center.addWidget(rule())
        center.addWidget(label("从示例开始", "muted", True))
        samples = row(10)
        samples.addWidget(self.example, 1)
        samples.addWidget(self.stack_example, 1)
        center.addLayout(samples)
        self.pages.addWidget(self.drop)
        info = QWidget()
        content = column(info, 12)
        self.project = label("", "headline")
        self.path = label("", "muted")
        self.stats = label("", "good")
        self.tags = label("", "info", wrap=True)
        self.detail = label("", "caption", wrap=True)
        self.notes = label("", "note", wrap=True)
        for w in (self.project, self.path):
            w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for w in (self.project, self.path, self.stats, rule(), label("识别到的技术栈"),
                  self.tags, label("本次构建范围"), self.detail, self.notes):
            content.addWidget(w)
        content.addStretch()
        self.summary = label("", "muted", wrap=True)
        content.addWidget(self.summary)
        self.manage = button("筛选 Python 依赖", lambda: self.start_build(edit=True))
        content.addWidget(self.manage)
        actions = row(8)
        actions.addWidget(button("数据库与资源", self.options, symbol="gear"), 1)
        actions.addWidget(button("构建预检", lambda: self.start_build(True), symbol="scan"), 1)
        content.addLayout(actions)
        self.pages.addWidget(info)
        layout.addWidget(self.pages, 1)
        self.support = label("支持 Python / PyQt、C++ / CMake、已有 EXE\nHTML、Vue / React 与本地后端", "muted", True, True)
        layout.addWidget(self.support)

    def config_panel(self, layout):
        heading = title("02", "打包配置")
        self.save = button("保存配置", self.save_settings, "quiet", "save")
        self.save.setToolTip("将可移植配置保存为项目根目录下的 easypack.json")
        heading.addWidget(self.save)
        layout.addLayout(heading)
        fields = row(14)
        self.name, self.version = QLineEdit(), QLineEdit("1.0.0")
        self.name.setPlaceholderText("从项目目录自动填写")
        for text, edit, stretch in (("应用名称", self.name, 2), ("版本号", self.version, 1)):
            col = column(gap=6)
            col.addWidget(label(text))
            col.addWidget(edit)
            fields.addLayout(col, stretch)
        layout.addLayout(fields)
        entry = column(gap=6)
        entry.addWidget(label("项目入口"))
        r = row(8)
        self.targets = QComboBox()
        self.targets.setPlaceholderText("请先选择项目")
        arrow = QLabel(self.targets)
        arrow.setPixmap(icon("down", "#787d97").pixmap(16, 16))
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        overlay = QHBoxLayout(self.targets)
        overlay.setContentsMargins(0, 0, 8, 0)
        overlay.addStretch()
        overlay.addWidget(arrow)
        self.targets.setMinimumContentsLength(10)
        self.targets.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.targets.currentIndexChanged.connect(self.sync)
        r.addWidget(self.targets, 1)
        self.manual = button("", self.browse_entry, symbol="file")
        self.manual.setToolTip("手动指定入口文件")
        r.addWidget(self.manual)
        entry.addLayout(r)
        layout.addLayout(entry)
        self.deploy_box = QWidget()
        deployment = column(self.deploy_box, 6)
        r = row()
        r.addWidget(label("部署模式"))
        self.mode = QComboBox()
        self.mode.setMinimumWidth(115)
        self.mode.addItems(["纯前端", "本地全栈", "远程服务"])
        self.mode.setToolTip("纯前端 / 本地全栈 / 远程服务")
        r.addWidget(self.mode)
        self.services = QComboBox()
        self.services.setMinimumContentsLength(8)
        self.services.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.services.setPlaceholderText("选择后端入口")
        for combo in (self.mode, self.services):
            arrow = QLabel(combo)
            arrow.setPixmap(icon("down", "#787d97").pixmap(16, 16))
            arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
            layout_arrow = QHBoxLayout(combo)
            layout_arrow.setContentsMargins(0, 0, 8, 0)
            layout_arrow.addStretch()
            layout_arrow.addWidget(arrow)
        self.remote = QLineEdit()
        self.remote.setPlaceholderText("https://api.example.com")
        r.addWidget(self.services, 1)
        r.addWidget(self.remote, 1)
        self.plain = label("仅打包前端资源", "muted")
        r.addWidget(self.plain, 1)
        deployment.addLayout(r)
        layout.addWidget(self.deploy_box)
        self.mode.currentIndexChanged.connect(self.sync)
        self.services.currentIndexChanged.connect(self.sync)
        options = column(gap=8)
        options.addWidget(label("输出格式"))
        formats = row()
        self.formats = QButtonGroup(self)
        self.setup = button("安装包  .exe", None, "format", "cube")
        self.zip = button("便携包  .zip", None, "format", "zip")
        for b in (self.setup, self.zip):
            b.setCheckable(True)
            self.formats.addButton(b)
            formats.addWidget(b, 1)
        self.setup.setChecked(True)
        self.setup.toggled.connect(self.sync)
        options.addLayout(formats)
        switches = row()
        self.shortcut = QCheckBox("创建桌面快捷方式")
        self.shortcut.setChecked(True)
        self.console = QCheckBox("保留控制台")
        switches.addWidget(self.shortcut)
        switches.addWidget(self.console)
        switches.addStretch()
        options.addLayout(switches)
        layout.addLayout(options)
        directory = column(gap=6)
        directory.addWidget(label("输出目录"))
        r = row(8)
        self.output = QLineEdit(str(Path.home() / "EasyPack-output"))
        self.output.setCursorPosition(0)
        r.addWidget(self.output, 1)
        browse = button("", self.browse_output, symbol="folder")
        browse.setToolTip("更改输出目录")
        r.addWidget(browse)
        directory.addLayout(r)
        layout.addLayout(directory)
        layout.addStretch()
        self.preview = label("选择项目后预览输出文件名", "muted", True)
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout.addWidget(self.preview)
        self.name.textChanged.connect(self.filename)
        self.version.textChanged.connect(self.filename)
        self.go = button("开始打包", self.start_build, "purple", "cube", "white")
        self.go.setMinimumHeight(26)
        layout.addWidget(self.go)

    def filename(self):
        if not self.name.text().strip():
            self.preview.setText("选择项目后预览输出文件名")
            return
        suffix = "-Setup.exe" if self.setup.isChecked() else "-Portable.zip"
        file = self.name.text().strip() + "-" + self.version.text().strip() + suffix
        self.preview.setText(self.preview.fontMetrics().elidedText(file, Qt.ElideMiddle, 380))
        self.preview.setToolTip(file)

    def sync(self, *_):
        self.filename()
        target = self.targets.currentData()
        self.manual.setEnabled(bool(self.report))
        self.targets.setEnabled(self.targets.count() > 0)
        self.go.setEnabled(bool(target))
        self.save.setEnabled(bool(target and self.report and
                                  not self.report.root.is_relative_to(BASE / "examples")))
        self.shortcut.setEnabled(self.setup.isChecked())
        web = bool(target and target.kind in ("web", "npm"))
        self.deploy_box.setVisible(web)
        mode = self.mode.currentIndex() if web else 0
        self.plain.setVisible(mode == 0)
        service = self.services.currentData() if mode == 1 else None
        python_api = service is not None and service.kind in ("fastapi", "flask")
        if self.sender() in (self.targets, self.services, self.mode):
            self.selection = None
            self.added.clear()
            self.fix.hide()
            self.retry.hide()
        self.manage.setVisible(bool(target and target.kind == "py") or python_api)
        self.manage.setText("筛选 Python 依赖" + (f"  ·  已选 {len(self.selection.chosen)} 项"
                                                    if self.selection else ""))
        if service and service.kind == "node" and self.extra.get("database") == "mysql":
            self.extra.update(database="none", seed="")
            self.status.setText("Node.js 暂不支持独立 MySQL，已取消该选项，可改用 SQLite")
        self.summary.setText("  ·  ".join(x for x in [
            ({"none":"应用自行管理数据库","sqlite":"SQLite 模板","mysql":"独立 MySQL"}.get(
                self.extra.get("database","none")) if service else ""),
            "图标已选" if self.extra.get("icon") else "",
            str(len(self.extra["assets"])) + " 项资源" if self.extra.get("assets") else "",
            "启动检查" if self.extra.get("verify") else ""] if x))
        self.services.setVisible(mode == 1)
        self.remote.setVisible(mode == 2)
        self.console.setVisible(bool(target and target.kind == "py"))
        if self.report and target:
            self.targets.setToolTip(str(target.entry))
            self.detail.setText({
                "py": "将创建隔离环境，安装打包工具和清单依赖。额外图片、模型需另行配置。",
                "web": "将入口所在文件夹和子目录封装到 WebView2 窗口，目标电脑需安装 WebView2 运行时。",
                "npm": "运行 npm run build，将 dist 目录封装到 WebView2 窗口。缺少依赖目录时将先安装 npm 依赖。",
                "cmake": "使用 CMake 与 MinGW 构建单个 EXE 目标，支持多源文件。",
                "cpp": "用 g++ 编译当前 C++ 文件，使用 C++11。不会链接其他源文件。",
                "exe": "将主程序所在的整个发布文件夹及子目录一并打包，请检查其中的个人文件。",
            }[target.kind])
            if mode == 1:
                self.detail.setText("前端通过 /api 访问本地 Python 后端。服务需导出 app 对象，端口由程序自动分配。")
                if self.services.currentData() and self.services.currentData().kind == "node":
                    self.detail.setText("携带 Node.js 和后端源码。请导出 HTTP handler 或 Express app，无需自行监听端口。前端使用 /api 路径。")
            elif mode == 2:
                self.detail.setText("前端对 /api 的请求将转发至所填 HTTPS 服务，保留 /api 路径，不包含本地后端。")
            if self.sender() is self.targets:
                self.console.setChecked(not target.gui)
                if target.version:
                    self.version.setText(target.version.split("-")[0])

    def options(self):
        target = self.targets.currentData()
        local = target and target.kind in ("web", "npm") and self.mode.currentIndex() == 1
        service = self.services.currentData() if local else None
        dialog = Options(self, self.report.root, service.kind if service else None, self.extra)
        if dialog.exec():
            settings = dialog.values()
            if not dialog.local:
                for key in ("database", "seed", "mysql_dir"):
                    settings[key] = self.extra.get(key, "none" if key == "database" else "")
            elif settings["database"] != self.extra.get("database", "none"):
                self.selection = None
            self.extra = settings
            self.sync()

    def history_dialog(self):
        if self.task:
            return
        dialog = HistoryDialog(self)
        if dialog.exec() and dialog.project:
            self.restore = next((r for r in history() if r["root"] == str(dialog.project)), None)
            self.analyze(dialog.project)
        dialog.deleteLater()

    def save_settings(self):
        if self.task or not self.report:
            return
        path = self.report.root / CONFIG
        if self.report.root.is_relative_to(BASE / "examples"):
            QMessageBox.information(self, "示例项目", "请复制示例到自己的项目目录，再保存配置。")
            return
        question = "将覆盖已有的 easypack.json。" if path.exists() else "将在项目根目录创建 easypack.json。"
        question += "\n保存入口、版本、依赖选择、数据库类型和资源。输出目录、远程地址、MySQL 安装目录和启动授权仅留在本机。"
        if QMessageBox.question(self, "保存项目配置", question, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes:
            self.start_build(persist=True)

    def meter(self, free):
        self.free = f"可用 {free:.1f} GiB"

    def draw_steps(self, stage=0, complete=False):
        self.stage = stage
        for i, widget in enumerate(self.steps, 1):
            done = complete or i < stage
            active = i == stage and not complete
            color = "#76e3c3" if done else "#ffffff" if active else "#b1bada"
            bg = "#2a4551" if done else "#6855df" if active else "#303854"
            widget.setText(("✓" if done else f"0{i}") + "    " + self.stages[i-1])
            widget.setStyleSheet(f"color:{color};background:{bg};border-radius:7px;padding:7px;font-size:13px;font-weight:600;")

    def repair(self):
        if self.task:
            return
        if self.repair_pkg:
            self.added.add(self.repair_pkg)
        else:
            self.managed = True
        self.start_build(True)

    def recent(self):
        menu = QMenu(self)
        rows = history()
        if not rows:
            menu.addAction("完成首次打包配置后将保存在这里").setEnabled(False)
        for row in rows:
            action = menu.addAction(row["root"])
            def load(_, item=row):
                self.restore = item
                self.analyze(Path(item["root"]))
            action.triggered.connect(load)
        menu.exec(self.history.mapToGlobal(self.history.rect().bottomLeft()))

    def apply_recent(self, item):
        self.name.setText(item["name"])
        self.version.setText(item["version"])
        if item.get("output"):
            self.output.setText(item["output"])
        self.shortcut.setChecked(item["shortcut"])
        (self.setup if item["setup"] else self.zip).setChecked(True)
        for i in range(self.targets.count()):
            if str(self.targets.itemData(i).entry) == item["target"]:
                self.targets.setCurrentIndex(i)
                break
        else:
            self.status.setText("原入口未找到，请重新选择")
            self.targets.setCurrentIndex(-1)
            return
        self.console.setChecked(item["console"])
        self.remote.setText(item.get("remote", ""))
        self.mode.setCurrentIndex({"front":0, "remote":2}.get(item["mode"], 1))
        if item["backend"]:
            index = next((i for i in range(self.services.count())
                          if str(self.services.itemData(i).entry) == item["backend"]), -1)
            self.services.setCurrentIndex(index)
        self.extra = item.get("extras", {})
        self.extra.pop("verify", None)
        self.sync()

    def open_tools(self):
        dialog = ToolDialog(self)
        dialog.managed.setChecked(self.managed)
        if dialog.exec():
            self.managed = dialog.managed.isChecked()

    def show_logs(self):
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def reveal(self):
        if self.result:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result.parent)))

    def pick(self):
        directory = QFileDialog.getExistingDirectory(self, "选择项目根目录")
        if directory:
            self.analyze(Path(directory))

    def browse_entry(self):
        root = self.report.root
        file, _ = QFileDialog.getOpenFileName(self, "指定入口", str(root),
                                              "入口文件 (*.exe *.py *.pyw *.html *.htm *.cpp *.cc *.cxx)")
        if not file:
            return
        path = Path(file)
        if not path.is_relative_to(root):
            QMessageBox.warning(self, "入口无效", "请选择当前项目内的文件。")
            return
        ext = path.suffix.lower()
        kind = {".exe":"exe", ".py":"py", ".pyw":"py", ".html":"web", ".htm":"web",
                ".cpp":"cpp", ".cc":"cpp", ".cxx":"cpp"}.get(ext)
        if not kind:
            return
        target = Target(kind, path.relative_to(root), "手动选择", gui=ext != ".py")
        self.targets.addItem(target.display(), target)
        self.targets.setCurrentIndex(self.targets.count() - 1)
        self.notes.setText("\n".join(n for n in self.report.notes if not n.startswith("未找到可构建入口")))
        self.notes.setVisible(bool(self.notes.text()))
        self.status.setText("已指定入口，请检查构建范围")

    def browse_output(self):
        folder = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output.text())
        if folder:
            self.output.setText(str(Path(folder)))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.task and len(urls) == 1 and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).is_dir():
            event.acceptProposedAction()
            self.highlight(True)

    def highlight(self, state):
        self.drop.setProperty("over", state)
        self.drop.style().polish(self.drop)

    def dragLeaveEvent(self, event):
        self.highlight(False)

    def dropEvent(self, event):
        self.highlight(False)
        event.acceptProposedAction()
        self.analyze(Path(event.mimeData().urls()[0].toLocalFile()))

    def analyze(self, path):
        if self.task:
            return
        self.logs.clear()
        self.logs.appendPlainText(f"只读扫描  {path}")
        self.submit(path, "正在分析技术栈…")

    def loaded(self, report: Report):
        self.report = report
        self.added.clear()
        self.stage_label.setText("等待构建")
        self.metrics.setText("READY")
        self.draw_steps()
        self.selection = None
        self.extra = {}
        self.pages.setCurrentIndex(1)
        self.replace.show()
        self.support.hide()
        self.project.setText(report.root.name)
        text = ("示例  /  " + report.root.name if report.root.is_relative_to(BASE / "examples")
                else str(report.root))
        self.path.setText(self.path.fontMetrics().elidedText(text, Qt.ElideMiddle, 325))
        self.path.setToolTip(str(report.root))
        self.stats.setText(f"已扫描 {report.count} 个文件   ·   {len(report.targets)} 个入口")
        self.tags.setText("   /   ".join(report.stack) or "未识别到已知框架")
        notes = "\n".join(report.notes[:2])
        self.notes.setText(notes)
        self.notes.setVisible(bool(notes))
        self.logs.appendPlainText(self.tags.text() + "\n" + "\n".join(report.notes))
        self.name.setText(re.sub(r"[^\w .-]", "", report.root.name).strip(". -")[:56] or "MyApp")
        self.version.setText("1.0.0")
        self.mode.setCurrentIndex(0)
        self.remote.clear()
        self.services.clear()
        for service in report.services:
            self.services.addItem(service.display(), service)
        if report.services:
            self.services.setCurrentIndex(0)
        self.targets.clear()
        self.targets.setPlaceholderText("点击右侧按钮指定入口")
        self.detail.setText("等待选择入口文件")
        for target in report.targets:
            self.targets.addItem(target.display(), target)
        if report.targets:
            self.targets.setCurrentIndex(0)
            if report.root == BASE / "examples/fullstack":
                self.mode.setCurrentIndex(1)
                self.extra["database"] = "sqlite"
        self.sync()
        self.status.setText("分析完成，请确认打包配置" if report.targets else "请手动指定入口文件")

        if report.config:
            item, target, selection, notice = report.config
            if target not in report.targets:
                self.targets.addItem(target.display(), target)
            self.apply_recent(item)
            self.selection = selection
            self.added.update(item.get("additions", ()))
            self.sync()
            self.status.setText("已加载 easypack.json" + ("  ·  " + notice if notice else ""))
        elif self.restore and self.restore["root"] == str(report.root):
            self.apply_recent(self.restore)
        self.restore = None

    def start_build(self, preview=False, edit=False, persist=False):
        if not self.report or self.task:
            return
        if self.targets.currentData() is None:
            QMessageBox.warning(self, "缺少入口", "请先指定项目入口。")
            return
        try:
            output = Path(self.output.text().strip())
            if not output.is_absolute():
                raise ValueError("请指定完整的输出目录。")
            target = self.targets.currentData()
            mode = self.mode.currentIndex() if target.kind in ("web", "npm") else 0
            service = self.services.currentData() if mode == 1 else None
            if mode == 1 and not service:
                raise ValueError("没有识别到可用的 FastAPI、Flask 或 Node.js 入口，再重新选择项目。")
            plan = Plan(self.report.root, target, self.name.text().strip(),
                        self.version.text().strip(), output, self.setup.isChecked(),
                        self.shortcut.isChecked(), self.console.isChecked(),
                        managed=self.managed, mode=service.kind if service else "remote" if mode == 2 else "front",
                        backend=service.entry if service else None, remote=self.remote.text().strip())
            settings = self.extra
            db = settings.get("database", "none") if mode == 1 else "none"
            plan = replace(plan, database=db,
                           seed=Path(settings["seed"]) if db != "none" and settings.get("seed") else None,
                           mysql_dir=Path(settings["mysql_dir"]) if db == "mysql" and settings.get("mysql_dir") else None,
                           assets=tuple(Path(x) for x in settings.get("assets", [])),
                           icon=Path(settings["icon"]) if settings.get("icon") else None,
                           verify=settings.get("verify", False), selection=self.selection)
            if self.added:
                plan = replace(plan, inferred=tuple(sorted(self.added)))
            self.submit(Check(plan, preview, edit, persist, settings.get("infer", False)),
                        "正在保存配置…" if persist else "正在分析项目依赖…" if edit else "正在预检构建配置…")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "请检查打包配置", str(exc))

    def checked(self, check, result):
        plan = check.plan
        if check.persist:
            self.status.setText("已保存 easypack.json，下次打开此项目时自动加载")
            return
        if isinstance(result[0], Selection):
            dialog = DependencyDialog(self, *result, self.selection)
            accepted = dialog.exec()
            dialog.deleteLater()
            if not accepted:
                self.status.setText("已取消筛选，未开始构建")
                return
            self.added.clear()
            self.selection = dialog.selected
            self.sync()
            if check.edit:
                self.status.setText("筛选已应用，本次构建不会修改项目清单" if self.selection else "已恢复原依赖清单")
            else:
                self.start_build(check.preview)
            return

        inspection, inferred = result
        settings = self.extra
        if plan.selection:
            inspection += f"\n手动筛选 {len(plan.selection.chosen)} / {len(plan.selection.entries)} 项，不自动补充建议包。"
        elif inferred and settings.get("infer"):
            plan = replace(plan, inferred=inferred)
            inspection += "\n将自动安装上述建议包。"
        if self.added:
            plan = replace(plan, inferred=tuple(sorted(set(plan.inferred) | self.added)))
            inspection += "\n本次手动补充：" + "、".join(sorted(self.added))
        self.logs.appendPlainText("预检完成\n" + inspection)
        self.status.setText("预检完成，尚未开始构建")
        if check.preview or check.edit or (inferred and not plan.inferred and not plan.selection):
            fixes = tuple(x for x in inferred if x not in plan.inferred)
            review = ReviewDialog(self, plan, inspection, fixes)
            review.exec()
            review.deleteLater()
            if review.choice == "fix":
                self.added.update(fixes)
                self.start_build(True)
                return
            if review.choice != "build":
                return
        scope = self.detail.text() + "\n\n" + inspection
        if plan.verify:
            scope += "\n将实际运行项目做启动检查，请确认可信。"
        if plan.target.kind in ("exe", "web"):
            scope += "\n只过滤常见密钥及点文件，请确认文件夹中没有隐私资料。"
        if plan.backend:
            scope += f"\n后端：{plan.backend}"
        if plan.mode == "remote":
            scope += "\n远程服务：" + plan.remote
        if plan.target.kind not in ("exe", "web") or plan.backend:
            scope += "\n可能下载缺少的工具、安装依赖并执行项目脚本。请仅处理可信项目。"
        if QMessageBox.question(self, "确认打包", f"{plan.name}  ·  {plan.version}\n"
                                f"入口文件：{plan.target.entry}\n\n{scope}\n\n确认继续？",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.logs.clear()
            self.logs.appendPlainText(f"\n开始构建  {plan.name}  {plan.version}")
            try:
                remember(plan, settings.get("infer", False))
            except OSError:
                self.logs.appendPlainText("无法保存最近项目。")
            self.submit(plan, "正在打包，可在右上角查看日志…")

    def submit(self, job, message):
        self.result = None
        self.open_folder.hide()
        self.status.setToolTip("")
        self.status.setText(message)
        self.panels.setEnabled(False)
        self.settings.setEnabled(False)
        self.example.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.stack_example.setEnabled(False)
        self.log_stop.setEnabled(True)
        self.log_stop.show()
        self.stop_button.show()
        self.history.setEnabled(False)
        self.archive.setEnabled(False)
        self.fix.hide()
        self.retry.hide()
        self.rate = self.free = ""
        self.stage_label.setText("正在构建" if isinstance(job, Plan) else "正在分析")
        self.metrics.setText("")
        self.draw_steps(1 if isinstance(job, Plan) else 0)
        self.started = time.monotonic()
        self.last_status = message
        self.timer.start()
        self.busy.setRange(0, 0 if isinstance(job, (Path, Check)) else 4)
        self.busy.setValue(0)
        self.busy.show()
        self.task = Task(job)
        self.task.disk.connect(self.meter)
        self.task.message.connect(self.progress)
        self.task.finished.connect(self.done)
        self.task.start()

    def progress(self, text):
        self.logs.appendPlainText(text)
        if self.task and not self.task.stop.is_set():
            line = text.strip().splitlines()[-1] if text.strip() else ""
            stages = re.findall(r"阶段 ([1-4])/4", text)
            if stages:
                self.draw_steps(int(stages[-1]))
                self.busy.setValue(max(0, self.stage - 1))
            speeds = re.findall(r"已下载 [^\n]+? MB/s", text)
            if speeds:
                self.rate = speeds[-1]
                self.rate_at = time.monotonic()
            self.last_status = self.status.fontMetrics().elidedText(line, Qt.ElideRight, 560)
            self.elapsed()

    def elapsed(self):
        if not self.task or self.task.stop.is_set():
            return
        seconds = int(time.monotonic() - self.started)
        if self.rate and time.monotonic() - self.rate_at > 4:
            self.rate = ""
        self.metrics.setText("    /    ".join(x for x in (self.rate, self.free, f"{seconds//60:02d}:{seconds%60:02d}") if x))
        self.status.setText(self.last_status)

    def cancel(self):
        if self.task:
            self.task.stop.set()
            self.log_stop.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.status.setText("正在终止本次任务并清理临时文件…")

    def done(self):
        task, self.task = self.task, None
        self.timer.stop()
        self.history.setEnabled(True)
        self.archive.setEnabled(True)
        elapsed = time.monotonic() - self.started
        self.metrics.setText(f"{elapsed:.1f} s")
        state = "已取消" if task.cancelled else "失败" if task.error else "成功"
        self.stage_label.setText("已停止" if task.cancelled else "需要检查" if task.error else "等待构建")
        if isinstance(task.job, Plan):
            self.stage_label.setText("构建" + state)
            self.draw_steps(self.stage, complete=state == "成功")
            try:
                record(task.job, state, elapsed, task.result)
            except OSError:
                self.logs.appendPlainText("无法保存构建历史。")
        if task.cancelled or task.error:
            self.restore = None
        self.panels.setEnabled(True)
        self.settings.setEnabled(True)
        self.example.setEnabled(True)
        self.busy.hide()
        task.deleteLater()
        self.stop_button.hide()
        self.stack_example.setEnabled(True)
        self.log_stop.hide()
        if self.exit_when_done:
            self.close()
            return
        if task.cancelled:
            self.logs.appendPlainText("用户已停止任务。")
            self.status.setText("已停止，可修改配置后重试")
        elif task.error and isinstance(task.job, Check):
            self.logs.appendPlainText("预检未通过  " + task.error)
            self.status.setText("请检查配置，尚未开始构建")
            QMessageBox.warning(self, "请检查打包配置", task.error)
        elif task.error:
            self.logs.appendPlainText("失败  " + task.error)
            self.status.setText("操作失败，请检查构建日志")
            suggestion = diagnose(task.error, self.logs.toPlainText())
            if isinstance(task.job, Plan):
                self.retry.show()
                self.repair_pkg = missing_package(self.logs.toPlainText())
                python = task.job.target.kind == "py" or task.job.mode in ("fastapi", "flask")
                if self.repair_pkg and python and self.repair_pkg not in task.job.inferred:
                    self.fix.setText("补充 " + self.repair_pkg + " 并复检")
                    self.fix.show()
                elif not self.managed and (python or task.job.target.kind in ("npm","cpp","cmake") or task.job.mode == "node"):
                    self.repair_pkg = None
                    self.fix.setText("改用独立工具并复检")
                    self.fix.show()
            if suggestion:
                self.logs.appendPlainText("排查建议：" + suggestion)
            QMessageBox.warning(self, "操作失败", task.error + "\n" + suggestion)
            self.show_logs()
        elif isinstance(task.result, Report):
            self.loaded(task.result)
        elif isinstance(task.job, Check):
            self.checked(task.job, task.result)
        else:
            self.result = task.result
            self.open_folder.show()
            self.logs.appendPlainText(f"完成  {self.result}")
            self.status.setText(f"打包成功  ·  {time.monotonic()-self.started:.1f} 秒  ·  {self.result.name}  ·  {self.result.stat().st_size / 1048576:.2f} MB")
            self.status.setToolTip(str(self.result))

    def closeEvent(self, event):
        if self.task:
            event.ignore()
            if self.task.stop.is_set() or QMessageBox.question(
                    self, "停止任务", "强制停止本次任务并退出 EasyPack？",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
                self.exit_when_done = True
                self.cancel()
        else:
            self.dialog.close()
            super().closeEvent(event)


def application():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in [(QPalette.Base, "#ffffff"), (QPalette.Text, "#232439"),
                        (QPalette.Window, "#f5f6fb"), (QPalette.WindowText, "#25263a"),
                        (QPalette.Highlight, "#6750df"), (QPalette.Button, "#ffffff"),
                        (QPalette.ButtonText, "#282941"), (QPalette.PlaceholderText, "#9699ad")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app
