"""
AI Social Video Editor - Windows app
====================================
One window: pick a video, choose options, click Make Videos, then review and
approve every post before anything goes online.

Run from source:  python app.py
Build the .exe:   build_exe.bat
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

APP_NAME = "AI Social Video Editor"

# ---- make bundled ffmpeg findable and hide console windows ------------------

if getattr(sys, "frozen", False):
    BASE = Path(sys._MEIPASS)
    os.environ["PATH"] = str(BASE) + os.pathsep + os.environ.get("PATH", "")
    if sys.platform.startswith("linux"):
        # the Linux build carries Qt's web view; its sandbox can't run from a bundle
        os.environ.setdefault("PYWEBVIEW_GUI", "qt")
        os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
else:
    BASE = Path(__file__).resolve().parent

if os.name == "nt":                     # no black console flashing for ffmpeg calls
    _orig_popen_init = subprocess.Popen.__init__

    def _quiet_popen_init(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | 0x08000000
        _orig_popen_init(self, *args, **kwargs)
    subprocess.Popen.__init__ = _quiet_popen_init

# a windowed .exe has no console: give libraries somewhere harmless to write
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, io.StringIO())

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
# plain downloads: they resume, and the Download buttons can show progress
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("PYTHONWARNINGS", "ignore")

try:                                   # the server version has no window
    import webview                     # noqa: E402
except Exception:                      # pragma: no cover
    webview = None
import social_editor                   # noqa: E402
import languages                       # noqa: E402
import moments                         # noqa: E402
import music as music_finder           # noqa: E402
import voiceover                       # noqa: E402
import model_store                     # noqa: E402
import styles                          # noqa: E402
from version import __version__        # noqa: E402
import approve_and_post                # noqa: E402
import postiz                          # noqa: E402

# ---- settings (API keys, recent projects) ------------------------------------

if os.name == "nt":
    SETTINGS_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
else:                                   # Linux (Omarchy etc.): ~/.config/ai-social-video-editor
    SETTINGS_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))         / "ai-social-video-editor"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"


def load_settings():
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(s):
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")


def apply_keys(s):
    for env, key in (("ANTHROPIC_API_KEY", "anthropic_key"),):
        if s.get(key):
            os.environ[env] = s[key]
        elif os.environ.get(env) and s.get(f"_{key}_set_by_app"):
            os.environ.pop(env, None)

# ---- video preview (for trimming) ---------------------------------------------


class MediaServer:
    """Serves the videos, thumbnails and voice samples the page shows, on
    127.0.0.1 only, with seeking, and only from folders the app opened."""

    def __init__(self):
        import secrets
        from http.server import ThreadingHTTPServer
        self.token = secrets.token_urlsafe(12)
        self.roots = set()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def allow(self, path):
        self.roots.add(Path(path).resolve())

    def url(self, path):
        import urllib.parse
        p = Path(path).resolve()
        self.allow(p.parent if p.is_file() else p)
        return (f"http://127.0.0.1:{self.srv.server_address[1]}/{self.token}/f/"
                f"{urllib.parse.quote(str(p).replace(os.sep, '/'))}?v={int(p.stat().st_mtime)}")

    def _ok(self, p):
        return any(p == r or r in p.parents for r in self.roots)

    def _handler(self):
        import mimetypes
        import re
        import urllib.parse
        from http.server import BaseHTTPRequestHandler
        media = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                pre = f"/{media.token}/f/"
                path = self.path.split("?")[0]
                if not path.startswith(pre):
                    return self._no(404)
                raw = urllib.parse.unquote(path[len(pre):])
                if os.name == "nt":
                    raw = raw.replace("/", os.sep)
                elif not raw.startswith("/"):
                    raw = "/" + raw
                f = Path(raw).resolve()
                if not media._ok(f) or not f.is_file():
                    return self._no(404)
                size = f.stat().st_size
                start, end = 0, size - 1
                m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
                if m and (m.group(1) or m.group(2)):
                    if m.group(1):
                        start = int(m.group(1))
                        end = int(m.group(2)) if m.group(2) else size - 1
                    else:
                        start = max(0, size - int(m.group(2)))
                else:
                    m = None
                end = min(end, size - 1)
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206 if m else 200)
                self.send_header("Content-Type", mimetypes.guess_type(f.name)[0]
                                 or "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(end - start + 1))
                if m:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                with open(f, "rb") as fh:
                    fh.seek(start)
                    left = end - start + 1
                    try:
                        while left > 0:
                            chunk = fh.read(min(1 << 20, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)
                    except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                        pass

            def _no(self, code):
                self.send_response(code)
                self.end_headers()
        return H


def ffprobe_secs(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


def thumb_for(folder, rel):
    """A small JPG from 1 s into the video, made once and kept in <project>/.thumbs."""
    src = Path(folder) / rel
    out = Path(folder) / ".thumbs" / (Path(rel).stem + ".jpg")
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(exist_ok=True)
        t = min(1.0, max(0.0, ffprobe_secs(src) / 3))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(src),
                        "-frames:v", "1", "-vf", "scale=360:-2", str(out)], timeout=60)
    return out if out.exists() else None


# ---- log capture --------------------------------------------------------------


class LogSink(io.TextIOBase):
    def __init__(self, job):
        self.job = job

    def write(self, s):
        if s:
            with self.job["lock"]:
                self.job["log"] += s
        return len(s)

    def flush(self):
        pass

def progress_of(log):
    """Percent done, read from the editor's log (same rule as the page's bar)."""
    import re
    total = 0
    m = re.search(r"Rendering FULL video \((\d+) file", log)
    if m:
        total += int(m.group(1))
    m = re.search(r"SHORT clips -> (\d+) file", log)
    if m:
        total += int(m.group(1))
    if not total:
        stages = ["Trimming", "Cutting silences", "Transcribing", "Finding the best",
                  "Choosing highlight", "Tracking", "Recording the AI voice"]
        return max([0] + [(i + 1) * 3 for i, st in enumerate(stages) if st in log])
    return int(20 + 80 * log.count("[ok]") / total)

# ---- the API the page calls ---------------------------------------------------


class Api:
    def __init__(self):
        self._window = None
        self._job = {"running": False, "log": "", "done": False, "error": "",
                    "folder": "", "lock": threading.Lock()}
        self._server = None
        self._media = MediaServer()
        self.out_root = None            # server: projects go in one folder
        self._settings = load_settings()
        for old in ("ayrshare_key", "_ayrshare_key_set_by_app"):   # no longer used
            self._settings.pop(old, None)
        save_settings(self._settings)
        apply_keys(self._settings)

    # navigation
    def go_home(self):
        if self._server:
            self._server.shutdown()
            self._server = None
        self._window.load_html(MAIN_HTML)

    # dialogs
    def pick_video(self):
        r = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False,
            file_types=("Video files (*.mp4;*.mov;*.mkv;*.webm;*.avi;*.m4v)",
                        "All files (*.*)"))
        return r[0] if r else ""

    def preview_url(self, path):
        """URL the page's video player can play, for picking trim/cut times."""
        if not path or not Path(path).exists():
            return ""
        return self._media.url(path)

    def pick_audio(self):
        r = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False,
            file_types=("Audio files (*.mp3;*.wav;*.m4a;*.aac;*.ogg;*.flac;*.wma)",
                        "All files (*.*)"))
        return r[0] if r else ""

    def pick_image(self):
        r = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False,
            file_types=("Images (*.png;*.jpg;*.jpeg;*.webp)", "All files (*.*)"))
        return r[0] if r else ""

    def pick_end_file(self):
        r = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False,
            file_types=("Images and videos (*.png;*.jpg;*.jpeg;*.webp;*.mp4;*.mov;*.webm;*.mkv)",
                        "All files (*.*)"))
        return r[0] if r else ""

    # options the page builds its lists from
    def choices(self):
        return {"styles": styles.choices(), "languages": languages.choices(),
                "kinds": moments.KINDS, "content_kinds": moments.CONTENT_KINDS,
                "voice": voiceover.choices(), "version": __version__}

    # background music from the web
    def suggest_music(self, content, words):
        try:
            extra = [w for w in (words or "").replace(",", " ").split() if w][:2]
            return {"ok": True, "tracks": music_finder.suggest(content or "talk", extra)}
        except Exception as e:
            return {"ok": False, "error": f"Couldn't reach the free music sites ({e}). "
                                          "Check the internet, or choose your own music file."}

    def use_music(self, track):
        try:
            return {"ok": True, "path": music_finder.download(track), "credit": track["credit"]}
        except Exception as e:
            return {"ok": False, "error": f"Download failed: {e}"}

    def pick_folder(self):
        r = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return r[0] if r else ""

    def open_path(self, path):
        if path and Path(path).exists():
            if os.name == "nt":
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", str(path)])

    # settings
    def get_settings(self):
        s = self._settings
        return {"anthropic_key": bool(s.get("anthropic_key") or os.environ.get("ANTHROPIC_API_KEY")),
                "recent": [r for r in s.get("recent", []) if Path(r).exists()][:6],
                "postiz_status": s.get("postiz_status"),
                "postiz_url": s.get("postiz_url", ""),
                "postiz_key": bool(s.get("postiz_key")),
                "last_options": s.get("last_options")}


    def set_key(self, which, value):
        value = (value or "").strip()
        name = {"anthropic": "anthropic_key"}[which]
        if value:
            self._settings[name] = value
            self._settings[f"_{name}_set_by_app"] = True
        else:
            self._settings.pop(name, None)
        save_settings(self._settings)
        apply_keys(self._settings)
        return self.get_settings()

    def set_postiz(self, url, key):
        """Save the Postiz address (blank = Postiz cloud) and, if given, a new key,
        then check the connection straight away."""
        self._settings["postiz_url"] = (url or "").strip()
        if (key or "").strip():
            self._settings["postiz_key"] = key.strip()
        save_settings(self._settings)
        return self.test_postiz() if self._settings.get("postiz_key") else \
            {"ok": False, "error": "Paste your Postiz API key too (Postiz: Settings > Developers > Public API)."}

    def clear_postiz(self):
        for k in ("postiz_url", "postiz_key", "postiz_status"):
            self._settings.pop(k, None)
        save_settings(self._settings)
        return self.get_settings()

    def test_postiz(self):
        import time as _t
        api, ui, key = postiz.load_config()
        if not api:
            return {"ok": False, "error": "Save your Postiz API key first."}
        try:
            ch = postiz.list_channels(api, key, fresh=True)
            st = {"ok": True, "api": api, "ui": ui, "at": int(_t.time()),
                  "channels": [{"name": c["name"], "identifier": c["identifier"],
                                "picture": c.get("picture", ""), "disabled": c["disabled"],
                                "supported": c["supported"]} for c in ch]}
        except postiz.PostizError as e:
            msg = str(e)
            low = msg.lower()
            if "401" in low or "unauthor" in low or "forbidden" in low:
                msg += "  -  The API key was refused: copy it again from Postiz > Settings > Developers."
            elif "404" in low or "not found" in low:
                msg += ("  -  Nothing answered at that address. Use the address you open Postiz "
                        "with (e.g. https://postiz.example.com); the app adds /api/public/v1 itself.")
            elif "timed out" in low or "refused" in low or "name or service" in low or "getaddrinfo" in low:
                msg += "  -  Postiz can't be reached: is the server running and the address right?"
            st = {"ok": False, "api": api, "ui": ui, "at": int(_t.time()), "error": msg}
        self._settings["postiz_status"] = st
        save_settings(self._settings)
        return st

    # ---- dashboard -------------------------------------------------------------
    def setup_status(self):
        s = self._settings
        whisper = [m for m in ("base", "small", "medium") if model_store.is_ready(f"whisper-{m}")]
        ga = model_store.is_ready("khaya")
        return {"claude": bool(s.get("anthropic_key") or os.environ.get("ANTHROPIC_API_KEY")),
                "postiz": s.get("postiz_status") if s.get("postiz_key") else None,
                "voice": voiceover.is_ready(), "whisper": whisper, "ghana": ga,
                "version": __version__}

    # ---- AI models ---------------------------------------------------------------
    def models(self):
        return model_store.status()

    def download_models(self, ids):
        """ids: a list of model ids, "needed" or "all"."""
        if ids == "needed":
            ids = list(model_store.NEEDED)
        elif ids == "all":
            ids = list(model_store.MODELS)
        return model_store.start(ids or [])

    def check_update(self):
        import updater
        return updater.check(__version__)

    def apply_update(self):
        """The Update button: get and install the newest version, then restart."""
        import updater
        ok = updater.start(__version__, "requirements.txt", on_done=self._after_update)
        return {"ok": ok}

    def update_status(self):
        import updater
        return dict(updater.status)

    def _after_update(self, res):
        import updater
        if self._job["running"]:            # never cut a video in half: restart later
            updater.status["step"] = "Updated. Close and reopen the app to use the new version."
            return
        updater.relaunch_desktop(res)

    def open_url(self, url):
        import webbrowser
        if url.startswith("https://"):
            webbrowser.open(url)

    # ---- projects -------------------------------------------------------------
    def _project_folders(self):
        seen, out = set(), []
        for f in self._settings.get("recent", []):
            p = Path(f)
            if str(p) not in seen and (p / "posts.json").exists():
                seen.add(str(p))
                out.append(p)
        return out

    def _project_summary(self, folder):
        plan = json.loads((folder / "posts.json").read_text(encoding="utf-8"))
        state = approve_and_post.load_state(folder)
        try:
            items = approve_and_post.build_queue(folder)
        except Exception:
            items = []
        files = [f for it in items for f in dict.fromkeys(it["files"].values())]
        thumb = ""
        if files:
            pick = next((f for f in files if f.startswith("SHORTS/")), files[0])
            t = thumb_for(folder, pick)
            thumb = self._media.url(t) if t else ""
        made = plan.get("made") or (folder / "posts.json").stat().st_mtime
        return {"folder": str(folder), "name": plan.get("name") or folder.name.removesuffix("_social"),
                "made": made, "content": plan.get("content", ""), "thumb": thumb,
                "full": any(it["id"] == "full" for it in items),
                "shorts": sum(1 for it in items if it["id"] != "full"),
                "approved": sum(1 for v in state.values() if v.get("status") in ("approved", "posted")),
                "posted": sum(1 for v in state.values() if v.get("status") == "posted"),
                "title": plan["full"].get("title", "")}

    def projects(self):
        out = []
        for f in self._project_folders():
            try:
                out.append(self._project_summary(f))
            except Exception:
                continue
        return out

    def add_project(self):
        p = self.pick_folder()
        if not p:
            return {"ok": False}
        if not (Path(p) / "posts.json").exists():
            return {"ok": False, "error": "That folder wasn't made by this app (no posts.json in it)."}
        self._remember(p)
        return {"ok": True, "folder": p}

    def forget_project(self, folder):
        self._settings["recent"] = [r for r in self._settings.get("recent", []) if r != folder]
        save_settings(self._settings)
        return True

    def _remember(self, folder):
        recent = [str(folder)] + [r for r in self._settings.get("recent", []) if r != str(folder)]
        self._settings["recent"] = recent[:60]
        save_settings(self._settings)

    def project(self, folder):
        folder = Path(folder)
        try:
            items = approve_and_post.build_queue(folder)
        except Exception as e:
            return {"ok": False, "error": f"Can't read this project: {e}"}
        state = approve_and_post.load_state(folder)
        plan = json.loads((folder / "posts.json").read_text(encoding="utf-8"))
        clips = {f"short{i}": c for i, c in enumerate(plan.get("clips", []), 1)}
        out = []
        for it in items:
            shapes = {}
            for plat, rel in it["files"].items():
                shapes.setdefault(rel, []).append(plat)
            vids = []
            for rel, plats in shapes.items():
                f = folder / rel
                if not f.exists():
                    continue
                t = thumb_for(folder, rel)
                vids.append({"rel": rel, "url": self._media.url(f), "thumb": self._media.url(t) if t else "",
                             "secs": round(ffprobe_secs(f), 1), "platforms": plats,
                             "shape": rel.rsplit("_", 1)[-1].removesuffix(".mp4"),
                             "has_original": (folder / ".originals" / Path(rel).name).exists()})
            c = clips.get(it["id"], {})
            out.append({**it, "videos": vids, "status": state.get(it["id"], {}).get("status", "new"),
                        "moment": c.get("moment", ""), "kind_tag": c.get("kind", ""),
                        "range": [c.get("start"), c.get("end")] if c else None})
        out.sort(key=lambda x: (x["id"] != "full", -(x.get("score") or 0)))
        return {"ok": True, "folder": str(folder), "items": out,
                "summary": self._project_summary(folder), "source": plan.get("source", "")}

    def _backup(self, f):
        orig = f.parent.parent / ".originals" / f.name
        if not orig.exists():
            orig.parent.mkdir(exist_ok=True)
            import shutil
            shutil.copy2(f, orig)

    def trim_clip(self, folder, rel, start, end):
        """Cut a finished video down to start..end (seconds). The first edit keeps
        the original in <project>/.originals so it can be restored."""
        f = (Path(folder) / rel).resolve()
        if not f.exists():
            return {"ok": False, "error": "The video file is gone."}
        start, end = float(start), float(end)
        if end - start < 1:
            return {"ok": False, "error": "Keep at least 1 second."}
        self._backup(f)
        tmp = f.with_suffix(".trim.mp4")
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(f),
                            "-t", f"{end - start:.3f}", "-c:v", "libx264", "-preset", "fast",
                            "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                            str(tmp)], capture_output=True, text=True)
        if r.returncode or not tmp.exists():
            tmp.unlink(missing_ok=True)
            return {"ok": False, "error": "ffmpeg: " + (r.stderr.strip().splitlines() or ["failed"])[-1]}
        os.replace(tmp, f)
        return {"ok": True, "url": self._media.url(f), "secs": round(ffprobe_secs(f), 1)}

    def restore_clip(self, folder, rel):
        f = (Path(folder) / rel).resolve()
        orig = f.parent.parent / ".originals" / f.name
        if not orig.exists():
            return {"ok": False, "error": "No original kept for this video."}
        import shutil
        shutil.copy2(orig, f)
        orig.unlink()
        return {"ok": True, "url": self._media.url(f), "secs": round(ffprobe_secs(f), 1)}

    def voice_sample(self, text, voice):
        """Make a short WAV so the page can play the voice before using it."""
        import tempfile
        try:
            out = Path(tempfile.gettempdir()) / f"aisve_voice_{voice}.wav"
            voiceover.synth(text or "This is how your voiceover will sound.", out, voice, log=lambda *a: None)
            return {"ok": True, "url": self._media.url(out)}
        except Exception as e:
            return {"ok": False, "error": f"Voice failed: {e}"}

    def add_voice(self, folder, rel, text, voice, volume=100):
        """Lay a Kokoro voiceover over the start of a finished video; the video's own
        sound is pushed down while the voice speaks."""
        import tempfile
        f = (Path(folder) / rel).resolve()
        if not f.exists():
            return {"ok": False, "error": "The video file is gone."}
        try:
            wav = Path(tempfile.gettempdir()) / f"aisve_vo_{os.getpid()}.wav"
            voiceover.synth(text, wav, voice, log=lambda *a: None)
        except Exception as e:
            return {"ok": False, "error": f"Voice failed: {e}"}
        self._backup(f)
        has_a = "audio" in subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type",
             "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout
        vol = max(0.0, float(volume)) / 100
        vx = (f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={vol:.2f},"
              f"adelay=300|300,apad[vx]")
        if has_a:
            graph = (vx + ";[vx]asplit=2[v1][sc];[0:a]aformat=sample_rates=48000:channel_layouts=stereo[o];"
                     "[o][sc]sidechaincompress=threshold=0.01:ratio=12:attack=20:release=500[bd];"
                     "[bd][v1]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1:LRA=11[a]")
        else:
            graph = vx + ";[vx]loudnorm=I=-14:TP=-1:LRA=11[a]"
        tmp = f.with_suffix(".vo.mp4")
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-i", str(wav),
                            "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                            str(tmp)], capture_output=True, text=True)
        wav.unlink(missing_ok=True)
        if r.returncode or not tmp.exists():
            tmp.unlink(missing_ok=True)
            return {"ok": False, "error": "ffmpeg: " + (r.stderr.strip().splitlines() or ["failed"])[-1]}
        os.replace(tmp, f)
        return {"ok": True, "url": self._media.url(f)}

    def update_item(self, folder, item_id, title, caption, hashtags):
        """Save edited text for one video into the project (posts.json)."""
        p = Path(folder) / "posts.json"
        plan = json.loads(p.read_text(encoding="utf-8"))
        target = plan["full"] if item_id == "full" else plan["clips"][int(item_id[5:]) - 1]
        target["title"] = title.strip() or target["title"]
        target["caption"] = caption
        target["hashtags"] = [t if t.startswith("#") else "#" + t for t in hashtags.split() if t]
        p.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"ok": True}

    # editing job
    def start(self, opts):
        if self._job["running"]:
            return {"ok": False, "error": "A video is already being made."}
        video = opts.get("video", "")
        if not video or not Path(video).exists():
            return {"ok": False, "error": "Choose a video first."}
        # your trim and scene cuts (checked here so mistakes show right away)
        trim = []
        try:
            t0 = (opts.get("trim_start") or "").strip()
            t1 = (opts.get("trim_end") or "").strip()
            cuts = (opts.get("cuts") or "").strip()
            s0 = social_editor.parse_time(t0) if t0 else 0.0
            s1 = social_editor.parse_time(t1) if t1 else None
            if s1 is not None and s1 - s0 < 1:
                raise ValueError("the end must be at least 1 second after the start")
            parsed = social_editor.parse_cuts(cuts)
        except ValueError as e:
            return {"ok": False, "error": f"Trim / cut: {e}"}
        if t0:
            trim += ["--start", t0]
        if t1:
            trim += ["--end", t1]
        if parsed:
            trim += ["--cut", cuts]
        mode = "highlights" if opts.get("shorts") == "highlights" else "parts"
        argv = [video, "--shorts", mode, "--clips", str(int(opts.get("clips", 3))),
                "--clip-min", str(int(opts.get("clip_min", 20))),
                "--clip-max", str(int(opts.get("clip_max", 60))),
                "--model", opts.get("model", "small")]
        plats = opts.get("platforms") or []
        if not plats:
            return {"ok": False, "error": "Tick at least one platform."}
        argv += ["--platforms", *plats] + trim
        if self.out_root:
            Path(self.out_root).mkdir(parents=True, exist_ok=True)
            argv += ["--out", str(Path(self.out_root) / (Path(video).stem + "_social"))]
        for flag, key in (("--keep-silence", "keep_silence"), ("--no-captions", "no_captions"),
                          ("--no-title", "no_title"), ("--no-tracking", "no_tracking")):
            if opts.get(key):
                argv.append(flag)
        if (opts.get("music") or "").strip():
            if not Path(opts["music"]).exists():
                return {"ok": False, "error": "The music file can't be found. Choose it again."}
            argv += ["--music-volume", str(float(opts.get("music_volume", 15)))]
            if not opts.get("duck", True):
                argv.append("--no-duck")
        for flag, key in (("--title", "title"), ("--hook", "hook"),
                          ("--caption", "caption"), ("--hashtags", "hashtags"),
                          ("--language", "language"), ("--music", "music"),
                          ("--music-credit", "music_credit"), ("--content", "content"),
                          ("--caption-style", "caption_style"), ("--captions-in", "captions_in"),
                          ("--moments", "moments")):
            if (opts.get(key) or "").strip():
                argv += [flag, opts[key].strip()]
        vmode = opts.get("voiceover") or "none"
        if vmode != "none":
            if vmode == "script" and not (opts.get("vo_script") or "").strip():
                return {"ok": False, "error": "Write the voiceover script, or choose another voiceover option."}
            argv += ["--voiceover", vmode, "--voice", opts.get("voice") or voiceover.DEFAULT_VOICE,
                     "--vo-volume", str(float(opts.get("vo_volume") or 100))]
            if (opts.get("vo_script") or "").strip():
                argv += ["--vo-script", opts["vo_script"].strip()]
        logo = (opts.get("logo") or "").strip()
        if logo:
            if not Path(logo).exists():
                return {"ok": False, "error": "The logo file can't be found. Choose it again."}
            argv += ["--logo", logo, "--logo-pos", opts.get("logo_pos") or "top-right",
                     "--logo-size", str(float(opts.get("logo_size") or 12))]
        end = opts.get("end_mode") or "none"
        if end != "none":
            argv += ["--end-screen", end, "--end-secs", str(float(opts.get("end_secs") or 4)),
                     "--end-text", (opts.get("end_text") or "Thanks for watching").strip(),
                     "--end-handle", (opts.get("end_handle") or "").strip()]
            if end == "file":
                ef = (opts.get("end_file") or "").strip()
                if not ef or not Path(ef).exists():
                    return {"ok": False, "error": "Choose the image or video for the end screen."}
                argv += ["--end-file", ef]
        # remember choices (not the video or its text) for next time
        self._settings["last_options"] = {k: opts.get(k) for k in (
            "platforms", "shorts", "clips", "clip_min", "clip_max", "model", "language",
            "keep_silence", "no_captions", "no_title", "no_tracking",
            "music", "music_volume", "duck", "music_credit", "content", "caption_style",
            "captions_in", "moments", "logo", "logo_pos", "logo_size", "end_mode",
            "end_secs", "end_text", "end_handle", "end_file", "voiceover", "voice", "vo_volume")}
        save_settings(self._settings)
        import time as _t
        import uuid
        self._job.update(running=True, done=False, error="", folder="", log="",
                         id=uuid.uuid4().hex[:12], started=_t.time(), finished=None,
                         video=video, callback=(opts.get("callback_url") or "").strip())
        threading.Thread(target=self._run, args=(argv,), daemon=True).start()
        return {"ok": True}

    def _run(self, argv):
        sink = LogSink(self._job)
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                folder = social_editor.main(argv)
            self._job["folder"] = str(folder)
            self._remember(folder)
        except SystemExit as e:
            self._job["error"] = str(e) or "Stopped."
        except Exception as e:
            self._job["error"] = f"{type(e).__name__}: {e}"
            sink.write("\n" + traceback.format_exc())
        finally:
            import time as _t
            self._job["running"] = False
            self._job["done"] = True
            self._job["finished"] = _t.time()
            cb = getattr(self, "on_job_done", None)
            if cb:
                threading.Thread(target=cb, args=(self.job_info(),), daemon=True).start()

    def job_info(self, log=False):
        """The current / last job, for the API."""
        with self._job["lock"]:
            j = {k: self._job.get(k) for k in ("id", "running", "done", "error", "folder",
                                               "started", "finished", "video")}
            if log:
                j["log"] = self._job["log"]
            j["progress"] = progress_of(self._job["log"]) if j["running"] else (100 if j["done"] and not j["error"] else 0)
        j["status"] = ("running" if j["running"] else "failed" if j["error"]
                       else "done" if j["done"] else "idle")
        return j

    def poll(self):
        with self._job["lock"]:
            return {k: self._job[k] for k in ("running", "log", "done", "error", "folder")}

    # approval
    def open_approval(self, folder):
        try:
            if self._server:
                self._server.shutdown()
            self._server, url, _items = approve_and_post.start_server(folder)
        except SystemExit as e:
            return {"ok": False, "error": str(e)}
        self._window.load_url(url)
        return {"ok": True}

