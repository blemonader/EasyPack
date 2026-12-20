# EasyPack third-party software

The MIT license in LICENSE applies to original EasyPack code only. It does not relicense any runtime, tool or application built with EasyPack.

- Python 3.11 on Windows, Python Software Foundation and contributors. See licenses/Python.txt in the binary distribution and https://www.python.org/downloads/source/.
- PySide6, Shiboken6 and dynamically loaded Qt 6.11.2 libraries, copyright The Qt Company Ltd and contributors. This build uses the LGPLv3 option for the included Qt modules. See licenses/LGPL-3.0-only.txt and licenses/GPL-3.0-only.txt. No changes to Qt are intended. Matching sources are available from https://download.qt.io/official_releases/QtForPython/pyside6/ and https://download.qt.io/archive/qt/6.11/6.11.2/submodules/ and upstream tags v6.11.2 at https://code.qt.io/cgit/. To relink, replace compatible shared libraries in _internal/PySide6 and _internal/shiboken6 or rebuild from the supplied scripts using your own PySide6 wheels. Modification and reverse engineering to debug those changes are permitted.
- Python packaging, copyright the packaging contributors. The distribution includes the license files in licenses/packaging. Project source at https://github.com/pypa/packaging.
- PyInstaller bootloader, GPL with a special exception. See https://pyinstaller.org/en/stable/license.html and the source at https://github.com/pyinstaller/pyinstaller.
- NSIS 3.13, including its stub and compression components. See _internal/tools/nsis-3.13/COPYING and https://nsis.sourceforge.io/.
- Microsoft WebView2 SDK 1.0.2903.40. See LICENSE.txt and NOTICE.txt under _internal/tools/web and in generated web packages. Microsoft Edge WebView2 Runtime is a separate system component.

Before publishing binary releases, provide access to the matching third-party source code and required notices alongside the binaries. The upstream links above identify the projects and do not replace the distributor's source provision obligations. Review the exact files of each build, including transitive dependencies. Projects packaged with this tool may have their own licensing and disclosure requirements.
