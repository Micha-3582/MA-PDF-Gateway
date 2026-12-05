# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec für MA-PDF Gateway.

Baut einen one-folder Build (dist/MA-PDF-Gateway/), den der Inno-Setup-Installer
weiter verpackt. tkinterdnd2 + dessen tkdnd-DLLs werden automatisch eingesammelt;
das icon.ico wird mit ausgeliefert.

Build manuell:   pyinstaller --noconfirm pdf-gateway.spec
Komplett-Build:  .\build.ps1
"""
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = collect_data_files('tkinterdnd2')
datas += [('icon.ico', '.')]
# CHANGELOG mit ausliefern, damit der "Was ist neu"-Dialog daraus den
# vollständigen Verlauf öffnen kann.
datas += [('CHANGELOG.md', '.')]
# Lizenztext gehört zum ausgelieferten Programm (AGPL-3.0).
datas += [('LICENSE', '.')]

hiddenimports = collect_submodules('tkinterdnd2')
# pdf_gateway: alle Submodule explizit einsammeln. collect_submodules() wird
# zusätzlich aufgerufen, aber einzelne Module werden sicherheitshalber auch
# direkt gelistet – PyInstaller überspringt gelegentlich Module still, wenn
# beim Package-Walk ein Importfehler auftritt.
hiddenimports += collect_submodules('pdf_gateway')
hiddenimports += [
    'pdf_gateway.app',
    'pdf_gateway.about',
    'pdf_gateway.ai',
    'pdf_gateway.constants',
    'pdf_gateway.crash_handler',
    'pdf_gateway.editor_window',
    'pdf_gateway.file_tile',
    'pdf_gateway.image_ops',
    'pdf_gateway.logging_setup',
    'pdf_gateway.paths',
    'pdf_gateway.pdf_ops',
    'pdf_gateway.reorder_window',
    'pdf_gateway.settings',
    'pdf_gateway.util',
    'pdf_gateway.security',
    'pdf_gateway.single_instance',
    'pdf_gateway.version_check',
    'pdf_gateway.widgets',
    'pdf_gateway.whats_new',
]
# keyring wird dynamisch geladen (Backend-Discovery via Entry-Points). Wir
# bundlen die Windows-Backends explizit, sonst findet keyring im frozen
# Build kein Backend und fällt auf den In-Memory-Fallback zurück.
hiddenimports += collect_submodules('keyring')
hiddenimports += [
    'keyring.backends.Windows',
    'keyring.backends.fail',
    'keyring.backends.null',
    'win32ctypes.pywin32',
    'win32ctypes.pywin32.pywintypes',
    'win32ctypes.pywin32.win32cred',
]
datas += collect_data_files('keyring')

# Excludes: schwere ML/Daten-Pakete, die im Python-Environment liegen, aber
# von dieser App nicht benoetigt werden. Wenn google-genai oder ein anderes
# Modul sie via optional-import referenziert, schleppt PyInstaller sie sonst
# mit (mehrere hundert MB extra).
EXCLUDED_MODULES = [
    'torch', 'torchvision', 'torchaudio',
    'bitsandbytes',
    'transformers', 'tokenizers', 'sentencepiece',
    'sklearn', 'scikit-learn',
    'pandas',
    'scipy',
    'matplotlib',
    'cv2', 'opencv-python',
    'sympy',
    'IPython', 'ipython', 'jupyter', 'notebook',
    'nbformat', 'nbconvert',
    'tensorflow', 'keras',
    'tensorboard',
    'onnx', 'onnxruntime',
    'pyarrow',
    'h5py',
]

a = Analysis(
    ['pdf-gateway.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDED_MODULES,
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
    name='MA-PDF-Gateway',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,           # UPX-Komprimierung weglassen – kollidiert oft mit Virenscannern
    console=False,       # Windowed-Modus, keine Console im Hintergrund
    disable_windowed_traceback=False,
    icon='icon.ico',
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='MA-PDF-Gateway',
)
