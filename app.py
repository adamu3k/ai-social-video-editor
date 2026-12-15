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
os.environ.setdefault("PYTHONWARNINGS", "ignore")

import webview                         # noqa: E402
import social_editor                   # noqa: E402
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


def start_preview_server(video):
    """Serve ONE video file on 127.0.0.1 (with seeking) so the page can play it
    while you pick where to trim and which scenes to cut. Returns (server, url)."""
    import mimetypes
    import re
    import secrets
    import urllib.parse
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    video = Path(video).resolve()
    token = secrets.token_urlsafe(12)
    route = f"/{token}/{urllib.parse.quote(video.name)}"

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.split("?")[0] != route:
                self.send_response(404)
                self.end_headers()
                return
            size = video.stat().st_size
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
            self.send_header("Content-Type", mimetypes.guess_type(video.name)[0] or "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if m:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with open(video, "rb") as fh:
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

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}{route}"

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

# ---- the API the page calls ---------------------------------------------------


class Api:
    def __init__(self):
        self._window = None
        self._job = {"running": False, "log": "", "done": False, "error": "",
                    "folder": "", "lock": threading.Lock()}
        self._server = None
        self._preview = None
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
        if self._preview:
            self._preview.shutdown()
            self._preview = None
        if not path or not Path(path).exists():
            return ""
        self._preview, url = start_preview_server(path)
        return url

    def pick_audio(self):
        r = self._window.create_file_dialog(
            webview.FileDialog.OPEN, allow_multiple=False,
            file_types=("Audio files (*.mp3;*.wav;*.m4a;*.aac;*.ogg;*.flac;*.wma)",
                        "All files (*.*)"))
        return r[0] if r else ""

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
        """Save the Postiz address (blank = Postiz cloud) and, if given, a new key."""
        self._settings["postiz_url"] = (url or "").strip()
        if (key or "").strip():
            self._settings["postiz_key"] = key.strip()
        save_settings(self._settings)
        return self.get_settings()

    def clear_postiz(self):
        for k in ("postiz_url", "postiz_key"):
            self._settings.pop(k, None)
        save_settings(self._settings)
        return self.get_settings()

    def test_postiz(self):
        api, _ui, key = postiz.load_config()
        if not api:
            return {"ok": False, "error": "Save your Postiz API key first."}
        try:
            ch = postiz.list_channels(api, key, fresh=True)
        except postiz.PostizError as e:
            return {"ok": False, "error": str(e)}
        names = [f"{c['name']} ({c['identifier']})" for c in ch if not c["disabled"]]
        return {"ok": True, "api": api, "channels": names}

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
                          ("--language", "language"), ("--music", "music")):
            if (opts.get(key) or "").strip():
                argv += [flag, opts[key].strip()]
        # remember choices (not the video or its text) for next time
        self._settings["last_options"] = {k: opts.get(k) for k in (
            "platforms", "shorts", "clips", "clip_min", "clip_max", "model", "language",
            "keep_silence", "no_captions", "no_title", "no_tracking",
            "music", "music_volume", "duck")}
        save_settings(self._settings)
        self._job.update(running=True, done=False, error="", folder="", log="")
        threading.Thread(target=self._run, args=(argv,), daemon=True).start()
        return {"ok": True}

    def _run(self, argv):
        sink = LogSink(self._job)
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                folder = social_editor.main(argv)
            self._job["folder"] = str(folder)
            recent = [str(folder)] + [r for r in self._settings.get("recent", [])
                                      if r != str(folder)]
            self._settings["recent"] = recent[:10]
            save_settings(self._settings)
        except SystemExit as e:
            self._job["error"] = str(e) or "Stopped."
        except Exception as e:
            self._job["error"] = f"{type(e).__name__}: {e}"
            sink.write("\n" + traceback.format_exc())
        finally:
            self._job["running"] = False
            self._job["done"] = True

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


