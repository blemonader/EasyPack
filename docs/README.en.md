# EasyPack for Windows

[中文](../README.md) · [Contributing](../CONTRIBUTING.md) · [MIT](../LICENSE)

EasyPack 0.5.0 is a Windows x64 preview with a Chinese desktop UI. Drop a trusted project into the window, review the detected entry point and dependencies, then create a per-user NSIS installer or a portable ZIP.

![Desktop workspace](workspace.png)

## Run from source

Use Windows x64 with Python 3.11 and the .NET Framework 4.x C# compiler. The preparation script downloads NSIS and the WebView2 SDK and checks the expected hashes. Web apps require the WebView2 Runtime.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\windows\prepare.ps1
python main.py
```

Try **体验示例** for the static demo or **全栈示例** for FastAPI with SQLite. Choose **构建预检** to review and **开始打包** to build. Use **强制停止** to stop a running job. **保存配置** writes portable settings to `easypack.json`. **构建历史** shows the last 50 local build attempts. Build time and size estimates use prior successful runs.

## Supported projects

- Python desktop apps use an isolated venv and PyInstaller. The dependency picker supports up to 50 direct requirements. Review dynamic imports manually.
- Static HTML, Vite or Vue CLI builds can use a local FastAPI, Flask or Node.js service, or forward `/api` requests to an existing HTTPS backend. Backend code needs to follow the documented entry-point convention.
- SQLite snapshots work with all three local backends. A private MySQL instance requires FastAPI or Flask and an existing local MySQL Server distribution. PostgreSQL and schema migrations are outside this release.
- Single-file C++, single-target CMake projects with MinGW and existing Windows release directories are supported.

Only build trusted projects. Builds can execute scripts, install dependencies, download tools and optionally run the staged program. Inspect the output before sharing. Read [third-party notices](../THIRD_PARTY.md) before redistributing any binaries.

Run `python -m unittest discover -v` with Node.js, npm and MinGW on PATH. Use `.\windows\release.ps1` to build the desktop directory, run the frozen example check and compile the installer.
