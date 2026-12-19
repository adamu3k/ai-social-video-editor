"""Write docs/API.md from api_docs.py (the same description the server's /docs page uses).
    python scripts/make_api_md.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import api_docs  # noqa: E402

out = [
    "# AI Social Video Editor: API",
    "",
    "Control the **server version** from anything that can make a web request: n8n, Make, Zapier, "
    "Pipedream, Activepieces, Node-RED, Home Assistant, a Python or PowerShell script, or `curl`. "
    "Set up the server first: [SERVER.md](SERVER.md).",
    "",
    "The server has the same docs, with **Try it** buttons, at `http://<server>:8765/docs`, and a "
    "machine-readable description at `/api/openapi.json`. Import it into Postman, Insomnia or an "
    "automation tool to get every call ready-made.",
    "",
    "> This file is made by `scripts/make_api_md.py` from `api_docs.py`. Edit those, not this file.",
    "",
    "## Contents",
    "",
    "- [API keys](#api-keys)",
    "- [Quick start](#quick-start)",
    "- [How a job works](#how-a-job-works)",
    "- [Webhooks](#webhooks)",
    "- [Automation recipes](#automation-recipes)",
    "- [Job options](#job-options)",
    "- [All endpoints](#all-endpoints)",
    "- [Errors](#errors)",
    "",
    "## API keys",
    "",
    "On its first start the server prints an **admin password** (for the web page) and a first **API key** "
    "(for automations), and saves both in `FIRST-START.txt` in its data folder. Make more keys, one per "
    "tool, in the web app under **Settings → Server → New API key**, or with `POST /api/v1/keys`. "
    "Delete a key to cut off that tool.",
    "",
    "Send the key with every call, in one of three ways:",
    "",
    "```",
    "Authorization: Bearer aisve_xxxxxxxx      (best)",
    "X-API-Key: aisve_xxxxxxxx",
    "https://server/api/v1/jobs?api_key=aisve_xxxxxxxx   (only for tools that can't set headers)",
    "```",
    "",
    "Use HTTPS when the server can be reached from the internet (see SERVER.md → HTTPS).",
    "",
    "## Quick start",
    "",
    "```bash",
    "SERVER=http://192.168.1.50:8765",
    "KEY=aisve_xxxxxxxx",
    "",
    "# 1. upload a video",
    'curl -X POST "$SERVER/api/v1/uploads?filename=sermon.mp4" \\',
    '  -H "Authorization: Bearer $KEY" --data-binary @sermon.mp4',
    '# -> {"id": "3f2a9c1b7d0e", "video": "upload:3f2a9c1b7d0e", ...}',
    "",
    "# 2. make 5 highlight clips for TikTok, Reels and Shorts, with an AI voice reading each hook",
    'curl -X POST "$SERVER/api/v1/jobs" -H "Authorization: Bearer $KEY" \\',
    '  -H "Content-Type: application/json" \\',
    """  -d '{"video": "upload:3f2a9c1b7d0e", "platforms": ["tiktok","reels","shorts"],""",
    """       "clips": 5, "content": "church", "voiceover": "hook"}'""",
    '# -> {"id": "a1b2c3d4e5f6", "status": "queued", ...}',
    "",
    "# 3. check on it (or use callback_url / a webhook instead)",
    'curl "$SERVER/api/v1/jobs/a1b2c3d4e5f6" -H "Authorization: Bearer $KEY"',
    '# -> {"status": "running", "progress": 45, ...}  ...later  {"status": "done", "project": {...}}',
    "",
    "# 4. download everything",
    'curl -o clips.zip "$SERVER/api/v1/projects/<project_id>/zip" -H "Authorization: Bearer $KEY"',
    "```",
    "",
    "A video already online? Skip the upload: `{\"video_url\": \"https://…\"}`. Direct links and "
    "YouTube, Facebook, TikTok and other sites (through yt-dlp, included in the Docker image) work.",
    "",
    "**Python:**",
    "",
    "```python",
    "import requests, time",
    'S, H = "http://192.168.1.50:8765/api/v1", {"Authorization": "Bearer aisve_xxxxxxxx"}',
    'up = requests.post(f"{S}/uploads", params={"filename": "game.mp4"}, headers=H,',
    '                   data=open("game.mp4", "rb")).json()',
    'job = requests.post(f"{S}/jobs", headers=H, json={"video": up["video"], "content": "gameplay",',
    '                                                 "platforms": ["tiktok", "shorts"], "clips": 4}).json()',
    'while (job := requests.get(f"{S}/jobs/{job[\'id\']}", headers=H).json())["status"] in ("queued", "downloading", "running"):',
    "    time.sleep(10)",
    'for item in job["project"]["items"]:',
    '    for v in item["videos"]:',
    '        print(item["id"], item.get("score"), v["platforms"], v["public_url"])',
    "```",
    "",
    "**PowerShell:**",
    "",
    "```powershell",
    '$S = "http://192.168.1.50:8765/api/v1"; $H = @{ Authorization = "Bearer aisve_xxxxxxxx" }',
    '$up = Invoke-RestMethod "$S/uploads?filename=service.mp4" -Method Post -Headers $H -InFile service.mp4',
    '$job = Invoke-RestMethod "$S/jobs" -Method Post -Headers $H -ContentType application/json `',
    "        -Body (@{ video = $up.video; content = 'church'; clips = 5 } | ConvertTo-Json)",
    "```",
    "",
    "## How a job works",
    "",
    "- `POST /api/v1/jobs` answers at once (`202`) with the job `id`. Videos are made **one at a time** "
    "(each uses the whole processor); others wait with status `queued`.",
    "- Status goes `queued` → `downloading` (only with `video_url`) → `running` → `done`, `failed` or `canceled`. "
    "`progress` is 0–100.",
    "- When it's `done`, `GET /api/v1/jobs/{id}` includes `project`: every video, its title, caption, hashtags, "
    "score (0–100, how strong the moment is) and links.",
    "- Each clip is made **once per picture shape** and shared: one 9:16 file serves TikTok, Reels, Shorts and "
    "Snapchat. Each video lists the platforms it is for, by their posting names (`instagram` = Reels, `youtube` = "
    "YouTube and Shorts, `tiktok`, `facebook`, `x`…).",
    "- `download_url` needs your key. `public_url` works for 7 days **without** a key: give it to tools that "
    "fetch the file themselves (Postiz, Buffer, Make's HTTP \"get a file\"). Anyone with that link can download "
    "that one video.",
    "- Jobs started in the web app show up here too (`source: \"web\"`), and API jobs appear in the web app's "
    "Projects page.",
    "",
    "## Webhooks",
    "",
    "Instead of asking again and again, be told when a job ends:",
    "",
    "- per job: add `\"callback_url\": \"https://…\"` to `POST /api/v1/jobs`;",
    "- for every job: add a webhook in **Settings → Server**, or `POST /api/v1/webhooks`.",
    "",
    "The server POSTs JSON: `{\"event\": \"job.done\", \"job\": {…}, \"project\": {…}, \"sent_at\": …}` "
    "(`event` is `job.done`, `job.failed` or `job.canceled`). It tries 4 times if your end doesn't answer 2xx.",
    "",
    "Every call carries `X-AISVE-Signature: sha256=<hex>`: the HMAC-SHA256 of the raw body, with the webhook's "
    "`secret` (or, for `callback_url`, the `callback_secret` from `GET /api/v1/webhooks`). Check it to be sure "
    "a call really came from your server:",
    "",
    "```python",
    "import hmac, hashlib",
    "def genuine(body: bytes, header: str, secret: str) -> bool:",
    '    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()',
    "    return hmac.compare_digest(good, header)",
    "```",
    "",
    "## Automation recipes",
    "",
    "### n8n: a video in Google Drive → clips → Postiz",
    "",
    "1. **Google Drive Trigger**: file created in folder *Sermons*.",
    "2. **Google Drive** → Download file (binary).",
    "3. **HTTP Request**: POST `http://SERVER:8765/api/v1/uploads?filename={{$json.name}}`, "
    "Authentication *Generic → Header Auth* (`Authorization` / `Bearer aisve_…`), "
    "Body *n8n Binary File*.",
    "4. **HTTP Request**: POST `/api/v1/jobs`, JSON "
    "`{\"video\": \"{{$json.video}}\", \"content\": \"church\", \"clips\": 5, \"callback_url\": \"<URL of step 5>\"}`.",
    "5. A second workflow: **Webhook** node (POST). It receives the finished job.",
    "6. **Split Out** `body.project.items`, then **HTTP Request** POST "
    "`/api/v1/projects/{{$json.body.project.id}}/items/{{$json.id}}/approve` and `/postiz` "
    "(`{\"mode\": \"schedule\", \"date\": \"…\"}`), or post `public_url` with any other node.",
    "",
    "### Make (Integromat)",
    "",
    "*HTTP → Make a request*: URL `…/api/v1/jobs`, Method POST, Headers `Authorization: Bearer aisve_…`, "
    "Body type Raw / JSON, content `{\"video_url\": \"{{1.webContentLink}}\", \"platforms\": [\"tiktok\",\"reels\"]}`. "
    "Catch the result with a *Webhooks → Custom webhook* module given as `callback_url`.",
    "",
    "### Zapier",
    "",
    "*Webhooks by Zapier → Custom Request* (POST `…/api/v1/jobs`, data as above) and a second Zap with "
    "*Webhooks by Zapier → Catch Hook* as the `callback_url`.",
    "",
    "### A watched folder on the server",
    "",
    "Start the server with `--media /mnt/videos` (Docker: mount it at `/media`), then a cron job or script "
    "can start jobs with `\"video\": \"/mnt/videos/sunday.mp4\"`, with no upload needed.",
    "",
    "## Job options",
    "",
    "Everything the web app's Workspace offers. Only `video` (or `video_url`) is needed; the rest have defaults "
    "(`GET /api/v1/info` → `job_defaults`).",
    "",
    "| Option | Type | What it does |",
    "|---|---|---|",
]
for k, (t, d) in api_docs.JOB_OPTIONS.items():
    out.append(f"| `{k}` | {t} | {d.replace('|', '/')} |")
