# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = [
    ('profiles', 'profiles'),
]

# Collect scrapling submodules and data
hiddenimports = [
    'scrapling',
    'scrapling.core',
    'scrapling.fetchers',
    'scrapling.fetchers.requests',
    'scrapling.parser',
    'scrapling.spiders',
    'curl_cffi',
    'curl_cffi.requests',
    'keyring',
    'keyring.backends',
    'keyring.backends.Windows',
    'sqlalchemy.sql.default_comparator',
    'sqlalchemy.ext.baked',
    'PIL',
    'PIL.Image',
    'PIL.WebPImagePlugin',
    'PIL.JpegImagePlugin',
    'PIL.PngImagePlugin',
    'yaml',
    'pydantic',
    'pydantic_core',
    'browserforge',
    'browserforge.headers',
    'browserforge.bayesian_network',
    'apify_fingerprint_datapoints',
    'playwright',
    'playwright.sync_api',
]

hiddenimports += collect_submodules('scrapling')
hiddenimports += collect_submodules('playwright')
datas += collect_data_files('scrapling')
datas += collect_data_files('playwright')
# BrowserForge reads these runtime ZIP/JSON resources from its package.
datas += collect_data_files('browserforge')
datas += collect_data_files('apify_fingerprint_datapoints')
try:
    import patchright
    hiddenimports += collect_submodules('patchright')
    datas += collect_data_files('patchright')
except Exception:
    pass

a = Analysis(
    ['app/main.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Qt on Windows imports the unversioned Windows ICU API. Other packages may
# supply a version-suffixed ICU library with the same DLL filename.
import os
from pathlib import Path
if os.name == 'nt':
    windows_icu = Path(os.environ['SystemRoot']) / 'System32' / 'icuuc.dll'
    if windows_icu.is_file():
        a.binaries = [
            (dest, str(windows_icu), kind) if Path(dest).name.lower() == 'icuuc.dll'
            else (dest, source, kind)
            for dest, source, kind in a.binaries
        ]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='UniversalScraper',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='UniversalScraper',
)
