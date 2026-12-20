# EasyPack · 轻装

**把项目文件夹打包成 Windows 安装程序或便携 ZIP。**

[English](docs/README.en.md) · [快速开始](#快速开始) · [开发和测试](#审核与测试) · [参与贡献](CONTRIBUTING.md) · [更新记录](CHANGELOG.md)

EasyPack 0.5.0 是面向 Windows x64 的预览版。拖入项目，选择入口和部署方式，在执行构建前核对工具、依赖和数据库。支持 Python 桌面应用、网页与本地后端、C++ 工程和已有 EXE。

![EasyPack 0.5.0 工作台，展示静态前端、FastAPI 后端和 SQLite 模板](docs/workspace.png)

## 快速开始

- **从源码启动**。在 Windows x64 安装 Python 3.11，按[开发步骤](#审核与测试)安装依赖、准备工具并运行 `python main.py`。源码压缩包不含打包工具和预编译 EXE。
- **第一次体验**。在首页点击「体验示例」，选「便携包」，点击「构建预检」并核对，再继续打包。解压后运行生成的 EXE。Windows 需要 WebView2 Runtime。
- **打包自己的应用**。拖入项目，核对入口和名称，按需配置资源与后端。只有可信项目才应允许执行构建或启动检查。

### 配置、复检和构建历史

- **保存配置** 在项目根写入 `easypack.json`。它记录名称、版本、相对入口、部署模式、输出格式、资源及依赖选择。依赖行使用摘要和行号记录，源清单变化后须重新选择。下次打开项目会读取配置，仍需确认才会构建。配置文件不会自动进入生成的应用。
- **本机设置** 包括输出目录、远程服务地址、MySQL 安装目录和启动检查授权，不写入便携配置。远程服务需要重新填写地址。跨电脑复用配置时，请保留项目内资源和模板的相对位置。请勿将真实用户数据或私密配置提交到代码仓库。
- **构建预检** 从入口跟踪本地 Python 模块和可静态识别的动态导入，提示可能写死的路径和连接地址。读取 PEP 621 依赖作为提示，不会直接安装整个 pyproject 项目。可以确认补充已知包后复检。预检不会执行项目代码。
- **构建历史** 保存本机最近 50 条成功、失败与取消记录，支持搜索、重新载入项目、打开产物目录和清空记录。结果保存在 `%LOCALAPPDATA%/EasyPack/builds.json`。相同入口、模式、数据库和输出格式有成功记录后，预估使用最近五次的中位数。依赖版本和网络变化都会影响实际结果。
- **进度** 显示准备与编译、资源与验证、生成分发包、发布产物四个阶段，含总耗时、输出盘可用空间和工具包下载速度。失败时可根据日志补充已知包或切换独立工具后复检。

## 运行与停止

1. 使用 `output/EasyPack-0.5.0-Setup.exe` 安装，或直接运行 `dist/v0.5.0/EasyPack/EasyPack.exe` 并保留同级文件。启动工具无需系统 Python。
2. **体验示例** 是静态网页，可离线构建。**全栈示例** 预选本地 FastAPI + SQLite，可在「数据库与资源」里改用 MySQL，第一次需联网。打包后运行生成的程序，计数会跨启动保留。
3. 也可拖入一个项目，选择入口、部署模式、名称和版本。输出目录须在项目外，默认 `%USERPROFILE%\EasyPack-output`。文件重名时自动编号。
4. 核对本次范围再开始。扫描不会运行项目，构建可能联网、安装依赖并执行项目代码，务必只处理可信项目。**构建日志** 显示当前阶段、下载速度及错误详情。
5. 扫描、预检或构建过程中均可点击窗口顶部或日志窗口中的 **强制停止**。也可以关闭主窗口并确认停止退出。每轮任务独占 Windows Job Object，终止时会结束所属编译器和子进程，并尽可能清理当轮临时目录。这个操作不会结束旧版本或单独运行的任务，不能撤回外部构建脚本已写入的文件。
6. 便携 ZIP 需完整解压。Setup 安装到 `%LOCALAPPDATA%\Programs\EasyPack\应用名`，提供卸载项和开始菜单入口，桌面快捷方式可选。请避免同名覆盖，旧版升级前请备份用户数据。构建物未数字签名。

## 工具链与下载

- 内置 NSIS 3.13 和 WebView2 窗口模板。目标电脑运行网页应用需安装 Microsoft Edge WebView2 Runtime。
- 默认优先使用 PATH 的 python.exe、node.exe + npm 或 g++.exe。缺失时下载固定版本的便携工具到 `%LOCALAPPDATA%\EasyPack\tools`。界面 **工具链** 中可勾选本次优先使用独立工具，绕开不兼容的本机版本。
- Python 3.12.10 取自华为云 NuGet 镜像，Node.js 22.22.0 取自 npmmirror，w64devkit 1.23.0 取自 GitHub 上游。三个压缩包在解压前验证固定 SHA-256。自定义链接须指向同版本、同字节文件。校验不符会拒绝使用。
- Python 依赖默认走清华 PyPI，npm 默认走 npmmirror。下载页支持修改 HTTPS 地址、恢复默认镜像或切回官方源，设置保存在 `%LOCALAPPDATA%\EasyPack\sources.json`。默认 Python、Node 工具下载遇网络错误时尝试官方源，默认 pip 安装失败会重试官方源。自定义源不会自动切换。依赖清单或锁文件可能另行指定网址。
- 镜像、项目依赖及安装脚本均有供应链风险。工具包哈希不校验项目依赖。建议使用审核过的依赖锁和受信任的源。构建工具不会自动添加系统 PATH。

## 构建方式

| 入口 | 处理范围 |
| --- | --- |
| 已有 EXE | 打包入口所在目录及子目录。请先准备独立发布文件夹 |
| 静态 HTML | WebView2 加载入口目录，前端资源应使用本地路径 |
| Vue、React 等前端 | 识别 Vite 或 Vue CLI 构建脚本。缺少 node_modules 时执行 npm ci 或 npm install，再运行 npm run build，要求生成新的 dist/index.html |
| Python、PyQt、PySide | 每次创建隔离 venv，使用 PyInstaller onedir，支持保留控制台 |
| 单个 C++ 文件 | g++ -std=c++11 -O2 -static，复杂工程需先独立编译 |

**Python 依赖控制**。由入口所在目录向上找至项目根，在每一层优先读取 requirements-build.txt，再读 requirements.txt。没有清单时仅准备打包基础依赖、对应服务依赖或根据入口的直接导入推测 Qt 绑定。额外依赖请写入清单。不会继承系统或旧虚拟环境的全部包。开发环境推荐 Python 3.11–3.12，需有 pip 和 venv。

### 如何处理几百项的 Python 依赖清单

1. 选择 Python 主程序或本地 FastAPI / Flask 后端，点击 **筛选 Python 依赖**。超过 50 项的普通清单会在构建前自动打开筛选窗口。
2. 程序从所选入口跟踪本地模块，优先列出匹配项。可搜索、勾选或清空。搜索不会取消勾选，动态导入、插件、数据库驱动和发行包别名需要手动核对。
3. 点击 **应用选择** 后，程序只将所选行按原顺序写到临时清单，保留版本、扩展选项和环境标记。原文件不变。筛选期间暂停自动补充建议包。切换项目、入口、后端或部署模式会清除选择。原清单有变动时需要重新选择。
4. 点击 **构建预检** 核对清单。含嵌套引用、直接网址、特殊 pip 参数、超过 3000 行有效条目或 128000 字节的清单不提供交互筛选，请在入口旁提供精简的 `requirements-build.txt`。

每次构建都会安装所需依赖。直接清单最多 50 项，超过 120 个已安装发行包会在 PyInstaller 前拦截。框架必需包、打包工具和间接依赖仍会安装，实际下载数量可能超过勾选数。工具缓存不保证完全离线。

## 三种网页部署模式

- **纯前端**：仅封装网页。没有配套服务时，依赖后端的操作不可用。
- **本地全栈**：下拉选择一个能导出 `app` 对象的 FastAPI 或 Flask 文件，例如 `backend/main.py`。使用 Uvicorn 或 Waitress 的本地子进程，绑定 127.0.0.1 随机端口。等待服务就绪后再打开网页。宿主代发带本次随机凭据的请求，窗口关闭后停止服务。静态网页与后端需分目录，包内导入请保留 __init__.py。
- **远程服务**：填写已有 HTTPS 服务的基地址，例如 `https://example.org`，不要把密钥或凭据写进地址。仅封装客户端，无须本地后端。

前端统一用 `fetch('/api/...')`，代理保留 /api 前缀和查询串。例如 `https://example.org/v1` 对应 `https://example.org/v1/api/...`。仅支持常规 HTTP 请求和缓冲响应，支持 Authorization 等常用头。暂不支持 WebSocket、SSE、OAuth 弹窗和任意自定义代理规则。绝对 URL 不经此代理。

本地 Python 或 Node.js 服务可从环境变量 `EASYPACK_DATA_DIR` 获取可写数据目录，`EASYPACK_DB_PATH` 指向 `%LOCALAPPDATA%\EasyPackApps\应用名\app.sqlite3`。后端负责建表，参考 examples/fullstack/backend/main.py。Django、工厂函数、多服务编排、Redis 和 PostgreSQL 暂不支持自动部署。

**Node.js 服务** 支持与前端分开的独立目录，含 package.json 及同级 main 入口或 server.js、app.js、index.js 等。导出默认 HTTP handler、Express 应用或具名 app，不要自行调用 listen。构建会分发后端源码、node.exe 及生产依赖，安装时可能执行 npm 生命周期脚本。原生模块、脚本生成的构建产物、复杂服务需要自行验证。Node.js 支持 SQLite 模板。请通过 `process.env.EASYPACK_DB_PATH` 获取本机可写路径，项目须自备兼容的数据库驱动。首次启动会在数据目录内用硬链接原子发布快照，数据盘需要支持硬链接（如 NTFS）。

**CMake** 支持 MinGW 下一个 EXE 目标的多文件工程。优先使用 PATH 中的 cmake.exe，否则通过 Python / pip 临时准备 CMake 3.31.6。项目需要可用的 MinGW Make，输出须遵循 CMAKE_RUNTIME_OUTPUT_DIRECTORY。仅复制可执行产物及常见 MinGW 运行库，额外动态库和资源需手工核对。

## 数据库部署

拖入项目 → 选择网页入口 → 本地全栈 → 选择 FastAPI / Flask / Node.js 服务 → **数据库与资源**。默认「应用自行管理」不附带服务端程序。应用名决定用户数据目录。请为不同项目使用不同应用名，备份后再升级。

| 模式 | 初始数据 | 运行时行为 |
| --- | --- | --- |
| SQLite（Python 和 Node.js） | 空库、.db / .sqlite / .sqlite3 或 UTF-8 SQL | 生成快照并检查完整性，首次启动写入 app.sqlite3。后续不覆盖用户数据 |
| 独立 MySQL（FastAPI 和 Flask） | 可选 UTF-8 SQL，最大 8 MB | 随包附加 MySQL 运行文件与许可，仅监听 127.0.0.1 随机端口。首次创建 easypack 数据库并执行初始化 SQL，后续复用数据 |

- **构建预检** 会显示 SQLite 主文件大小和用户表数，或 MySQL 随包运行文件的数量与压缩前大小。预检只检查 SQL 的编码和基本内容，不会执行脚本。SQLite 使用只读主文件统计，存在 WAL 时请先关闭写入程序再构建。
- 预检会显示目标用户数据路径，若本机已有同名数据库，会提示检查应用名称。发布到另一台电脑前也请核对应用名。
- 必须显式选择已脱敏的模板。不会连接原数据库或复制原服务数据目录。SQLite SQL 不接受 ATTACH、DETACH、PRAGMA。MySQL SQL 应仅包含 easypack 库内的普通建表与数据语句，不能使用客户端 DELIMITER、切换其他库或管理员命令。导入失败后检查 seed-pending 和日志并备份，避免反复插入数据。没有自动迁移或升级现有库结构。
- MySQL 模式需要打包电脑提供 **MySQL Server 根目录**，内有 bin/mysqld.exe、运行库、share 和 LICENSE。此版本测试了 Windows x64 MySQL Server 9.0，目标机可能仍需 Microsoft Visual C++ 运行库。不把 MySQL 加入 EasyPack 自身安装包。仅分发用户选择的运行文件子集，插件、跨主版本升级等需另测。
- Python 后端应读取环境变量 DATABASE_URL。SQLite 同时支持 EASYPACK_DB_PATH，MySQL 同时提供 DB_HOST、DB_PORT、DB_USER、DB_PASSWORD、DB_NAME。MySQL 凭据每次启动随机生成，专用进程在闭窗时关闭。不要在日志输出环境变量。已硬编码其他连接地址的应用必须先改为读取上述变量。
- MySQL 数据和日志位于 %LOCALAPPDATA%/EasyPackApps/应用名/MySQL。支持应用级本地数据库，不会接管系统中已运行的数据库服务。分发前查阅 [Oracle MySQL 许可说明](https://www.mysql.com/about/legal/licensing/oem/)，确认有权分发、备齐许可和对应源码。项目 MIT 许可不适用于 MySQL。

## 构建前后

- 「构建预检」检查磁盘、入口、工具、清单版本冲突。仅静态分析扫描范围内最多 350 份 Python 文件，每份至多 256 KiB，建议可能不完整。仅勾选补充依赖后才按预置包名映射加入建议包，开工前核对清单。导入名不等于发行包名。
- 「数据库与资源」可添加项目内的普通文件和子目录，保留相对路径复制到主程序目录。不要重复添加已自动收集的文件。PNG / ICO 图标用于安装包和快捷方式，并用于 Python EXE 或网页窗口。不会修改已有 EXE 的图标。
- 可选启动检查会执行暂存程序。网页使用临时数据目录测试导航与服务启动；其他程序在 5 秒内正常退出或持续运行视为通过，然后停止测试进程。这不是沙箱，也不代表业务功能正确。仅对可信程序启用。
- 「最近项目」保存最近 10 个已确认的配置到 %LOCALAPPDATA%/EasyPack/recent.json，不保存数据库密码和自动运行授权，可在下次构建前修改。

## 审核与测试

扫描最深 4 层、最多 12000 项，跳过依赖、测试和常见生成目录。EXE 与网页目录会排除符号链接、点文件、node_modules、部分密钥及日志，过滤不能识别所有隐私数据。建议先查看 ZIP 内容再分发。生成产物仍需在干净系统验证。

在 Windows x64 的 PowerShell 中执行，需 Python 3.11 和 .NET Framework 4.x csc.exe。准备工具和隔离打包需要联网。运行全部测试请预装 Node.js、npm、MinGW g++ 和 WebView2 Runtime。先关闭窗口再继续执行后面的命令。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\windows\prepare.ps1
python main.py
python -m unittest discover -v
New-Item -ItemType Directory -Force .scratch | Out-Null
python -m tests.smoke_build
python -m tests.smoke_cmake
python -m tests.smoke_node
.\windows\release.ps1
```

准备脚本获取并校验 NSIS 与 WebView2 SDK，已有 SDK 可传 -WebSdk 参数。单元测试包含实际停止 Node 子进程树、界面和本地编译器测试。可在具备 flask、waitress 的环境运行 `python tests/smoke_flask.py`。安装 PyMySQL[rsa] 且本机有 MySQL Server 时，可在项目根的 .scratch 目录准备好后运行 `python -m tests.smoke_mysql`。可运行 `python -m tests.smoke_node` 检查 Node.js 和 SQLite 的首次启动及升级保留数据，或用 `python -m tests.smoke_build` 编译并运行前端、C++ 和 250 项清单的 Python 示例。发布脚本读取版本号生成桌面目录，运行冻结程序的依赖筛选和示例自检，最后构建安装包。生成目录不提交到 Git。

## 开源范围

原创源码采用 [MIT](LICENSE)。第三方运行库和编译器沿用各自许可，见 [组件说明](THIRD_PARTY.md) 与 licenses。向公众发布二进制之前需要核对对应源码、通知和实际随包文件。
