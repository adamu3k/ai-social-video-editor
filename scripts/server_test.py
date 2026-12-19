"""
End-to-end test of the server version, the way an automation tool uses it.

    python scripts/server_test.py http://127.0.0.1:8790 <data-folder> test.mp4

Reads the first API key from <data-folder>/FIRST-START.txt, then: health, 401 without a key,
upload (raw and multipart), a job with a callback webhook, the finished project, downloads
(signed public link, Range, zip), editing (text, trim, restore), approve, docs pages.
Exits non-zero on the first failure.
"""
import http.server
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE, DATA, VIDEO = sys.argv[1].rstrip("/"), Path(sys.argv[2]), Path(sys.argv[3])
HOOK = {}


def call(method, path, body=None, key=True, raw=None, headers=None, want=200):
    h = dict(headers or {})
    if key:
        h["Authorization"] = "Bearer " + KEY
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            code, out, ctype = r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        code, out, ctype = e.code, e.read(), e.headers.get("Content-Type", "")
    if code != want:
        sys.exit(f"FAIL {method} {path}: {code} (wanted {want}) {out[:400]!r}")
    return json.loads(out) if "json" in ctype else out


def ok(msg):
    print("  ok ", msg, flush=True)


# wait for the server and its first-start file
for _ in range(120):
    try:
        urllib.request.urlopen(BASE + "/api/v1/health", timeout=3)
        break
    except Exception:
        time.sleep(1)
else:
    sys.exit("FAIL the server did not start")
KEY = re.search(r"aisve_[\w-]+", (DATA / "FIRST-START.txt").read_text()).group(0)
ok("server is up")

health = call("GET", "/api/v1/health", key=False)
ok(f"health: version {health['version']}")
call("GET", "/api/v1/info", key=False, want=401)
ok("no key -> 401")
info = call("GET", "/api/v1/info")
assert "tiktok" in info["platforms"] and info["voices"], info
ok(f"info: {len(info['platforms'])} platforms")

up = call("POST", "/api/v1/uploads?filename=test.mp4", raw=VIDEO.read_bytes(),
          headers={"Content-Type": "application/octet-stream"}, want=201)
assert up["size"] == VIDEO.stat().st_size, up
ok("raw upload")
b = uuid.uuid4().hex
form = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"form test.mp4\"\r\n"
        "Content-Type: video/mp4\r\n\r\n").encode() + VIDEO.read_bytes() + f"\r\n--{b}--\r\n".encode()
up2 = call("POST", "/api/v1/uploads", raw=form, headers={"Content-Type": f"multipart/form-data; boundary={b}"},
           want=201)
assert up2["size"] == VIDEO.stat().st_size and up2["name"] == "form test.mp4", up2
ok("multipart upload")


class Hook(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        HOOK["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        HOOK["sig"] = self.headers.get("X-AISVE-Signature", "")
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


hs = http.server.HTTPServer(("127.0.0.1", 0), Hook)
threading.Thread(target=hs.serve_forever, daemon=True).start()
job = call("POST", "/api/v1/jobs", {
    "video": up["video"], "platforms": ["tiktok", "reels", "youtube"], "clips": 1, "clip_min": 8,
    "clip_max": 15, "model": "tiny", "keep_silence": True, "content": "gameplay", "voiceover": "hook",
    "callback_url": f"http://127.0.0.1:{hs.server_address[1]}/hook"}, want=202)
ok(f"job {job['id']} queued")
call("POST", "/api/v1/jobs", {"video": "/etc/passwd"}, want=400)
ok("a file outside the server's folders is refused")

t0 = time.time()
while True:
    j = call("GET", f"/api/v1/jobs/{job['id']}")
    if j["status"] in ("done", "failed", "canceled"):
        break
    if time.time() - t0 > 1500:
        sys.exit("FAIL the job took too long")
    time.sleep(3)
if j["status"] != "done":
    print(call("GET", f"/api/v1/jobs/{job['id']}/log").decode(errors="replace")[-3000:])
    sys.exit(f"FAIL job {j['status']}: {j['error']}")
ok(f"job done in {time.time() - t0:.0f}s")
p = j["project"]
short = next(i for i in p["items"] if i["id"] == "short1")
files = {v["file"] for i in p["items"] for v in i["videos"]}
assert len(files) == 2, files          # one 9:16 file for TikTok+Reels, one 16:9 for YouTube
ok(f"project: {sorted(files)}")
for _ in range(30):
    if HOOK:
        break
    time.sleep(1)
assert HOOK.get("body", {}).get("event") == "job.done" and HOOK["sig"].startswith("sha256="), HOOK
ok("webhook received and signed")

v = short["videos"][0]
pub = v["public_url"].split("/dl/", 1)[1]
data = call("GET", "/dl/" + pub, key=False)
assert len(data) > 10000
ok(f"public link without a key: {len(data)} bytes")
call("GET", "/dl/" + pub.replace("sig=", "sig=0"), key=False, want=403)
ok("tampered link -> 403")
part = call("GET", f"/api/v1/projects/{p['id']}/files/{v['file']}", headers={"Range": "bytes=0-99"}, want=206)
assert len(part) == 100
ok("Range download")
z = call("GET", f"/api/v1/projects/{p['id']}/zip")
assert z[:2] == b"PK"
ok(f"zip: {len(z)} bytes")

r = call("PATCH", f"/api/v1/projects/{p['id']}/items/short1", {"hashtags": "#ci #test"})
assert next(i for i in r["items"] if i["id"] == "short1")["hashtags"] == "#ci #test"
ok("edit text")
r = call("POST", f"/api/v1/projects/{p['id']}/videos/trim", {"file": v["file"], "start": 1, "end": 6})
tv = next(x for i in r["items"] for x in i["videos"] if x["file"] == v["file"])
assert 4.5 < tv["seconds"] < 5.5 and tv["edited"], tv
ok("trim")
r = call("POST", f"/api/v1/projects/{p['id']}/videos/restore", {"file": v["file"]})
tv = next(x for i in r["items"] for x in i["videos"] if x["file"] == v["file"])
assert not tv["edited"], tv
ok("restore")
call("POST", f"/api/v1/projects/{p['id']}/videos/trim", {"file": "../server.json", "end": 2}, want=404)
ok("path outside the project refused")
r = call("POST", f"/api/v1/projects/{p['id']}/items/short1/approve", {"platforms": ["tiktok"]})
assert r["state"]["status"] == "approved"
ok("approve")
assert b"AI Social Video Editor API" in call("GET", "/docs", key=False)
assert call("GET", "/api/openapi.json", key=False)["paths"]
ok("docs pages")
page = urllib.request.urlopen(BASE + "/login").read()
assert b"password" in page
ok("web sign-in page")
print("SERVER TEST PASSED")
