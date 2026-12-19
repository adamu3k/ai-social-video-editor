"""The server's API description (OpenAPI 3.1) and its /docs page."""
import json

JOB_OPTIONS = {
    "video": ("string", "Upload id from POST /uploads (\"upload:3f2a…\" or just the id), or a file path inside "
                        "the server's media folders. Give this or video_url."),
    "video_url": ("string", "A link to download instead: a direct .mp4/.mov link, or YouTube, Facebook, "
                            "TikTok… (needs yt-dlp, included in Docker)."),
    "platforms": ("array|string", "tiktok, reels, shorts, snapchat, youtube, facebook, instagram, x, linkedin, "
                                  "pinterest… or [\"all\"]. Same-shape platforms share one file."),
    "shorts": ("string", "highlights = the best moments (default) · parts = cut the video into parts"),
    "clips": ("integer", "highlights: how many clips (default 3)"),
    "clip_min": ("integer", "shortest clip, seconds (default 20)"),
    "clip_max": ("integer", "longest clip, seconds (default 60)"),
    "content": ("string", "auto, talk, gameplay, church, music, sports, … (GET /info → content_kinds)"),
    "moments": ("string", "comma list of moment kinds to look for (GET /info → moment_kinds)"),
    "model": ("string", "speech model: tiny, base, small (default), medium, large-v3"),
    "language": ("string", "spoken language code, e.g. en, fr, tw (Twi), ga, ee (Ewe)… blank = detect"),
    "captions_in": ("string", "\"English\" = translate the captions to English"),
    "caption_style": ("string", "GET /info → caption_styles"),
    "no_captions": ("boolean", "no burned-in captions"),
    "no_title": ("boolean", "no title banner"),
    "no_tracking": ("boolean", "don't follow faces when making vertical videos"),
    "keep_silence": ("boolean", "don't cut out silent parts"),
    "title": ("string", "title for the full video (blank = AI writes it)"),
    "hook": ("string", "the hook line on screen"),
    "caption": ("string", "post caption (blank = AI)"),
    "hashtags": ("string", "e.g. \"#gaming #fyp\""),
    "trim_start": ("string", "use the video from here, e.g. 1:20"),
    "trim_end": ("string", "…to here, e.g. 45:00"),
    "cuts": ("string", "parts to remove, e.g. \"2:00-3:10, 10:05-10:40\""),
    "music": ("string", "upload id or server path of background music"),
    "music_volume": ("number", "music volume %, default 15"),
    "duck": ("boolean", "lower the music under speech (default true)"),
    "music_credit": ("string", "credit line added to the caption"),
    "voiceover": ("string", "none (default) · hook = AI voice reads each clip's hook · script = reads vo_script"),
    "voice": ("string", "Kokoro voice, e.g. am_michael, af_heart, bm_george, bf_emma (GET /info → voices)"),
    "vo_script": ("string", "text for voiceover=script"),
    "vo_volume": ("number", "voice volume %, default 100"),
    "logo": ("string", "upload id or server path of a PNG logo"),
    "logo_pos": ("string", "top-right (default), top-left, bottom-right, bottom-left"),
    "logo_size": ("number", "logo width as % of the video, default 12"),
    "end_mode": ("string", "none · card (text end screen) · file (your own image/video)"),
    "end_secs": ("number", "end screen seconds, default 4"),
    "end_text": ("string", "end screen text"),
    "end_handle": ("string", "your @handle on the end screen"),
    "end_file": ("string", "upload id or server path for end_mode=file"),
    "callback_url": ("string", "POST the finished job (with download links) here when it's done or fails"),
}

E = []   # endpoints: (method, path, tag, summary, description, body example, response example)


def ep(method, path, tag, summary, desc="", body=None, resp=None, query=None, raw_body=None):
    E.append({"method": method, "path": path, "tag": tag, "summary": summary, "desc": desc,
              "body": body, "resp": resp, "query": query or {}, "raw_body": raw_body})


ep("GET", "/api/v1/health", "Server", "Is the server up?", "No API key needed. Good for uptime checks.",
   resp={"ok": True, "version": "2.0.9", "busy": False, "queued": 0})
ep("GET", "/api/v1/info", "Server", "Options you can use",
   "Platforms (with shapes and limits), content kinds, moment kinds, caption styles, languages, voices, "
   "the job defaults and the setup checklist.")
