"""
AI Social Video Editor - server version.

The same app (Dashboard, Workspace, Projects, Settings, Review & post) in any web browser,
plus a REST API with API keys so scripts and automation tools (n8n, Make, Zapier,
Pipedream, Activepieces, curl, Python...) can control everything.

    python server.py                      # http://0.0.0.0:8765  (data in ./server-data)
    python server.py --port 9000 --data /srv/aisve --media /mnt/videos
    "AI Social Video Editor" --server     # the desktop app can run as a server too

On the first start it prints the admin password and a first API key (and saves
them in <data>/FIRST-START.txt). Docs: http://<server>:8765/docs  - and docs/API.md.
"""
import argparse
import hashlib
import hmac
import http.client
import json
import mimetypes
import mmap
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

core = None              # the app module (app.py): set in main()
api = None               # core.Api(): the very same code the desktop window uses
CFG = {}                 # server.json
DATA = Path()
MEDIA_ROOTS = []
PUBLIC_URL = ""
_cfg_lock = threading.Lock()
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ts", ".flv", ".wmv", ".mpg", ".mpeg"}
UPLOAD_EXT = VIDEO_EXT | {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".png", ".jpg", ".jpeg", ".webp"}
MAX_UPLOAD = int(float(os.environ.get("AISVE_MAX_UPLOAD_GB", "20")) * (1 << 30))

DEFAULT_JOB = {"platforms": ["tiktok", "reels", "shorts"], "shorts": "highlights", "clips": 3,
               "clip_min": 20, "clip_max": 60, "model": "small", "content": "auto",
               "voiceover": "none", "duck": True, "music_volume": 15}


# ------------------------------------------------------------------ config & keys ---

_cfg_mtime = [0.0]


def reload_cfg():
    """Pick up changes made by another process (e.g. 'server.py --password' while running)."""
    try:
        m = (DATA / "server.json").stat().st_mtime
        if m != _cfg_mtime[0]:
            CFG.update(json.loads((DATA / "server.json").read_text(encoding="utf-8")))
            _cfg_mtime[0] = m
    except Exception:
        pass


def save_cfg():
    with _cfg_lock:
        tmp = DATA / "server.json.tmp"
        tmp.write_text(json.dumps(CFG, indent=2), encoding="utf-8")
        os.replace(tmp, DATA / "server.json")
        _cfg_mtime[0] = (DATA / "server.json").stat().st_mtime
        try:
            os.chmod(DATA / "server.json", 0o600)
        except OSError:
            pass


def _hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return {"salt": salt, "hash": hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt),
                                                      200_000).hex()}


def check_password(pw):
    p = CFG.get("password")
    return bool(p) and hmac.compare_digest(_hash_pw(pw or "", p["salt"])["hash"], p["hash"])


def set_password(pw):
    if len(pw or "") < 8:
        raise ValueError("Use at least 8 characters.")
    CFG["password"] = _hash_pw(pw)
    CFG["secret"] = secrets.token_hex(32)          # signs everyone out
    save_cfg()


def new_key(name="API key"):
    key = "aisve_" + secrets.token_urlsafe(30)
    rec = {"id": secrets.token_hex(4), "name": (name or "API key")[:60], "prefix": key[:12],
           "hash": hashlib.sha256(key.encode()).hexdigest(), "created": time.time(), "last_used": None}
    CFG.setdefault("keys", []).append(rec)
    save_cfg()
    return key, rec


def key_ok(key):
    if not key:
        return None
    h = hashlib.sha256(key.encode()).hexdigest()
    for k in CFG.get("keys", []):
        if hmac.compare_digest(k["hash"], h):
            if not k.get("last_used") or time.time() - k["last_used"] > 60:
                k["last_used"] = time.time()
                save_cfg()
            return k
    return None


def sign(text):
    return hmac.new(bytes.fromhex(CFG["secret"]), text.encode(), hashlib.sha256).hexdigest()[:32]


def make_session():
    exp = str(int(time.time()) + 30 * 86400)
    return exp + "." + sign("session:" + exp)


def session_ok(cookie):
    m = re.search(r"(?:^|;\s*)aisve=(\d+)\.([0-9a-f]+)", cookie or "")
    return bool(m) and int(m.group(1)) > time.time() and \
        hmac.compare_digest(sign("session:" + m.group(1)), m.group(2))


def signed_link(pid, rel, days=7):
    exp = str(int(time.time()) + days * 86400)
    q = urllib.parse.urlencode({"exp": exp, "sig": sign(f"dl:{pid}:{rel}:{exp}")})
    return f"/dl/{pid}/{urllib.parse.quote(rel)}?{q}"


def first_start(password=None):
    msgs = []
    if "secret" not in CFG:
        CFG["secret"] = secrets.token_hex(32)
    if not CFG.get("password"):
        pw = password or os.environ.get("AISVE_PASSWORD") or secrets.token_urlsafe(12)
        set_password(pw)
        msgs.append(f"Admin password (for the web page):  {pw}")
    elif password:
        set_password(password)
        msgs.append("Admin password changed.")
    if not CFG.get("keys"):
        key, _ = new_key("First key")
        msgs.append(f"API key (for automations):          {key}")
    save_cfg()
    if msgs:
        text = "\n".join(msgs)
        (DATA / "FIRST-START.txt").write_text(
            text + "\n\nKeep these safe. Change the password and make more keys in Settings.\n"
                   "Delete this file once you've saved them.\n", encoding="utf-8")
        try:
            os.chmod(DATA / "FIRST-START.txt", 0o600)
        except OSError:
            pass
        print("\n" + "=" * 64 + "\n" + text + f"\n(also saved in {DATA / 'FIRST-START.txt'})\n" + "=" * 64)


# ------------------------------------------------------------------------ paths ---

def allowed_path(p):
    """Server files a request may name: the data folder and the --media folders."""
    try:
        p = Path(p).resolve()
    except Exception:
        return None
    for root in [DATA.resolve(), *MEDIA_ROOTS]:
        if p == root or root in p.parents:
            return p
    return None


def pid_of(folder):
    return hashlib.sha1(str(Path(folder).resolve()).encode()).hexdigest()[:12]


def folder_of(pid):
    for f in api._project_folders():
        if pid_of(f) == pid:
            return f
    return None


def safe_rel(folder, rel):
    f = (Path(folder) / rel).resolve()
    if Path(folder).resolve() not in f.parents or not f.is_file():
        return None
    return f


class WebMedia:
    """Takes the place of the desktop's local media server: links go through this server."""

    def __init__(self):
        self.token = secrets.token_urlsafe(10)
        self.files = set()
        self.roots = set()

    def allow(self, path):
        self.roots.add(Path(path).resolve())

    def url(self, path):
        p = Path(path).resolve()
        self.files.add(p)
        return f"/media/{self.token}/{urllib.parse.quote(str(p).replace(os.sep, '/'))}?v={int(p.stat().st_mtime)}"

    def ok(self, p):
        return p in self.files or any(r == p or r in p.parents for r in self.roots)


# ------------------------------------------------------------------- uploads ---

def _uploads():
    d = DATA / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def upload_info(d):
    files = [f for f in d.iterdir() if f.is_file() and not f.name.startswith(".")]
    if not files:
        return None
    f = files[0]
    return {"id": d.name, "name": f.name, "path": str(f), "size": f.stat().st_size,
            "created": f.stat().st_mtime, "video": f"upload:{d.name}"}


