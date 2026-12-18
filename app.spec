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
hiddenimports = ["anthropic", "languages", "moments", "styles", "music", "ghana_asr", "version"]
datas += collect_data_files("cv2")
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "webview"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
if sys.platform == "win32":
    hiddenimports += ["clr"]
excludes = ["matplotlib", "tkinter", "_tkinter", "torch", "tensorflow", "PyQt5", "PySide2", "PySide6"]
if sys.platform != "linux":
    excludes += ["PyQt6"]

a = Analysis(["app.py"], pathex=[str(ROOT)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=excludes, noarchive=False)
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