ep("POST", "/api/v1/uploads", "Uploads", "Upload a video (or music / logo / image)",
   "Send the file as the raw request body (any Content-Type) with ?filename=, or as multipart/form-data "
   "with the field 'file'. Up to 20 GB by default (AISVE_MAX_UPLOAD_GB). Use the returned 'video' "
   "value in POST /jobs.",
   query={"filename": "the file's name, e.g. sermon.mp4 (raw uploads)"}, raw_body=True,
   resp={"id": "3f2a9c1b7d0e", "name": "sermon.mp4", "path": "/data/uploads/3f2a9c1b7d0e/sermon.mp4",
         "size": 734003200, "created": 1766160000.0, "video": "upload:3f2a9c1b7d0e"})
ep("POST", "/api/v1/uploads/from-url", "Uploads", "Download a video from a link into the server",
   "Direct file links, or YouTube and other sites (yt-dlp). Waits until the download is done.",
   body={"url": "https://example.com/stream.mp4"})
ep("GET", "/api/v1/uploads", "Uploads", "List uploads")
ep("GET", "/api/v1/uploads/{id}", "Uploads", "One upload")
ep("DELETE", "/api/v1/uploads/{id}", "Uploads", "Delete an upload")

ep("POST", "/api/v1/jobs", "Jobs", "Make videos (start a job)",
   "Queues the video; one is made at a time and the rest wait. Returns 202 at once: follow it with "
   "GET /jobs/{id}, or give callback_url / add a webhook to be told when it's done. Every option the "
   "app's Workspace has can be set; anything left out uses the defaults (GET /info → job_defaults).",
   body={"video": "upload:3f2a9c1b7d0e", "platforms": ["tiktok", "reels", "shorts", "youtube"],
         "shorts": "highlights", "clips": 5, "content": "church", "voiceover": "hook", "voice": "bm_george",
         "callback_url": "https://n8n.example.com/webhook/clips-done"},
   resp={"id": "a1b2c3d4e5f6", "status": "queued", "progress": 0,
         "links": {"self": "…/api/v1/jobs/a1b2c3d4e5f6"}})
ep("GET", "/api/v1/jobs", "Jobs", "List jobs (newest first)",
   query={"status": "queued | downloading | running | done | failed | canceled", "limit": "default 50"})
ep("GET", "/api/v1/jobs/{id}", "Jobs", "A job's status (and its videos when done)",
   "status: queued → (downloading) → running → done | failed | canceled. progress is 0-100. When done, "
   "'project' has every video with download links. Add ?log to include the log.",
   query={"log": "include the full log"},
   resp={"id": "a1b2c3d4e5f6", "status": "done", "progress": 100, "project_id": "9e8d7c6b5a43",
         "project": {"id": "9e8d7c6b5a43", "items": [{"id": "short1", "title": "He said WHAT?!", "score": 92,
                     "videos": [{"file": "SHORTS/short1_He_said_WHAT_9x16.mp4",
                                 "platforms": ["tiktok", "reels", "shorts"], "shape": "9x16",
                                 "download_url": "…", "public_url": "…/dl/…?exp=…&sig=…"}]}]}})
ep("GET", "/api/v1/jobs/{id}/log", "Jobs", "A job's log (plain text)")
ep("POST", "/api/v1/jobs/{id}/cancel", "Jobs", "Cancel a job", "Queued jobs are removed; a running one is stopped.")
ep("DELETE", "/api/v1/jobs/{id}", "Jobs", "Cancel a job (same as /cancel)")

ep("GET", "/api/v1/projects", "Projects", "List projects (finished videos)")
ep("POST", "/api/v1/projects", "Projects", "Add an existing project folder",
   "A folder on the server (inside the data or media folders) made by the app (has posts.json).",
   body={"folder": "/media/old/sermon_social"})
ep("GET", "/api/v1/projects/{id}", "Projects", "A project: every video, its text, score, status and links",
   "Each item (full, short1, short2…) has videos, one per picture shape, with the platforms it is for "
   "(posting names: instagram = Reels, youtube = YouTube and Shorts, facebook, tiktok, x…). "
   "download_url needs your API key; public_url works for 7 days without one (give it to Postiz, Make, "
   "Buffer…).")