def find_upload(uid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,40}", uid or ""):
        return None
    d = _uploads() / uid
    return upload_info(d) if d.is_dir() else None


def clean_name(name):
    name = Path(name or "video.mp4").name
    name = re.sub(r"[^\w.\- ]+", "_", name).strip(" .") or "video.mp4"
    return name[-120:]


def save_stream(rfile, length, dest, multipart_boundary=None):
    """Store a request body on disk without holding it in memory."""
    tmp = dest.with_name(".part")
    with open(tmp, "wb") as f:
        left = length
        while left > 0:
            chunk = rfile.read(min(1 << 20, left))
            if not chunk:
                raise ValueError("the upload stopped before the end")
            f.write(chunk)
            left -= len(chunk)
    if not multipart_boundary:
        os.replace(tmp, dest)
        return dest
    b = b"--" + multipart_boundary.encode()
    with open(tmp, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        pos = 0
        while True:
            start = m.find(b, pos)
            if start < 0:
                raise ValueError("no file in the form (send it as the field 'file')")
            head_end = m.find(b"\r\n\r\n", start)
            if head_end < 0:
                raise ValueError("bad multipart form")
            head = m[start:head_end].decode("utf-8", "replace")
            body_start = head_end + 4
            end = m.find(b"\r\n" + b, body_start)
            if end < 0:
                raise ValueError("bad multipart form")
            fn = re.search(r'filename\*?="?(?:UTF-8\'\')?([^";\r\n]*)', head, re.I)
            if fn and fn.group(1):
                dest = dest.with_name(clean_name(urllib.parse.unquote(fn.group(1))))
                with open(dest, "wb") as out:
                    p = body_start
                    while p < end:
                        out.write(m[p:min(end, p + (1 << 22))])
                        p += 1 << 22
                break
            pos = end + 2
    tmp.unlink()
    return dest


def fetch_url(url, log=print):
    """Download a video from a link (direct file, or YouTube & co. when yt-dlp is installed)."""
    if not re.match(r"^https?://", url or ""):
        raise ValueError("video_url must start with http:// or https://")
    uid = secrets.token_hex(6)
    d = _uploads() / uid
    d.mkdir()
    direct = re.search(r"\.(mp4|mov|mkv|webm|m4v|avi)(\?|$)", urllib.parse.urlparse(url).path + "?", re.I)
    ytdlp = shutil.which("yt-dlp")
    if not direct and not ytdlp:
        try:
            import yt_dlp  # noqa: F401
            ytdlp = [sys.executable, "-m", "yt_dlp"]
        except ImportError:
            pass
    if not direct and ytdlp:
        log(f"Downloading with yt-dlp: {url}")
        cmd = (ytdlp if isinstance(ytdlp, list) else [ytdlp]) + [
            "-f", "bv*[height<=1080]+ba/b[height<=1080]/b", "--merge-output-format", "mp4",
            "--no-playlist", "-o", str(d / "%(title).80s.%(ext)s"), url]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            shutil.rmtree(d, ignore_errors=True)
            raise RuntimeError("yt-dlp: " + (r.stderr.strip().splitlines() or ["failed"])[-1])
    else:
        log(f"Downloading {url}")
        name = clean_name(urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name) or "video.mp4")
        if Path(name).suffix.lower() not in VIDEO_EXT:
            name += ".mp4"
        req = urllib.request.Request(url, headers={"User-Agent": "ai-social-video-editor"})
        with urllib.request.urlopen(req, timeout=60) as r, open(d / name, "wb") as f:
            got = 0
            while chunk := r.read(1 << 20):
                got += len(chunk)
                if got > MAX_UPLOAD:
                    raise ValueError("the file is bigger than the upload limit")
                f.write(chunk)
    info = upload_info(d)
    if not info:
        raise RuntimeError("the download made no file")
    return info


def resolve_file(value, what="video"):
    """upload:<id>, an upload id, or a path inside the allowed folders -> real path."""
    v = (value or "").strip()
    if not v:
        return ""
    u = find_upload(v.removeprefix("upload:"))
    if u:
        return u["path"]
    p = allowed_path(v)
    if p and p.is_file():
        return str(p)
    raise ValueError(f"{what}: '{v}' isn't an upload id or a file in the server's media folders")


# ----------------------------------------------------------------------- jobs ---

class Jobs:
    """One video at a time (it uses the whole CPU); the rest wait in line."""

    def __init__(self):
        self.path = DATA / "jobs.json"
        self.lock = threading.Lock()
        self.wake = threading.Event()
        try:
            self.jobs = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.jobs = []
        for j in self.jobs:
            if j["status"] in ("running", "downloading"):
                j.update(status="failed", error="The server restarted while this was running.",
                         finished=time.time())
        self.save()
        threading.Thread(target=self.worker, daemon=True).start()

    def save(self):
        with self.lock:
            keep = self.jobs[-500:]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(keep, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    def get(self, jid):
        return next((j for j in self.jobs if j["id"] == jid), None)

    def busy(self):
        return any(j["status"] in ("running", "downloading") for j in self.jobs)

    def submit(self, opts, source="api"):
        opts = dict(opts or {})
        cb = (opts.pop("callback_url", "") or "").strip()
        if cb and not re.match(r"^https?://", cb):
            raise ValueError("callback_url must start with http:// or https://")
        url = (opts.pop("video_url", "") or "").strip()
        vid = opts.get("video") or opts.pop("upload_id", "")
        if not url and not vid:
            raise ValueError("Give a video: 'video' (an upload id from POST /api/v1/uploads, or a "
                             "server path) or 'video_url' (a link to download).")
        if not url:
            opts["video"] = resolve_file(vid)
        for k in ("music", "logo", "end_file"):
            if opts.get(k):
                opts[k] = resolve_file(opts[k], k)
        full = {**DEFAULT_JOB, **{k: v for k, v in opts.items()
                                   if not (k in DEFAULT_JOB and v in ("", None, []))}}
        if isinstance(full.get("platforms"), str):
            full["platforms"] = [p for p in re.split(r"[,\s]+", full["platforms"]) if p]
        if "all" in full["platforms"]:
            full["platforms"] = list(core.social_editor.PLATFORMS)
        bad = [p for p in full["platforms"] if p not in core.social_editor.PLATFORMS]
        if bad:
            raise ValueError(f"Unknown platform(s): {', '.join(bad)}. Use: {', '.join(core.social_editor.PLATFORMS)}")
        j = {"id": secrets.token_hex(6), "status": "queued", "source": source, "created": time.time(),
             "started": None, "finished": None, "options": full, "video_url": url, "callback_url": cb,
             "progress": 0, "error": "", "folder": "", "project_id": ""}
        with self.lock:
            idle = not self.busy() and not any(x["status"] == "queued" for x in self.jobs)
            self.jobs.append(j)
        self.save()
        self.wake.set()
        if idle:                       # let the page's progress bar start right away
            for _ in range(40):
                if j["status"] != "queued":
                    break
                time.sleep(0.05)
        return j

    def cancel(self, jid):
        j = self.get(jid)
        if not j:
            return None
        if j["status"] == "queued":
            j.update(status="canceled", finished=time.time())
        elif j["status"] in ("running", "downloading"):
            j["cancel"] = True
            _kill_children()         # stops ffmpeg; the editor then stops with an error
        self.save()
        return j

    def worker(self):
        while True:
            j = next((x for x in self.jobs if x["status"] == "queued"), None)
            if not j:
                self.wake.wait(5)
                self.wake.clear()
                continue
            try:
                self.run(j)
            except Exception as e:
                j.update(status="failed", error=f"{type(e).__name__}: {e}")
                traceback.print_exc()
            j["finished"] = j.get("finished") or time.time()
            j.pop("cancel", None)
            self.save()
            notify(j)

    def run(self, j):
        j["started"] = time.time()
        if j["video_url"]:
            j["status"] = "downloading"
            self.save()
            info = fetch_url(j["video_url"])
            j["options"]["video"] = info["path"]
            j["upload_id"] = info["id"]
        j["status"] = "running"
        self.save()
        keep = dict(api._settings.get("last_options") or {})
        api.out_root = str(DATA / "projects" / (time.strftime("%Y%m%d-%H%M%S-") + j["id"]))
        r = api.start(j["options"])
        if j["source"] != "web":                   # API jobs don't change the page's remembered choices
            api._settings["last_options"] = keep
            core.save_settings(api._settings)
        if not r.get("ok"):
            j.update(status="failed", error=r.get("error", "could not start"))
            return
        j["job_ref"] = api._job.get("id")
        while api._job["running"]:
            time.sleep(1)
            j["progress"] = int(core.job_progress.snapshot()["pct"])
        log = api._job["log"]
        (DATA / "logs").mkdir(exist_ok=True)
        (DATA / "logs" / f"{j['id']}.log").write_text(log, encoding="utf-8")
        if j.get("cancel"):
            j.update(status="canceled", error="Stopped by request.")
        elif api._job["error"]:
            j.update(status="failed", error=api._job["error"])
        else:
            j.update(status="done", progress=100, folder=api._job["folder"],
                     project_id=pid_of(api._job["folder"]))

    def log(self, j):
        if j["status"] == "running":
            return api._job["log"]
        f = DATA / "logs" / f"{j['id']}.log"
        return f.read_text(encoding="utf-8") if f.exists() else ""


def _kill_children():
    try:
        if os.name == "nt":
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={os.getpid()}').ProcessId"],
                                 capture_output=True, text=True, creationflags=0x08000000).stdout
            for pid in re.findall(r"\d+", out):
                subprocess.run(["taskkill", "/F", "/T", "/PID", pid], capture_output=True,
                               creationflags=0x08000000)
        else:
            subprocess.run(["pkill", "-TERM", "-P", str(os.getpid())], capture_output=True)
    except Exception:
        pass


