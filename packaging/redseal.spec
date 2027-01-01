# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Redseal (100% offline Windows --onedir build)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

spec_dir = Path(SPECPATH).resolve()
root_dir = spec_dir.parent
icon_file = spec_dir / "redseal.ico"

hiddenimports = [
    *collect_submodules("argon2"),
    *collect_submodules("_argon2_cffi_bindings"),
    *collect_submodules("cryptography.hazmat.primitives.ciphers"),
]

binaries = [
    *collect_dynamic_libs("argon2"),
    *collect_dynamic_libs("_argon2_cffi_bindings"),
    *collect_dynamic_libs("cryptography"),
]

# Exclude networking, web, QML, and other unused Qt modules so the offline
# build stays compact and never even bundles Qt6Network.dll.
excludes = [
    "PySide6.QtNetwork",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebSockets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "tkinter",
    "pytest",
]

a = Analysis(
    [str(root_dir / "redseal" / "__main__.py")],
    pathex=[str(root_dir)],
    binaries=binaries,
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Extra guarantee: strip Qt6Network.dll even if pulled in indirectly.
a.binaries = [b for b in a.binaries if "qt6network" not in b[0].lower()]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Redseal",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_file) if icon_file.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Redseal",
)
