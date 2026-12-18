# Chess Lab for Android

## The app (recommended)

Download **ChessLab.apk** from the newest release on this repository's Releases page and install it (allow your browser to install apps when Android asks). Everything runs inside the app: the board, both Python engines and Stockfish. No Termux needed.

When a newer version is published, the app offers it when you open it: tap Download, then open the file to install it over the old one. Your saved positions and engine ideas are kept.

Every push to `main` builds a new APK with GitHub Actions (`.github/workflows/android.yml`). The build needs the `CHESSLAB_KEY` Actions secret, which unlocks the signing key in `android/release.jks.enc`, so every version installs over the last one.

## Windows

Download **ChessLab-Windows-x64.zip** from the same release, extract it, and double-click **ChessLab.exe** in the ChessLab folder. It opens in your browser. Built by the same workflow with PyInstaller (`desktop/ChessLab.spec`).

## Termux edition

This ZIP contains the complete board and both Python UCI engines. Native Stockfish is installed for your phone by Termux. This is not an APK: Termux runs the engines, and your browser displays the board. No PC or network server is required after installation.

## Install once

1. Install Termux from an official source listed at https://github.com/termux/termux-app#installation (for example F-Droid).
2. Download `ChessLab-Android.zip` to your phone's Downloads folder.
3. Open Termux and run `termux-setup-storage`. Allow storage access when Android asks.
4. Run these commands in Termux:

```sh
pkg install -y unzip
unzip ~/storage/downloads/ChessLab-Android.zip -d ~
cd ~/ChessLab-Android
bash install.sh
bash start.sh
```

5. Open **http://127.0.0.1:8765/** in Chrome or another browser on the same phone. You can bookmark it or use your browser's Add to home screen option if available.

### Or install straight from GitHub

```sh
pkg install -y git
git clone https://github.com/Dragaba7/chesslab ~/ChessLab-Android
cd ~/ChessLab-Android
bash install.sh
bash start.sh
```

## Start again

Open Termux and run:

```sh
cd ~/ChessLab-Android
bash start.sh
```

`start.sh` first checks GitHub for a newer Chess Lab (the address is in `update-source.txt`) and installs it, then starts the board. Without a connection it starts the version you have. Your saved positions and engine ideas live in the browser and are kept. If the repository is private, put a GitHub token with read-only Contents access in a file named `.update-token` in this folder.

Keep Termux running while using the board. Close app in the page footer shuts down the engines. The home-screen/browser link only opens the board; it does not start Termux. Android can stop background apps, so reopen Termux if the board disconnects.

The piece palette is always visible. Tap a piece in the palette, then tap one or more squares to add copies. Move returns to moving existing pieces; Erase removes pieces. Choose Side to move before calculating. Use Threads 2 and Hash 128 MB initially on a phone, then increase them if performance and temperature are comfortable.

## Compatibility and verification

Prepared from the tested Windows app and its same UCI search code, with a small Android hardware-query fallback in `android_compat/sitecustomize.py`. This Android package has NOT been executed on an Android device in this workspace. If Android denies memory queries, a conservative 2 GiB budgeting fallback may appear instead of measured RAM. Actual performance and battery use depend on your phone.

The official Termux Stockfish package currently specifies version 19 and architecture-specific Android builds: https://github.com/termux/termux-packages/blob/master/packages/stockfish/build.sh . Termux installs its current package version; future repository updates may change it. Dependencies need internet during initial installation. The installed app can subsequently calculate offline.

GNU GPL v3 or later. Project source is included directly. Chess artwork is from python-chess; its corresponding source is under `source`. Third-party notices are included in THIRD_PARTY.md. Stockfish is downloaded separately through Termux, not bundled as a Windows executable.
