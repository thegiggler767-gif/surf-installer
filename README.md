# Surf Installer Classic

Restored the earlier version from Surf-Installer-Mac.zip, before the saved themes, custom buttons and Discord/Prism/Netflix additions. The application source matches that package except for a build-only --smoke-test entry point.

Download a DMG from [Releases](https://github.com/thegiggler767-gif/surf-installer/releases). Choose Intel or Apple Silicon for your Mac. Copy Surf Installer.app into your own ~/Applications folder. These builds require macOS 11 or newer.

## Build

Run `bash build.sh` on a Mac with Python and Tkinter. Output is dist/Surf Installer.app and dist/Surf-Installer.dmg. The original DMG format and build script are restored. Its Applications shortcut uses the builder's home path; on another computer, manually copy the app into your own ~/Applications folder.

## Verification

Run `python3 -m unittest discover -s . -v`. GitHub builds Intel and Apple Silicon DMGs and checks both source and bundled classic interface before publishing.

This is a rebuild of earlier source, not a byte-for-byte copy of a previously downloaded DMG. The build remains ad-hoc signed and is not Apple notarised; restoring earlier code cannot guarantee that Gatekeeper will accept a new download without approval.

The original install, backup, restore, locking and repair behaviour remains, including extended-attribute removal and potential ad-hoc re-signing of installed apps.
