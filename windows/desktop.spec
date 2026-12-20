from pathlib import Path
root = Path(SPECPATH).parent
a = Analysis([str(root / "main.py")], pathex=[str(root)])
# Only ship the Widgets stack. In particular, do not pull in the unrelated
# virtual keyboard and PDF plugins via Qt's default image/plugin discovery.
def needed(entry):
    path = Path(entry[0])
    if path.name.lower().startswith(("qt6virtualkeyboard", "qtvirtualkeyboard", "qt6pdf",
                                     "qpdf.", "qt6qml", "qt6quick")):
        return False
    return "qml" not in path.parts

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EasyPack", console=False,
          upx=False, icon=str(root / "build/easypack.ico"))
coll = COLLECT(exe, list(filter(needed, a.binaries)), list(filter(needed, a.datas)),
               upx=False, name="EasyPack")
