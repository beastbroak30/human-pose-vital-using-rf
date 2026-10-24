# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for RuView Vitals.

Build (from D:\\Ruview_v1\\app):

    uv run pyinstaller --noconfirm --clean ruview_vitals.spec

Output: dist/RuViewVitals.exe (single file, no console window).

Notes
-----
* Only ``PySide6-Essentials`` is installed, so no WebEngine/3D plugins can be
  dragged in accidentally.
* ``console=False``: the app reports everything in its own diagnostics pane.
  Use ``--console`` on the command line during debugging if you want stdout.
"""

from pathlib import Path

APP_NAME = "RuViewVitals"
ROOT = Path(SPECPATH).resolve()
ICON = ROOT / "assets" / "ruview.ico"

a = Analysis(
    [str(ROOT / "src" / "ruview_vitals" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[],
    hiddenimports=[
        # pyserial discovers ports at runtime.
        "serial.tools.list_ports_windows",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuick3D",
        "PySide6.Qt3DCore",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.is_file() else None,
)
