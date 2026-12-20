# 参与 EasyPack

请先查看 [README](README.md) 和 [安全说明](SECURITY.md)。欢迎提交小范围、可复现的修复、示例和翻译。

1. Fork 仓库，在独立分支开发。使用 Windows x64 和 Python 3.11 创建虚拟环境。
2. 安装 `requirements.txt`，运行 `.\windows\prepare.ps1`。运行完整测试需 Node.js、npm、MinGW 和 WebView2。
3. 为改动增加最小复现和回归测试。请保持扫描阶段只读，新增构建命令必须受强制停止机制管理。
4. 执行 `python -m unittest discover -v` 和 `git diff --check`。界面改动请附不含私人目录的截图。涉及运行时的改动请注明实际测试的系统、工具和入口类型。
5. 提交 PR 时说明用户遇到的问题、变更范围、验证结果和已知限制。请勿提交构建产物、令牌、私有依赖地址或真实数据库。

Changes are welcome in English or Chinese. Keep pull requests focused and include reproduction steps and test results. New contributions use the project's MIT license.