JOBS = None


def public_job(j, base=""):
    out = {k: j.get(k) for k in ("id", "status", "source", "created", "started", "finished",
                                 "progress", "error", "project_id", "video_url", "callback_url")}
    o = dict(j.get("options") or {})
    out["options"] = o
    out["links"] = {"self": f"{base}/api/v1/jobs/{j['id']}", "log": f"{base}/api/v1/jobs/{j['id']}/log"}
    if j.get("project_id"):
        out["links"]["project"] = f"{base}/api/v1/projects/{j['project_id']}"
        out["links"]["zip"] = f"{base}/api/v1/projects/{j['project_id']}/zip"
    return out


def project_json(folder, base=""):
    pid = pid_of(folder)
    d = api.project(folder)
    if not d.get("ok"):
        return d
    items = []
    for it in d["items"]:
        vids = [{"file": v["rel"], "platforms": v["platforms"], "shape": v["shape"], "seconds": v["secs"],
                 "edited": v["has_original"],
                 "download_url": base + f"/api/v1/projects/{pid}/files/{urllib.parse.quote(v['rel'])}",
                 "public_url": base + signed_link(pid, v["rel"])} for v in it["videos"]]
        items.append({"id": it["id"], "title": it.get("title", ""), "caption": it.get("caption", ""),
                      "hashtags": it.get("hashtags", ""), "score": it.get("score"),
                      "status": it["status"], "moment": it.get("moment", ""),
                      "range": it.get("range"), "videos": vids})
    s = d["summary"]
    return {"id": pid, "name": s["name"], "folder": str(folder), "made": s["made"],
            "content": s["content"], "title": s["title"], "source": d.get("source", ""),
            "counts": {k: s[k] for k in ("shorts", "approved", "posted")}, "items": items,
            "links": {"self": f"{base}/api/v1/projects/{pid}", "zip": f"{base}/api/v1/projects/{pid}/zip",
                      "review_page": f"{base}/review/{pid}/"}}


def base_url(handler=None):
    if PUBLIC_URL:
        return PUBLIC_URL.rstrip("/")
    if handler is not None and handler.headers.get("Host"):
        proto = handler.headers.get("X-Forwarded-Proto") or "http"
        return f"{proto}://{handler.headers['Host']}"
    return f"http://{CFG.get('_host', 'localhost')}"


# ------------------------------------------------------------------- webhooks ---

def notify(j):
    targets = []
    if j.get("callback_url"):
        targets.append({"url": j["callback_url"], "secret": CFG.get("callback_secret", "")})
    ev = "job.done" if j["status"] == "done" else f"job.{j['status']}"
    for w in CFG.get("webhooks", []):
        if not w.get("events") or ev in w["events"] or "*" in w["events"]:
            targets.append(w)
    if not targets:
        return
    base = base_url()
    body = {"event": ev, "job": public_job(j, base), "sent_at": time.time()}
    if j["status"] == "done" and j.get("folder"):
        try:
            body["project"] = project_json(Path(j["folder"]), base)
        except Exception as e:
            body["project_error"] = str(e)

    def send(t):
        data = json.dumps(body).encode()
        hdr = {"Content-Type": "application/json", "User-Agent": "ai-social-video-editor",
               "X-AISVE-Event": ev}
        if t.get("secret"):
            hdr["X-AISVE-Signature"] = "sha256=" + hmac.new(t["secret"].encode(), data,
                                                           hashlib.sha256).hexdigest()
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(t["url"], data=data, headers=hdr),
                                            timeout=20) as r:
                    if r.status < 300:
                        return
            except Exception as e:
                print(f"webhook {t['url']}: {e}")
            time.sleep(5 * (attempt + 1) ** 2)
    for t in targets:
        threading.Thread(target=send, args=(t,), daemon=True).start()


# ----------------------------------------------------------- review page proxy ---

REVIEWS = {}


def open_review(folder):
    pid = pid_of(folder)
    old = REVIEWS.pop(pid, None)
    if old:
        old.shutdown()
    srv, _url, _items = core.approve_and_post.start_server(folder)
    REVIEWS[pid] = srv
    return f"/review/{pid}/"


# --------------------------------------------------------------------- web page ---

