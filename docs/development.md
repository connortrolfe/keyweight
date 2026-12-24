# Working on Keyweight

## Run it from the source

You need Python 3.10 or newer with Tkinter.

**Windows.** Python from [python.org](https://www.python.org/downloads/) has everything:

```powershell
git clone https://github.com/connortrolfe/keyweight.git
cd keyweight
python -m keyweight
```

**Linux.** Tkinter and evdev come from your distribution: `python3-tk python3-evdev` on Debian, Ubuntu and Mint, `python3-tkinter python3-evdev` on Fedora, `tk python-evdev` on Arch. Then:

```bash
git clone https://github.com/connortrolfe/keyweight.git
cd keyweight
python3 -m keyweight
```

Your user needs access to the keyboard first: see [Do it by hand](setup-linux.md#do-it-by-hand).

## Tests

```bash
pip install pytest
python -m pytest        # on Windows: python -m pytest -s
```

Some tests need the real thing and are off by default:

| | What it does |
|---|---|
| `KEYWEIGHT_KERNEL_TESTS=1` (Linux) | Tests device handling with throwaway virtual keyboards. Safe on a computer in use |
| `KEYWEIGHT_REAL_KEYS=1` (Windows) | Types real keys, and checks what other programs see. Use a computer nobody is working on |
| `python tests/windows_app.py <folder>` | Uses the whole program on Windows and photographs it. Also types |
| `python3 tests/linux_app.py` | The same on Linux, without the photos. Takes over every keyboard, so it refuses to run if there is a real one |

GitHub runs all of them on every push.

## Build

```bash
pip install pyinstaller
python -m PyInstaller packaging/keyweight.spec    # Windows: dist/Keyweight.exe
packaging/build-linux.sh                          # Linux: dist/keyweight-<version>-linux-x86_64.tar.gz
```

A Linux build runs on systems with the same glibc or a newer one, so releases are built on Ubuntu 22.04.

## Release

1. Set the version in `keyweight/__init__.py`, and in the file names in the README and the setup guides.
2. Write `docs/releases/v<version>.md`.
3. Push a tag: `git tag v1.0.1 && git push origin v1.0.1`.

GitHub then builds both programs, tries them out, scans the Windows one, and publishes them with checksums and a signed build record.

## The look

The pictures in `keyweight/assets` are drawn by the scripts in `art/` from a design system that isn't public, so you can't redraw them from this repository alone. Nothing else needs it. `theme.json` lists where each control is on its sheet.