ep("DELETE", "/api/v1/projects/{id}", "Projects", "Remove a project from the list",
   query={"delete_files": "1 = also delete its files (only projects made by the server)"})
ep("GET", "/api/v1/projects/{id}/zip", "Projects", "Download everything as a .zip")
ep("GET", "/api/v1/projects/{id}/files/{file}", "Projects", "Download one video",
   "file is a video's 'file' value, e.g. SHORTS/short1_Hook_9x16.mp4. Supports Range (seeking).",
   query={"download": "send as an attachment"})
ep("PATCH", "/api/v1/projects/{id}/items/{item}", "Editing", "Change a video's title, caption or hashtags",
   body={"title": "New title", "caption": "Watch till the end", "hashtags": "#church #worship"})
ep("POST", "/api/v1/projects/{id}/videos/trim", "Editing", "Trim a video",
   "Keeps start..end (seconds). The first edit keeps the original, so /restore can undo it.",
   body={"file": "SHORTS/short1_Hook_9x16.mp4", "start": 1.5, "end": 28})
ep("POST", "/api/v1/projects/{id}/videos/voiceover", "Editing", "Add an AI voiceover to a finished video",
   body={"file": "SHORTS/short1_Hook_9x16.mp4", "text": "Wait for it…", "voice": "af_heart", "volume": 100})
ep("POST", "/api/v1/projects/{id}/videos/restore", "Editing", "Undo edits (back to the original)",
   body={"file": "SHORTS/short1_Hook_9x16.mp4"})

ep("POST", "/api/v1/projects/{id}/items/{item}/approve", "Posting", "Approve a video",
   "Optionally for some platforms only, and with new text.",
   body={"platforms": ["tiktok", "reels"], "caption": "…", "hashtags": "#fyp"})
ep("POST", "/api/v1/projects/{id}/items/{item}/reject", "Posting", "Reject a video")
ep("POST", "/api/v1/projects/{id}/items/{item}/postiz", "Posting", "Send an approved video to Postiz",
   "mode draft (default) or schedule (with date, ISO 8601). channels = Postiz channel ids "
   "(GET /postiz/channels); leave out to use every connected channel that matches the approved platforms.",
   body={"mode": "schedule", "date": "2026-12-24T18:00:00Z", "channels": []})
ep("POST", "/api/v1/projects/{id}/items/{item}/posted", "Posting", "Mark as posted (by you or another tool)",
   body={"platform": "tiktok", "done": True, "url": "https://www.tiktok.com/@me/video/123"})
ep("GET", "/api/v1/postiz/channels", "Posting", "Test Postiz and list its channels")

ep("POST", "/api/v1/voice/sample", "Voice", "Hear a voice (returns a WAV)",
   body={"text": "This is how your voiceover will sound.", "voice": "bm_george"})

ep("GET", "/api/v1/settings", "Settings", "Claude and Postiz settings (keys are never shown)")
ep("PATCH", "/api/v1/settings", "Settings", "Set the Claude key and/or Postiz",
   "claude_key: an Anthropic API key (AI picks the best moments and writes titles). "
   "postiz_url + postiz_key: your Postiz (blank url = Postiz cloud). An empty postiz_url disconnects.",
   body={"claude_key": "sk-ant-…", "postiz_url": "https://postiz.example.com", "postiz_key": "…"})
ep("GET", "/api/v1/update", "Settings", "Is there a newer version?")
ep("POST", "/api/v1/update", "Settings", "Update now",
   "Gets the new code from GitHub (git pull + packages, or the new release) and restarts, after the "
   "video being made is finished. GET /update shows progress.")

ep("GET", "/api/v1/webhooks", "Webhooks", "List webhooks")
ep("POST", "/api/v1/webhooks", "Webhooks", "Add a webhook",
   "Called with {event, job, project} when a job ends. events: job.done, job.failed, job.canceled or \"*\". "
   "Each call is signed: X-AISVE-Signature: sha256=HMAC_SHA256(secret, body). Calls to a job's own "
   "callback_url are signed with callback_secret (GET /webhooks).",
   body={"url": "https://hook.make.com/abc123", "events": ["job.done", "job.failed"]})