SHIM = r"""<script>
window.AISVE_WEB = true;
(function(){
async function rpc(m, args){
  const r = await fetch('/rpc/'+m, {method:'POST', headers:{'Content-Type':'application/json','X-AISVE':'1'},
                                     body: JSON.stringify({args})});
  if (r.status === 401) { location.href = '/login'; throw new Error('signed out'); }
  const t = await r.text(); let j; try { j = JSON.parse(t); } catch(e) { throw new Error(t); }
  if (!r.ok) throw new Error(j.error || t); return j.result;
}
function overlay(t){ let o=document.getElementById('aisveUp'); if(!o){ o=document.createElement('div'); o.id='aisveUp';
  o.style.cssText='position:fixed;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;z-index:9999;color:#fff;font:15px system-ui';
  o.innerHTML='<div style="background:#1c1c26;padding:22px 26px;border-radius:12px;min-width:320px"><b>Uploading to the server</b><div id="aisveUpT" style="margin:8px 0;color:#aaa"></div><div style="height:8px;background:#333;border-radius:4px"><div id="aisveUpB" style="height:8px;width:0;background:#7c5cff;border-radius:4px"></div></div></div>';
  document.body.appendChild(o);} o.style.display = t===null?'none':'flex'; return o; }
function upload(accept){ return new Promise(res=>{
  const i=document.createElement('input'); i.type='file'; i.accept=accept;
  i.onchange=()=>{ const f=i.files[0]; if(!f) return res('');
    overlay(''); const x=new XMLHttpRequest(); x.open('POST','/api/v1/uploads?filename='+encodeURIComponent(f.name));
    x.setRequestHeader('X-AISVE','1');
    x.upload.onprogress=e=>{ document.getElementById('aisveUpT').textContent=f.name+': '+Math.round(e.loaded/1048576)+' of '+Math.round(e.total/1048576)+' MB';
      document.getElementById('aisveUpB').style.width=(100*e.loaded/e.total)+'%'; };
    x.onload=()=>{ overlay(null); try{ const j=JSON.parse(x.responseText); if(x.status>=300) throw new Error(j.error); res(j.path); }catch(e){ alert('Upload failed: '+e.message); res(''); } };
    x.onerror=()=>{ overlay(null); alert('Upload failed (connection).'); res(''); };
    x.send(f); };
  i.addEventListener('cancel',()=>res('')); i.click(); }); }
const local = {
  pick_video: ()=>upload('video/*,.mkv,.mov,.ts'),
  pick_audio: ()=>upload('audio/*'),
  pick_image: ()=>upload('image/*'),
  pick_end_file: ()=>upload('image/*,video/*'),
  pick_folder: async()=>prompt('Folder on the SERVER (inside its media or data folders):')||'',
  add_project: async()=>{ const p=prompt('Project folder on the SERVER (it has a posts.json):'); if(!p) return {ok:false}; return rpc('add_project',[p]); },
  open_url: async(u)=>{ window.open(u,'_blank'); },
  open_path: async(p)=>{ if(p) { try{ openProject(p); }catch(e){} } },
  open_approval: async(f)=>{ const r=await rpc('open_approval',[f]); if(r.ok) location.href=r.url; return r; },
  go_home: async()=>{ location.href='/'; },
};
window.pywebview = { api: new Proxy({}, { get: (_, m) => local[m] || ((...a) => rpc(m, a)) }) };
document.addEventListener('DOMContentLoaded', ()=>{ setTimeout(()=>{
  window.dispatchEvent(new Event('pywebviewready'));
  if (location.hash==='#proj') { try{ go('proj'); }catch(e){} }
  serverCard(); }, 0); });

async function serverCard(){
  const page=document.getElementById('p-set'); if(!page) return;
  const c=document.createElement('div'); c.className='card'; c.id='srvCard';
  c.innerHTML=`<style>#srvCard a{color:#c9bcff} #srvCard h3{font-size:14px;margin:18px 0 2px} #srvCard .row button{flex:0 0 auto}</style>
   <h2>Server: API keys, webhooks, password</h2>
   <div class="muted">Automations (n8n, Make, Zapier, scripts) use an API key: <code>Authorization: Bearer &lt;key&gt;</code>. <a href="/docs" target="_blank">Open the API docs</a> · <a href="/logout">Sign out</a></div>
   <div id="srvKeys" style="margin-top:8px"></div>
   <div class="row" style="margin-top:8px"><input type="text" id="srvKeyName" placeholder="Name, e.g. n8n"><button class="acc" id="srvNewKey">New API key</button></div>
   <div id="srvKeyOut"></div>
   <h3>Webhooks</h3><div class="muted">When a video is finished (or fails), the server POSTs the job and its download links here.</div>
   <div id="srvHooks"></div><div class="muted" id="srvCb" style="margin:6px 0"></div>
   <div class="row"><input type="text" id="srvHookUrl" placeholder="https://your-n8n/webhook/..."><button id="srvAddHook">Add webhook</button></div>
   <h3>Admin password</h3>
   <div class="row"><input id="srvPw" type="password" placeholder="New password (8+ characters)"><button id="srvSetPw">Change</button></div>`;
  page.appendChild(c);
  const $$=id=>document.getElementById(id), E=s=>String(s).replace(/[&<>"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
  async function load(){ const s=await rpc('server_info',[]);
    $$('srvKeys').innerHTML=s.keys.map(k=>`<div class="check"><span class="dot ok"></span><div class="tx"><b>${E(k.name)}</b><span>${E(k.prefix)}… · made ${new Date(k.created*1000).toLocaleDateString()}${k.last_used?' · used '+new Date(k.last_used*1000).toLocaleString():' · never used'}</span></div><button class="sm" data-k="${k.id}">Delete</button></div>`).join('')||'<p class="hint">No keys.</p>';
    $$('srvKeys').querySelectorAll('button').forEach(b=>b.onclick=async()=>{ if(confirm('Delete this key? Automations using it stop working.')){ await rpc('server_del_key',[b.dataset.k]); load(); } });
    $$('srvHooks').innerHTML=s.webhooks.map((w,i)=>`<div class="check"><span class="dot ok"></span><div class="tx"><b>${E(w.url)}</b><span>secret: <code>${E(w.secret)}</code> (check the X-AISVE-Signature header)</span></div><button class="sm" data-i="${i}">Remove</button></div>`).join('');
    $$('srvCb').innerHTML='Jobs with their own <code>callback_url</code> are signed with: <code>'+E(s.callback_secret)+'</code>';
    $$('srvHooks').querySelectorAll('button').forEach(b=>b.onclick=async()=>{ await rpc('server_del_hook',[+b.dataset.i]); load(); }); }
  $$('srvNewKey').onclick=async()=>{ const r=await rpc('server_new_key',[$$('srvKeyName').value]);
    $$('srvKeyOut').innerHTML=`<div class="status ok" style="margin-top:8px">Copy it now, it is shown only once:<br><code style="user-select:all;word-break:break-all">${E(r.key)}</code></div>`; load(); };
  $$('srvAddHook').onclick=async()=>{ const r=await rpc('server_add_hook',[$$('srvHookUrl').value]); if(r.error) alert(r.error); $$('srvHookUrl').value=''; load(); };
  $$('srvSetPw').onclick=async()=>{ const r=await rpc('server_set_password',[$$('srvPw').value]); if(r.error) alert(r.error); else { alert('Password changed. Sign in again.'); location.href='/login'; } };
  load();
}
})();
</script>"""

