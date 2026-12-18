"""
Build the app for the computer this runs on (Windows, Linux or macOS).

    python build.py                 # version "dev"
    python build.py --version 2.0.7

Steps: write version.py, download a static ffmpeg + ffprobe for this OS into
./bin, run PyInstaller (app.spec), then package into ./release:
    Windows  AI-Social-Video-Editor-<v>-windows-x64-setup.exe (Inno Setup) + portable .zip
    Linux    AI-Social-Video-Editor-<v>-linux-x64.tar.gz (with install.sh)
    macOS    AI-Social-Video-Editor-<v>-macos-<arch>.dmg

GitHub Actions runs this on all three (.github/workflows/release.yml).
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "AI Social Video Editor"
SLUG = "AI-Social-Video-Editor"
BIN = ROOT / "bin"
REL = ROOT / "release"

FFMPEG = {
    "windows": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    "linux": "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz",
    "macos-arm64": "https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release/{tool}.zip",
    "macos-x64": "https://ffmpeg.martin-riedl.de/redirect/latest/macos/amd64/release/{tool}.zip",
}


def osname():
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos-arm64" if platform.machine() == "arm64" else "macos-x64"
    return "linux"


def fetch(url, dest):
    print(f"  download {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "build"})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def get_ffmpeg(osn):
    exe = ".exe" if osn == "windows" else ""
    if (BIN / f"ffmpeg{exe}").exists() and (BIN / f"ffprobe{exe}").exists():
        return
    BIN.mkdir(exist_ok=True)
    tmp = ROOT / "build" / "ffdl"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    if osn.startswith("macos"):
        for tool in ("ffmpeg", "ffprobe"):
            z = tmp / f"{tool}.zip"
            fetch(FFMPEG[osn].format(tool=tool), z)
            zipfile.ZipFile(z).extract(tool, BIN)
    else:
        arc = tmp / ("ff.zip" if osn == "windows" else "ff.tar.xz")
        fetch(FFMPEG[osn], arc)
        if osn == "windows":
            zipfile.ZipFile(arc).extractall(tmp)
        else:
            with tarfile.open(arc) as t:
                t.extractall(tmp)
        for tool in ("ffmpeg", "ffprobe"):
            found = next(tmp.rglob(f"bin/{tool}{exe}"))
            shutil.copy2(found, BIN / f"{tool}{exe}")
    for tool in ("ffmpeg", "ffprobe"):
        p = BIN / f"{tool}{exe}"
        p.chmod(0o755)
        out = subprocess.run([str(p), "-version"], capture_output=True, text=True).stdout
        print("  " + out.splitlines()[0])


def mac_icon():
    """assets/icon.png -> build/icon.icns (macOS tools sips + iconutil)."""
    iconset = ROOT / "build" / "icon.iconset"
    shutil.rmtree(iconset, ignore_errors=True)
    iconset.mkdir(parents=True)
    for s in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            px = s * scale
            name = f"icon_{s}x{s}{'@2x' if scale == 2 else ''}.png"
            subprocess.run(["sips", "-z", str(px), str(px), str(ROOT / "assets" / "icon.png"),
                            "--out", str(iconset / name)], check=True, capture_output=True)
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ROOT / "build" / "icon.icns")],
                   check=True)


def package(osn, ver):
    REL.mkdir(exist_ok=True)
    dist = ROOT / "dist"
    if osn == "windows":
        folder = dist / NAME
        zip_path = REL / f"{SLUG}-{ver}-windows-x64-portable.zip"
        shutil.make_archive(str(zip_path.with_suffix("")), "zip", dist, NAME)
        iscc = shutil.which("iscc") or next(
            (str(p) for p in (Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
                              Path("C:/Program Files/Inno Setup 6/ISCC.exe")) if p.exists()), None)
        if iscc:
            subprocess.run([iscc, f"/DAppVersion={ver}", f"/DSourceDir={folder}",
                            f"/DOutputDir={REL}", f"/DOutputName={SLUG}-{ver}-windows-x64-setup",
                            str(ROOT / "packaging" / "windows" / "installer.iss")], check=True)
        else:
            print("  Inno Setup not found - made the portable zip only")
    elif osn == "linux":
        stage = ROOT / "build" / f"{SLUG}-{ver}-linux-x64"
        shutil.rmtree(stage, ignore_errors=True)
        shutil.copytree(dist / NAME, stage / "app", symlinks=True)
        for f in ("install.sh", "uninstall.sh", "README.txt"):
            shutil.copy2(ROOT / "packaging" / "linux" / f, stage / f)
        shutil.copy2(ROOT / "assets" / "icon.png", stage / "icon.png")
        with tarfile.open(REL / f"{stage.name}.tar.gz", "w:gz") as t:
            t.add(stage, arcname=stage.name)
    else:
        app = dist / f"{NAME}.app"
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=False)
        dmg_dir = ROOT / "build" / "dmg"
        shutil.rmtree(dmg_dir, ignore_errors=True)
        dmg_dir.mkdir(parents=True)
        subprocess.run(["ditto", str(app), str(dmg_dir / f"{NAME}.app")], check=True)
        os.symlink("/Applications", dmg_dir / "Applications")
        arch = osn.split("-")[1]
        subprocess.run(["hdiutil", "create", "-volname", NAME, "-srcfolder", str(dmg_dir),
                        "-ov", "-format", "UDZO", str(REL / f"{SLUG}-{ver}-macos-{arch}.dmg")],
                       check=True)
    for f in sorted(REL.iterdir()):
        print(f"  {f.name}  {f.stat().st_size / 1e6:.0f} MB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="dev")
    ap.add_argument("--skip-package", action="store_true")
    a = ap.parse_args()
    osn = osname()
    print(f"==> Building {NAME} {a.version} for {osn}")
    (ROOT / "version.py").write_text(
        "# Set automatically by the release build (GitHub Actions): MAJOR.MINOR from\n"
        "# the VERSION file, PATCH = the build number. Running from source shows \"dev\".\n"
        f'__version__ = "{a.version}"\n', encoding="utf-8")
    print("==> ffmpeg")
    get_ffmpeg(osn)
    if osn.startswith("macos"):
        mac_icon()
    print("==> PyInstaller")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "app.spec"],
                   cwd=ROOT, check=True)
    if not a.skip_package:
        print("==> Packaging")
        package(osn, a.version)


if __name__ == "__main__":
    main()
