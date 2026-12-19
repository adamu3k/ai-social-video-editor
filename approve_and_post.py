"""
Approve & Post (you post them yourself)
=======================================
A review page for a folder made by social_editor.py. For every video (the full
video and each short) you can watch it, edit the title, caption and hashtags,
and Approve or Reject it.

When you approve a video you get a posting checklist, one row per platform:
  * Copy caption - puts the caption + hashtags on your clipboard
                   (cut to 280 characters for X)
  * Copy title   - for YouTube and Pinterest, which have a separate title box
  * Open upload page - opens that platform's upload page in your browser,
                       where you are already signed in
  * Show file    - opens the folder with that platform's video selected
  * Posted       - tick it when done (you can paste the post link to keep it)

No third-party service is used and nothing is posted automatically.

Usage:
  python approve_and_post.py my_video_social
"""

import argparse
import json
import mimetypes
import os
import re
import secrets
import subprocess
import threading
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import postiz

# platform -> which rendered file suffix belongs to it
SHORT_MAP = {"tiktok": "tiktok", "instagram": "reels", "youtube": "shorts",
             "snapchat": "snapchat", "pinterest": "pinterest"}
FULL_MAP = {"youtube": "youtube", "facebook": "facebook", "linkedin": "linkedin",
            "twitter": "x"}
NICE = {"tiktok": "TikTok", "instagram": "Instagram Reels", "youtube": "YouTube",
        "snapchat": "Snapchat", "pinterest": "Pinterest", "facebook": "Facebook",
        "linkedin": "LinkedIn", "twitter": "X / Twitter"}
UPLOAD_PAGES = {
    "youtube": "https://www.youtube.com/upload",
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
    "instagram": "https://www.instagram.com/",
    "facebook": "https://www.facebook.com/",
    "linkedin": "https://www.linkedin.com/feed/?shareActive=true",
    "twitter": "https://x.com/compose/post",
    "pinterest": "https://www.pinterest.com/pin-creation-tool/",
    "snapchat": "https://my.snapchat.com/",
    "metricool": "https://app.metricool.com/",
}
HAS_TITLE = {"youtube", "pinterest"}
# set by server.py: the page is used from another computer's browser
REMOTE = os.environ.get("AISVE_SERVER") == "1"

# ------------------------------------------------------------- the queue --

def build_queue(folder):
    plan = json.loads((folder / "posts.json").read_text(encoding="utf-8"))
    items = []

    def files_for(subdir, prefix, mapping, recorded=None):
        out = {}
        if recorded:      # new projects: one file per picture shape, shared by platforms
            for plat, name in mapping.items():
                if recorded.get(name) and (folder / recorded[name]).exists():
                    out[plat] = recorded[name]
            return out
        for plat, suffix in mapping.items():     # older projects: one file per platform
            hits = sorted((folder / subdir).glob(f"{prefix}*_{suffix}.mp4")) \
                if (folder / subdir).exists() else []
            if hits:
                out[plat] = str(hits[0].relative_to(folder)).replace("\\", "/")
        return out

    full = files_for("FULL", "", FULL_MAP, plan["full"].get("files"))
    if full:
        f = plan["full"]
        items.append({"id": "full", "kind": "Full video", "title": f["title"],
                      "caption": f["caption"], "hashtags": " ".join(f["hashtags"]),
                      "files": full})
    for i, c in enumerate(plan["clips"], 1):
        files = files_for("SHORTS", f"short{i}_", SHORT_MAP, c.get("files"))
        if files:
            items.append({"id": f"short{i}", "kind": f"Short {i}", "title": c["title"],
                          "caption": c["caption"], "hashtags": " ".join(c["hashtags"]),
                          "score": c.get("score"), "files": files})
    return items


def load_state(folder):
    p = folder / "approvals.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        return {}


def save_state(folder, state):
    (folder / "approvals.json").write_text(json.dumps(state, indent=2, ensure_ascii=False),
                                           encoding="utf-8")