LOGIN = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Sign in · AI Social Video Editor</title><style>
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0f0f14;color:#eee;font:15px system-ui,sans-serif}
form{background:#1a1a23;padding:30px;border-radius:14px;width:320px;box-shadow:0 10px 40px #0008}
h1{font-size:20px;margin:0 0 4px}p{color:#999;margin:0 0 18px;font-size:13px}
input{width:100%;box-sizing:border-box;padding:11px;border-radius:8px;border:1px solid #333;background:#111;color:#eee;font-size:15px}
button{margin-top:12px;width:100%;padding:11px;border:0;border-radius:8px;background:#7c5cff;color:#fff;font-size:15px;cursor:pointer}
.e{color:#ff8a80;font-size:13px;margin-top:10px}</style></head><body>
<form method="post" action="/login"><h1>AI Social Video Editor</h1><p>Server · version VERSION</p>
<input type="password" name="password" placeholder="Admin password" autofocus required>
<button>Sign in</button>ERR<p style="margin:16px 0 0">First start? The password is in FIRST-START.txt in the server's data folder (or in its log).</p></form></body></html>"""


# ---------------------------------------------------------------------- RPC ---

RPC_OK = {"get_settings", "poll", "voice_sample", "setup_status", "projects", "check_update",
          "use_music", "update_status", "update_item", "trim_clip", "test_postiz", "suggest_music",
          "set_postiz", "set_key", "restore_clip", "project", "preview_url", "forget_project",
          "models", "download_models", "clear_postiz", "choices", "add_voice", "apply_update"}
FOLDER_FIRST = {"project", "trim_clip", "restore_clip", "add_voice", "update_item"}


def rpc(method, args):
    if method == "start":
        try:
            j = JOBS.submit(args[0] if args else {}, source="web")
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        if j["status"] == "queued":
            return {"ok": False, "error": f"Another video is being made. Yours is in the queue (job {j['id']}) "
                                          "and starts by itself when that one is done."}
        if j["status"] == "failed":
            return {"ok": False, "error": j["error"]}
        return {"ok": True, "job": j["id"]}
    if method == "open_approval":
        f = Path(args[0])
        if f not in api._project_folders():
            return {"ok": False, "error": "Unknown project."}
        try:
            return {"ok": True, "url": open_review(f)}
        except SystemExit as e:
            return {"ok": False, "error": str(e)}
    if method == "add_project":
        p = allowed_path(args[0] if args else "")
        if not p or not (p / "posts.json").exists():
            return {"ok": False, "error": "That folder isn't a project inside the server's data or media folders."}
        api._remember(p)
        return {"ok": True, "folder": str(p)}
    if method == "server_info":
        return {"keys": [{k: v for k, v in x.items() if k != "hash"} for x in CFG.get("keys", [])],
                "webhooks": CFG.get("webhooks", []), "callback_secret": CFG.get("callback_secret", "")}
    if method == "server_new_key":
        key, rec = new_key(args[0] if args else "")
        return {"key": key, "id": rec["id"]}
    if method == "server_del_key":
        CFG["keys"] = [k for k in CFG.get("keys", []) if k["id"] != args[0]]
        save_cfg()
        return True
    if method == "server_add_hook":
        try:
            return add_hook(args[0] if args else "")
        except ValueError as e:
            return {"error": str(e)}
    if method == "server_del_hook":
        hooks = CFG.get("webhooks", [])
        if 0 <= args[0] < len(hooks):
            hooks.pop(args[0])
            save_cfg()
        return True
    if method == "server_set_password":
        try:
            set_password(args[0])
            return {"ok": True}
        except ValueError as e:
            return {"error": str(e)}
    if method not in RPC_OK:
        raise PermissionError(f"'{method}' isn't available in the web version")
    if method in FOLDER_FIRST:
        if not args or Path(args[0]) not in api._project_folders():
            raise PermissionError("unknown project")
    if method == "preview_url" and not allowed_path(args[0] if args else ""):
        return ""
    return getattr(api, method)(*args)


def add_hook(url, events=None):
    if not re.match(r"^https?://", url or ""):
        raise ValueError("The webhook address must start with http:// or https://")
    w = {"id": secrets.token_hex(4), "url": url, "secret": secrets.token_hex(16),
         "events": events or ["job.done", "job.failed"], "created": time.time()}
    CFG.setdefault("webhooks", []).append(w)
    save_cfg()
    return w


def after_update(res):
    """The Update button on the server: wait for the video being made, then restart."""
    import updater
    while JOBS.busy():
        updater.status["step"] = "Updated. Restarting when the current video is finished..."
        time.sleep(5)
    time.sleep(1)
    print("Restarting after the update...")
    if res.get("restart") == "relaunch" and res.get("exe"):
        subprocess.Popen([res["exe"], *sys.argv[1:]], close_fds=True, start_new_session=True)
        os._exit(0)
    if getattr(sys, "frozen", False):
        subprocess.Popen([sys.executable, *sys.argv[1:]], close_fds=True, start_new_session=True)
        os._exit(0)
    if os.environ.get("AISVE_SUPERVISED"):      # Docker / systemd restarts us
        os._exit(3)
    os.execv(sys.executable, [sys.executable, *sys.argv])


# -------------------------------------------------------------------- HTTP ---

def send_file(h, f, download=False):
    size = f.stat().st_size
    start, end = 0, size - 1
    m = re.match(r"bytes=(\d*)-(\d*)", h.headers.get("Range") or "")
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
        h.send_response(416)
        h.send_header("Content-Range", f"bytes */{size}")
        h.end_headers()
        return
    h.send_response(206 if m else 200)
    h.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(end - start + 1))
    if download:
        h.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(f.name)}")
    if m:
        h.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    h.end_headers()
    if h.command == "HEAD":
        return
    with open(f, "rb") as fh:
        fh.seek(start)
        left = end - start + 1
        try:
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                h.wfile.write(chunk)
                left -= len(chunk)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            pass


class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


FAILS = {}


class Handler(BaseHTTPRequestHandler):
    server_version = "AISVE"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        if os.environ.get("AISVE_LOG_REQUESTS"):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a))

    # ---- helpers
    def out(self, code, body, ctype="application/json", headers=None):
        if not isinstance(body, (bytes, str)):
            body = json.dumps(body, indent=1, default=str)
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if "json" in ctype or "text" in ctype else ""))
        self.send_header("Content-Length", str(len(b)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path.startswith("/api/"):
            self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if code >= 400:              # the request body may be unread: don't reuse this connection
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 10 << 20:
            raise ApiError(413, "body too big")
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        ctype = self.headers.get("Content-Type", "")
        if "application/x-www-form-urlencoded" in ctype:
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
        try:
            return json.loads(raw)
        except Exception:
            raise ApiError(400, "send JSON (Content-Type: application/json)")

    def auth(self):
        """-> 'key' | 'session' | None"""
        reload_cfg()
        h = self.headers
        key = ""
        a = h.get("Authorization", "")
        if a.lower().startswith("bearer "):
            key = a[7:].strip()
        key = key or h.get("X-API-Key", "") or \
            urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("api_key", [""])[0]
        if key and key_ok(key):
            return "key"
        if session_ok(h.get("Cookie")):
            # cookies only for same-site page calls (a custom header can't be sent cross-site)
            if self.command in ("GET", "HEAD") or h.get("X-AISVE") == "1":
                return "session"
        return None

    def need_auth(self):
        who = self.auth()
        if not who:
            raise ApiError(401, "Missing or wrong API key. Send 'Authorization: Bearer <key>'.")
        return who

    # ---- verbs
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key")
        self.send_header("Access-Control-Max-Age", "86400")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PATCH(self):
        self.route("PATCH")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        u = urllib.parse.urlparse(self.path)
        path, q = urllib.parse.unquote(u.path), urllib.parse.parse_qs(u.query)
        try:
            if path.startswith("/review/"):
                return self.review(method, u)
            if path.startswith("/api/"):
                return self.rest(method, path, q)
            return self.web(method, path, q)
        except ApiError as e:
            if e.code == 401 and not path.startswith(("/api/", "/rpc/", "/media/")):
                return self.redirect("/login")
            self.out(e.code, {"error": str(e)})
        except (ValueError, PermissionError) as e:
            self.out(403 if isinstance(e, PermissionError) else 400, {"error": str(e)})
        except (ConnectionResetError, BrokenPipeError):
            pass
        except Exception as e:
            traceback.print_exc()
            try:
                self.out(500, {"error": f"{type(e).__name__}: {e}"})
            except Exception:
                pass

    def redirect(self, to, cookie=None):
        self.close_connection = True
        self.send_response(303)
        self.send_header("Connection", "close")
        self.send_header("Location", to)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    # ---- the web app
    def web(self, method, path, q):
        if path == "/login":
            if method == "POST":
                reload_cfg()
                ip = self.client_address[0]
                fails = [t for t in FAILS.get(ip, []) if time.time() - t < 600]
                if len(fails) >= 10:
                    return self.out(429, LOGIN.replace("VERSION", core.__version__).replace(
                        "ERR", '<div class="e">Too many tries. Wait 10 minutes.</div>'), "text/html")
                pw = self.body().get("password", "")
                if check_password(pw):
                    FAILS.pop(ip, None)
                    secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") == "https"
                                           or PUBLIC_URL.startswith("https")) else ""
                    return self.redirect("/", f"aisve={make_session()}; Path=/; HttpOnly; SameSite=Lax; "
                                              f"Max-Age={30 * 86400}{secure}")
                FAILS[ip] = fails + [time.time()]
                time.sleep(1)
                err = '<div class="e">Wrong password.</div>'
            else:
                err = ""
            return self.out(200, LOGIN.replace("VERSION", core.__version__).replace("ERR", err), "text/html")
        if path == "/logout":
            return self.redirect("/login", "aisve=; Path=/; Max-Age=0")
        if path in ("/docs", "/docs/"):
            import api_docs
            return self.out(200, api_docs.page(core.__version__), "text/html")
        if path == "/favicon.ico":
            ico = Path(core.__file__).parent / "assets" / "icon.png"
            return send_file(self, ico) if ico.exists() else self.out(404, "")
        if path.startswith("/dl/"):                      # signed links: no key needed
            m = re.match(r"^/dl/([0-9a-f]{12})/(.+)$", path)
            exp, sig = q.get("exp", ["0"])[0], q.get("sig", [""])[0]
            if not m or int(exp) < time.time() or not hmac.compare_digest(
                    sign(f"dl:{m.group(1)}:{m.group(2)}:{exp}"), sig):
                raise ApiError(403, "This link is wrong or has expired.")
            folder = folder_of(m.group(1))
            f = folder and safe_rel(folder, m.group(2))
            if not f:
                raise ApiError(404, "file not found")
            return send_file(self, f)
        if path.startswith("/media/"):
            self.need_auth()
            m = re.match(r"^/media/([^/]+)/(.+)$", path)
            if not m or m.group(1) != api._media.token:
                raise ApiError(404, "not found")
            raw = m.group(2)
            if os.name == "nt":
                raw = raw.replace("/", os.sep)
            elif not raw.startswith("/"):
                raw = "/" + raw
            f = Path(raw).resolve()
            if not api._media.ok(f) or not f.is_file():
                raise ApiError(404, "not found")
            return send_file(self, f)
        if path.startswith("/rpc/"):
            if method != "POST":
                raise ApiError(405, "POST only")
            self.need_auth()
            b = self.body()
            return self.out(200, {"result": rpc(path[5:], b.get("args") or [])})
        if path in ("/", "/index.html"):
            if not session_ok(self.headers.get("Cookie")):
                return self.redirect("/login")
            page = core.MAIN_HTML.replace("<head>", "<head>" + SHIM, 1)
            return self.out(200, page, "text/html", {"Cache-Control": "no-store"})
        raise ApiError(404, "not found")

    def review(self, method, u):
        self.need_auth()
        m = re.match(r"^/review/([0-9a-f]{12})(/.*)?$", u.path)
        srv = m and REVIEWS.get(m.group(1))
        if not srv:
            folder = m and folder_of(m.group(1))
            if not folder:
                raise ApiError(404, "unknown project")
            open_review(folder)
            srv = REVIEWS[m.group(1)]
        if not m.group(2):
            return self.redirect(u.path + "/")
        port = srv.server_address[1]
        n = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(n) if n else None
        hdr = {k: self.headers[k] for k in ("Content-Type", "X-Token", "Range") if self.headers.get(k)}
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=900)
        c.request(method, m.group(2) + ("?" + u.query if u.query else ""), body=data, headers=hdr)
        r = c.getresponse()
        self.send_response(r.status)
        for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
            if r.getheader(k):
                self.send_header(k, r.getheader(k))
        self.end_headers()
        try:
            while chunk := r.read(1 << 16):
                self.wfile.write(chunk)
        finally:
            c.close()

    # ---- the REST API  (/api/v1/...)
    def rest(self, method, path, q):
        base = base_url(self)
        if path in ("/api/v1/health", "/api/health"):
            return self.out(200, {"ok": True, "version": core.__version__, "busy": JOBS.busy(),
                                  "queued": sum(1 for j in JOBS.jobs if j["status"] == "queued")})
        if path == "/api/openapi.json":
            import api_docs
            return self.out(200, api_docs.spec(core.__version__, base))
        self.need_auth()
        p = path.removeprefix("/api/v1").rstrip("/") or "/"
        parts = [x for x in p.split("/") if x]
        B = self.body if method in ("POST", "PATCH", "PUT") else (lambda: {})

        if p == "/info" and method == "GET":
            ch = api.choices()
            return self.out(200, {"version": core.__version__,
                                  "platforms": {k: {"shape": f"{v[1]}x{v[2]}", "max_seconds": v[3], "label": v[4],
                                                    "kind": v[0]} for k, v in core.social_editor.PLATFORMS.items()},
                                  "content_kinds": ch["content_kinds"], "moment_kinds": ch["kinds"],
                                  "caption_styles": ch["styles"], "languages": ch["languages"],
                                  "voices": ch["voice"], "job_defaults": DEFAULT_JOB,
                                  "setup": api.setup_status()})

        # uploads
        if parts[:1] == ["uploads"]:
            if method == "POST" and len(parts) == 1:
                n = int(self.headers.get("Content-Length") or 0)
                if not n:
                    raise ApiError(411, "send the file as the request body (with Content-Length)")
                if n > MAX_UPLOAD:
                    raise ApiError(413, f"bigger than the {MAX_UPLOAD >> 30} GB limit (AISVE_MAX_UPLOAD_GB)")
                uid = secrets.token_hex(6)
                d = _uploads() / uid
                d.mkdir()
                ctype = self.headers.get("Content-Type", "")
                bm = re.search(r"boundary=\"?([^\";]+)", ctype) if "multipart/form-data" in ctype else None
                name = clean_name(q.get("filename", [""])[0] or "video.mp4")
                try:
                    f = save_stream(self.rfile, n, d / name, bm.group(1) if bm else None)
                except Exception:
                    shutil.rmtree(d, ignore_errors=True)
                    raise
                if f.suffix.lower() not in UPLOAD_EXT:
                    shutil.rmtree(d, ignore_errors=True)
                    raise ApiError(415, f"'{f.suffix}' files aren't accepted (videos, audio, images)")
                return self.out(201, upload_info(d))
            if method == "POST" and parts[1:] == ["from-url"]:
                b = B()
                return self.out(201, fetch_url(b.get("url", "")))
            if method == "GET" and len(parts) == 1:
                ups = [upload_info(d) for d in sorted(_uploads().iterdir(), key=lambda d: d.stat().st_mtime,
                                                     reverse=True) if d.is_dir()]
                return self.out(200, [u for u in ups if u])
            if len(parts) == 2:
                u = find_upload(parts[1])
                if not u:
                    raise ApiError(404, "no such upload")
                if method == "GET":
                    return self.out(200, u)
                if method == "DELETE":
                    shutil.rmtree(_uploads() / parts[1], ignore_errors=True)
                    return self.out(200, {"deleted": parts[1]})

        # jobs
        if parts[:1] == ["jobs"]:
            if method == "POST" and len(parts) == 1:
                j = JOBS.submit(B(), source="api")
                return self.out(202, public_job(j, base))
            if method == "GET" and len(parts) == 1:
                st = q.get("status", [""])[0]
                js = [public_job(j, base) for j in reversed(JOBS.jobs) if not st or j["status"] == st]
                return self.out(200, js[:int(q.get("limit", ["50"])[0])])
            j = JOBS.get(parts[1]) if len(parts) > 1 else None
            if not j:
                raise ApiError(404, "no such job")
            if len(parts) == 2 and method == "GET":
                out = public_job(j, base)
                if j["status"] == "running":
                    out["progress"] = int(core.job_progress.snapshot()["pct"])
                if "log" in q:
                    out["log"] = JOBS.log(j)
                if j["status"] == "done" and j.get("folder") and Path(j["folder"]).exists():
                    out["project"] = project_json(Path(j["folder"]), base)
                return self.out(200, out)
            if parts[2:] == ["log"] and method == "GET":
                return self.out(200, JOBS.log(j), "text/plain")
            if len(parts) == 2 and method == "DELETE" or parts[2:] == ["cancel"] and method == "POST":
                return self.out(200, public_job(JOBS.cancel(j["id"]), base))

        # projects
        if parts[:1] == ["projects"]:
            if method == "GET" and len(parts) == 1:
                out = []
                for s in api.projects():
                    pid = pid_of(s["folder"])
                    out.append({"id": pid, **{k: s[k] for k in ("name", "folder", "made", "content", "title",
                                                                "shorts", "approved", "posted", "full")},
                                "links": {"self": f"{base}/api/v1/projects/{pid}"}})
                return self.out(200, out)
            if method == "POST" and len(parts) == 1:
                r = rpc("add_project", [B().get("folder", "")])
                if not r.get("ok"):
                    raise ApiError(400, r["error"])
                return self.out(201, project_json(Path(r["folder"]), base))
            folder = folder_of(parts[1]) if len(parts) > 1 else None
            if not folder:
                raise ApiError(404, "no such project")
            if len(parts) == 2:
                if method == "GET":
                    return self.out(200, project_json(folder, base))
                if method == "DELETE":
                    api.forget_project(str(folder))
                    deleted = False
                    if q.get("delete_files", ["0"])[0] in ("1", "true") and allowed_path(folder) \
                            and DATA.resolve() in folder.resolve().parents:
                        shutil.rmtree(folder, ignore_errors=True)
                        deleted = True
                    return self.out(200, {"forgotten": parts[1], "files_deleted": deleted})
            if parts[2:3] == ["zip"] and method == "GET":
                return self.zip(folder)
            if parts[2:3] == ["files"] and method in ("GET", "HEAD"):
                f = safe_rel(folder, "/".join(parts[3:]))
                if not f:
                    raise ApiError(404, "file not found")
                return send_file(self, f, download="download" in q)
            if parts[2:3] == ["videos"] and method == "POST" and len(parts) == 4:
                b = B()
                rel = b.get("file", "")
                if not safe_rel(folder, rel):
                    raise ApiError(404, "file not found in this project (use a 'file' from the project's videos)")
                act = parts[3]
                if act == "trim":
                    r = api.trim_clip(str(folder), rel, float(b.get("start", 0)), float(b["end"]))
                elif act == "voiceover":
                    r = api.add_voice(str(folder), rel, b.get("text", ""), b.get("voice") or core.voiceover.DEFAULT_VOICE,
                                      float(b.get("volume", 100)))
                elif act == "restore":
                    r = api.restore_clip(str(folder), rel)
                else:
                    raise ApiError(404, "use trim, voiceover or restore")
                if not r.get("ok"):
                    raise ApiError(400, r.get("error", "failed"))
                return self.out(200, project_json(folder, base))
            if parts[2:3] == ["items"] and len(parts) >= 4:
                items = {it["id"]: it for it in core.approve_and_post.build_queue(folder)}
                it = items.get(parts[3])
                if not it:
                    raise ApiError(404, f"no item '{parts[3]}' (items: {', '.join(items)})")
                b = B()
                aap = core.approve_and_post
                if len(parts) == 4 and method == "PATCH":
                    cur = aap.load_state(folder).get(it["id"], {})
                    r = api.update_item(str(folder), it["id"], b.get("title", cur.get("title", it["title"])),
                                        b.get("caption", cur.get("caption", it["caption"])),
                                        b.get("hashtags", cur.get("hashtags", it["hashtags"])))
                    if isinstance(r, dict) and r.get("ok") is False:
                        raise ApiError(400, r.get("error"))
                    return self.out(200, project_json(folder, base))
                act = parts[4] if len(parts) == 5 else ""
                if method == "POST" and act in ("approve", "reject"):
                    ht = b.get("hashtags")
                    if isinstance(ht, list):
                        ht = " ".join(ht)
                    e = aap.api_decide(folder, it, act, b.get("platforms"), b.get("title"), b.get("caption"), ht)
                    return self.out(200, {"item": it["id"], "state": e})
                if method == "POST" and act == "posted":
                    e = aap.api_mark_posted(folder, it, b.get("platform", "all"), b.get("done", True), b.get("url", ""))
                    return self.out(200, {"item": it["id"], "state": e})
                if method == "POST" and act == "postiz":
                    try:
                        e = aap.api_postiz(folder, it, b.get("channels") or [], b.get("mode", "draft"), b.get("date", ""))
                    except core.postiz.PostizError as ex:
                        raise ApiError(400, str(ex))
                    return self.out(200, {"item": it["id"], "state": e})

        if p == "/voice/sample" and method == "POST":
            b = B()
            if (b.get("voice") or core.voiceover.DEFAULT_VOICE) not in core.voiceover.VOICES:
                raise ApiError(400, "unknown voice: see GET /api/v1/info -> voices")
            r = api.voice_sample(b.get("text", ""), b.get("voice") or core.voiceover.DEFAULT_VOICE)
            if not r.get("ok"):
                raise ApiError(400, r["error"])
            import tempfile as _t
            return send_file(self, Path(_t.gettempdir()) / f"aisve_voice_{b.get('voice') or core.voiceover.DEFAULT_VOICE}.wav")

        if p == "/settings":
            if method == "GET":
                s = api.get_settings()
                return self.out(200, {"claude_key_set": s["anthropic_key"], "postiz_url": s["postiz_url"],
                                      "postiz_key_set": s["postiz_key"], "postiz_status": s["postiz_status"],
                                      "last_options": s["last_options"]})
            if method in ("PATCH", "PUT", "POST"):
                b = B()
                out = {}
                if "claude_key" in b:
                    out["claude"] = api.set_key("anthropic", b["claude_key"])
                if "postiz_url" in b or "postiz_key" in b:
                    if not b.get("postiz_url"):
                        out["postiz"] = api.clear_postiz()
                    else:
                        out["postiz"] = api.set_postiz(b["postiz_url"], b.get("postiz_key", ""))
                return self.out(200, out)
        if p == "/postiz/channels" and method == "GET":
            return self.out(200, api.test_postiz())

        if p == "/update":
            import updater
            if method == "GET":
                return self.out(200, {**updater.check(core.__version__), "status": dict(updater.status)})
            if method == "POST":
                ok = updater.start(core.__version__, "requirements-server.txt"
                                   if (Path(core.__file__).parent / "requirements-server.txt").exists()
                                   else "requirements.txt", on_done=after_update)
                return self.out(202 if ok else 409, {"started": ok, "status": dict(updater.status)})

        if parts[:1] == ["webhooks"]:
            if method == "GET":
                return self.out(200, {"webhooks": CFG.get("webhooks", []),
                                      "callback_secret": CFG.get("callback_secret", "")})
            if method == "POST":
                b = B()
                return self.out(201, add_hook(b.get("url", ""), b.get("events")))
            if method == "DELETE" and len(parts) == 2:
                CFG["webhooks"] = [w for w in CFG.get("webhooks", []) if w["id"] != parts[1]]
                save_cfg()
                return self.out(200, {"deleted": parts[1]})

        if parts[:1] == ["keys"]:
            if method == "GET":
                return self.out(200, [{k: v for k, v in x.items() if k != "hash"} for x in CFG.get("keys", [])])
            if method == "POST":
                key, rec = new_key(B().get("name", ""))
                return self.out(201, {"key": key, **{k: v for k, v in rec.items() if k != "hash"}})
            if method == "DELETE" and len(parts) == 2:
                CFG["keys"] = [k for k in CFG.get("keys", []) if k["id"] != parts[1]]
                save_cfg()
                return self.out(200, {"deleted": parts[1]})

        raise ApiError(404, f"No {method} {path}. See /docs")

    def zip(self, folder):
        files = [folder / "posts.json"] + sorted(p for sub in ("FULL", "SHORTS") for p in (folder / sub).glob("*")
                                                 if p.is_file())
        tmp = Path(tempfile.mkstemp(suffix=".zip", dir=DATA)[1])
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
                for f in files:
                    if f.exists():
                        z.write(f, f.relative_to(folder))
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(tmp.stat().st_size))
            self.send_header("Content-Disposition", f'attachment; filename="{folder.name}.zip"')
            self.end_headers()
            with open(tmp, "rb") as fh:
                shutil.copyfileobj(fh, self.wfile, 1 << 20)
        finally:
            tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------- main ---