# ---- the main page --------------------------------------------------------------


from ui_html import MAIN_HTML        # noqa: E402  (the page is in ui_html.py)


def _stop_children():
    """Closing the window ends any video still being made, including its ffmpeg."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(os.getpid())],
                           capture_output=True, timeout=10)
        else:
            subprocess.run(["pkill", "-TERM", "-P", str(os.getpid())],
                           capture_output=True, timeout=10)
    except Exception:
        pass


def main():
    # Mac (and Windows) start helper processes by re-running this program; without this
    # each helper would open another window and the real job would wait forever.
    import multiprocessing
    multiprocessing.freeze_support()
    # hidden test mode:  "AI Social Video Editor.exe" --cli <logfile> <editor args...>
    if len(sys.argv) > 2 and sys.argv[1] == "--cli":
        with open(sys.argv[2], "w", encoding="utf-8") as log, \
                contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                print("RESULT:", social_editor.main(sys.argv[3:]))
            except BaseException:
                traceback.print_exc()
        return
    # server version:  "AI Social Video Editor" --server [--port 8765] [--data DIR] ...
    if len(sys.argv) > 1 and sys.argv[1] == "--server":
        import server
        return server.main(sys.argv[2:], app_module=sys.modules[__name__])
    api = Api()
    if "--get-models" in sys.argv[1:]:     # ticked in the installer
        api.download_models("needed")
    window = webview.create_window(f"{APP_NAME} {__version__}", html=MAIN_HTML, js_api=api,
                                   width=1180, height=860, min_size=(960, 680))
    api._window = window

    def on_closing():
        if api._job["running"]:
            ok = window.create_confirmation_dialog(
                "A video is still being made",
                "Closing now stops it and the videos won't be finished. Close anyway?")
            if not ok:
                return False      # keep the window open
        return True
    window.events.closing += on_closing
    webview.start(private_mode=False)
    if api._job["running"]:       # window closed mid-job: don't leave ffmpeg running
        _stop_children()


if __name__ == "__main__":
    main()
