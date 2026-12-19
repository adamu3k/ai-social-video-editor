# AI Social Video Editor: API

Control the **server version** from anything that can make a web request: n8n, Make, Zapier, Pipedream, Activepieces, Node-RED, Home Assistant, a Python or PowerShell script, or `curl`. Set up the server first: [SERVER.md](SERVER.md).

The server has the same docs, with **Try it** buttons, at `http://<server>:8765/docs`, and a machine-readable description at `/api/openapi.json`. Import it into Postman, Insomnia or an automation tool to get every call ready-made.

> This file is made by `scripts/make_api_md.py` from `api_docs.py`. Edit those, not this file.

## Contents

- [API keys](#api-keys)
- [Quick start](#quick-start)
- [How a job works](#how-a-job-works)
- [Webhooks](#webhooks)
- [Automation recipes](#automation-recipes)
- [Job options](#job-options)
- [All endpoints](#all-endpoints)
- [Errors](#errors)

## API keys

On its first start the server prints an **admin password** (for the web page) and a first **API key** (for automations), and saves both in `FIRST-START.txt` in its data folder. Make more keys, one per tool, in the web app under **Settings → Server → New API key**, or with `POST /api/v1/keys`. Delete a key to cut off that tool.

Send the key with every call, in one of three ways:

```
Authorization: Bearer aisve_xxxxxxxx      (best)
X-API-Key: aisve_xxxxxxxx
https://server/api/v1/jobs?api_key=aisve_xxxxxxxx   (only for tools that can't set headers)
```

Use HTTPS when the server can be reached from the internet (see SERVER.md → HTTPS).

## Quick start

```bash
SERVER=http://192.168.1.50:8765
KEY=aisve_xxxxxxxx

# 1. upload a video
curl -X POST "$SERVER/api/v1/uploads?filename=sermon.mp4" \
  -H "Authorization: Bearer $KEY" --data-binary @sermon.mp4
# -> {"id": "3f2a9c1b7d0e", "video": "upload:3f2a9c1b7d0e", ...}

# 2. make 5 highlight clips for TikTok, Reels and Shorts, with an AI voice reading each hook
curl -X POST "$SERVER/api/v1/jobs" -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"video": "upload:3f2a9c1b7d0e", "platforms": ["tiktok","reels","shorts"],
       "clips": 5, "content": "church", "voiceover": "hook"}'
# -> {"id": "a1b2c3d4e5f6", "status": "queued", ...}

# 3. check on it (or use callback_url / a webhook instead)
curl "$SERVER/api/v1/jobs/a1b2c3d4e5f6" -H "Authorization: Bearer $KEY"
# -> {"status": "running", "progress": 45, ...}  ...later  {"status": "done", "project": {...}}

# 4. download everything
curl -o clips.zip "$SERVER/api/v1/projects/<project_id>/zip" -H "Authorization: Bearer $KEY"
```

A video already online? Skip the upload: `{"video_url": "https://…"}`. Direct links and YouTube, Facebook, TikTok and other sites (through yt-dlp, included in the Docker image) work.

**Python:**

```python
import requests, time
S, H = "http://192.168.1.50:8765/api/v1", {"Authorization": "Bearer aisve_xxxxxxxx"}
up = requests.post(f"{S}/uploads", params={"filename": "game.mp4"}, headers=H,
                   data=open("game.mp4", "rb")).json()
job = requests.post(f"{S}/jobs", headers=H, json={"video": up["video"], "content": "gameplay",
                                                 "platforms": ["tiktok", "shorts"], "clips": 4}).json()
while (job := requests.get(f"{S}/jobs/{job['id']}", headers=H).json())["status"] in ("queued", "downloading", "running"):
    time.sleep(10)
for item in job["project"]["items"]:
    for v in item["videos"]:
        print(item["id"], item.get("score"), v["platforms"], v["public_url"])
```

**PowerShell:**

```powershell
$S = "http://192.168.1.50:8765/api/v1"; $H = @{ Authorization = "Bearer aisve_xxxxxxxx" }
$up = Invoke-RestMethod "$S/uploads?filename=service.mp4" -Method Post -Headers $H -InFile service.mp4
$job = Invoke-RestMethod "$S/jobs" -Method Post -Headers $H -ContentType application/json `
        -Body (@{ video = $up.video; content = 'church'; clips = 5 } | ConvertTo-Json)
```

## How a job works

- `POST /api/v1/jobs` answers at once (`202`) with the job `id`. Videos are made **one at a time** (each uses the whole processor); others wait with status `queued`.
- Status goes `queued` → `downloading` (only with `video_url`) → `running` → `done`, `failed` or `canceled`. `progress` is 0–100.
- When it's `done`, `GET /api/v1/jobs/{id}` includes `project`: every video, its title, caption, hashtags, score (0–100, how strong the moment is) and links.
- Each clip is made **once per picture shape** and shared: one 9:16 file serves TikTok, Reels, Shorts and Snapchat. Each video lists the platforms it is for, by their posting names (`instagram` = Reels, `youtube` = YouTube and Shorts, `tiktok`, `facebook`, `x`…).
- `download_url` needs your key. `public_url` works for 7 days **without** a key: give it to tools that fetch the file themselves (Postiz, Buffer, Make's HTTP "get a file"). Anyone with that link can download that one video.
- Jobs started in the web app show up here too (`source: "web"`), and API jobs appear in the web app's Projects page.

## Webhooks

Instead of asking again and again, be told when a job ends:

- per job: add `"callback_url": "https://…"` to `POST /api/v1/jobs`;
- for every job: add a webhook in **Settings → Server**, or `POST /api/v1/webhooks`.

The server POSTs JSON: `{"event": "job.done", "job": {…}, "project": {…}, "sent_at": …}` (`event` is `job.done`, `job.failed` or `job.canceled`). It tries 4 times if your end doesn't answer 2xx.

Every call carries `X-AISVE-Signature: sha256=<hex>`: the HMAC-SHA256 of the raw body, with the webhook's `secret` (or, for `callback_url`, the `callback_secret` from `GET /api/v1/webhooks`). Check it to be sure a call really came from your server:

```python
import hmac, hashlib
def genuine(body: bytes, header: str, secret: str) -> bool:
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, header)
```

## Automation recipes

### n8n: a video in Google Drive → clips → Postiz

1. **Google Drive Trigger**: file created in folder *Sermons*.
2. **Google Drive** → Download file (binary).
3. **HTTP Request**: POST `http://SERVER:8765/api/v1/uploads?filename={{$json.name}}`, Authentication *Generic → Header Auth* (`Authorization` / `Bearer aisve_…`), Body *n8n Binary File*.
4. **HTTP Request**: POST `/api/v1/jobs`, JSON `{"video": "{{$json.video}}", "content": "church", "clips": 5, "callback_url": "<URL of step 5>"}`.
5. A second workflow: **Webhook** node (POST). It receives the finished job.
6. **Split Out** `body.project.items`, then **HTTP Request** POST `/api/v1/projects/{{$json.body.project.id}}/items/{{$json.id}}/approve` and `/postiz` (`{"mode": "schedule", "date": "…"}`), or post `public_url` with any other node.

### Make (Integromat)

*HTTP → Make a request*: URL `…/api/v1/jobs`, Method POST, Headers `Authorization: Bearer aisve_…`, Body type Raw / JSON, content `{"video_url": "{{1.webContentLink}}", "platforms": ["tiktok","reels"]}`. Catch the result with a *Webhooks → Custom webhook* module given as `callback_url`.

### Zapier

*Webhooks by Zapier → Custom Request* (POST `…/api/v1/jobs`, data as above) and a second Zap with *Webhooks by Zapier → Catch Hook* as the `callback_url`.

### A watched folder on the server

Start the server with `--media /mnt/videos` (Docker: mount it at `/media`), then a cron job or script can start jobs with `"video": "/mnt/videos/sunday.mp4"`, with no upload needed.

## Job options

Everything the web app's Workspace offers. Only `video` (or `video_url`) is needed; the rest have defaults (`GET /api/v1/info` → `job_defaults`).

| Option | Type | What it does |
|---|---|---|
| `video` | string | Upload id from POST /uploads ("upload:3f2a…" or just the id), or a file path inside the server's media folders. Give this or video_url. |
| `video_url` | string | A link to download instead: a direct .mp4/.mov link, or YouTube, Facebook, TikTok… (needs yt-dlp, included in Docker). |
| `platforms` | array|string | tiktok, reels, shorts, snapchat, youtube, facebook, instagram, x, linkedin, pinterest… or ["all"]. Same-shape platforms share one file. |
| `shorts` | string | highlights = the best moments (default) · parts = cut the video into parts |
| `clips` | integer | highlights: how many clips (default 3) |
| `clip_min` | integer | shortest clip, seconds (default 20) |
| `clip_max` | integer | longest clip, seconds (default 60) |
| `content` | string | auto, talk, gameplay, church, music, sports, … (GET /info → content_kinds) |
| `moments` | string | comma list of moment kinds to look for (GET /info → moment_kinds) |
| `model` | string | speech model: tiny, base, small (default), medium, large-v3 |
| `language` | string | spoken language code, e.g. en, fr, tw (Twi), ga, ee (Ewe)… blank = detect |
| `captions_in` | string | "English" = translate the captions to English |
| `caption_style` | string | GET /info → caption_styles |
| `no_captions` | boolean | no burned-in captions |
| `no_title` | boolean | no title banner |
| `no_tracking` | boolean | don't follow faces when making vertical videos |
| `keep_silence` | boolean | don't cut out silent parts |
| `title` | string | title for the full video (blank = AI writes it) |
| `hook` | string | the hook line on screen |
| `caption` | string | post caption (blank = AI) |
| `hashtags` | string | e.g. "#gaming #fyp" |
| `trim_start` | string | use the video from here, e.g. 1:20 |
| `trim_end` | string | …to here, e.g. 45:00 |
| `cuts` | string | parts to remove, e.g. "2:00-3:10, 10:05-10:40" |
| `music` | string | upload id or server path of background music |
| `music_volume` | number | music volume %, default 15 |
| `duck` | boolean | lower the music under speech (default true) |
| `music_credit` | string | credit line added to the caption |
| `voiceover` | string | none (default) · hook = AI voice reads each clip's hook · script = reads vo_script |
| `voice` | string | Kokoro voice, e.g. am_michael, af_heart, bm_george, bf_emma (GET /info → voices) |
| `vo_script` | string | text for voiceover=script |
| `vo_volume` | number | voice volume %, default 100 |
| `logo` | string | upload id or server path of a PNG logo |
| `logo_pos` | string | top-right (default), top-left, bottom-right, bottom-left |
| `logo_size` | number | logo width as % of the video, default 12 |
| `end_mode` | string | none · card (text end screen) · file (your own image/video) |
| `end_secs` | number | end screen seconds, default 4 |
| `end_text` | string | end screen text |
| `end_handle` | string | your @handle on the end screen |
| `end_file` | string | upload id or server path for end_mode=file |
| `callback_url` | string | POST the finished job (with download links) here when it's done or fails |

## All endpoints

Paths start at the server, e.g. `http://192.168.1.50:8765/api/v1/jobs`.

| | |
|---|---|
| `GET /api/v1/health` | [Is the server up?](#get-apiv1health) |
| `GET /api/v1/info` | [Options you can use](#get-apiv1info) |
| `POST /api/v1/uploads` | [Upload a video (or music / logo / image)](#post-apiv1uploads) |
| `POST /api/v1/uploads/from-url` | [Download a video from a link into the server](#post-apiv1uploadsfrom-url) |
| `GET /api/v1/uploads` | [List uploads](#get-apiv1uploads) |
| `GET /api/v1/uploads/{id}` | [One upload](#get-apiv1uploadsid) |
| `DELETE /api/v1/uploads/{id}` | [Delete an upload](#delete-apiv1uploadsid) |
| `POST /api/v1/jobs` | [Make videos (start a job)](#post-apiv1jobs) |
| `GET /api/v1/jobs` | [List jobs (newest first)](#get-apiv1jobs) |
| `GET /api/v1/jobs/{id}` | [A job's status (and its videos when done)](#get-apiv1jobsid) |
| `GET /api/v1/jobs/{id}/log` | [A job's log (plain text)](#get-apiv1jobsidlog) |
| `POST /api/v1/jobs/{id}/cancel` | [Cancel a job](#post-apiv1jobsidcancel) |
| `DELETE /api/v1/jobs/{id}` | [Cancel a job (same as /cancel)](#delete-apiv1jobsid) |
| `GET /api/v1/projects` | [List projects (finished videos)](#get-apiv1projects) |
| `POST /api/v1/projects` | [Add an existing project folder](#post-apiv1projects) |
| `GET /api/v1/projects/{id}` | [A project: every video, its text, score, status and links](#get-apiv1projectsid) |
| `DELETE /api/v1/projects/{id}` | [Remove a project from the list](#delete-apiv1projectsid) |
| `GET /api/v1/projects/{id}/zip` | [Download everything as a .zip](#get-apiv1projectsidzip) |
| `GET /api/v1/projects/{id}/files/{file}` | [Download one video](#get-apiv1projectsidfilesfile) |
| `PATCH /api/v1/projects/{id}/items/{item}` | [Change a video's title, caption or hashtags](#patch-apiv1projectsiditemsitem) |
| `POST /api/v1/projects/{id}/videos/trim` | [Trim a video](#post-apiv1projectsidvideostrim) |
| `POST /api/v1/projects/{id}/videos/voiceover` | [Add an AI voiceover to a finished video](#post-apiv1projectsidvideosvoiceover) |
| `POST /api/v1/projects/{id}/videos/restore` | [Undo edits (back to the original)](#post-apiv1projectsidvideosrestore) |
| `POST /api/v1/projects/{id}/items/{item}/approve` | [Approve a video](#post-apiv1projectsiditemsitemapprove) |
| `POST /api/v1/projects/{id}/items/{item}/reject` | [Reject a video](#post-apiv1projectsiditemsitemreject) |
| `POST /api/v1/projects/{id}/items/{item}/postiz` | [Send an approved video to Postiz](#post-apiv1projectsiditemsitempostiz) |
| `POST /api/v1/projects/{id}/items/{item}/posted` | [Mark as posted (by you or another tool)](#post-apiv1projectsiditemsitemposted) |
| `GET /api/v1/postiz/channels` | [Test Postiz and list its channels](#get-apiv1postizchannels) |
| `POST /api/v1/voice/sample` | [Hear a voice (returns a WAV)](#post-apiv1voicesample) |
| `GET /api/v1/settings` | [Claude and Postiz settings (keys are never shown)](#get-apiv1settings) |
| `PATCH /api/v1/settings` | [Set the Claude key and/or Postiz](#patch-apiv1settings) |
| `GET /api/v1/update` | [Is there a newer version?](#get-apiv1update) |
| `POST /api/v1/update` | [Update now](#post-apiv1update) |
| `GET /api/v1/webhooks` | [List webhooks](#get-apiv1webhooks) |
| `POST /api/v1/webhooks` | [Add a webhook](#post-apiv1webhooks) |
| `DELETE /api/v1/webhooks/{id}` | [Remove a webhook](#delete-apiv1webhooksid) |
| `GET /api/v1/keys` | [List API keys](#get-apiv1keys) |
| `POST /api/v1/keys` | [Make a new API key (shown once)](#post-apiv1keys) |
| `DELETE /api/v1/keys/{id}` | [Delete an API key](#delete-apiv1keysid) |

### Server

#### `GET /api/v1/health`

**Is the server up?.** No API key needed. Good for uptime checks.

Answer:

```json
{
  "ok": true,
  "version": "2.0.9",
  "busy": false,
  "queued": 0
}
```

#### `GET /api/v1/info`

**Options you can use.** Platforms (with shapes and limits), content kinds, moment kinds, caption styles, languages, voices, the job defaults and the setup checklist.

### Uploads

#### `POST /api/v1/uploads`

**Upload a video (or music / logo / image).** Send the file as the raw request body (any Content-Type) with ?filename=, or as multipart/form-data with the field 'file'. Up to 20 GB by default (AISVE_MAX_UPLOAD_GB). Use the returned 'video' value in POST /jobs.

| Query | |
|---|---|
| `filename` | the file's name, e.g. sermon.mp4 (raw uploads) |

Body: the file (raw), or `multipart/form-data` with the field `file`.

Answer:

```json
{
  "id": "3f2a9c1b7d0e",
  "name": "sermon.mp4",
  "path": "/data/uploads/3f2a9c1b7d0e/sermon.mp4",
  "size": 734003200,
  "created": 1766160000.0,
  "video": "upload:3f2a9c1b7d0e"
}
```

#### `POST /api/v1/uploads/from-url`

**Download a video from a link into the server.** Direct file links, or YouTube and other sites (yt-dlp). Waits until the download is done.

```json
{
  "url": "https://example.com/stream.mp4"
}
```

#### `GET /api/v1/uploads`

**List uploads.**

#### `GET /api/v1/uploads/{id}`

**One upload.**

#### `DELETE /api/v1/uploads/{id}`

**Delete an upload.**

### Jobs

#### `POST /api/v1/jobs`

**Make videos (start a job).** Queues the video; one is made at a time and the rest wait. Returns 202 at once: follow it with GET /jobs/{id}, or give callback_url / add a webhook to be told when it's done. Every option the app's Workspace has can be set; anything left out uses the defaults (GET /info → job_defaults).

```json
{
  "video": "upload:3f2a9c1b7d0e",
  "platforms": [
    "tiktok",
    "reels",
    "shorts",
    "youtube"
  ],
  "shorts": "highlights",
  "clips": 5,
  "content": "church",
  "voiceover": "hook",
  "voice": "bm_george",
  "callback_url": "https://n8n.example.com/webhook/clips-done"
}
```

Answer:

```json
{
  "id": "a1b2c3d4e5f6",
  "status": "queued",
  "progress": 0,
  "links": {
    "self": "…/api/v1/jobs/a1b2c3d4e5f6"
  }
}
```

#### `GET /api/v1/jobs`

**List jobs (newest first).**

| Query | |
|---|---|
| `status` | queued | downloading | running | done | failed | canceled |
| `limit` | default 50 |

#### `GET /api/v1/jobs/{id}`

**A job's status (and its videos when done).** status: queued → (downloading) → running → done | failed | canceled. progress is 0-100. When done, 'project' has every video with download links. Add ?log to include the log.

| Query | |
|---|---|
| `log` | include the full log |

Answer:

```json
{
  "id": "a1b2c3d4e5f6",
  "status": "done",
  "progress": 100,
  "project_id": "9e8d7c6b5a43",
  "project": {
    "id": "9e8d7c6b5a43",
    "items": [
      {
        "id": "short1",
        "title": "He said WHAT?!",
        "score": 92,
        "videos": [
          {
            "file": "SHORTS/short1_He_said_WHAT_9x16.mp4",
            "platforms": [
              "tiktok",
              "reels",
              "shorts"
            ],
            "shape": "9x16",
            "download_url": "…",
            "public_url": "…/dl/…?exp=…&sig=…"
          }
        ]
      }
    ]
  }
}
```

#### `GET /api/v1/jobs/{id}/log`

**A job's log (plain text).**

#### `POST /api/v1/jobs/{id}/cancel`

**Cancel a job.** Queued jobs are removed; a running one is stopped.

#### `DELETE /api/v1/jobs/{id}`

**Cancel a job (same as /cancel).**

### Projects

#### `GET /api/v1/projects`

**List projects (finished videos).**

#### `POST /api/v1/projects`

**Add an existing project folder.** A folder on the server (inside the data or media folders) made by the app (has posts.json).

```json
{
  "folder": "/media/old/sermon_social"
}
```

#### `GET /api/v1/projects/{id}`

**A project: every video, its text, score, status and links.** Each item (full, short1, short2…) has videos, one per picture shape, with the platforms it is for (posting names: instagram = Reels, youtube = YouTube and Shorts, facebook, tiktok, x…). download_url needs your API key; public_url works for 7 days without one (give it to Postiz, Make, Buffer…).

#### `DELETE /api/v1/projects/{id}`

**Remove a project from the list.**

| Query | |
|---|---|
| `delete_files` | 1 = also delete its files (only projects made by the server) |

#### `GET /api/v1/projects/{id}/zip`

**Download everything as a .zip.**

#### `GET /api/v1/projects/{id}/files/{file}`

**Download one video.** file is a video's 'file' value, e.g. SHORTS/short1_Hook_9x16.mp4. Supports Range (seeking).

| Query | |
|---|---|
| `download` | send as an attachment |

### Editing

#### `PATCH /api/v1/projects/{id}/items/{item}`

**Change a video's title, caption or hashtags.**

```json
{
  "title": "New title",
  "caption": "Watch till the end",
  "hashtags": "#church #worship"
}
```

#### `POST /api/v1/projects/{id}/videos/trim`

**Trim a video.** Keeps start..end (seconds). The first edit keeps the original, so /restore can undo it.

```json
{
  "file": "SHORTS/short1_Hook_9x16.mp4",
  "start": 1.5,
  "end": 28
}
```

#### `POST /api/v1/projects/{id}/videos/voiceover`

**Add an AI voiceover to a finished video.**

```json
{
  "file": "SHORTS/short1_Hook_9x16.mp4",
  "text": "Wait for it…",
  "voice": "af_heart",
  "volume": 100
}
```

#### `POST /api/v1/projects/{id}/videos/restore`

**Undo edits (back to the original).**

```json
{
  "file": "SHORTS/short1_Hook_9x16.mp4"
}
```

### Posting

#### `POST /api/v1/projects/{id}/items/{item}/approve`

**Approve a video.** Optionally for some platforms only, and with new text.

```json
{
  "platforms": [
    "tiktok",
    "reels"
  ],
  "caption": "…",
  "hashtags": "#fyp"
}
```

#### `POST /api/v1/projects/{id}/items/{item}/reject`

**Reject a video.**

#### `POST /api/v1/projects/{id}/items/{item}/postiz`

**Send an approved video to Postiz.** mode draft (default) or schedule (with date, ISO 8601). channels = Postiz channel ids (GET /postiz/channels); leave out to use every connected channel that matches the approved platforms.

```json
{
  "mode": "schedule",
  "date": "2026-12-24T18:00:00Z",
  "channels": []
}
```

#### `POST /api/v1/projects/{id}/items/{item}/posted`

**Mark as posted (by you or another tool).**

```json
{
  "platform": "tiktok",
  "done": true,
  "url": "https://www.tiktok.com/@me/video/123"
}
```

#### `GET /api/v1/postiz/channels`

**Test Postiz and list its channels.**

### Voice

#### `POST /api/v1/voice/sample`

**Hear a voice (returns a WAV).**

```json
{
  "text": "This is how your voiceover will sound.",
  "voice": "bm_george"
}
```

### Settings

#### `GET /api/v1/settings`

**Claude and Postiz settings (keys are never shown).**

#### `PATCH /api/v1/settings`

**Set the Claude key and/or Postiz.** claude_key: an Anthropic API key (AI picks the best moments and writes titles). postiz_url + postiz_key: your Postiz (blank url = Postiz cloud). An empty postiz_url disconnects.

```json
{
  "claude_key": "sk-ant-…",
  "postiz_url": "https://postiz.example.com",
  "postiz_key": "…"
}
```

#### `GET /api/v1/update`

**Is there a newer version?.**

#### `POST /api/v1/update`

**Update now.** Gets the new code from GitHub (git pull + packages, or the new release) and restarts, after the video being made is finished. GET /update shows progress.

### Webhooks

#### `GET /api/v1/webhooks`

**List webhooks.**

#### `POST /api/v1/webhooks`

**Add a webhook.** Called with {event, job, project} when a job ends. events: job.done, job.failed, job.canceled or "*". Each call is signed: X-AISVE-Signature: sha256=HMAC_SHA256(secret, body). Calls to a job's own callback_url are signed with callback_secret (GET /webhooks).

```json
{
  "url": "https://hook.make.com/abc123",
  "events": [
    "job.done",
    "job.failed"
  ]
}
```

#### `DELETE /api/v1/webhooks/{id}`

**Remove a webhook.**

### API keys

#### `GET /api/v1/keys`

**List API keys.**

#### `POST /api/v1/keys`

**Make a new API key (shown once).**

```json
{
  "name": "Zapier"
}
```

#### `DELETE /api/v1/keys/{id}`

**Delete an API key.**

## Errors

Errors are JSON, `{"error": "what went wrong, in plain words"}`, with the status:

| Status | Means |
|---|---|
| 400 | something in your request is wrong (the error says what) |
| 401 | no API key, or a wrong / deleted one |
| 403 | not allowed (e.g. a file outside the server's folders, an expired public link) |
| 404 | no such job, project, item or file |
| 409 | busy (e.g. an update is already running) |
| 411 / 413 / 415 | upload without a length / too big / a file type that isn't accepted |
| 429 | too many wrong passwords on the sign-in page: wait 10 minutes |
| 500 | a bug: the error text and the server log say more |
