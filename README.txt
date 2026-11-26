SURF INSTALLER

This package contains the complete Python app and a Mac build script.
It does not contain a prebuilt .app or .dmg. Those require macOS.

BUILD ON YOUR MAC
1. Extract this ZIP.
2. Open Terminal and type cd followed by a space.
3. Drag the extracted SurfInstaller folder into Terminal. Press Return.
4. Run:
   bash build.sh

The script uses ~/pythons/python/bin/python3.11 if available, otherwise
python3. To select another Python:
   SURF_PYTHON=/absolute/path/to/python3 bash build.sh

Python must have working Tkinter. The build installs free PyInstaller into
an isolated local environment. Internet is required on the first build.
No admin password or Apple Developer account is required for building.

OUTPUT
  dist/Surf Installer.app
  dist/Surf-Installer.dmg

The DMG uses HFS+ and compressed UDZO format. Its Applications shortcut
points to the builder's personal Applications folder. On another Mac,
copy the app manually into that user's ~/Applications folder.
The app is built for the current Python architecture, not automatically
for both Intel and Apple Silicon. Older macOS compatibility depends on
Python, Tk and the Mac used to build it; HFS+ alone does not guarantee it.

RUN THE SOURCE WITHOUT BUILDING
  ~/pythons/python/bin/python3.11 surf_installer.py

CHANGES
Plain Tk interface with a larger header, rounded application panel,
light/dark palettes, more padding and button hover states.
DMG installation now remounts the image after inspection and keeps it
mounted until copying finishes. Worker threads no longer read the Tk
checkbox directly. Cancelled installs report the actual completed count.
Roblox download temporary files are cleaned up afterward.

EXISTING BEHAVIOUR RETAINED
The supplied install, backup, restore, locking and automatic repair
functions remain. The supplied code removes extended attributes and
may ad-hoc re-sign installed applications, and Cleanup ejects all detected
mounted disk images. Locking can prevent normal app updates. Re-signing
can break software that relies on its original signature. An installer
stub is not reliably distinguishable from a full app by its Info.plist.
These inherited behaviours were not redesigned in this UI update.

LIMITS AND VALIDATION
Python syntax and build-script syntax were checked on Linux. GUI rendering,
actual macOS installation, Roblox download, signing and DMG creation have
not been tested here. PyInstaller includes Python/Tk, but does not bake in
system fonts or guarantee a fix for every blank-window issue.
Ad-hoc signing is not Apple notarization and does not guarantee Gatekeeper
acceptance. Use macOS Privacy & Security approval for trusted builds.
The installer cannot override organisation management or app restrictions.

VERSION 2 UPDATE
See README.md for the new theme selector, clearer buttons, Discord and Prism
quick downloads, Netflix browser shortcut and public GitHub publishing command.
