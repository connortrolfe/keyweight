#!/bin/sh
# Builds dist/keyweight and packs it with its installer into dist/keyweight-<version>-linux-x86_64.tar.gz.
# Needs Python 3.10 or newer with Tkinter, evdev and PyInstaller. The result runs on systems with the same
# glibc or a newer one, so public builds are made on an old system (see .github/workflows/release.yml).
set -e
cd "$(dirname "$0")/.."

python3 -m PyInstaller --clean --noconfirm packaging/keyweight.spec
version=$(python3 -c "import keyweight; print(keyweight.__version__)")
name="keyweight-$version-linux-$(uname -m)"
rm -rf "dist/$name"
mkdir "dist/$name"
cp dist/keyweight packaging/install.sh packaging/keyweight.desktop LICENSE "dist/$name/"
cp keyweight/assets/icon-256.png "dist/$name/keyweight.png"
tar -C dist --owner=0 --group=0 -czf "dist/$name.tar.gz" "$name"
rm -rf "dist/$name"
echo "dist/$name.tar.gz"