def default_data():
    """./server-data next to the code; for the installed desktop app, the user's app-data folder."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent / "server-data"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AI Social Video Editor" / "server"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "AI Social Video Editor" / "server"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ai-social-video-editor" / "server"


def main(argv=None, app_module=None):
    global core, api, CFG, DATA, MEDIA_ROOTS, PUBLIC_URL, JOBS
    ap = argparse.ArgumentParser(prog="ai-social-video-editor --server",
                                 description="Run AI Social Video Editor as a web server with an API.")
    ap.add_argument("--host", default=os.environ.get("AISVE_HOST", "0.0.0.0"),
                    help="address to listen on (127.0.0.1 = this computer only)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("AISVE_PORT", "8765")))
    ap.add_argument("--data", default=os.environ.get("AISVE_DATA", ""),
                    help="folder for uploads, projects, settings (default ./server-data)")
    ap.add_argument("--media", nargs="*", default=[m for m in os.environ.get("AISVE_MEDIA", "").split(os.pathsep) if m],
                    help="extra server folders the API may read videos from")
    ap.add_argument("--public-url", default=os.environ.get("AISVE_PUBLIC_URL", ""),
                    help="the address people use, e.g. https://clips.example.com (for links in webhooks)")
    ap.add_argument("--password", default="", help="set the admin password")
    ap.add_argument("--new-key", metavar="NAME", help="print a new API key and exit")
    ap.add_argument("--open", action="store_true", help="open the web app in this computer's browser")
    a = ap.parse_args(argv)

    DATA = Path(a.data or os.environ.get("AISVE_DATA") or default_data()).expanduser().resolve()
    DATA.mkdir(parents=True, exist_ok=True)
    MEDIA_ROOTS = [Path(m).expanduser().resolve() for m in a.media]
    PUBLIC_URL = a.public_url
    try:
        CFG = json.loads((DATA / "server.json").read_text(encoding="utf-8"))
    except Exception:
        CFG = {}
    if "secret" not in CFG or "callback_secret" not in CFG:
        CFG.setdefault("secret", secrets.token_hex(32))
        CFG.setdefault("callback_secret", secrets.token_hex(16))
        save_cfg()
    if a.new_key:
        if a.password:
            set_password(a.password)
        key, _ = new_key(a.new_key)
        print(key)
        return
    first_start(a.password or None)

    if app_module is None:
        import app as app_module
    core = app_module
    core.SETTINGS_DIR = DATA / "config"                 # the server keeps its own settings
    core.SETTINGS_FILE = core.SETTINGS_DIR / "settings.json"
    core.postiz.settings_file = lambda: core.SETTINGS_FILE
    core.approve_and_post.REMOTE = True
    os.environ["AISVE_SERVER"] = "1"
    api = core.Api()
    try:
        api._media.srv.shutdown()                       # the desktop's local media server isn't used
    except Exception:
        pass
    api._media = WebMedia()
    api._after_update = after_update
    JOBS = Jobs()
    CFG["_host"] = f"{'localhost' if a.host in ('0.0.0.0', '::') else a.host}:{a.port}"

    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    shown = "localhost" if a.host in ("0.0.0.0", "::") else a.host
    print(f"AI Social Video Editor {core.__version__} server")
    print(f"  web app : http://{shown}:{a.port}/   (sign in with the admin password)")
    print(f"  API docs: http://{shown}:{a.port}/docs")
    print(f"  data    : {DATA}")
    if sys.stdout:
        sys.stdout.flush()
    if a.open:
        import webbrowser
        threading.Timer(1.0, webbrowser.open, [f"http://{shown}:{a.port}/"]).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _kill_children()


if __name__ == "__main__":
    main()
