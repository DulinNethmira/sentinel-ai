# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for SENTINEL AI (Windows x64 desktop bundle)."""

from __future__ import annotations

from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
SRC_MAIN = ROOT / "src" / "sentinel_ai" / "main.py"
ICON_PATH = ROOT / "packaging" / "sentinel_ai.ico"

hidden = [
    *collect_submodules("sentinel_ai"),
    *collect_submodules("keyring.backends"),
    "google.genai",
    "cv2",
    "numpy",
    "pyaudiowpatch",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
]

a = Analysis(
    [str(SRC_MAIN)],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ROOT / "src" / "sentinel_ai" / "ui" / "assets"), "sentinel_ai/ui/assets"),
    ],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "pytest",
        "ruff",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SENTINEL_AI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ICON_PATH) if ICON_PATH.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SENTINEL_AI",
)
