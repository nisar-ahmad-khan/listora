# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Listora (Windows + Linux, onedir layout).

Build from the repo root:

    pyinstaller --noconfirm --clean listora.spec

Output: dist/Listora/Listora[.exe] plus a _internal folder with the
bundled libraries and data. Zip/share the whole dist/Listora folder —
the executable needs its _internal folder next to it.

The legacy Selenium automation (main.py, helpers/) is deliberately
excluded: the packaged app is the local listing manager only.
"""

import os

from PyInstaller.utils.hooks import collect_data_files

# SPECPATH is provided by PyInstaller and points at this file's folder
# (the repo root), so the spec works from any working directory and on
# any machine without absolute paths.
ROOT = SPECPATH  # noqa: F821 - injected by PyInstaller

datas = collect_data_files("customtkinter") + [
    (os.path.join(ROOT, "csvs"), "csvs"),
]

a = Analysis(
    [os.path.join(ROOT, "desktop_app.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=[
        # SQLAlchemy loads its SQLite dialect dynamically.
        "sqlalchemy.dialects.sqlite",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Legacy Facebook automation — must never ship in the app.
        "selenium",
        "helpers",
        "main",
        # Heavy packages the app does not use.
        "matplotlib",
        "numpy",
        "pandas",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Listora",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX off: compressed executables trigger antivirus false positives.
    upx=False,
    console=False,  # windowed app, no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # To add an icon later: save a multi-size .ico as assets/listora.ico
    # and set icon=os.path.join(ROOT, "assets", "listora.ico").
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Listora",
)
