# PyInstaller spec for Lawlite Studio. Run from the repository root:  pyinstaller --noconfirm --clean build/lawlite.spec
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = os.path.join(ROOT, "app")
datas = [(os.path.join(APP, "assets"), "assets"), (os.path.join(APP, "docs"), "docs"),
         (os.path.join(APP, "catalog.json"), "."), (os.path.join(APP, "project_info.json"), ".")]
binaries, hidden = [], []
for pkg in ("ddgs", "primp"):
    try:
        d, b, h = collect_all(pkg); datas += d; binaries += b; hidden += h
    except Exception:
        pass
hidden += collect_submodules("lxml") + ["markdown.extensions.tables", "markdown.extensions.sane_lists", "markdown.extensions.nl2br",
                                        "PySide6.QtSvg", "PySide6.QtMultimedia", "cryptography.fernet"]
a = Analysis([os.path.join(APP, "main.py")], pathex=[APP], datas=datas, binaries=binaries, hiddenimports=hidden, excludes=["tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LawliteStudio", icon=os.path.join(APP, "assets", "icon.ico"), console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="LawliteStudio")