out += ["", "## All endpoints", "", "Paths start at the server, e.g. `http://192.168.1.50:8765/api/v1/jobs`.", ""]
tags = []
for e in api_docs.E:
    if e["tag"] not in tags:
        tags.append(e["tag"])
out.append("| | |\n|---|---|")
for e in api_docs.E:
    anchor = re.sub(r"[^a-z0-9 -]", "", f"{e['method']} {e['path']}".lower()).replace(" ", "-")
    out.append(f"| `{e['method']} {e['path']}` | [{e['summary']}](#{anchor}) |")
out.append("")
for t in tags:
    out += [f"### {t}", ""]
    for e in [x for x in api_docs.E if x["tag"] == t]:
        out += [f"#### `{e['method']} {e['path']}`", "", f"**{e['summary']}.** {e['desc']}".rstrip(), ""]
        if e["query"]:
            out += ["| Query | |", "|---|---|"] + [f"| `{n}` | {d} |" for n, d in e["query"].items()] + [""]
        if e["raw_body"]:
            out += ["Body: the file (raw), or `multipart/form-data` with the field `file`.", ""]
        if e["body"] is not None:
            out += ["```json", json.dumps(e["body"], indent=2, ensure_ascii=False), "```", ""]
        if e["resp"] is not None:
            out += ["Answer:", "", "```json", json.dumps(e["resp"], indent=2, ensure_ascii=False), "```", ""]
out += [
    "## Errors",
    "",
    "Errors are JSON, `{\"error\": \"what went wrong, in plain words\"}`, with the status:",
    "",
    "| Status | Means |",
    "|---|---|",
    "| 400 | something in your request is wrong (the error says what) |",
    "| 401 | no API key, or a wrong / deleted one |",
    "| 403 | not allowed (e.g. a file outside the server's folders, an expired public link) |",
    "| 404 | no such job, project, item or file |",
    "| 409 | busy (e.g. an update is already running) |",
    "| 411 / 413 / 415 | upload without a length / too big / a file type that isn't accepted |",
    "| 429 | too many wrong passwords on the sign-in page: wait 10 minutes |",
    "| 500 | a bug: the error text and the server log say more |",
    "",
]
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "API.md").write_text("\n".join(out), encoding="utf-8")
print("wrote docs/API.md")
