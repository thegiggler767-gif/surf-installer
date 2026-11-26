#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ "$(uname -s)" != Darwin ]]; then
  echo 'Build this package on a Mac. macOS is required for .app and .dmg output.' >&2
  exit 1
fi
PYTHON="${SURF_PYTHON:-$HOME/pythons/python/bin/python3.11}"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || true)"
fi
if [[ -z "$PYTHON" ]]; then
  echo 'Python 3 with Tkinter is required.' >&2
  exit 1
fi
"$PYTHON" -c 'import tkinter; root=tkinter.Tk(); root.withdraw(); root.update(); root.destroy()'
"$PYTHON" -m venv .build-venv
.build-venv/bin/python -m pip install --upgrade 'pyinstaller>=6,<7'
.build-venv/bin/python -m PyInstaller \
  --noconfirm --clean --windowed --name 'Surf Installer' \
  --osx-bundle-identifier local.surf.installer \
  --codesign-identity - \
  --distpath dist --workpath build --specpath build \
  surf_installer.py
APP="$PWD/dist/Surf Installer.app"
/usr/bin/codesign --force --deep --sign - "$APP"
/usr/bin/codesign --verify --deep --strict "$APP"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/surf-dmg.XXXXXX")"
trap 'rm -rf -- "$STAGE"' EXIT
/usr/bin/ditto "$APP" "$STAGE/Surf Installer.app"
ln -s "$HOME/Applications" "$STAGE/Applications"
mkdir -p "$HOME/Applications"
DMG="$PWD/dist/Surf-Installer.dmg"
# Build under a temporary output name; preserve the previous DMG on failure.
NEXT="$PWD/dist/Surf-Installer-next.dmg"
rm -f -- "$NEXT"
/usr/bin/hdiutil create -volname 'Surf Installer' -srcfolder "$STAGE" \
  -fs HFS+ -format UDZO -ov "$NEXT"
/usr/bin/hdiutil verify "$NEXT"
mv -f -- "$NEXT" "$DMG"
echo "Built: $APP"
echo "Built: $DMG"
