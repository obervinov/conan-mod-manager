# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the Windows app: one windowed exe, `ConanModManager.exe`.
# Built in CI by obervinov/_templates python-windows-exe.yaml, locally by build.bat.
# conan_mm/assets (window icon) is bundled as data; the same .ico is the exe icon.

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('conan_mm/assets/icon.ico', 'conan_mm/assets'), ('conan_mm/assets/icon.png', 'conan_mm/assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ConanModManager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='conan_mm/assets/icon.ico',
)
