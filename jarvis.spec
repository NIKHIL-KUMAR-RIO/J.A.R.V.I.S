# -*- mode: python ; coding: utf-8 -*-
import sys
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

hidden_imports = [
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.QtMultimedia',
    'PyQt6.QtMultimediaWidgets',
    'PyQt6.QtNetwork',
    'win32com.client',
    'win32api',
    'win32con',
    'win32gui',
    'wmi',
    'sounddevice',
    'cv2',
    'numpy',
    'PIL',
    'psutil',
    'uvicorn',
    'fastapi',
    'google.genai',
] + collect_submodules('actions') + collect_submodules('plugins') + collect_submodules('core') + collect_submodules('gui')

datas = [
    ('core/face_model.obj', 'core'),
    ('core/prompt.txt', 'core'),
    ('assets', 'assets'),
    ('config', 'config'),
    ('plugins', 'plugins'),
    ('actions', 'actions'),
    ('models', 'models'),
]

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'unittest'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='JARVIS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='assets/jarvis.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='JARVIS',
)
