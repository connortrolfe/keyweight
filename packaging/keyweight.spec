# -*- mode: python ; coding: utf-8 -*-
# Packs Keyweight into one file with PyInstaller: dist/keyweight, or dist/Keyweight.exe.
#   python -m PyInstaller packaging/keyweight.spec

import os
import re
import sys

from PyInstaller.depend.bindepend import get_imports

WINDOWS = sys.platform == 'win32'
REPO = os.path.dirname(SPECPATH)
with open(os.path.join(REPO, 'keyweight', '__init__.py'), encoding='utf-8') as f:
    VERSION = re.search(r'__version__ = "(.+)"', f.read()).group(1)


def linked_only(binaries):
    """
    Keep the Python modules and the libraries they link to, directly or not.

    PyInstaller packs every Tcl package it finds. On Arch that includes
    graphviz, which nothing here loads and which drags in some 25 MB of video
    codecs.
    """
    by_name = {dest: (dest, source, kind) for dest, source, kind in binaries}
    waiting = [dest for dest, _source, kind in binaries if kind == 'EXTENSION' or dest.startswith('libpython')]
    kept = set()
    while waiting:
        dest = waiting.pop()
        if dest in by_name and dest not in kept:
            kept.add(dest)
            waiting += [name for name, _path in get_imports(by_name[dest][1])]
    return [entry for dest, entry in by_name.items() if dest in kept]


def version_resource():
    """Return what Windows shows under Properties, Details."""
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )
    numbers = tuple(int(n) for n in VERSION.split('.')) + (0,)
    texts = {
        'FileDescription': 'Keyweight', 'ProductName': 'Keyweight', 'OriginalFilename': 'Keyweight.exe',
        'FileVersion': VERSION, 'ProductVersion': VERSION, 'LegalCopyright': 'MIT License, connortrolfe',
    }
    return VSVersionInfo(ffi=FixedFileInfo(filevers=numbers, prodvers=numbers), kids=[
        StringFileInfo([StringTable('040904B0', [StringStruct(k, v) for k, v in texts.items()])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])]),
    ])


a = Analysis(
    ['entry.py'],
    pathex=[REPO],
    datas=[(os.path.join(REPO, 'keyweight', 'assets'), 'assets')],
    hiddenimports=[] if WINDOWS else ['evdev', 'evdev.ecodes', 'evdev._ecodes', 'evdev.uinput'],
    # asyncio (through evdev) and hashlib both do without these; nothing here uses the network.
    excludes=['ssl', '_ssl', '_hashlib'],
)
if not WINDOWS:
    a.binaries = linked_only(a.binaries)
    a.datas = [entry for entry in a.datas if 'graphviz' not in entry[0]]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name='Keyweight' if WINDOWS else 'keyweight',
    console=not WINDOWS,
    # Compressed programs look more like malware to virus scanners.
    upx=False,
    icon=os.path.join(SPECPATH, 'keyweight.ico') if WINDOWS else None,
    version=version_resource() if WINDOWS else None,
)
