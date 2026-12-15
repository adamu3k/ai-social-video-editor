"""Postiz (self-hosted or cloud) connector.

Sends an approved video to your Postiz as a draft or scheduled post, using
the Postiz public API: GET /integrations, POST /upload, POST /posts.
The address and API key live only in this PC's settings.json; the key is
never sent to the review page.
"""
import json
import mimetypes
import os
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

APP_NAME = "AI Social Video Editor"
CLOUD_API = "https://api.postiz.com/public/v1"
CLOUD_UI = "https://platform.postiz.com"

# Postiz channel type -> which of our rendered videos it gets
# (None = no exact match: use the main video of that item)
CHANNEL_PLATFORM = {
    "x": "twitter", "youtube": "youtube", "tiktok": "tiktok",
    "instagram": "instagram", "instagram-standalone": "instagram",
    "facebook": "facebook", "linkedin": "linkedin", "linkedin-page": "linkedin",
    "threads": None, "bluesky": None, "mastodon": None, "telegram": None,
    "nostr": None, "vk": None,
}
TEXT_LIMIT = {"x": 280, "bluesky": 300, "threads": 500, "mastodon": 500}


# ------------------------------------------------------------- settings --

def settings_file():
    if os.name == "nt":
        d = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    else:
        d = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) \
            / "ai-social-video-editor"
    return d / "settings.json"


def load_config():
    """-> (api_base, ui_url, key) or (None, None, None) when not set up."""
    try:
        s = json.loads(settings_file().read_text(encoding="utf-8"))
    except Exception:
        return None, None, None
    key = (s.get("postiz_key") or "").strip()
    if not key:
        return None, None, None
    api, ui = normalize(s.get("postiz_url") or "")
    return api, ui, key


def normalize(url):
    """User's Postiz address -> (API base, web address).
    ''                          -> Postiz cloud
    https://postiz.me.com       -> https://postiz.me.com/api/public/v1
    .../api/public/v1 or .../public/v1 given directly is kept."""
    url = (url or "").strip().rstrip("/")
    if not url or "postiz.com" in url and ("api.postiz.com" in url or "platform.postiz.com" in url):
        return CLOUD_API, CLOUD_UI
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    for tail in ("/api/public/v1", "/public/v1"):
        if url.endswith(tail):
            return url, url[: -len(tail)].removesuffix("/api") or url
    if url.endswith("/api"):
        return url + "/public/v1", url[:-4]
    return url + "/api/public/v1", url


# ----------------------------------------------------------------- HTTP --

class PostizError(Exception):
    pass


def _request(method, url, key, body=None, ctype=None, timeout=60, length=None):
    headers = {"Authorization": key, "Accept": "application/json",
               "User-Agent": "ai-social-video-editor"}
    if ctype:
        headers["Content-Type"] = ctype
    if length is not None:              # streamed body: the size must be given
        headers["Content-Length"] = str(length)
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        msg = {401: "Postiz didn't accept the API key (check it in Postiz: Settings > Developers).",
               403: "Postiz says this API key can't use that channel.",
               404: "Postiz address not found - check the address under Accounts.",
               413: "The video is too big for your Postiz server's upload limit.",
               429: "Postiz rate limit reached (it allows only a few API calls per hour). Try again later."
               }.get(e.code, f"Postiz error {e.code}: {detail}")
        raise PostizError(msg) from None
    except urllib.error.URLError as e:
        raise PostizError(f"Can't reach Postiz at {url.split('/api')[0]} ({e.reason}).") from None
    except TimeoutError:
        raise PostizError("Postiz took too long to answer.") from None
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        raise PostizError("Postiz answered with something that isn't JSON - "
                          "is the address right?") from None


_cache = {}


def list_channels(api, key, fresh=False):
    """Connected Postiz channels (cached 10 min: the API allows few calls per hour)."""
    hit = _cache.get((api, key))
    if hit and not fresh and time.time() - hit[0] < 600:
        return hit[1]
    data = _request("GET", api + "/integrations", key, timeout=20)
    if not isinstance(data, list):
        raise PostizError("Unexpected answer from Postiz /integrations.")
    out = []
    for c in data:
        ident = c.get("identifier") or ""
        out.append({"id": c.get("id"), "name": c.get("name") or ident,
                    "identifier": ident, "picture": c.get("picture") or "",
                    "disabled": bool(c.get("disabled")),
                    "supported": ident in CHANNEL_PLATFORM,
                    "platform": CHANNEL_PLATFORM.get(ident)})
    _cache[(api, key)] = (time.time(), out)
    return out