MAIN_HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>AI Social Video Editor</title>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:"Segoe UI",Arial,sans-serif;background:#f3f3f7;color:#1d1d22}
 header{background:linear-gradient(90deg,#16161d,#2b1f4a);color:#fff;padding:18px 26px}
 header h1{margin:0;font-size:21px} header p{margin:3px 0 0;color:#c7c2dd;font-size:13px}
 main{display:grid;grid-template-columns:1.25fr 1fr;gap:18px;padding:18px 22px}
 .card{background:#fff;border-radius:12px;box-shadow:0 1px 3px #0002;padding:16px 18px;margin-bottom:16px}
 h2{font-size:14px;margin:0 0 10px;text-transform:uppercase;letter-spacing:.05em;color:#5b5675}
 label{display:block;font-size:13px;font-weight:600;margin:8px 0 3px}
 input[type=text],input[type=number],input[type=password],select,textarea{width:100%;padding:7px 9px;border:1px solid #cfcfda;border-radius:7px;font:inherit;font-size:14px}
 textarea{min-height:54px}
 .row{display:flex;gap:10px} .row>*{flex:1}
 .pick{display:flex;gap:10px;align-items:center}
 .file{flex:1;padding:9px 11px;border:2px dashed #b9b4d6;border-radius:9px;color:#666;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .file.has{border-style:solid;border-color:#6d5bd0;color:#1d1d22;font-weight:600}
 button{border:0;border-radius:8px;padding:9px 16px;font-weight:700;cursor:pointer;font-size:14px;background:#e6e4f0;color:#2a2640}
 button.primary{background:#6d5bd0;color:#fff;font-size:16px;padding:12px 22px;width:100%}
 button.go{background:#1f9d55;color:#fff}
 button:disabled{opacity:.5;cursor:default}
 .chips{display:flex;flex-wrap:wrap;gap:7px}
 .chips label{font-weight:400;background:#f0eff6;padding:5px 10px;border-radius:15px;margin:0;cursor:pointer;font-size:13px}
 .opts label{font-weight:400;display:flex;gap:7px;align-items:center;margin:5px 0}
 details summary{cursor:pointer;font-weight:600;font-size:13px;color:#5b5675;margin-top:6px}
 #log{background:#14131a;color:#d6d3e8;font:12px Consolas,monospace;border-radius:8px;padding:10px;height:230px;overflow:auto;white-space:pre-wrap}
 .bar{height:8px;background:#e6e4f0;border-radius:4px;overflow:hidden;margin:10px 0}
 .bar div{height:100%;width:0;background:#6d5bd0;transition:width .4s}
 .status{font-size:14px;font-weight:600;margin-top:6px}
 .err{color:#b42318} .ok{color:#1f7a45}
 .recent a{display:block;color:#4b3fb0;cursor:pointer;font-size:13px;margin:4px 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .key{display:flex;gap:8px;align-items:center} .key span{font-size:12px;color:#777;white-space:nowrap}
 .muted{font-size:12px;color:#777}
 #pv{width:100%;max-height:320px;background:#000;border-radius:8px;display:none;margin-top:10px}
 .trim{display:none;margin-top:8px}
 .trim .row{align-items:flex-end}
 .tbtn{padding:7px 10px;font-size:12px;white-space:nowrap}
 button.cut{background:#b42318;color:#fff}
 .now{font:600 13px Consolas,monospace;color:#4b3fb0}
 .tlwrap{margin:28px 8px 4px;user-select:none}
 .tl{position:relative;height:46px;background:#2a2733;border-radius:8px;cursor:pointer;touch-action:none}
 .tl .out{position:absolute;top:0;bottom:0;background:repeating-linear-gradient(45deg,#3a3644 0 6px,#2a2733 6px 12px);border-radius:8px}
 .tl .keep{position:absolute;top:0;bottom:0;background:#6d5bd0;opacity:.85}
 .tl .cutb{position:absolute;top:0;bottom:0;background:repeating-linear-gradient(45deg,#d92d20 0 6px,#b42318 6px 12px);cursor:grab;z-index:2}
 .tl .cutb .ce{position:absolute;top:0;bottom:0;width:10px;cursor:ew-resize}
 .tl .cutb .ce.l{left:-5px} .tl .cutb .ce.r{right:-5px}
 .tl .cutb .x{position:absolute;top:-22px;left:50%;transform:translateX(-50%);background:#b42318;color:#fff;border-radius:9px;font:700 11px Arial;padding:2px 6px;cursor:pointer;white-space:nowrap}
 .tl .h{position:absolute;top:-6px;bottom:-6px;width:14px;margin-left:-7px;background:#fff;border:3px solid #6d5bd0;border-radius:6px;cursor:ew-resize;z-index:3;box-shadow:0 1px 4px #0006}
 .tl .h::after{content:"";position:absolute;left:3px;right:3px;top:40%;bottom:40%;border-top:2px solid #6d5bd0;border-bottom:2px solid #6d5bd0}
 .tl .ph{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:#ffd400;z-index:4;pointer-events:none}
 .tl .ph::before{content:"";position:absolute;top:-6px;left:-5px;border:6px solid transparent;border-top-color:#ffd400}
 .ticks{position:relative;height:16px;font:11px Consolas,monospace;color:#777}
 .ticks span{position:absolute;transform:translateX(-50%)}
 .tlbtns{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
 .legend{font-size:12px;color:#777;display:flex;gap:12px;margin-top:4px}
 .legend i{display:inline-block;width:12px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
</style></head><body>
<header><h1>AI Social Video Editor</h1>
<p>One video in &rarr; full videos + short clips for every platform, with titles and captions. You approve and post every video yourself.</p></header>
<main>
<div>
 <div class="card">
  <h2>1. Your video</h2>
  <div class="pick"><div id="file" class="file">No video chosen</div><button onclick="pickVideo()">Choose video&hellip;</button></div>
  <video id="pv" controls preload="metadata"></video>
 </div>
 <div class="card">
  <h2>2. Trim &amp; cut scenes <span class="muted" style="text-transform:none">(optional)</span></h2>
  <div class="muted" id="trimHint">Choose a video to trim it or cut out scenes.</div>
  <div class="trim" id="trimBox">
   <div class="muted">Drag the white handles to trim the start and end. Red blocks are scenes that get cut out: drag them, stretch their edges, or click &times; to remove one. Click the bar to jump there.</div>
   <div class="tlwrap">
    <div class="tl" id="tl"></div>
    <div class="ticks" id="ticks"></div>
   </div>
   <div class="legend"><span><i style="background:#6d5bd0"></i>kept</span><span><i style="background:#b42318"></i>cut out</span><span><i style="background:#3a3644"></i>trimmed off</span><span><i style="background:#ffd400"></i>playing now</span></div>
   <div class="tlbtns">
    <button class="tbtn" onclick="setNow('s')">Start here (<span class="now nowt">0:00</span>)</button>
    <button class="tbtn" onclick="setNow('e')">End here</button>
    <button class="tbtn cut" onclick="addCut()">Cut a scene here</button>
    <button class="tbtn" id="cutA" onclick="cutStart()">Cut from here&hellip;</button>
    <button class="tbtn cut" id="cutB" onclick="cutEnd()" disabled>&hellip;to here</button>
    <button class="tbtn" onclick="clearTrim()">Reset</button>
   </div>
   <div class="muted" id="cutMsg" style="margin-top:4px"></div>
   <details style="margin-top:6px"><summary>Type exact times instead</summary>
    <div class="row" style="margin-top:6px">
     <div><label>Start at</label><input type="text" id="tstart" placeholder="beginning"></div>
     <div><label>End at</label><input type="text" id="tend" placeholder="end of video"></div>
    </div>
    <label>Scenes to cut out</label>
    <input type="text" id="cuts" placeholder="e.g. 1:20-1:45, 3:00-3:10">
   </details>
   <div class="muted" id="trimSum" style="margin-top:6px"></div>
  </div>
 </div>
 <div class="card">
  <h2>3. Title &amp; caption <span class="muted" style="text-transform:none">(leave empty and AI writes them)</span></h2>
  <label>Title</label><input type="text" id="title" placeholder="e.g. Brutal Boss Fight + New Blade">
  <div class="row"><div><label>On-screen banner</label><input type="text" id="hook" placeholder="short, e.g. BRUTAL BOSS FIGHT"></div>
   <div><label>Hashtags</label><input type="text" id="hashtags" placeholder="#gaming #fyp"></div></div>
  <label>Post caption</label><textarea id="caption" placeholder="What people read under the video"></textarea>
 </div>
 <div class="card">
  <h2>4. Background music <span class="muted" style="text-transform:none">(optional)</span></h2>
  <div class="pick"><div id="music" class="file">No music</div><button onclick="pickMusic()">Choose music&hellip;</button><button onclick="clearMusic()">Remove</button></div>
  <div class="row" style="margin-top:8px;align-items:center">
   <div><label>Music volume: <span id="mvl">15</span>%</label><input type="range" id="mvol" min="3" max="60" value="15" style="width:100%" oninput="$('mvl').textContent=this.value"></div>
   <div class="opts"><label><input type="checkbox" id="duck" checked> Lower the music while someone talks</label></div>
  </div>
  <div class="muted">The music loops to fit and fades in and out. Use music you have the rights to: TikTok, YouTube and Instagram can mute or flag copyrighted songs.</div>
 </div>
 <div class="card">
  <h2>5. Platforms</h2>
  <div class="muted">Full video</div>
  <div class="chips" id="pfull"></div>
  <div class="muted" style="margin-top:8px">Short clips (vertical)</div>
  <div class="chips" id="pshort"></div>
  <div class="row" style="margin-top:6px">
   <div><label>Shorts</label><select id="shorts" onchange="shortsMode()"><option value="parts">Whole video, in parts (nothing left out)</option><option value="highlights">Only the best moments</option></select></div>
   <div id="clipsBox"><label>Number of short clips</label><input type="number" id="clips" value="3" min="1" max="10"></div>
   <div><label id="lenLbl">Clip length (seconds)</label><div class="row"><input type="number" id="cmin" value="20" min="5"><input type="number" id="cmax" value="60" min="10"></div></div>
  </div>
  <details><summary>More options</summary>
   <div class="opts">
    <label><input type="checkbox" id="cut" checked> Cut out silences and pauses (turn off for gameplay / music)</label>
    <label><input type="checkbox" id="caps" checked> Burn in word-by-word captions</label>
    <label><input type="checkbox" id="banner" checked> Show the title banner at the start</label>
    <label><input type="checkbox" id="track" checked> Follow the speaker's face when reshaping</label>
   </div>
   <div class="row"><div><label>Caption accuracy</label><select id="model">
     <option value="base">Fast</option><option value="small" selected>Balanced</option><option value="medium">Best (slow)</option></select></div>
    <div><label>Spoken language</label><input type="text" id="lang" placeholder="auto (or en, ha, fr...)"></div></div>
  </details>
 </div>
 <button class="primary" id="go" onclick="start()">Make videos</button>
</div>
<div>
 <div class="card">
  <h2>Progress</h2>
  <div class="status" id="status">Ready.</div>
  <div class="bar"><div id="bar"></div></div>
  <div id="log"></div>
  <div class="row" style="margin-top:10px">
   <button class="go" id="review" disabled onclick="review(lastFolder)">Review &amp; approve posts</button>
   <button id="openf" disabled onclick="pywebview.api.open_path(lastFolder)">Open folder</button>
  </div>
 </div>
 <div class="card">
  <h2>Review earlier videos</h2>
  <div class="recent" id="recent"><span class="muted">None yet.</span></div>
  <button style="margin-top:8px" onclick="pickFolder()">Open a &hellip;_social folder</button>
 </div>
 <div class="card">
  <h2>Accounts</h2>
  <label>Claude key <span class="muted">(AI titles, captions, best-clip picking)</span></label>
  <div class="key"><input type="password" id="akey" placeholder="paste key, then Save"><button onclick="saveKey('anthropic','akey')">Save</button><span id="akeys"></span></div>
  <div class="muted" style="margin-top:6px">Stored only on this PC. Without it the app still works and writes simple titles itself.</div>
  <label style="margin-top:12px">Postiz <span class="muted">(your own Postiz scheduler)</span></label>
  <div class="key"><input type="text" id="pzurl" placeholder="your Postiz address, e.g. https://postiz.example.com (blank = Postiz cloud)"></div>
  <div class="key" style="margin-top:6px"><input type="password" id="pzkey" placeholder="Postiz API key (Postiz: Settings > Developers)"><button onclick="savePostiz()">Save</button><button onclick="testPostiz()">Test connection</button><span id="pzs"></span></div>
  <div class="muted" id="pzres" style="margin-top:6px">Stored only on this PC. Approved videos then get a "Send to Postiz" button (draft or scheduled). Nothing is sent until you click it.</div>
  <label style="margin-top:12px">Other ways to post</label>
  <div class="muted">The review screen also helps you post in Metricool, or on each platform's own upload page: it copies the caption and shows you the right video file.</div>
 </div>
</div>
</main>
<script>
const FULL={youtube:'YouTube',facebook:'Facebook',linkedin:'LinkedIn',x:'X / Twitter'};
const SHORT={tiktok:'TikTok',reels:'Instagram Reels',shorts:'YouTube Shorts',snapchat:'Snapchat',pinterest:'Pinterest'};
let video='', music='', lastFolder='', timer=null;
function showMusic(){ const el=document.getElementById('music'); if(music){ el.textContent=music.split(/[\\/]/).pop(); el.title=music; el.classList.add('has'); } else { el.textContent='No music'; el.title=''; el.classList.remove('has'); } }
async function pickMusic(){ const p=await pywebview.api.pick_audio(); if(p){ music=p; showMusic(); } }
function clearMusic(){ music=''; showMusic(); }
for (const [k,v] of Object.entries(FULL)) document.getElementById('pfull').innerHTML+=`<label><input type="checkbox" value="${k}" checked> ${v}</label>`;
for (const [k,v] of Object.entries(SHORT)) document.getElementById('pshort').innerHTML+=`<label><input type="checkbox" value="${k}" checked> ${v}</label>`;
const $=id=>document.getElementById(id);
async function pickVideo(){ const p=await pywebview.api.pick_video(); if(p){video=p; $('file').textContent=p.split(/[\\/]/).pop(); $('file').title=p; $('file').classList.add('has'); clearTrim(); loadPreview();} }
// ---- trim & cut scenes: timeline slider
// T is the source of truth; the typed fields are kept in step with it
let T={s:0,e:null,cuts:[]}, cutFrom=null, drag=null;
const pv=()=>$('pv'), DUR=()=>pv().duration||0;
function fmt(t){ t=Math.max(0,t); const h=Math.floor(t/3600), m=Math.floor(t%3600/60), s=(t%60).toFixed(1).padStart(4,'0');
  return (h?h+':'+String(m).padStart(2,'0'):m)+':'+s.replace(/\.0$/,''); }
function secs(v){ v=(v||'').trim(); if(!v) return null; let t=0; for(const p of v.split(':')){ const n=parseFloat(p); if(isNaN(n)) return NaN; t=t*60+n; } return t; }
function round1(t){ return Math.round(t*10)/10; }
async function loadPreview(){ const url=await pywebview.api.preview_url(video);
  if(!url){ pv().style.display='none'; return; } pv().src=url; pv().style.display='block';
  $('trimHint').style.display='none'; $('trimBox').style.display='block'; }
function endT(){ return T.e==null?DUR():T.e; }
function normCuts(){ T.cuts=T.cuts.map(([a,b])=>[Math.max(0,a),Math.min(DUR(),b)]).filter(([a,b])=>b-a>=0.2).sort((x,y)=>x[0]-y[0]);
  const m=[]; for(const c of T.cuts){ if(m.length&&c[0]<=m[m.length-1][1]) m[m.length-1][1]=Math.max(m[m.length-1][1],c[1]); else m.push([c[0],c[1]]); } T.cuts=m; }
function writeFields(){ const f=document.activeElement;
  if(f!==$('tstart')) $('tstart').value=T.s>0?fmt(T.s):'';
  if(f!==$('tend')) $('tend').value=(T.e!=null&&T.e<DUR()-0.05)?fmt(T.e):'';
  if(f!==$('cuts')) $('cuts').value=T.cuts.map(([a,b])=>fmt(a)+'-'+fmt(b)).join(', '); }
function readFields(){ const a=secs($('tstart').value), b=secs($('tend').value);
  const cuts=[]; let bad=Number.isNaN(a)||Number.isNaN(b);
  for(const ch of $('cuts').value.split(/[,;\n]+/)){ if(!ch.trim()) continue;
    const m=ch.trim().match(/^([\d:.]+)\s*(?:-|to|–)\s*([\d:.]+)$/); if(!m){ bad=true; continue; }
    const x=secs(m[1]), y=secs(m[2]); if(isNaN(x)||isNaN(y)||y<=x){ bad=true; continue; } cuts.push([x,y]); }
  if(bad){ $('trimSum').innerHTML='<span class="err">Check the times - use e.g. 1:05 and 1:20-1:45.</span>'; return; }
  T.s=a??0; T.e=b; T.cuts=cuts; draw(false); }
function pct(t){ const d=DUR(); return d?(100*t/d):0; }
function draw(fields=true){
  const d=DUR(), tl=$('tl'); if(!d){ tl.innerHTML=''; return; }
  normCuts(); const s=Math.min(T.s,d), e=Math.min(endT(),d);
  let h=`<div class="out" style="left:0;width:100%"></div><div class="keep" style="left:${pct(s)}%;width:${pct(e-s)}%"></div>`;
  T.cuts.forEach(([a,b],i)=>{ h+=`<div class="cutb" data-i="${i}" style="left:${pct(a)}%;width:${pct(b-a)}%" title="Cut ${fmt(a)} - ${fmt(b)}"><div class="ce l" data-i="${i}" data-k="a"></div><div class="ce r" data-i="${i}" data-k="b"></div><span class="x" data-i="${i}">&times; ${fmt(b-a)}</span></div>`; });
  h+=`<div class="h" data-k="s" style="left:${pct(s)}%" title="Start ${fmt(s)}"></div><div class="h" data-k="e" style="left:${pct(e)}%" title="End ${fmt(e)}"></div><div class="ph" id="ph" style="left:${pct(pv().currentTime)}%"></div>`;
  tl.innerHTML=h;
  // time labels
  const steps=[1,2,5,10,15,30,60,120,300,600,900,1800,3600]; const step=steps.find(x=>d/x<=8)||3600; let tk='';
  for(let t=0;t<=d+0.001;t+=step) tk+=`<span style="left:${pct(t)}%">${fmt(t)}</span>`;
  $('ticks').innerHTML=tk;
  if(fields) writeFields(); summary(); }
function summary(){ const d=DUR(), el=$('trimSum'); if(!d){ el.textContent=''; return; }
  const s=T.s, e=endT(); let keep=e-s; for(const [x,y] of T.cuts) keep-=Math.max(0,Math.min(y,e)-Math.max(x,s));
  el.textContent=(s>0||e<d-0.05||T.cuts.length)?`Keeping ${fmt(keep)} of ${fmt(d)}`+(T.cuts.length?`, with ${T.cuts.length} scene${T.cuts.length>1?'s':''} cut out`:'')+'. Silences are cut after this.':'Nothing trimmed yet - the whole video is used.'; }
function tAt(x){ const r=$('tl').getBoundingClientRect(); return Math.max(0,Math.min(DUR(),(x-r.left)/r.width*DUR())); }
function seek(t){ try{ pv().currentTime=t; }catch(e){} }
$('tl').addEventListener('pointerdown',ev=>{
  const el=ev.target, d=DUR(); if(!d) return;
  if(el.classList.contains('x')){ T.cuts.splice(+el.dataset.i,1); draw(); return; }
  const t=tAt(ev.clientX);
  if(el.classList.contains('h')) drag={k:el.dataset.k};
  else if(el.classList.contains('ce')) drag={k:'c'+el.dataset.k,i:+el.dataset.i};
  else if(el.classList.contains('cutb')){ const [a,b]=T.cuts[+el.dataset.i]; drag={k:'move',i:+el.dataset.i,off:t-a,len:b-a}; }
  else { seek(t); drag={k:'seek'}; }
  $('tl').setPointerCapture(ev.pointerId); ev.preventDefault(); });
$('tl').addEventListener('pointermove',ev=>{ if(!drag) return; const d=DUR(); let t=round1(tAt(ev.clientX));
  if(drag.k==='s'){ T.s=Math.min(t,endT()-1); seek(T.s); }
  else if(drag.k==='e'){ T.e=Math.max(t,T.s+1); if(T.e>=d-0.05) T.e=null; seek(endT()); }
  else if(drag.k==='ca'){ const c=T.cuts[drag.i]; c[0]=Math.min(t,c[1]-0.2); seek(c[0]); }
  else if(drag.k==='cb'){ const c=T.cuts[drag.i]; c[1]=Math.max(t,c[0]+0.2); seek(c[1]); }
  else if(drag.k==='move'){ const c=T.cuts[drag.i]; let a=Math.max(0,Math.min(d-drag.len,round1(tAt(ev.clientX)-drag.off))); c[0]=a; c[1]=a+drag.len; seek(a); }
  else if(drag.k==='seek'){ seek(t); return; }
  drawLive(); });
$('tl').addEventListener('pointerup',()=>{ if(drag&&drag.k!=='seek') draw(); drag=null; });
let raf=0; function drawLive(){ if(raf) return; raf=requestAnimationFrame(()=>{ raf=0;
  // while dragging, keep element order stable: no merge/sort until release
  const d=DUR(), tl=$('tl'), s=T.s, e=endT();
  tl.querySelector('.keep').style.left=pct(s)+'%'; tl.querySelector('.keep').style.width=pct(e-s)+'%';
  const hs=tl.querySelectorAll('.h'); hs[0].style.left=pct(s)+'%'; hs[1].style.left=pct(e)+'%';
  tl.querySelectorAll('.cutb').forEach(b=>{ const c=T.cuts[+b.dataset.i]; if(!c) return; b.style.left=pct(c[0])+'%'; b.style.width=pct(c[1]-c[0])+'%'; b.querySelector('.x').innerHTML='&times; '+fmt(c[1]-c[0]); });
  writeFields(); summary(); }); }
function setNow(which){ const t=round1(pv().currentTime);
  if(which==='s') T.s=Math.min(t,Math.max(0,endT()-1)); else { T.e=Math.max(t,T.s+1); if(T.e>=DUR()-0.05) T.e=null; } draw(); }
function addCut(){ const d=DUR(); if(!d) return; const t=round1(pv().currentTime); const len=Math.min(3,d/10);
  const a=Math.max(0,Math.min(t,d-len)); T.cuts.push([a,round1(a+len)]); draw();
  $('cutMsg').textContent='Added a '+fmt(len)+' cut at '+fmt(a)+' - drag its red edges to fit the scene.'; }
function cutStart(){ cutFrom=pv().currentTime; $('cutB').disabled=false; $('cutMsg').textContent='Cutting from '+fmt(cutFrom)+' - play on and press "...to here".'; }
function cutEnd(){ const to=pv().currentTime; if(cutFrom===null) return;
  if(to<=cutFrom+0.2){ $('cutMsg').textContent='Move past '+fmt(cutFrom)+' first, then press "...to here".'; return; }
  T.cuts.push([round1(cutFrom),round1(to)]); $('cutMsg').textContent='Scene '+fmt(cutFrom)+' to '+fmt(to)+' will be cut out.'; cutFrom=null; $('cutB').disabled=true; draw(); }
function clearTrim(){ T={s:0,e:null,cuts:[]}; cutFrom=null; $('cutB').disabled=true; $('cutMsg').textContent=''; draw(); }
['tstart','tend','cuts'].forEach(id=>$(id).addEventListener('input',readFields));
pv().addEventListener('loadedmetadata',()=>draw());
pv().addEventListener('timeupdate',()=>{ document.querySelectorAll('.nowt').forEach(e=>e.textContent=fmt(pv().currentTime)); const ph=$('ph'); if(ph) ph.style.left=pct(pv().currentTime)+'%'; });
window.addEventListener('resize',()=>draw(false));
async function pickFolder(){ const p=await pywebview.api.pick_folder(); if(p) review(p); }
async function review(f){ const r=await pywebview.api.open_approval(f); if(!r.ok) alert(r.error); }
function shortsMode(){ const parts=$('shorts').value==='parts';
  $('clipsBox').style.display=parts?'none':''; $('cmin').style.display=parts?'none':'';
  $('lenLbl').textContent=parts?'Longest part (seconds) - the video is split evenly':'Clip length (seconds)'; }
function plats(){ return [...document.querySelectorAll('#pfull input:checked,#pshort input:checked')].map(c=>c.value); }
async function start(){
  const r=await pywebview.api.start({video, platforms:plats(), shorts:$('shorts').value, clips:$('clips').value, clip_min:$('cmin').value, clip_max:$('cmax').value,
    model:$('model').value, language:$('lang').value, keep_silence:!$('cut').checked, no_captions:!$('caps').checked,
    no_title:!$('banner').checked, no_tracking:!$('track').checked,
    title:$('title').value, hook:$('hook').value, caption:$('caption').value, hashtags:$('hashtags').value,
    music, music_volume:$('mvol').value, duck:$('duck').checked,
    trim_start:$('tstart').value, trim_end:$('tend').value, cuts:$('cuts').value});
  if(!r.ok){ alert(r.error); return; }
  $('go').disabled=true; $('review').disabled=true; $('openf').disabled=true;
  $('status').className='status'; $('status').textContent='Working... (the first run downloads the speech model, ~0.5 GB)';
  $('bar').style.width='3%'; clearInterval(timer); timer=setInterval(poll,700);
}
function progress(log){
  let total=0,m;
  if(m=log.match(/Rendering FULL video for (\d+)/)) total+=+m[1];
  if(m=log.match(/Rendering (\d+) SHORT clips x (\d+)/)) total+=m[1]*m[2];
  const done=(log.match(/\[ok\]/g)||[]).length;
  const stages=['Trimming','Cutting silences','Transcribing','Choosing highlight','Tracking'];
  let pre=0; stages.forEach((s,i)=>{ if(log.includes(s)) pre=(i+1)*4; });
  if(!total) return {pct:pre, text:'Analysing the video...'};
  return {pct:20+80*done/total, text:`Rendering videos: ${done} of ${total} done`};
}
async function poll(){
  const s=await pywebview.api.poll();
  const log=$('log'); const atEnd=log.scrollTop+log.clientHeight>=log.scrollHeight-20;
  log.textContent=s.log; if(atEnd) log.scrollTop=log.scrollHeight;
  if(s.running){ const p=progress(s.log); $('bar').style.width=Math.max(3,p.pct)+'%'; $('status').textContent=p.text; return; }
  if(s.done){ clearInterval(timer); $('go').disabled=false;
    if(s.error){ $('status').className='status err'; $('status').textContent='Problem: '+s.error; }
    else { $('bar').style.width='100%'; $('status').className='status ok'; $('status').textContent='Done! Review and approve your posts.';
      lastFolder=s.folder; $('review').disabled=false; $('openf').disabled=false; refresh(); }
  }
}
async function savePostiz(){ await pywebview.api.set_postiz($('pzurl').value,$('pzkey').value); $('pzkey').value=''; $('pzres').textContent='Saved. Click Test connection to check it.'; refresh(); }
async function testPostiz(){ $('pzres').textContent='Checking...'; const r=await pywebview.api.test_postiz();
  $('pzres').textContent = r.ok ? ('Connected. Channels: '+(r.channels.length?r.channels.join(', '):'none yet - connect your accounts in Postiz')) : ('Problem: '+r.error); }
async function saveKey(which,id){ await pywebview.api.set_key(which,$(id).value); $(id).value=''; refresh(); }
function restore(o){
  if(!o) return;
  if(o.platforms) document.querySelectorAll('#pfull input,#pshort input').forEach(c=>c.checked=o.platforms.includes(c.value));
  if(o.shorts) $('shorts').value=o.shorts; shortsMode();
  if(o.clips) $('clips').value=o.clips; if(o.clip_min) $('cmin').value=o.clip_min; if(o.clip_max) $('cmax').value=o.clip_max;
  if(o.model) $('model').value=o.model; if(o.language) $('lang').value=o.language;
  $('cut').checked=!o.keep_silence; $('caps').checked=!o.no_captions; $('banner').checked=!o.no_title; $('track').checked=!o.no_tracking;
  if(o.music){ music=o.music; showMusic(); } if(o.music_volume){ $('mvol').value=o.music_volume; $('mvl').textContent=o.music_volume; }
  if(o.duck===false) $('duck').checked=false;
}
async function refresh(){
  const s=await pywebview.api.get_settings();
  $('akeys').textContent=s.anthropic_key?'saved':'not set';
  $('pzs').textContent=s.postiz_key?'key saved':'not set'; if(document.activeElement!==$('pzurl')) $('pzurl').value=s.postiz_url||'';
  const rc=$('recent'); if(s.recent.length){ rc.innerHTML=''; for(const f of s.recent){ const a=document.createElement('a'); a.textContent=f.split(/[\\/]/).pop(); a.title=f; a.onclick=()=>review(f); rc.appendChild(a);} }
}
window.addEventListener('pywebviewready', async ()=>{ refresh(); shortsMode();
  restore((await pywebview.api.get_settings()).last_options); const s=await pywebview.api.poll();
  if(s.running||s.done){ timer=setInterval(poll,700); poll(); } });
</script></body></html>"""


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
    # hidden test mode:  "AI Social Video Editor.exe" --cli <logfile> <editor args...>
    if len(sys.argv) > 2 and sys.argv[1] == "--cli":
        with open(sys.argv[2], "w", encoding="utf-8") as log, \
                contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                print("RESULT:", social_editor.main(sys.argv[3:]))
            except BaseException:
                traceback.print_exc()
        return
    api = Api()
    window = webview.create_window(APP_NAME, html=MAIN_HTML, js_api=api,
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
