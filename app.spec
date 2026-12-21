# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for Windows, Linux and macOS. Run through build.py, which
# first puts ffmpeg + ffprobe for this OS in ./bin.
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

NAME = "AI Social Video Editor"
ROOT = Path(SPECPATH)
EXT = ".exe" if sys.platform == "win32" else ""

binaries = [(str(ROOT / "bin" / f"ffmpeg{EXT}"), "."), (str(ROOT / "bin" / f"ffprobe{EXT}"), ".")]
datas = [(str(ROOT / "assets" / "fonts"), "assets/fonts"),
         (str(ROOT / "assets" / "icon.png"), "assets"),
         (str(ROOT / "assets" / "khaya_fbank.npz"), "assets")]
hiddenimports = ["anthropic", "languages", "moments", "styles", "music", "ghana_asr", "version",
                 "voiceover", "model_store", "job_progress", "ui_html", "server", "updater", "api_docs"]
datas += collect_data_files("cv2")
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "webview",
            "kokoro_onnx", "espeakng_loader", "phonemizer"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
if sys.platform == "win32":
    hiddenimports += ["clr"]
excludes = ["matplotlib", "tkinter", "_tkinter", "torch", "tensorflow", "PyQt5", "PySide2", "PySide6"]
if sys.platform != "linux":
    excludes += ["PyQt6"]

a = Analysis(["app.py"], pathex=[str(ROOT)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=excludes, noarchive=False)
if sys.platform == "linux":
    # Don't ship the build machine's own system libraries (C++ runtime, graphics, fonts,
    # glib, X11/Wayland). Every desktop Linux already has them, and newer distros
    # (Arch, Fedora...) crash at start when an old copy shadows theirs: Mesa's GPU
    # drivers fail to load against an old libstdc++, and Qt WebEngine aborts.
    # Copies bundled inside pip wheels (renamed with a hash, e.g. libxcb-5ddf6756.so)
    # come from other folders and are kept.
    import re
    SYSTEM_LIB = re.compile(
        r"^lib(stdc\+\+|gcc_s|GL|GLX|GLdispatch|EGL|OpenGL|gbm|drm|glapi|X11|X11-xcb|xcb[-\w]*|"
        r"xkbcommon[-\w]*|xkbfile|wayland-[\w]+|fontconfig|freetype|harfbuzz|png16|"
        r"glib-2\.0|gio-2\.0|gobject-2\.0|gmodule-2\.0|gthread-2\.0|pcre2?-?[\w]*|dbus-1|"
        r"z|expat|ffi|Xext|Xrender|Xi|Xfixes|Xau|Xdmcp|bsd|md|selinux|mount|blkid|udev)\.so")
    def from_system(src):
        return src.startswith(("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/"))
    dropped = [d for d, s, t in a.binaries if from_system(s) and SYSTEM_LIB.match(Path(d).name)]
    a.binaries = [b for b in a.binaries if not (from_system(b[1]) and SYSTEM_LIB.match(Path(b[0]).name))]
    print("not bundling system libraries:", ", ".join(sorted(dropped)))
pyz = PYZ(a.pure)
icon = str(ROOT / "assets" / ("icon.ico" if sys.platform == "win32" else "icon.png"))
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False,
          upx=False, icon=icon if sys.platform != "darwin" else None,
          argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=NAME)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{NAME}.app", icon=str(ROOT / "build" / "icon.icns"),
                 bundle_identifier="com.adamu3k.aisocialvideoeditor",
                 info_plist={"NSHighResolutionCapable": True,
                             "CFBundleShortVersionString": open(ROOT / "version.py").read().split('"')[1],
                             "LSMinimumSystemVersion": "11.0"})