class _MultipartStream:
    """The multipart body (head + video file + tail), read piece by piece while
    uploading, so a multi-GB video is never loaded into memory all at once."""

    def __init__(self, head, path, tail):
        self._parts = [head, None, tail]
        self._path = path
        self._fh = None
        self.length = len(head) + path.stat().st_size + len(tail)

    def read(self, n=-1):
        if n is None or n < 0:
            n = 1 << 20
        while self._parts:
            part = self._parts[0]
            if part is None:                       # the video file itself
                if self._fh is None:
                    self._fh = open(self._path, "rb")
                chunk = self._fh.read(n)
                if chunk:
                    return chunk
                self._fh.close()
                self._parts.pop(0)
                continue
            self._parts.pop(0)
            if part:
                return part
        return b""

    def close(self):
        if self._fh and not self._fh.closed:
            self._fh.close()


def upload(api, key, path):
    """POST /upload (multipart, field 'file') -> {'id', 'path'}"""
    path = Path(path)
    boundary = "----aisve" + secrets.token_hex(12)
    mime = mimetypes.guess_type(path.name)[0] or "video/mp4"
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
            f"filename=\"{path.name}\"\r\nContent-Type: {mime}\r\n\r\n").encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = _MultipartStream(head, path, tail)
    try:
        r = _request("POST", api + "/upload", key, body,
                     f"multipart/form-data; boundary={boundary}", timeout=900,
                     length=body.length)
    finally:
        body.close()
    if not r.get("id") or not r.get("path"):
        raise PostizError("Postiz upload didn't return a media id.")
    return {"id": r["id"], "path": r["path"]}


# --------------------------------------------------------------- posting --

def post_text(ident, caption, hashtags):
    text = (caption.strip() + "\n\n" + hashtags.strip()).strip()
    limit = TEXT_LIMIT.get(ident)
    if limit and len(text) > limit:
        room = limit - len(hashtags) - 3
        text = (caption[: max(0, room - 1)].strip() + "…\n\n" + hashtags)[:limit]
    return text


def provider_settings(ident, title, is_short):
    t = (title or "").strip() or "New video"
    if ident == "x":
        return {"__type": "x", "who_can_reply_post": "everyone"}
    if ident == "youtube":
        yt = (t + " #Shorts") if is_short and "#shorts" not in t.lower() else t
        if len(yt) > 100:
            yt = t[:100]
        return {"__type": "youtube", "title": yt.ljust(2, "."), "type": "public",
                "selfDeclaredMadeForKids": "no"}
    if ident == "tiktok":
        return {"__type": "tiktok", "title": t[:90], "privacy_level": "PUBLIC_TO_EVERYONE",
                "duet": False, "stitch": False, "comment": True, "autoAddMusic": "no",
                "brand_content_toggle": False, "brand_organic_toggle": False,
                "content_posting_method": "DIRECT_POST"}
    if ident in ("instagram", "instagram-standalone"):
        return {"__type": ident, "post_type": "post"}
    return {"__type": ident}


def send(folder, item, entry, channels, chosen_ids, mode, date_iso, log=print):
    """Upload the right video per channel and create one Postiz post group.
    mode: 'draft' or 'schedule'. Returns the API result list."""
    api, _ui, key = load_config()
    if not api:
        raise PostizError("Postiz isn't set up - add its address and API key under Accounts.")
    by_id = {c["id"]: c for c in channels}
    picked = [by_id[i] for i in chosen_ids if i in by_id]
    if not picked:
        raise PostizError("Tick at least one Postiz channel.")
    bad = [c["name"] for c in picked if not c["supported"] or c["disabled"]]
    if bad:
        raise PostizError("These channels need extra settings - post them from Postiz itself: "
                          + ", ".join(bad))
    if mode == "schedule":
        when = datetime.fromisoformat(date_iso.replace("Z", "+00:00"))
        if when <= datetime.now(timezone.utc):
            raise PostizError("Pick a time in the future to schedule.")
    else:
        mode, date_iso = "draft", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    files = item["files"]
    main_file = files.get("youtube") if item["id"] == "full" else files.get("tiktok")
    main_file = main_file or next(iter(files.values()))
    uploaded = {}
    posts = []
    for c in picked:
        rel = files.get(c["platform"]) or main_file
        if rel not in uploaded:
            log(f"uploading {Path(rel).name} to Postiz")
            uploaded[rel] = upload(api, key, Path(folder) / rel)
        posts.append({
            "integration": {"id": c["id"]},
            "value": [{"content": post_text(c["identifier"], entry["caption"], entry["hashtags"]),
                       "image": [uploaded[rel]]}],
            "settings": provider_settings(c["identifier"], entry["title"], item["id"] != "full"),
        })
    body = {"type": mode, "date": date_iso, "shortLink": False, "tags": [], "posts": posts}
    return _request("POST", api + "/posts", key, json.dumps(body).encode(),
                    "application/json", timeout=120)
