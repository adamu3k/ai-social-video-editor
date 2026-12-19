"""
One-click updates, for every way the app can be installed.

  source / server (a git checkout)  git pull from GitHub + update the Python packages,
                                    then restart
  Windows installer                 download the new setup .exe and run it silently
                                    (it reopens the app when done)
  Linux .tar.gz install (~/.local)  download the new .tar.gz and run its install.sh
  Linux .deb install (/opt)         download the new .deb and install it (asks for your
                                    password through pkexec)
  Mac .app                          download the new .dmg and replace the app

`status` is shared with the page, which polls it while an update runs.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

REPO = "adamu3k/ai-social-video-editor"
ROOT = Path(__file__).resolve().parent
status = {"running": False, "step": "", "pct": 0, "error": "", "done": False, "restart": False}


def _set(**kw):
    status.update(kw)


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-social-video-editor",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _git(*args, timeout=120):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                          timeout=timeout)


def install_kind():
    if not getattr(sys, "frozen", False):
        return "git" if (ROOT / ".git").exists() and shutil.which("git") else "source"
    exe = Path(sys.executable).resolve()
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "mac"
    if str(exe).startswith("/opt/"):
        return "deb"
    return "linux"


def _key(v):
    return [int(x) for x in v.split(".") if x.isdigit()]


def check(current):
    """-> {ok, kind, current, latest, newer, notes, url, behind}"""
    kind = install_kind()
    out = {"ok": True, "kind": kind, "current": current}
    try:
        rel = _get(f"https://api.github.com/repos/{REPO}/releases/latest")
        out.update(latest=rel.get("tag_name", "").lstrip("v"), release=rel.get("tag_name", "").lstrip("v"),
                   url=rel.get("html_url", ""),
                   notes=(rel.get("body") or "")[:1500],
                   assets={a["name"]: a["browser_download_url"] for a in rel.get("assets", [])})
    except Exception as e:
        out.update(ok=False, error=f"Couldn't reach GitHub ({e}).")
        return out
    if kind == "git":
        f = _git("fetch", "--quiet", "origin")
        if f.returncode == 0:
            br = _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "main"
            n = _git("rev-list", "--count", f"HEAD..origin/{br}").stdout.strip()
            out["behind"] = int(n or 0)
            out["newer"] = out["behind"] > 0
            out["latest"] = f"{out['behind']} new change(s) on GitHub" if out["behind"] else out["latest"]
        else:
            out["newer"] = False
            out["error"] = "git fetch failed: " + (f.stderr.strip() or "?")
    else:
        out["newer"] = current == "dev" or _key(out["latest"]) > _key(current)
    out.pop("assets", None) if kind == "git" else None
    return out


def _asset(assets, kind):
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    want = {"windows": "windows-x64-setup.exe", "linux": "linux-x64.tar.gz",
            "deb": "linux-x64.deb", "mac": f"macos-{arch}.dmg"}[kind]
    for name, url in assets.items():
        if name.endswith(want):
            return name, url
    raise RuntimeError(f"The latest release has no {want} download.")


def _download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-social-video-editor"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if total:
                _set(pct=int(90 * got / total), step=f"Downloading {got >> 20} of {total >> 20} MB")


def _apply(current, requirements):
    kind = install_kind()
    if kind == "source":
        raise RuntimeError("This copy isn't a git checkout: download the new version from GitHub.")
    if kind == "git":
        _set(step="Getting the new code from GitHub (git pull)", pct=20)
        r = _git("pull", "--ff-only", timeout=300)
        if r.returncode:
            raise RuntimeError("git pull failed: " + (r.stderr.strip() or r.stdout.strip())
                               + "  (local changes? commit or stash them first)")
        try:                       # remember which release this code is now (see version.py)
            tag = _get(f"https://api.github.com/repos/{REPO}/releases/latest").get("tag_name", "").lstrip("v")
            if tag:
                (ROOT / ".release-version").write_text(tag + "\n")
        except Exception:
            pass
        _set(step="Updating Python packages", pct=60)
        req = ROOT / requirements
        if req.exists():
            p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(req)],
                               capture_output=True, text=True, timeout=1800)
            if p.returncode:
                raise RuntimeError("pip install failed: " + p.stderr.strip()[-400:])
        return {"restart": "self"}
    info = check(current)
    if not info.get("ok"):
        raise RuntimeError(info.get("error", "update check failed"))
    rel = _get(f"https://api.github.com/repos/{REPO}/releases/latest")
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
    name, url = _asset(assets, kind)
    tmp = Path(tempfile.mkdtemp(prefix="aisve-update-"))
    dest = tmp / name
    _set(step=f"Downloading {name}", pct=1)
    _download(url, dest)
    _set(step="Installing", pct=92)
    exe = Path(sys.executable).resolve()
    if kind == "windows":
        # Inno Setup closes this app, installs, then reopens it (see installer.iss)
        subprocess.Popen([str(dest), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                          "/CLOSEAPPLICATIONS"], close_fds=True)
        return {"restart": "installer"}
    if kind == "linux":
        with tarfile.open(dest) as t:
            t.extractall(tmp, filter="data")
        folder = next(p for p in tmp.iterdir() if p.is_dir())
        r = subprocess.run(["bash", str(folder / "install.sh")], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("install.sh failed: " + r.stderr.strip()[-400:])
        return {"restart": "relaunch", "exe": str(exe)}
    if kind == "deb":
        cmd = ["pkexec", "apt-get", "install", "-y", str(dest)] if shutil.which("pkexec") else None
        r = subprocess.run(cmd, capture_output=True, text=True) if cmd else None
        if not r or r.returncode:
            subprocess.Popen(["xdg-open", str(dest)])
            raise RuntimeError("Couldn't install it automatically, so the .deb was opened: "
                               "click Install there, then reopen the app.")
        return {"restart": "relaunch", "exe": str(exe)}
    if kind == "mac":
        mnt = tmp / "mnt"
        subprocess.run(["hdiutil", "attach", "-nobrowse", "-quiet", "-mountpoint", str(mnt),
                        str(dest)], check=True)
        try:
            new_app = next(mnt.glob("*.app"))
            bundle = exe.parents[2]                     # .../X.app/Contents/MacOS/exe
            old = bundle.with_name(bundle.name + ".old")
            shutil.rmtree(old, ignore_errors=True)
            bundle.rename(old)
            subprocess.run(["ditto", str(new_app), str(bundle)], check=True)
            shutil.rmtree(old, ignore_errors=True)
        finally:
            subprocess.run(["hdiutil", "detach", "-quiet", str(mnt)])
        return {"restart": "relaunch", "exe": str(bundle), "open": True}
    raise RuntimeError(f"Don't know how to update a '{kind}' install.")


def start(current, requirements="requirements.txt", on_done=None):
    """Run the update in the background; the page polls `status`."""
    if status["running"]:
        return False
    _set(running=True, step="Starting", pct=0, error="", done=False, restart=False)

    def go():
        try:
            res = _apply(current, requirements)
            _set(step="Updated. Restarting...", pct=100, done=True, restart=True)
            if on_done:
                on_done(res)
        except Exception as e:
            _set(error=str(e), done=True)
        finally:
            _set(running=False)
    threading.Thread(target=go, daemon=True).start()
    return True


def relaunch_desktop(res):
    """After a desktop update: start the new version and leave."""
    time.sleep(1.5)
    how = res.get("restart")
    if how == "installer":
        os._exit(0)
    if how == "self":
        subprocess.Popen([sys.executable, *sys.argv], close_fds=True)
        os._exit(0)
    if how == "relaunch":
        if res.get("open"):
            subprocess.Popen(["open", "-n", res["exe"]])
        else:
            subprocess.Popen([res["exe"]], close_fds=True, start_new_session=True)
        os._exit(0)