ep("DELETE", "/api/v1/webhooks/{id}", "Webhooks", "Remove a webhook")
ep("GET", "/api/v1/keys", "API keys", "List API keys")
ep("POST", "/api/v1/keys", "API keys", "Make a new API key (shown once)", body={"name": "Zapier"})
ep("DELETE", "/api/v1/keys/{id}", "API keys", "Delete an API key")


def spec(version, base=""):
    paths = {}
    for e in E:
        op = {"tags": [e["tag"]], "summary": e["summary"], "description": e["desc"],
              "responses": {"200": {"description": "OK"}}}
        params = [{"name": n, "in": "path", "required": True, "schema": {"type": "string"}}
                  for n in __import__("re").findall(r"{(\w+)}", e["path"])]
        params += [{"name": n, "in": "query", "description": d, "schema": {"type": "string"}}
                   for n, d in e["query"].items()]
        if params:
            op["parameters"] = params
        if e["raw_body"]:
            op["requestBody"] = {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
                                             "multipart/form-data": {"schema": {"type": "object", "properties": {
                                                 "file": {"type": "string", "format": "binary"}}}}}}
        elif e["body"] is not None:
            schema = {"type": "object", "example": e["body"]}
            if e["path"] == "/api/v1/jobs":
                schema["properties"] = {k: {"type": t.split("|")[0], "description": d}
                                        for k, (t, d) in JOB_OPTIONS.items()}
            op["requestBody"] = {"content": {"application/json": {"schema": schema}}}
        if e["resp"] is not None:
            op["responses"]["200"]["content"] = {"application/json": {"example": e["resp"]}}
        if e["path"] == "/api/v1/health":
            op["security"] = []
        paths.setdefault(e["path"], {})[e["method"].lower()] = op
    return {"openapi": "3.1.0",
            "info": {"title": "AI Social Video Editor API", "version": version,
                     "description": "Turn long videos into clips for every platform, then edit, approve and post them."},
            "servers": [{"url": base or "/"}],
            "components": {"securitySchemes": {"bearer": {"type": "http", "scheme": "bearer"},
                                               "header": {"type": "apiKey", "in": "header", "name": "X-API-Key"}}},
            "security": [{"bearer": []}, {"header": []}], "paths": paths}


def page(version):
    data = json.dumps({"eps": E, "opts": JOB_OPTIONS, "version": version}).replace("</", "<\\/")
    return PAGE.replace("DATA_JSON", data)