# ------------------------------------------------------------------- page --

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<title>Approve & Post</title>
<style>
 body{font-family:Segoe UI,Arial,sans-serif;background:#f4f4f6;margin:0;color:#1d1d22}
 header{background:#16161d;color:#fff;padding:18px 28px}
 header h1{margin:0;font-size:20px} header p{margin:4px 0 0;color:#b9b9c6;font-size:14px}
 main{max-width:1120px;margin:24px auto;padding:0 16px}
 .card{background:#fff;border-radius:12px;box-shadow:0 1px 3px #0002;margin-bottom:22px;display:flex;gap:22px;padding:18px}
 video{width:260px;max-height:460px;background:#000;border-radius:8px;flex:none}
 .form{flex:1;display:flex;flex-direction:column;gap:10px;min-width:0}
 .kind{font-size:12px;font-weight:700;text-transform:uppercase;color:#6b6b7b;letter-spacing:.05em}
 label{font-size:13px;font-weight:600}
 input[type=text],textarea{width:100%;box-sizing:border-box;padding:8px;border:1px solid #ccc;border-radius:6px;font:inherit}
 textarea{min-height:80px}
 .plats{display:flex;flex-wrap:wrap;gap:8px}
 .plats label{font-weight:400;background:#f0f0f4;padding:5px 10px;border-radius:16px;cursor:pointer}
 .btns{display:flex;gap:10px;align-items:center}
 button{border:0;border-radius:8px;padding:10px 18px;font-weight:700;cursor:pointer;font-size:14px}
 .ok{background:#1f9d55;color:#fff} .no{background:#e5e5ea;color:#333}
 .badge{font-size:12px;font-weight:700;padding:3px 9px;border-radius:10px;margin-left:8px}
 .b-pending{background:#eee} .b-approved{background:#cfe3ff} .b-posted{background:#c9f2d9} .b-rejected{background:#f8d0d0}
 .check{border:1px solid #e3e3ea;border-radius:10px;overflow:hidden}
 .check .head{background:#f7f7fa;padding:8px 12px;font-size:13px;font-weight:700;color:#444}
 .prow{display:flex;align-items:center;gap:8px;padding:8px 12px;border-top:1px solid #eee;flex-wrap:wrap}
 .prow .pn{width:130px;font-weight:700;font-size:14px}
 .prow button{padding:6px 11px;font-size:12px;background:#ecebf5;color:#2a2640}
 .prow button.open{background:#6d5bd0;color:#fff}
 .prow input.link{flex:1;min-width:160px;padding:5px 8px;font-size:12px}
 .prow.done{background:#f0fbf4} .prow.done .pn{color:#1f7a45}
 .small{font-size:12px;color:#777}
 #toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#16161d;color:#fff;padding:9px 16px;border-radius:8px;font-size:14px;display:none}
</style></head><body>
<header><button id="back" style="display:none;float:right;background:#33333f;color:#fff"
 onclick="window.pywebview?window.pywebview.api.go_home():(location.href='/#proj')">&larr; Back</button>
<h1>Approve &amp; Post</h1>
<p>Review each video. Approve it, then post it to all your platforms at once from Metricool.</p></header>
<main id="list"></main><div id="toast"></div>
<script>
const TOKEN = "TOKENVAL";
// works at any address prefix (the desktop app serves it at /, the server at /review/<id>/)
const BASE = location.pathname.replace(/\\/$/, '');
const _fetch = window.fetch.bind(window);
window.fetch = (u, o) => {
  if (BASE) { o = Object.assign({}, o); o.headers = Object.assign({'X-AISVE': '1'}, o.headers || {}); }
  return _fetch(typeof u === 'string' && u.startsWith('/') ? BASE + u : u, o); };
const NICE = NICEJSON;
const HAS_TITLE = HASTITLEJSON;
function toast(t){ const el=document.getElementById('toast'); el.textContent=t; el.style.display='block'; clearTimeout(el._t); el._t=setTimeout(()=>el.style.display='none',2200); }
async function call(path, body){
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Token':TOKEN},body:JSON.stringify(body)});
  if(!r.ok) throw new Error(await r.text());
  const j=await r.json();   // on the server, links open in YOUR browser instead
  if(j&&j.url) window.open(/^https?:/.test(j.url)?j.url:BASE+'/'+j.url,'_blank');
  return j;
}
function postText(p, st){
  let text=(st.caption.trim()+'\\n\\n'+st.hashtags.trim()).trim();
  if(p==='twitter' && text.length>280){ const room=280-st.hashtags.length-3; text=(st.caption.slice(0,Math.max(0,room-1)).trim()+'\\u2026\\n\\n'+st.hashtags).slice(0,280); }
  return text;
}
async function copy(text, what){
  try{ await navigator.clipboard.writeText(text); }
  catch(e){ const t=document.createElement('textarea'); t.value=text; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); }
  toast(what+' copied - paste it on the upload page');
}
async function load(){
  const q = await (await fetch('/api/queue')).json();
  const list = document.getElementById('list'); list.innerHTML='';
  for (const it of q){
    const st = it.state || {status:'pending'};
    const first = Object.values(it.files)[0];
    const card = document.createElement('div'); card.className='card';
    const badge={approved:'b-approved',posted:'b-posted',rejected:'b-rejected'}[st.status]||'b-pending';
    const chosen = st.platforms || Object.keys(it.files);
    card.innerHTML = `
      <video controls preload="metadata" src="${BASE}/media/${encodeURI(first)}"></video>
      <div class="form">
        <div class="kind">${it.kind}<span class="badge ${badge}">${st.status}</span></div>
        <label>Title<input type="text" class="t"></label>
        <label>Caption<textarea class="c"></textarea></label>
        <label>Hashtags<input type="text" class="h"></label>
        <div><label>Post to</label><div class="plats">${Object.keys(it.files).map(p=>
          `<label><input type="checkbox" value="${p}" ${chosen.includes(p)?'checked':''}> ${NICE[p]||p}</label>`).join('')}</div></div>
        <div class="btns"><button class="ok">${st.status==='pending'||st.status==='rejected'?'Approve':'Save changes'}</button>
          <button class="no">Reject</button>
          <span class="small">${st.status==='pending'?'Approving shows your posting checklist.':''}</span></div>
        <div class="checklist"></div>
      </div>`;
    card.querySelector('.t').value = st.title ?? it.title;
    card.querySelector('.c').value = st.caption ?? it.caption;
    card.querySelector('.h').value = st.hashtags ?? it.hashtags;
    card.querySelectorAll('.plats input').forEach(cb=>cb.onchange=()=>{
      if(cb.checked) card.querySelector('video').src=BASE+'/media/'+encodeURI(it.files[cb.value]);});
    card.querySelector('.ok').onclick = ()=>decide(card,it,'approve');
    card.querySelector('.no').onclick = ()=>decide(card,it,'reject');
    if(st.status==='approved'||st.status==='posted') checklist(card,it,st);
    list.appendChild(card);
  }
}
function checklist(card,it,st){
  const box=card.querySelector('.checklist');
  const posted=st.posted||{};
  st.platforms=st.platforms||[];
  const allDone=st.platforms.length&&st.platforms.every(p=>posted[p]);
  const someDone=st.platforms.some(p=>posted[p]);
  const mc=`<div class="prow mc ${allDone?'done':''}" style="background:${allDone?'#f0fbf4':'#f5f3ff'}">
      <span class="pn">${allDone?'&#10003; ':''}Metricool</span>
      <button class="mct">Copy title</button>
      <button class="mcc">Copy caption</button>
      <button class="open mco">Open Metricool</button>
      <button class="mcf">Show files</button>
      <label style="font-weight:400"><input type="checkbox" class="mcd" ${allDone?'checked':''}> Scheduled in Metricool (marks all)</label>
      <div class="small" style="width:100%">1. Copy caption &rarr; 2. Open Metricool &rarr; 3. Show files and drag the video into a new post &rarr; 4. pick ${st.platforms.map(p=>NICE[p]||p).join(', ')} &rarr; 5. schedule, then tick the box above.</div>
    </div>`;
  box.innerHTML=`<div class="check"><div class="head">Posting - send it to Postiz, or post it in Metricool</div><div class="pz"></div>${mc}
    <details class="solo" ${someDone&&!allDone?'open':''}><summary class="small" style="padding:8px 12px;cursor:pointer">Post a platform myself instead (without Metricool)</summary>${st.platforms.map(p=>`
    <div class="prow ${posted[p]?'done':''}" data-p="${p}">
      <span class="pn">${posted[p]?'&#10003; ':''}${NICE[p]||p}</span>
      ${HAS_TITLE.includes(p)?'<button class="ct">Copy title</button>':''}
      <button class="cc">Copy caption</button>
      <button class="open">Open upload page</button>
      <button class="sf">Show file</button>
      <input class="link" type="text" placeholder="post link (optional)" value="${(posted[p]&&posted[p].url||'').replace(/"/g,'&quot;')}">
      <label style="font-weight:400"><input type="checkbox" class="pd" ${posted[p]?'checked':''}> Posted</label>
    </div>`).join('')}</details></div>`;
  const m=box.querySelector('.mc');
  m.querySelector('.mct').onclick=()=>copy(st.title,'Title');
  m.querySelector('.mcc').onclick=()=>copy((st.caption.trim()+'\\n\\n'+st.hashtags.trim()).trim(),'Caption');
  m.querySelector('.mco').onclick=()=>call('/api/open',{platform:'metricool'}).then(()=>toast('Opened Metricool in your browser'));
  m.querySelector('.mcf').onclick=()=>call('/api/reveal',{id:it.id,platform:'all'});
  m.querySelector('.mcd').onchange=e=>call('/api/posted',{id:it.id,platform:'all',done:e.target.checked,url:''}).then(load);
  box.querySelectorAll('.prow[data-p]').forEach(row=>{
    const p=row.dataset.p;
    const ct=row.querySelector('.ct'); if(ct) ct.onclick=()=>copy(p==='youtube'&&it.id!=='full'?st.title+' #Shorts':st.title,'Title');
    row.querySelector('.cc').onclick=()=>copy(postText(p,st),'Caption');
    row.querySelector('.open').onclick=()=>call('/api/open',{platform:p}).then(()=>toast('Opened '+(NICE[p]||p)+' in your browser'));
    row.querySelector('.sf').onclick=()=>call('/api/reveal',{id:it.id,platform:p});
    const mark=()=>call('/api/posted',{id:it.id,platform:p,done:row.querySelector('.pd').checked,url:row.querySelector('.link').value}).then(load);
    row.querySelector('.pd').onchange=mark;
    row.querySelector('.link').onchange=()=>{ if(row.querySelector('.pd').checked) mark(); };
  });
  postizRow(box,it,st);
}
function esc(t){ return String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
let PZ=null;
function pzChannels(fresh){ if(!PZ||fresh) PZ=fetch('/api/postiz/channels'+(fresh?'?fresh=1':'')).then(r=>r.json()); return PZ; }
function nextHour(){ const d=new Date(Date.now()+3600e3); d.setMinutes(0,0,0); d.setMinutes(d.getMinutes()-d.getTimezoneOffset()); return d.toISOString().slice(0,16); }
async function postizRow(box,it,st){
  const el=box.querySelector('.pz'); if(!el) return;
  let d; try{ d=await pzChannels(); }catch(e){ d={configured:true,error:'could not load channels'}; }
  if(!d.configured){ el.innerHTML='<div class="small" style="padding:8px 12px;border-top:1px solid #eee">Have Postiz? Add its address and API key under Accounts in the app to send videos straight to it.</div>'; return; }
  if(d.error){ el.innerHTML=`<div class="small" style="padding:8px 12px;border-top:1px solid #eee;color:#b3261e">Postiz: ${esc(d.error)} <a href="#" class="rt">Try again</a></div>`;
    el.querySelector('.rt').onclick=e=>{ e.preventDefault(); pzChannels(true); postizRow(box,it,st); }; return; }
  const sent=st.postiz;
  const info=sent ? `Sent ${sent.mode==='schedule'?'and scheduled for '+new Date(sent.date).toLocaleString():'as a draft'} (${new Date(sent.at).toLocaleString()}) to ${esc(sent.channels.join(', '))}.${sent.mode==='draft'?' Open Postiz to schedule it.':''}`
                  : 'Uploads the right video with its caption and title to the ticked channels. A draft waits in Postiz until you schedule it there.';
  el.innerHTML=`<div class="prow ${sent&&sent.mode==='schedule'?'done':''}" style="background:${sent&&sent.mode==='schedule'?'#f0fbf4':'#fff7ec'}">
    <span class="pn">${sent?'&#10003; ':''}Postiz</span>
    <div class="pzch" style="display:flex;flex-wrap:wrap;gap:6px;flex:1">${d.channels.length?d.channels.map(c=>{
      const ok=c.supported&&!c.disabled; const on=ok&&(c.platform?st.platforms.includes(c.platform):false);
      return `<label title="${ok?esc(c.identifier):'Needs extra settings - post this one from Postiz itself'}" style="font-weight:400;background:#f0f0f4;padding:4px 9px;border-radius:14px;${ok?'':'opacity:.5'}"><input type="checkbox" value="${esc(c.id)}" ${on?'checked':''} ${ok?'':'disabled'}> ${esc(c.name)} <span class="small">${esc(c.identifier)}</span></label>`;}).join('')
      :'<span class="small">No channels connected in Postiz yet.</span>'}</div>
    <div style="display:flex;gap:8px;align-items:center;width:100%;flex-wrap:wrap">
      <select class="pzm" style="padding:6px;border-radius:6px;border:1px solid #ccc"><option value="draft">Save as draft</option><option value="schedule">Schedule at</option></select>
      <input type="datetime-local" class="pzd" value="${nextHour()}" style="display:none;padding:5px;border-radius:6px;border:1px solid #ccc">
      <button class="open pzs">${sent?'Send again':'Send to Postiz'}</button>
      <button class="pzo">Open Postiz</button>
    </div>
    <div class="small" style="width:100%">${info}</div></div>`;
  const m=el.querySelector('.pzm'), dt=el.querySelector('.pzd'), btn=el.querySelector('.pzs');
  m.onchange=()=>{ dt.style.display=m.value==='schedule'?'':'none'; };
  el.querySelector('.pzo').onclick=()=>call('/api/open',{platform:'postiz'}).then(()=>toast('Opened Postiz in your browser'));
  btn.onclick=async()=>{
    const ids=[...el.querySelectorAll('.pzch input:checked')].map(c=>c.value);
    if(!ids.length){ alert('Tick at least one Postiz channel.'); return; }
    let date='';
    if(m.value==='schedule'){ const t=new Date(dt.value); if(!dt.value||isNaN(t)||t<=new Date()){ alert('Pick a time in the future.'); return; } date=t.toISOString(); }
    const names=d.channels.filter(c=>ids.includes(c.id)).map(c=>c.name).join(', ');
    if(!confirm(`Send "${st.title}" to Postiz ${m.value==='schedule'?'scheduled for '+new Date(date).toLocaleString():'as a draft'}?

Channels: ${names}`)) return;
    btn.disabled=true; btn.textContent='Uploading... (can take a few minutes)';
    try{ await call('/api/postiz/send',{id:it.id,channels:ids,mode:m.value,date}); toast(m.value==='schedule'?'Scheduled in Postiz':'Saved as a draft in Postiz'); load(); }
    catch(e){ alert(e.message); btn.disabled=false; btn.textContent='Send to Postiz'; }
  };
}
async function decide(card,it,action){
  const plats=[...card.querySelectorAll('.plats input:checked')].map(c=>c.value);
  if(action==='approve' && !plats.length){ alert('Tick at least one platform.'); return; }
  try{
    await call('/api/decide',{id:it.id,action,platforms:plats,title:card.querySelector('.t').value,
      caption:card.querySelector('.c').value,hashtags:card.querySelector('.h').value});
  }catch(e){ alert('Error: '+e.message); }
  load();
}
load();
function showBack(){ document.getElementById('back').style.display='block'; }
if (window.pywebview || BASE) showBack(); else window.addEventListener('pywebviewready', showBack);
</script></body></html>"""


def reveal(path):
    """Open File Explorer with the file selected."""
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(path)])
        return
    # Linux: ask the file manager (Nautilus on Omarchy) to highlight the file,
    # otherwise just open the folder
    try:
        r = subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                            "--object-path", "/org/freedesktop/FileManager1", "--method",
                            "org.freedesktop.FileManager1.ShowItems",
                            f"['{Path(path).as_uri()}']", ""], capture_output=True, timeout=5)
        if r.returncode == 0:
            return
    except Exception:
        pass
    subprocess.Popen(["xdg-open", str(Path(path).parent)])


def make_handler(folder, items, token, lock):
    by_id = {it["id"]: it for it in items}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            path = urllib.parse.unquote(self.path.split("?")[0])
            if path == "/":
                page = (PAGE.replace("TOKENVAL", token)
                        .replace("NICEJSON", json.dumps(NICE))
                        .replace("HASTITLEJSON", json.dumps(sorted(HAS_TITLE))))
                return self.send(200, page, "text/html; charset=utf-8")
            if path == "/api/queue":
                state = load_state(folder)
                return self.send(200, json.dumps([{**it, "state": state.get(it["id"])}
                                                  for it in items]))
            if path == "/api/postiz/channels":
                api, ui, key = postiz.load_config()
                if not api:
                    return self.send(200, json.dumps({"configured": False}))
                try:
                    ch = postiz.list_channels(api, key, fresh="fresh=1" in self.path)
                    return self.send(200, json.dumps({"configured": True, "channels": ch}))
                except postiz.PostizError as e:
                    return self.send(200, json.dumps({"configured": True, "error": str(e)}))
            if path.startswith("/media/"):
                return self.serve_file(path[len("/media/"):])
            self.send(404, "not found", "text/plain")

        def serve_file(self, rel):
            allowed = {f for it in items for f in it["files"].values()}
            if rel not in allowed:
                return self.send(404, "not found", "text/plain")
            fp = folder / rel
            size = fp.stat().st_size
            start, end = 0, size - 1
            m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if m:
                if m.group(1):
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else size - 1
                else:
                    start = size - int(m.group(2))
            end = min(end, size - 1)
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", mimetypes.guess_type(fp.name)[0] or "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if m:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with open(fp, "rb") as fh:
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

        def do_POST(self):
            if self.headers.get("X-Token") != token:
                return self.send(403, "forbidden", "text/plain")
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/api/open":
                url = UPLOAD_PAGES.get(req.get("platform"))
                if req.get("platform") == "postiz":
                    url = postiz.load_config()[1]
                if not url:
                    return self.send(404, "unknown platform", "text/plain")
                if REMOTE:
                    return self.send(200, json.dumps({"url": url}))
                webbrowser.open(url)
                return self.send(200, "{}")
            item = by_id.get(req.get("id"))
            if not item:
                return self.send(404, "unknown item", "text/plain")
            if self.path == "/api/reveal":
                plat = req.get("platform")
                if plat == "all":
                    chosen = (load_state(folder).get(item["id"], {}).get("platforms")
                              or list(item["files"]))
                    plat = chosen[0] if chosen else None
                rel = item["files"].get(plat)
                if not rel:
                    return self.send(404, "no file", "text/plain")
                if REMOTE:          # server: download the file instead of a file manager
                    return self.send(200, json.dumps({"url": "media/" + urllib.parse.quote(rel)}))
                reveal((folder / rel).resolve())
                return self.send(200, "{}")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            if self.path == "/api/postiz/send":
                entry = load_state(folder).get(item["id"], {})
                if entry.get("status") not in ("approved", "posted"):
                    return self.send(400, "Approve the video first.", "text/plain")
                api, _ui, key = postiz.load_config()
                try:
                    if not api:
                        raise postiz.PostizError("Postiz isn't set up - add it under Accounts.")
                    channels = postiz.list_channels(api, key)
                    result = postiz.send(folder, item, entry, channels, req.get("channels", []),
                                         req.get("mode"), req.get("date", ""))
                except postiz.PostizError as e:
                    return self.send(400, str(e), "text/plain")
                except Exception as e:                      # keep the page usable
                    return self.send(500, f"Sending to Postiz failed: {e}", "text/plain")
                with lock:
                    state = load_state(folder)
                    entry = state.get(item["id"], {})
                    picked = [c for c in channels if c["id"] in req.get("channels", [])]
                    mode = "schedule" if req.get("mode") == "schedule" else "draft"
                    entry["postiz"] = {"at": now, "mode": mode,
                                       "date": req.get("date") if mode == "schedule" else "",
                                       "channels": [c["name"] + " (" + c["identifier"] + ")"
                                                    for c in picked],
                                       "result": result}
                    if mode == "schedule":       # scheduled = done for the matching platforms
                        for c in picked:
                            plat = c["platform"]
                            if plat in entry.get("platforms", []):
                                entry.setdefault("posted", {})[plat] = {"at": now, "url": "",
                                                                        "via": "postiz"}
                        done = set(entry.get("posted", {}))
                        if entry.get("platforms") and done >= set(entry["platforms"]):
                            entry["status"] = "posted"
                    state[item["id"]] = entry
                    save_state(folder, state)
                return self.send(200, json.dumps(entry))
            with lock:
                state = load_state(folder)
                entry = state.get(item["id"], {})
                if self.path == "/api/decide":
                    entry.update(title=req["title"], caption=req["caption"],
                                 hashtags=req["hashtags"], decided_at=now)
                    if req["action"] == "reject":
                        entry["status"] = "rejected"
                    else:
                        entry["platforms"] = [p for p in req["platforms"] if p in item["files"]]
                        entry.setdefault("posted", {})
                        entry["status"] = "approved"
                elif self.path == "/api/posted":
                    if entry.get("status") not in ("approved", "posted"):
                        return self.send(400, "approve it first", "text/plain")
                    plat = req.get("platform")
                    targets = entry.get("platforms", []) if plat == "all" else [plat]
                    for plat in targets:
                        if req.get("done"):
                            entry.setdefault("posted", {})[plat] = {
                                "at": now, "url": req.get("url", ""),
                                **({"via": "metricool"} if req.get("platform") == "all" else {})}
                        else:
                            entry.get("posted", {}).pop(plat, None)
                else:
                    return self.send(404, "not found", "text/plain")
                if entry.get("status") in ("approved", "posted"):
                    done = set(entry.get("posted", {}))
                    entry["status"] = "posted" if done >= set(entry.get("platforms", [])) \
                        and entry.get("platforms") else "approved"
                state[item["id"]] = entry
                save_state(folder, state)
            self.send(200, json.dumps(entry))

    return H


def start_server(folder, port=0):
    """Start the review server in a background thread. Returns (server, url, items).
    port=0 picks a free port. Raises SystemExit with a readable message on problems."""
    folder = Path(folder).resolve()
    if not (folder / "posts.json").exists():
        raise SystemExit(f"{folder} has no posts.json - make the videos first")
    items = build_queue(folder)
    if not items:
        raise SystemExit("no videos found in FULL/ or SHORTS/")
    token = secrets.token_urlsafe(16)
    srv = ThreadingHTTPServer(("127.0.0.1", port),
                              make_handler(folder, items, token, threading.Lock()))
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, url, items


def main():
    ap = argparse.ArgumentParser(description="Review, approve and post your videos yourself")
    ap.add_argument("folder", help="folder made by social_editor.py (has posts.json)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    srv, url, items = start_server(a.folder, a.port)
    print(f"{len(items)} videos to review. Review page: {url}   (Ctrl+C to stop)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()


# ------------------------------------------- the same actions, for the server's API --

_api_lock = threading.Lock()


def api_decide(folder, item, action, platforms=None, title=None, caption=None, hashtags=None):
    """Approve (for these platforms) or reject one video, as the Approve button does."""
    folder = Path(folder)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _api_lock:
        state = load_state(folder)
        entry = state.get(item["id"], {})
        entry.update(title=title if title is not None else entry.get("title", item["title"]),
                     caption=caption if caption is not None else entry.get("caption", item["caption"]),
                     hashtags=hashtags if hashtags is not None else entry.get("hashtags", item["hashtags"]),
                     decided_at=now)
        if action == "reject":
            entry["status"] = "rejected"
        elif action == "approve":
            plats = platforms or list(item["files"])
            entry["platforms"] = [p for p in plats if p in item["files"]]
            entry.setdefault("posted", {})
            done = set(entry["posted"])
            entry["status"] = "posted" if entry["platforms"] and done >= set(entry["platforms"]) \
                else "approved"
        else:
            raise ValueError("action must be approve or reject")
        state[item["id"]] = entry
        save_state(folder, state)
        return entry


def api_mark_posted(folder, item, platform, done=True, url=""):
    folder = Path(folder)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _api_lock:
        state = load_state(folder)
        entry = state.get(item["id"], {})
        if entry.get("status") not in ("approved", "posted"):
            raise ValueError("approve it first")
        for plat in (entry.get("platforms", []) if platform == "all" else [platform]):
            if done:
                entry.setdefault("posted", {})[plat] = {"at": now, "url": url}
            else:
                entry.get("posted", {}).pop(plat, None)
        posted = set(entry.get("posted", {}))
        entry["status"] = "posted" if entry.get("platforms") and posted >= set(entry["platforms"]) \
            else "approved"
        state[item["id"]] = entry
        save_state(folder, state)
        return entry


def api_postiz(folder, item, channel_ids, mode="draft", date=""):
    """Send an approved video to Postiz (draft or scheduled), as the review page does."""
    folder = Path(folder)
    entry = load_state(folder).get(item["id"], {})
    if entry.get("status") not in ("approved", "posted"):
        raise ValueError("Approve the video first.")
    api, _ui, key = postiz.load_config()
    if not api:
        raise ValueError("Postiz isn't set up - add it in Settings.")
    channels = postiz.list_channels(api, key)
    if not channel_ids:
        channel_ids = [c["id"] for c in channels if c["supported"] and not c["disabled"]
                       and (not c["platform"] or c["platform"] in entry.get("platforms", []))]
    result = postiz.send(folder, item, entry, channels, channel_ids, mode, date)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _api_lock:
        state = load_state(folder)
        entry = state.get(item["id"], {})
        picked = [c for c in channels if c["id"] in channel_ids]
        mode = "schedule" if mode == "schedule" else "draft"
        entry["postiz"] = {"at": now, "mode": mode, "date": date if mode == "schedule" else "",
                           "channels": [c["name"] + " (" + c["identifier"] + ")" for c in picked],
                           "result": result}
        if mode == "schedule":
            for c in picked:
                if c["platform"] in entry.get("platforms", []):
                    entry.setdefault("posted", {})[c["platform"]] = {"at": now, "url": "", "via": "postiz"}
            if entry.get("platforms") and set(entry.get("posted", {})) >= set(entry["platforms"]):
                entry["status"] = "posted"
        state[item["id"]] = entry
        save_state(folder, state)
        return entry
