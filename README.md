# Surf Installer

A plain Tk macOS installer for your personal `~/Applications` folder.

## Features

- Large, high contrast, canvas-drawn buttons with hover and keyboard focus.
- Saved System, Ocean, Purple, Forest and Light colour themes.
- Quick download and installation for Roblox Player, Discord and Prism Launcher.
- Open Netflix in your browser. Netflix does not offer a native macOS download.
- Inspect local DMGs, choose applications and install them.
- Original backup, restore, unlock and repair tools.

Downloads come from publisher endpoints. Discord chooses an Apple Silicon or Intel
request to match the current Python process. Prism resolves the latest universal
macOS ZIP from the official PrismLauncher GitHub repository. Publisher availability,
macOS requirements and GitHub API rate limits can affect downloads.

## Run on your Mac

Use a Python installation with working Tkinter:

```sh
python3 surf_installer.py
```

## Build an app and DMG

```sh
bash build.sh
```

If your Python is in a different location:

```sh
SURF_PYTHON=/absolute/path/to/python3 bash build.sh
```

Output is `dist/Surf Installer.app` and `dist/Surf-Installer.dmg`.
Building needs internet for the free PyInstaller dependency. No administrator
password or Apple Developer account is needed for the build. macOS is required.
The bundle is ad-hoc signed, not notarized. macOS may require explicit approval.
The build targets the current Python architecture, not both architectures.

The compressed HFS+ DMG includes an Install.command helper that copies the app into the recipient's ~/Applications folder without an administrator password. It refuses to overwrite an existing installation. CI builds require macOS 11 or newer.

## Publish a new public GitHub repository

Install GitHub CLI from https://cli.github.com and run:

```sh
bash publish-public.sh
```

The script asks you to sign in if necessary, then creates a **new public**
`surf-installer` repository under your signed-in account and pushes the project.
If that name already exists, choose another:

```sh
bash publish-public.sh surf-installer-mac
```

The script uses a local Git identity and GitHub noreply email if no identity is
configured. It never changes an existing repository's visibility.

The GitHub workflow can be run from **Actions → Build and release Mac DMGs → Run workflow**. It builds separate Intel and Apple Silicon DMGs, runs source and bundled GUI theme smoke tests, then publishes the DMGs and SHA-256 checksums in Releases. It also runs for pushed `v*` tags. Standard public GitHub-hosted runners are used.

## Checks

```sh
python3 -m unittest discover -s . -v
```

Worker tests use mocks and do not download or install applications. Python and
shell syntax checks passed on Linux. Actual macOS GUI appearance, installs,
signing and DMG generation still need testing on a Mac.

## Inherited installer behaviour

The original installer removes extended attributes, may ad-hoc re-sign installed
apps, locks copies and attempts repairs. These can interfere with signatures or
normal app updates. Cleanup ejects all detected disk images, not just images
mounted by Surf. Keep this in mind before using these tools. The installer does
not override organisation management or device restrictions.

Prism Launcher and Minecraft have their own account and system requirements.
Netflix playback requires a supported browser and an appropriate Netflix account.
Third-party apps are not included in this repository or ZIP.