PAGE = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>API docs · AI Social Video Editor</title><style>
:root{--bg:#0f0f14;--card:#181820;--line:#2a2a36;--txt:#e9e9f0;--mut:#9a9aab;--acc:#7c5cff}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.55 system-ui,sans-serif}
nav{position:fixed;top:0;bottom:0;left:0;width:250px;overflow:auto;border-right:1px solid var(--line);padding:18px;box-sizing:border-box;background:#121219}
nav a{display:block;color:var(--mut);text-decoration:none;font-size:13px;padding:3px 0}nav a:hover{color:#fff}
nav h4{margin:14px 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#fff}
main{margin-left:250px;padding:28px 40px;max-width:980px}
h1{margin:0 0 6px}h2{margin:36px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
code,pre{font:13px ui-monospace,Menlo,Consolas,monospace}code{background:#23232e;padding:1px 5px;border-radius:4px}
pre{background:#0b0b10;border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;white-space:pre-wrap;word-break:break-all}
.ep{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:12px 0;overflow:hidden}
.ep>summary{cursor:pointer;padding:11px 14px;display:flex;gap:10px;align-items:center;list-style:none}
.m{font:700 12px ui-monospace,monospace;padding:3px 7px;border-radius:5px;min-width:52px;text-align:center}
.GET{background:#0e3b2c;color:#5ee0a8}.POST{background:#2b2160;color:#b8a6ff}.PATCH{background:#4a3a10;color:#ffd166}.DELETE{background:#4a1520;color:#ff8a9a}
.p{font:13px ui-monospace,monospace}.s{color:var(--mut);margin-left:auto;font-size:13px}
.body{padding:4px 16px 16px;border-top:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid var(--line);padding:5px 6px;text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:500}
.try{display:flex;gap:8px;margin:10px 0}button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:7px 14px;cursor:pointer}
input,textarea{background:#0b0b10;color:var(--txt);border:1px solid var(--line);border-radius:7px;padding:7px;font:13px ui-monospace,monospace;box-sizing:border-box}
textarea{width:100%;min-height:90px}.note{background:#1d1a2e;border-left:3px solid var(--acc);padding:10px 14px;border-radius:6px;margin:12px 0}
</style></head><body><nav id="nav"></nav><main>
<h1>AI Social Video Editor API</h1><p style="color:var(--mut)">Version <span id="ver"></span> · <a href="/api/openapi.json" style="color:#b8a6ff">openapi.json</a> (import it into Postman, n8n, Make, Zapier, Pipedream, Activepieces…) · <a href="/" style="color:#b8a6ff">Back to the app</a></p>

<div class="note"><b>Your API key</b> (make one in the app: Settings → Server → New API key). Used by the “Try it” buttons on this page, kept only in this browser tab.<div class="try"><input id="key" placeholder="aisve_…" style="flex:1"></div></div>

<h2 id="start">Quick start</h2>
<p>Every call needs your key: <code>Authorization: Bearer &lt;key&gt;</code> (or <code>X-API-Key: &lt;key&gt;</code>, or <code>?api_key=</code> for tools that can only set a URL). Replace <code>SERVER</code> with this server's address: <code id="srv"></code></p>
<pre id="qs"></pre>
<p>Making the videos takes a while (minutes for a short video, longer for a two-hour stream). Instead of asking again and again, give <code>callback_url</code> or add a webhook: the server POSTs the finished job, with every video's links, to it.</p>

<h2 id="auto">Automation tools</h2>
<p><b>n8n:</b> <i>HTTP Request</i> node → Method POST, URL <code>SERVER/api/v1/uploads?filename=video.mp4</code>, Authentication: Header Auth (<code>Authorization</code> = <code>Bearer &lt;key&gt;</code>), Body: <i>Binary file</i>. Then a second HTTP Request: POST <code>/api/v1/jobs</code> with JSON <code>{"video": "{{$json.video}}", "callback_url": "&lt;your Webhook node URL&gt;"}</code>. A <i>Webhook</i> node receives the result; loop over <code>project.items[].videos[]</code> and use <code>public_url</code>.</p>
<p><b>Make / Zapier / Pipedream / Activepieces:</b> the same with their HTTP module (“Make a request”, “Webhooks by Zapier → Custom Request”). For files already online, skip the upload: POST <code>/api/v1/jobs</code> with <code>{"video_url": "https://…"}</code>.</p>
<p><b>Google Drive / Dropbox folder → clips:</b> trigger “new file in folder” → get a direct download link → POST <code>/api/v1/jobs</code> with <code>video_url</code> → webhook → post with your scheduler, or call <code>/items/{item}/postiz</code>.</p>

<h2 id="hooks">Webhooks</h2>
<p>Body: <code>{"event": "job.done" | "job.failed" | "job.canceled", "job": {...}, "project": {...}}</code>. Check that a call really came from your server: <code>X-AISVE-Signature</code> is <code>sha256=</code> + HMAC-SHA256 of the raw body with the webhook's secret (shown in Settings / GET /api/v1/webhooks). Calls are retried 4 times.</p>
<pre>import hmac, hashlib
ok = hmac.compare_digest(request.headers["X-AISVE-Signature"],
       "sha256=" + hmac.new(SECRET.encode(), request.body, hashlib.sha256).hexdigest())</pre>

<h2 id="opts">Job options</h2><table id="optt"><tr><th>Option</th><th>Type</th><th>What it does</th></tr></table>

<div id="eps"></div>
<h2 id="errors">Errors</h2>
<p>Errors are JSON: <code>{"error": "what went wrong, in plain words"}</code>, with 400 (bad input), 401 (no/wrong key), 403, 404, 409 (busy), 413 (too big), 429 (too many sign-in tries) or 500.</p>
</main><script>
const D=DATA_JSON; const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
$('ver').textContent=D.version; const SRV=location.origin; $('srv').textContent=SRV;
$('key').value=sessionStorage.getItem('aisveKey')||''; $('key').oninput=e=>sessionStorage.setItem('aisveKey',e.target.value);
$('qs').textContent=`# 1. upload a video
curl -X POST "${SRV}/api/v1/uploads?filename=sermon.mp4" \\
  -H "Authorization: Bearer $KEY" --data-binary @sermon.mp4
# -> {"id": "3f2a9c1b7d0e", "video": "upload:3f2a9c1b7d0e", ...}

# 2. make 5 highlight clips for TikTok, Reels and Shorts, with an AI voice on the hook
curl -X POST "${SRV}/api/v1/jobs" -H "Authorization: Bearer $KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"video": "upload:3f2a9c1b7d0e", "platforms": ["tiktok","reels","shorts"],
       "clips": 5, "content": "church", "voiceover": "hook"}'
# -> {"id": "a1b2c3d4e5f6", "status": "queued", ...}

# 3. wait for it (or use callback_url), then download
curl "${SRV}/api/v1/jobs/a1b2c3d4e5f6" -H "Authorization: Bearer $KEY"
curl -o clips.zip "${SRV}/api/v1/projects/<project_id>/zip" -H "Authorization: Bearer $KEY"`;
const ot=$('optt'); Object.entries(D.opts).forEach(([k,[t,d]])=>ot.insertAdjacentHTML('beforeend',`<tr><td><code>${k}</code></td><td>${t}</td><td>${esc(d)}</td></tr>`));
const tags=[...new Set(D.eps.map(e=>e.tag))]; let nav='<h4>Guide</h4><a href="#start">Quick start</a><a href="#auto">Automation tools</a><a href="#hooks">Webhooks</a><a href="#opts">Job options</a><a href="#errors">Errors</a>';
let html='';
tags.forEach(t=>{ const id='t-'+t.replace(/\W/g,''); nav+=`<h4>${t}</h4>`; html+=`<h2 id="${id}">${t}</h2>`;
  D.eps.filter(e=>e.tag===t).forEach((e,i)=>{ const eid=id+i; nav+=`<a href="#${eid}">${e.method} ${e.path.replace('/api/v1','')}</a>`;
    const q=Object.entries(e.query); const curl=`curl -X ${e.method} "${SRV}${e.path}"${e.path.endsWith('/health')?'':' \\\n  -H "Authorization: Bearer $KEY"'}`+
      (e.raw_body?` \\\n  --data-binary @video.mp4`:'')+(e.body?` \\\n  -H "Content-Type: application/json" \\\n  -d '${JSON.stringify(e.body)}'`:'');
    html+=`<details class="ep" id="${eid}"><summary><span class="m ${e.method}">${e.method}</span><span class="p">${esc(e.path)}</span><span class="s">${esc(e.summary)}</span></summary><div class="body">
     <p>${esc(e.desc||e.summary)}</p>${q.length?'<table><tr><th>Query</th><th></th></tr>'+q.map(([n,d])=>`<tr><td><code>${n}</code></td><td>${esc(d)}</td></tr>`).join('')+'</table>':''}
     <pre>${esc(curl)}</pre>${e.resp?'<p style="color:var(--mut);margin-bottom:0">Example answer</p><pre>'+esc(JSON.stringify(e.resp,null,2))+'</pre>':''}
     ${e.raw_body?'':`<p style="color:var(--mut);margin-bottom:4px">Try it</p><div class="try"><input class="u" value="${esc(e.path)}" style="flex:1"><button class="go">Send</button></div>${e.body?`<textarea class="b">${esc(JSON.stringify(e.body,null,2))}</textarea>`:''}<pre class="r" style="display:none"></pre>`}</div></details>`; }); });
$('nav').innerHTML=nav; $('eps').innerHTML=html;
document.querySelectorAll('.ep').forEach(d=>{ const b=d.querySelector('.go'); if(!b) return; b.onclick=async()=>{
  const m=d.querySelector('.m').textContent, u=d.querySelector('.u').value, t=d.querySelector('.b'), r=d.querySelector('.r');
  r.style.display='block'; r.textContent='…';
  try{ const res=await fetch(u,{method:m,headers:{'Authorization':'Bearer '+$('key').value,'Content-Type':'application/json'},body:t&&m!=='GET'?t.value:undefined});
    const txt=await res.text(); let o=txt; try{o=JSON.stringify(JSON.parse(txt),null,2);}catch(e){} r.textContent=res.status+' '+res.statusText+'\n'+o.slice(0,20000);
  }catch(e){ r.textContent='Error: '+e.message; } }; });
</script></body></html>"""
