"""The app window's page: Dashboard, Workspace, Projects and Settings."""

MAIN_HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>AI Social Video Editor</title><style>
:root{--bg:#0c0e15;--side:#10131d;--card:#151926;--card2:#1b2030;--line:#262c3e;--text:#e9ebf3;--mut:#8b91a8;
 --acc:#7c5cff;--acc2:#a78bfa;--ok:#22c58b;--warn:#f5a524;--bad:#f04438;--r:14px}
*{box-sizing:border-box} html,body{height:100%}
body{margin:0;font-family:"Segoe UI",Inter,"Noto Sans",Arial,sans-serif;background:var(--bg);color:var(--text);display:flex;overflow:hidden}
::-webkit-scrollbar{width:10px;height:10px} ::-webkit-scrollbar-thumb{background:#2a3046;border-radius:6px} ::-webkit-scrollbar-track{background:transparent}
aside{width:228px;flex:none;background:var(--side);border-right:1px solid var(--line);display:flex;flex-direction:column;padding:18px 12px}
.brand{display:flex;gap:10px;align-items:center;padding:4px 8px 22px}
.logo{width:38px;height:38px;border-radius:11px;background:linear-gradient(135deg,#7c5cff,#22c58b);display:grid;place-items:center;font:800 15px Arial;color:#fff;box-shadow:0 6px 18px #7c5cff55}
.brand b{display:block;font-size:14px;line-height:1.15} .brand span{font-size:11px;color:var(--mut)}
nav button{display:flex;gap:11px;align-items:center;width:100%;background:none;border:0;color:var(--mut);padding:10px 12px;border-radius:10px;font:600 14px inherit;cursor:pointer;margin-bottom:3px;text-align:left}
nav button svg{width:18px;height:18px;flex:none} nav button:hover{background:#181c29;color:var(--text)}
nav button.on{background:linear-gradient(90deg,#7c5cff33,#7c5cff10);color:#fff;box-shadow:inset 3px 0 0 var(--acc)}
.side-job{margin-top:auto;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-size:12px;color:var(--mut);display:none;cursor:pointer}
.side-job b{color:var(--text);display:block;font-size:12px;margin-bottom:6px}
.side-ver{margin-top:10px;font-size:11px;color:#596079;padding:0 8px}
#main{flex:1;overflow:auto}
.page{display:none;padding:26px 30px 40px;max-width:1500px} .page.on{display:block}
.ph{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.ph h1{margin:0;font-size:24px;letter-spacing:-.01em} .ph p{margin:4px 0 0;color:var(--mut);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;margin-bottom:16px}
h2{font-size:12.5px;margin:0 0 12px;text-transform:uppercase;letter-spacing:.08em;color:var(--acc2)}
label{display:block;font-size:13px;font-weight:600;margin:9px 0 4px;color:#cfd2df}
input[type=text],input[type=number],input[type=password],input[type=search],select,textarea{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:9px;font:inherit;font-size:14px;background:#0f121b;color:var(--text);outline:none}
input:focus,select:focus,textarea:focus{border-color:var(--acc);box-shadow:0 0 0 3px #7c5cff30}
select option{background:#151926} textarea{min-height:58px;resize:vertical}
input[type=range]{accent-color:var(--acc)} input[type=checkbox]{accent-color:var(--acc);width:15px;height:15px}
.row{display:flex;gap:12px} .row>*{flex:1}
.pick{display:flex;gap:10px;align-items:center}
.file{flex:1;padding:10px 12px;border:2px dashed #343b55;border-radius:10px;color:var(--mut);font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.file.has{border-style:solid;border-color:var(--acc);color:var(--text);font-weight:600;background:#7c5cff12}
button{border:1px solid var(--line);border-radius:9px;padding:9px 15px;font-weight:650;cursor:pointer;font-size:13.5px;background:var(--card2);color:var(--text);font-family:inherit}
button:hover{border-color:#3a4260;background:#21273a}
button.primary{background:linear-gradient(135deg,#7c5cff,#6246ea);border:0;color:#fff;font-size:16px;padding:14px 22px;width:100%;box-shadow:0 8px 22px #7c5cff40}
button.primary:hover{filter:brightness(1.08)}
button.acc{background:var(--acc);border-color:var(--acc);color:#fff} button.acc:hover{filter:brightness(1.1)}
button.go{background:var(--ok);border-color:var(--ok);color:#06130d}
button.ghost{background:none} button.sm,.tbtn{padding:6px 11px;font-size:12.5px}
button:disabled{opacity:.45;cursor:default;filter:none}
.chips{display:flex;flex-wrap:wrap;gap:7px}
.chips label{font-weight:500;background:#1d2232;border:1px solid var(--line);padding:6px 11px;border-radius:20px;margin:0;cursor:pointer;font-size:13px;display:flex;gap:6px;align-items:center}
.chips label:has(input:checked){border-color:#7c5cff88;background:#7c5cff1c;color:#fff}
.opts label{font-weight:400;display:flex;gap:8px;align-items:center;margin:6px 0}
details summary{cursor:pointer;font-weight:600;font-size:13px;color:var(--acc2);margin-top:8px}
#log{background:#090b11;color:#b9bdd0;font:12px Consolas,"JetBrains Mono",monospace;border-radius:10px;padding:10px;height:300px;overflow:auto;white-space:pre-wrap;border:1px solid var(--line)}
.bar{height:8px;background:#0f121b;border-radius:5px;overflow:hidden;margin:10px 0;border:1px solid var(--line)}
.bar div{height:100%;width:0;background:linear-gradient(90deg,#7c5cff,#22c58b);transition:width .4s}
.status{font-size:14px;font-weight:600;margin-top:4px}
.err{color:var(--bad)} .ok{color:var(--ok)}
.key{display:flex;gap:8px;align-items:center} .key span{font-size:12px;color:var(--mut);white-space:nowrap}
.muted{font-size:12.5px;color:var(--mut)}
#pv{width:100%;max-height:340px;background:#000;border-radius:10px;display:none;margin-top:12px}
.trim{display:none;margin-top:8px} .trim .row{align-items:flex-end}
button.cut{background:#3a1518;border-color:#7a2a2a;color:#ffb4ad}
.now{font:600 13px Consolas,monospace;color:var(--acc2)}
.tlwrap{margin:28px 8px 4px;user-select:none}
.tl{position:relative;height:46px;background:#232838;border-radius:8px;cursor:pointer;touch-action:none}
.tl .out{position:absolute;top:0;bottom:0;background:repeating-linear-gradient(45deg,#2c3244 0 6px,#232838 6px 12px);border-radius:8px}
.tl .keep{position:absolute;top:0;bottom:0;background:#7c5cff;opacity:.85}
.tl .cutb{position:absolute;top:0;bottom:0;background:repeating-linear-gradient(45deg,#d92d20 0 6px,#b42318 6px 12px);cursor:grab;z-index:2}
.tl .cutb .ce{position:absolute;top:0;bottom:0;width:10px;cursor:ew-resize}
.tl .cutb .ce.l{left:-5px} .tl .cutb .ce.r{right:-5px}
.tl .cutb .x{position:absolute;top:-22px;left:50%;transform:translateX(-50%);background:#b42318;color:#fff;border-radius:9px;font:700 11px Arial;padding:2px 6px;cursor:pointer;white-space:nowrap}
.tl .h{position:absolute;top:-6px;bottom:-6px;width:14px;margin-left:-7px;background:#fff;border:3px solid #7c5cff;border-radius:6px;cursor:ew-resize;z-index:3;box-shadow:0 1px 4px #0006}
.tl .h::after{content:"";position:absolute;left:3px;right:3px;top:40%;bottom:40%;border-top:2px solid #7c5cff;border-bottom:2px solid #7c5cff}
.tl .ph{position:absolute;top:-4px;bottom:-4px;width:2px;margin-left:-1px;background:#ffd400;z-index:4;pointer-events:none}
.tl .ph::before{content:"";position:absolute;top:-6px;left:-5px;border:6px solid transparent;border-top-color:#ffd400}
.ticks{position:relative;height:16px;font:11px Consolas,monospace;color:var(--mut)}
.ticks span{position:absolute;transform:translateX(-50%)}
.tlbtns{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
.legend{font-size:12px;color:var(--mut);display:flex;gap:12px;margin-top:4px}
.legend i{display:inline-block;width:12px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.trk{display:flex;gap:8px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line);font-size:13px}
.trk .t{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .trk audio{height:30px;width:170px}
.trk .lic{color:var(--mut);font-size:11px;white-space:nowrap}
#capPrev{margin-top:8px;height:78px;border-radius:10px;background:linear-gradient(135deg,#3a4a3a,#1d2733 60%,#3a2f22);display:flex;align-items:center;justify-content:center;font-size:24px;letter-spacing:.02em}
.hint{background:#7c5cff14;border:1px solid #7c5cff33;border-radius:9px;padding:8px 11px;font-size:12.5px;color:#c9bcff;margin-top:10px}
/* workspace */
.ws{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(330px,1fr);gap:20px;align-items:start}
.sticky{position:sticky;top:0}
/* dashboard */
.hero{background:radial-gradient(1200px 300px at 0% 0%,#7c5cff38,transparent 60%),radial-gradient(800px 260px at 100% 100%,#22c58b26,transparent 60%),var(--card);border:1px solid var(--line);border-radius:18px;padding:26px 28px;display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:18px;flex-wrap:wrap}
.hero h1{margin:0 0 6px;font-size:26px} .hero p{margin:0;color:#b8bdd2;max-width:640px;font-size:14px;line-height:1.5}
.hero .btns{display:flex;gap:10px} .hero .btns button{padding:12px 18px;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:16px 18px}
.stat b{display:block;font-size:28px;letter-spacing:-.02em} .stat span{color:var(--mut);font-size:13px}
.stat i{float:right;width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-style:normal;font-size:16px}
.dgrid{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(300px,1fr);gap:18px;align-items:start}
.check{display:flex;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid var(--line)}
.check:last-child{border:0} .check .tx{flex:1} .check .tx b{display:block;font-size:14px} .check .tx span{font-size:12.5px;color:var(--mut)}
.dot{width:10px;height:10px;border-radius:50%;flex:none;background:#3a4057} .dot.ok{background:var(--ok);box-shadow:0 0 10px #22c58b80} .dot.warn{background:var(--warn)} .dot.bad{background:var(--bad)}
/* projects */
.pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
.pcard{background:var(--card);border:1px solid var(--line);border-radius:var(--r);overflow:hidden;cursor:pointer;transition:transform .12s,border-color .12s}
.pcard:hover{transform:translateY(-2px);border-color:#7c5cff88}
.pcard .th{aspect-ratio:16/10;background:#0a0c12 center/cover no-repeat;position:relative}
.pcard .th .tag{position:absolute;left:10px;top:10px}
.pcard .bd{padding:12px 14px} .pcard .bd b{display:block;font-size:14.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pcard .bd span{font-size:12.5px;color:var(--mut)}
.pill{display:inline-flex;align-items:center;gap:5px;font-size:11.5px;font-weight:650;padding:3px 9px;border-radius:20px;background:#ffffff14;color:#d6d9e6;backdrop-filter:blur(6px)}
.pill.acc{background:#7c5cff30;color:#cbbcff} .pill.ok{background:#22c58b25;color:#7ce8bd} .pill.warn{background:#f5a52425;color:#ffd08a} .pill.bad{background:#f0443825;color:#ffa49c}
.empty{text-align:center;padding:50px 20px;color:var(--mut);border:2px dashed var(--line);border-radius:16px}
.empty b{display:block;color:var(--text);font-size:16px;margin-bottom:6px}
.vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.vcard{background:var(--card);border:1px solid var(--line);border-radius:var(--r);overflow:hidden;display:flex;flex-direction:column}
.vcard .vw{background:#06070b;display:flex;justify-content:center;position:relative}
.vcard video{max-width:100%;height:340px;display:block}
.vcard .vw .score{position:absolute;right:10px;top:10px;font:800 13px Arial;padding:5px 9px;border-radius:9px;background:#000a;border:1px solid #ffffff2a}
.vcard .vb{padding:12px 14px;display:flex;flex-direction:column;gap:6px}
.vcard .vb .meta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.vcard .acts{display:flex;gap:6px;flex-wrap:wrap;margin-top:4px}
.shapes{display:flex;gap:4px} .shapes button{padding:3px 9px;font-size:11.5px;border-radius:7px}
.shapes button.on{background:var(--acc);border-color:var(--acc);color:#fff}
.vcard input,.vcard textarea{font-size:13px;padding:6px 8px}
.backlink{background:none;border:0;color:var(--acc2);padding:0;font-size:13.5px;margin-bottom:10px}
.backlink:hover{background:none;text-decoration:underline}
/* modal */
.modal{position:fixed;inset:0;background:#05060acc;display:none;align-items:center;justify-content:center;z-index:50;backdrop-filter:blur(4px)}
.modal.on{display:flex}
.mbox{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px 22px;width:min(760px,92vw);max-height:92vh;overflow:auto;box-shadow:0 30px 80px #000a}
.mbox h3{margin:0 0 12px;font-size:18px}
.mbox video{width:100%;max-height:52vh;background:#000;border-radius:10px}
.range2{position:relative;height:40px;margin:16px 6px 4px}
.range2 .rail{position:absolute;left:0;right:0;top:15px;height:10px;border-radius:5px;background:#232838}
.range2 .sel{position:absolute;top:15px;height:10px;border-radius:5px;background:var(--acc)}
.range2 .hd{position:absolute;top:7px;width:16px;height:26px;margin-left:-8px;border-radius:6px;background:#fff;border:3px solid var(--acc);cursor:ew-resize}
.range2 .pl{position:absolute;top:4px;width:2px;height:32px;background:#ffd400;margin-left:-1px;pointer-events:none}
.toast{position:fixed;bottom:22px;left:50%;transform:translateX(-50%) translateY(30px);background:#1f2436;border:1px solid var(--line);padding:11px 18px;border-radius:12px;font-size:14px;opacity:0;transition:.25s;z-index:60;pointer-events:none}
.toast.on{opacity:1;transform:translateX(-50%)}
.chan{display:inline-flex;gap:7px;align-items:center;background:#1d2232;border:1px solid var(--line);border-radius:20px;padding:4px 10px 4px 4px;font-size:12.5px;margin:3px 4px 3px 0}
.chan img,.chan i{width:22px;height:22px;border-radius:50%;background:#2a3046;display:inline-block}
.setgrid{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}
@media (max-width:1100px){.ws,.dgrid,.setgrid{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}}
</style></head><body>
<aside>
 <div class="brand"><div class="logo">AI</div><div><b>Social Video<br>Editor</b><span id="verTxt"></span></div></div>
 <nav>
  <button data-p="dash" class="on"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/></svg> Dashboard</button>
  <button data-p="work"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 5v14M5 12h14"/><rect x="3" y="3" width="18" height="18" rx="4"/></svg> Workspace</button>
  <button data-p="proj"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z" fill="currentColor"/></svg> Projects</button>
  <button data-p="set"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg> Settings</button>
 </nav>
 <div class="side-job" id="sideJob" onclick="go('work')"><b>Making videos&hellip;</b><div class="bar" style="margin:0"><div id="sideBar"></div></div><div id="sideTxt" style="margin-top:6px"></div></div>
 <div class="side-ver" id="sideVer"></div>
</aside>
<div id="main">
<section class="page on" id="p-dash">
 <div class="hero"><div><h1 id="greet">Welcome back</h1>
  <p>Drop in a gameplay recording, a church live stream or a talk. The app finds the best moments, makes short clips with captions, your logo and an AI voiceover, and you approve every post.</p></div>
  <div class="btns"><button class="acc" onclick="go('work')">+ New project</button><button onclick="go('proj')">Open projects</button></div></div>
 <div class="stats">
  <div class="stat"><i style="background:#7c5cff26">&#127916;</i><b id="stP">0</b><span>Projects</span></div>
  <div class="stat"><i style="background:#22c58b22">&#9986;</i><b id="stC">0</b><span>Short clips made</span></div>
  <div class="stat"><i style="background:#f5a52422">&#10003;</i><b id="stA">0</b><span>Approved</span></div>
  <div class="stat"><i style="background:#38bdf822">&#8599;</i><b id="stS">0</b><span>Posted</span></div>
 </div>
 <div class="dgrid">
  <div>
 <div class="card" id="dashMd" style="display:none"><div class="check"><span class="dot warn"></span><div class="tx"><b>AI models</b><span id="dashMdTxt"></span></div><button class="sm acc" id="dashMdBtn" onclick="getModels('needed')">Download</button></div></div>
   <div class="card" id="dashUpd" style="display:none;border-color:#7c5cff88;background:linear-gradient(90deg,#7c5cff22,transparent)"><div class="check" style="border:0;padding:0"><span class="dot ok"></span><div class="tx"><b id="dashUpdTxt">A new version is out</b><span>One click: it downloads, installs and restarts.</span></div><button class="acc sm" onclick="go('set');doUpdate()">Update now</button></div></div>
   <div class="card" id="dashJob" style="display:none"><h2>Now making</h2><div class="status" id="dashJobTxt"></div><div class="bar"><div id="dashJobBar"></div></div><button class="sm" onclick="go('work')">Watch progress</button></div>
   <div class="card"><div class="ph" style="margin-bottom:12px"><h2 style="margin:0">Recent projects</h2><button class="sm ghost" onclick="go('proj')">See all &rarr;</button></div>
    <div class="pgrid" id="dashRecent"></div></div>
  </div>
  <div>
   <div class="card"><h2>Your setup</h2><div id="setupList"></div></div>
   <div class="card"><h2>Tips</h2>
    <div class="muted" style="line-height:1.6">&bull; <b>Gameplay</b>: choose "Gameplay" and "Only the best moments" &ndash; kills, boss fights and your reactions are found for you.<br>
    &bull; <b>Church</b>: worship songs, strong sermon lines and the congregation's response &ndash; Twi, Ga, Ewe and English.<br>
    &bull; Each short is made <b>once per shape</b>: one vertical file serves TikTok, Reels, Shorts and Snapchat.</div></div>
  </div>
 </div>
</section>
<section class="page" id="p-work">
 <div class="ph"><div><h1>Workspace</h1><p>One video in &rarr; a full video and short clips for every platform, with titles, captions, music and voice. You approve every post.</p></div></div>
 <div class="ws"><div>
 <div class="card">
  <h2>1. Your video</h2>
  <div class="pick"><div id="file" class="file">No video chosen</div><button onclick="pickVideo()">Choose video&hellip;</button></div>
  <video id="pv" controls preload="metadata"></video>
 </div>
 <div class="card">
  <h2>2. What's in the video?</h2>
  <div class="row">
   <div><label>Kind of video</label><select id="content" onchange="contentChanged(true)">
    <option value="auto">Let the app decide</option><option value="talk">Talking (vlog, podcast, interview)</option>
    <option value="gameplay">Gameplay / stream</option><option value="church">Church service / live stream</option>
    <option value="music">Music / singing performance</option><option value="funny">Comedy / funny</option></select></div>
   <div><label>Spoken language</label><select id="lang"></select></div>
  </div>
  <label>Moments to look for <span class="muted">(for "Only the best moments" shorts)</span></label>
  <div class="chips" id="kinds"></div>
  <div class="opts"><label><input type="checkbox" id="capEn"> Write the captions in English (translates Twi, Ga, Ewe, Pidgin... needs the Claude key)</label></div>
  <div class="hint" id="contentHint"></div>
 </div>
 <div class="card">
  <h2>3. Trim &amp; cut scenes <span class="muted" style="text-transform:none;letter-spacing:0">(optional)</span></h2>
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
  <h2>4. Title &amp; caption <span class="muted" style="text-transform:none;letter-spacing:0">(leave empty and AI writes them)</span></h2>
  <label>Title</label><input type="text" id="title" placeholder="e.g. Brutal Boss Fight + New Blade">
  <div class="row"><div><label>On-screen banner</label><input type="text" id="hook" placeholder="short, e.g. BRUTAL BOSS FIGHT"></div>
   <div><label>Hashtags</label><input type="text" id="hashtags" placeholder="#gaming #fyp"></div></div>
  <label>Post caption</label><textarea id="caption" placeholder="What people read under the video"></textarea>
  <label>Caption style</label><select id="cstyle" onchange="capPreview()"></select>
  <div id="capPrev"></div>
 </div>
 <div class="card">
  <h2>5. Background music <span class="muted" style="text-transform:none;letter-spacing:0">(optional)</span></h2>
  <div class="pick"><div id="music" class="file">No music</div><button onclick="pickMusic()">Choose music&hellip;</button><button onclick="clearMusic()">Remove</button></div>
  <div class="row" style="margin-top:8px;align-items:center">
   <div><label>Music volume: <span id="mvl">15</span>%</label><input type="range" id="mvol" min="3" max="60" value="15" style="width:100%" oninput="$('mvl').textContent=this.value"></div>
   <div class="opts"><label><input type="checkbox" id="duck" checked> Lower the music while someone talks</label></div>
  </div>
  <div class="muted">The music loops to fit and fades in and out. Use music you have the rights to: TikTok, YouTube and Instagram can mute or flag copyrighted songs.</div>
  <div class="row" style="margin-top:10px;align-items:center"><button onclick="suggestMusic()">Suggest free music from the web</button>
   <input type="text" id="mwords" placeholder="mood words (optional), e.g. afrobeat, piano"></div>
  <div id="mlist"></div>
  <div class="muted" id="mcredit"></div>
 </div>
 <div class="card">
  <h2>6. Logo &amp; end screen <span class="muted" style="text-transform:none;letter-spacing:0">(optional)</span></h2>
  <div class="pick"><div id="logo" class="file">No logo</div><button onclick="pickLogo()">Choose logo&hellip;</button><button onclick="setLogo('')">Remove</button></div>
  <div class="row" style="margin-top:6px">
   <div><label>Logo position</label><select id="lpos"><option value="top-right">Top right</option><option value="top-left">Top left</option><option value="bottom-right">Bottom right</option><option value="bottom-left">Bottom left</option><option value="end-only">Only on the end screen</option></select></div>
   <div><label>Logo size: <span id="lszl">12</span>% of the width</label><input type="range" id="lsz" min="5" max="30" value="12" style="width:100%" oninput="$('lszl').textContent=this.value"></div>
  </div>
  <div class="row">
   <div><label>End screen</label><select id="endm" onchange="endMode()"><option value="none">None</option><option value="card">Logo + text over the last moment (blurred)</option><option value="file">My own image or video</option></select></div>
   <div><label>Length (seconds)</label><input type="number" id="ends" value="4" min="1" max="15"></div>
  </div>
  <div id="endCard"><div class="row"><div><label>Big text</label><input type="text" id="endt" placeholder="Thanks for watching"></div>
   <div><label>Small line</label><input type="text" id="endh" placeholder="@mychannel - Follow for more"></div></div></div>
  <div id="endFile" class="pick" style="margin-top:8px"><div id="endf" class="file">No file</div><button onclick="pickEnd()">Choose&hellip;</button></div>
 </div>
 <div class="card">
  <h2>7. AI voiceover <span class="muted" style="text-transform:none;letter-spacing:0">(optional &middot; Kokoro, runs on this PC)</span></h2>
  <div class="row">
   <div><label>Voiceover</label><select id="vomode" onchange="voMode()"></select></div>
   <div><label>Voice</label><select id="voice"></select></div>
  </div>
  <div id="voScriptBox"><label>Script <span class="muted">(read over the start of the full video)</span></label><textarea id="voscript" placeholder="e.g. Tonight we take on the hardest boss in the game. Watch till the end."></textarea></div>
  <div class="row" style="margin-top:6px;align-items:center">
   <div><label>Voice volume: <span id="vovl">100</span>%</label><input type="range" id="vovol" min="40" max="160" value="100" style="width:100%" oninput="$('vovl').textContent=this.value"></div>
   <div><button onclick="previewVoice(this)">&#9654; Hear this voice</button> <audio id="voAudio" style="display:none"></audio></div>
  </div>
  <div class="muted" style="margin-top:6px">The game, music or church sound is lowered automatically while the voice speaks. The first use downloads the voice model (120 MB).</div>
 </div>
 <div class="card">
  <h2>8. Platforms</h2>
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
    </div>
  </details>
 </div>
 <button class="primary" id="go" onclick="start()">&#9889; Make videos</button>
 </div>
<div class="sticky">
 <div class="card">
  <h2>Progress</h2>
  <div class="status" id="status">Ready.</div>
  <div class="bar"><div id="bar"></div></div>
  <div id="log"></div>
  <div class="row" style="margin-top:12px">
   <button class="acc" id="openProj" disabled onclick="openProject(lastFolder)">Open project</button>
   <button class="go" id="review" disabled onclick="review(lastFolder)">Review &amp; post</button>
   <button id="openf" disabled onclick="pywebview.api.open_path(lastFolder)">Folder</button>
  </div>
 </div>
</div>
</div>
</section>
<section class="page" id="p-proj">
 <div id="projList">
  <div class="ph"><div><h1>Projects</h1><p>Everything you've made. Open one to watch, trim, add a voiceover or post.</p></div>
   <div class="row" style="flex:0 0 auto;gap:8px"><input type="search" id="projQ" placeholder="Search projects" oninput="drawProjects()" style="width:230px"><button onclick="addProject()">Add a folder&hellip;</button><button class="acc" onclick="go('work')">+ New</button></div></div>
  <div class="pgrid" id="projGrid"></div>
 </div>
 <div id="projOne" style="display:none">
  <button class="backlink" onclick="showList()">&larr; All projects</button>
  <div class="ph"><div><h1 id="pjName"></h1><p id="pjMeta"></p></div>
   <div class="row" style="flex:0 0 auto;gap:8px">
    <button class="go" onclick="review(curProj)">Review &amp; post</button>
    <button onclick="pywebview.api.open_path(curProj)">Open folder</button>
    <button class="ghost" onclick="forgetProject()">Remove from list</button></div></div>
  <div class="vgrid" id="pjItems"></div>
 </div>
</section>

<section class="page" id="p-set">
 <div class="ph"><div><h1>Settings</h1><p>Keys and connections are kept only on this computer.</p></div></div>
 <div class="setgrid">
 <div>
  <div class="card">
   <h2>Claude (AI)</h2>
   <div class="muted">Writes titles, captions and hashtags, watches the candidate moments to pick the best, and translates captions.</div>
   <label>Claude API key</label>
   <div class="key"><input type="password" id="akey" placeholder="paste key, then Save"><button class="acc" onclick="saveKey('anthropic','akey')">Save</button><span id="akeys"></span></div>
   <div class="muted" style="margin-top:6px">Without a key the app still works and writes simple titles itself.</div>
  </div>
  <div class="card">
   <h2>Postiz (scheduler)</h2>
   <div class="muted">Send approved videos to your own Postiz as drafts or scheduled posts.</div>
   <label>Postiz address <span class="muted">(blank = Postiz cloud)</span></label>
   <input type="text" id="pzurl" placeholder="https://postiz.example.com">
   <label>API key <span class="muted">(Postiz: Settings &gt; Developers &gt; Public API)</span></label>
   <div class="key"><input type="password" id="pzkey" placeholder="paste key"><span id="pzs"></span></div>
   <div class="row" style="margin-top:10px;flex-wrap:wrap"><button class="acc" style="flex:0 0 auto" onclick="savePostiz()">Save &amp; connect</button><button style="flex:0 0 auto" onclick="testPostiz()">Test again</button><button style="flex:0 0 auto" id="pzOpen" onclick="openPostiz()">Open Postiz</button><button class="ghost" style="flex:0 0 auto" onclick="clearPostiz()">Disconnect</button></div>
   <div id="pzres" style="margin-top:12px"></div>
  </div>
 </div>
 <div>
  <div class="card">
   <h2>AI voice (Kokoro)</h2>
   <div class="check"><span class="dot" id="voDot"></span><div class="tx"><b id="voTitle">Voice model</b><span id="voSub"></span></div><button class="sm" id="voBtn" onclick="voiceButton(this)"></button></div>
   <div class="muted" style="margin-top:6px">Kokoro TTS (Apache-2.0) runs on this computer: no account, no cost. 12 voices, English (US, UK), Spanish and French.</div>
  </div>
  <div class="card">
   <h2>AI models</h2>
   <div class="muted">Download them now, so your first video starts right away. They stay on this computer.</div>
   <div id="asrList"></div>
   <div class="row" style="margin-top:10px;flex-wrap:wrap"><button class="acc" style="flex:0 0 auto" id="mdNeed" onclick="getModels('needed')">Download what I need</button><button style="flex:0 0 auto" id="mdAll" onclick="getModels('all')">Download everything</button></div>
   <div class="muted" style="margin-top:6px">Anything you skip downloads by itself the first time it's needed. Twi uses the Ghana NLP Whisper model; Ga, Ewe, Fante, Dangme and Nzema use Khaya AI's model.</div>
  </div>
  <div class="card">
   <h2>About</h2>
   <div class="check"><span class="dot ok"></span><div class="tx"><b id="aboutVer"></b><span id="updTxt">Updates come from GitHub.</span></div><button class="sm" onclick="checkUpdate(this)">Check for updates</button><button class="sm acc" id="updBtn" style="display:none" onclick="doUpdate()">Update now</button></div>
   <div id="updBox" style="display:none;margin-top:10px"><div class="status" id="updStep"></div><div class="bar"><div id="updBar"></div></div></div>
   <div class="muted" style="margin-top:8px"><a href="#" style="color:var(--acc2)" onclick="pywebview.api.open_url('https://github.com/adamu3k/ai-social-video-editor');return false">github.com/adamu3k/ai-social-video-editor</a></div>
  </div>
 </div>
 </div>
</section>
</div>
<div class="modal" id="mTrim"><div class="mbox">
 <h3>Trim video</h3>
 <video id="tmV" controls preload="metadata"></video>
 <div class="range2" id="tmR"><div class="rail"></div><div class="sel" id="tmSel"></div><div class="pl" id="tmPl"></div><div class="hd" data-k="a" id="tmA"></div><div class="hd" data-k="b" id="tmB"></div></div>
 <div class="row" style="align-items:center;margin-top:6px">
  <div class="muted" id="tmTxt"></div>
  <div style="flex:0 0 auto;display:flex;gap:8px"><button class="sm" onclick="tmSet('a')">Start here</button><button class="sm" onclick="tmSet('b')">End here</button></div>
 </div>
 <div class="row" style="margin-top:16px;justify-content:flex-end"><div style="flex:0 0 auto;display:flex;gap:8px"><button onclick="closeModal('mTrim')">Cancel</button><button class="acc" id="tmSave" onclick="saveTrim()">Save trim</button></div></div>
 <div class="muted" style="margin-top:8px">The original is kept, so you can restore it later. Every platform that uses this video gets the trimmed one.</div>
</div></div>
<div class="modal" id="mVoice"><div class="mbox">
 <h3>Add an AI voiceover</h3>
 <label>What the voice says</label><textarea id="avText"></textarea>
 <div class="row"><div><label>Voice</label><select id="avVoice"></select></div><div><label>Volume: <span id="avVl">100</span>%</label><input type="range" id="avVol" min="40" max="160" value="100" style="width:100%" oninput="$('avVl').textContent=this.value"></div></div>
 <div class="row" style="margin-top:16px;justify-content:flex-end"><div style="flex:0 0 auto;display:flex;gap:8px"><button onclick="previewVoice(this,'avText','avVoice')">&#9654; Listen</button><button onclick="closeModal('mVoice')">Cancel</button><button class="acc" id="avSave" onclick="saveVoice()">Add to video</button></div></div>
 <div class="muted" style="margin-top:8px">The voice starts at the beginning of the video; the video's own sound is lowered while it speaks. The original is kept.</div>
</div></div>
<div class="toast" id="toast"></div>
<script>
const FULL={youtube:'YouTube',facebook:'Facebook',linkedin:'LinkedIn',x:'X / Twitter'};
const SHORT={tiktok:'TikTok',reels:'Instagram Reels',shorts:'YouTube Shorts',snapchat:'Snapchat',pinterest:'Pinterest'};
let video='', music='', musicCredit='', logo='', endFile='', lastFolder='', timer=null, CH=null;
const STYLE_CSS={bold:['Anton','#fff','#ffff00',true],one_word:['Anton','#fff','#ffe500',true],boxed:['Poppins','#111','#6d5bd0',false,'#fff'],
 karaoke:['Poppins','#fff','#d4af37',false],gospel:['Poppins','#f2f2f2','#d4af37',false],gamer:['Bebas Neue','#fff','#39ff14',true],minimal:['Poppins','#fff','#fff',false]};
function capPreview(){ const k=$('cstyle').value, c=STYLE_CSS[k]||STYLE_CSS.bold; const w=['praise','the','lord'];
  const t=w.map((x,i)=>`<span style="color:${i==1?c[2]:c[1]};${k==='gamer'&&i==1?'text-shadow:0 0 10px '+c[2]:''}">${c[3]?x.toUpperCase():x}</span>`).join(' ');
  $('capPrev').innerHTML=`<span style="font-family:'${c[0]}',Impact,sans-serif;font-weight:800;${c[4]?'background:'+c[4]+';padding:4px 12px;border-radius:6px;':'text-shadow:0 0 4px #000,0 2px 3px #000;'}">${k==='one_word'?t.split(' ')[0]:t}</span>`; }
const HINTS={auto:'The app listens and watches to work out what kind of video it is.',
 talk:'Best for speaking videos. Silences get cut; shorts can cover the whole video or the best lines.',
 gameplay:'Finds kills, big plays, fights, fails and your reactions. Silence cutting is turned off so the game sound stays whole. Tip: pick "Only the best moments".',
 church:'Finds praise & worship songs, the strongest sermon lines, testimonies and the congregation responding - in Twi, Ga, Ewe or English. Silence cutting is off so songs stay whole. Long services are fine (it reads them in small pieces).',
 music:'Finds the best sung or played parts: the chorus, high notes, the crowd joining in.',
 funny:'Finds the biggest laughs and the setup before them.'};
function contentChanged(user){ const c=$('content').value; $('contentHint').textContent=HINTS[c];
  const want=(CH&&CH.content_kinds[c==='auto'?'talk':c])||[];
  if(c!=='auto') document.querySelectorAll('#kinds input').forEach(i=>i.checked=want.includes(i.value));
  if(user&&['gameplay','church','music'].includes(c)){ $('cut').checked=false; $('shorts').value='highlights'; shortsMode(); }
  if(user&&c==='church'&&$('cstyle').value==='bold'){ $('cstyle').value='gospel'; capPreview(); }
  if(user&&c==='gameplay'&&$('cstyle').value==='bold'){ $('cstyle').value='gamer'; capPreview(); } }
function setLogo(p){ logo=p; const el=$('logo'); el.textContent=p?p.split(/[\\/]/).pop():'No logo'; el.classList.toggle('has',!!p); }
async function pickLogo(){ const p=await pywebview.api.pick_image(); if(p) setLogo(p); }
async function pickEnd(){ const p=await pywebview.api.pick_end_file(); if(p){ endFile=p; $('endf').textContent=p.split(/[\\/]/).pop(); $('endf').classList.add('has'); } }
function endMode(){ const m=$('endm').value; $('endCard').style.display=m==='card'?'':'none'; $('endFile').style.display=m==='file'?'':'none'; }
async function suggestMusic(){ $('mlist').innerHTML='<div class="muted" style="margin-top:6px">Searching free music sites (ccMixter, Openverse)...</div>';
  const r=await pywebview.api.suggest_music($('content').value==='auto'?'talk':$('content').value, $('mwords').value);
  if(!r.ok){ $('mlist').innerHTML='<div class="err" style="margin-top:6px">'+r.error+'</div>'; return; }
  if(!r.tracks.length){ $('mlist').innerHTML='<div class="muted">Nothing found - try other mood words.</div>'; return; }
  window._tracks=r.tracks; $('mlist').innerHTML=r.tracks.map((t,i)=>`<div class="trk"><span class="t" title="${t.title} - ${t.creator}"><b>${t.title}</b> - ${t.creator}</span><span class="lic">${Math.floor(t.secs/60)}:${String(t.secs%60).padStart(2,'0')} &middot; ${t.license}</span><audio controls preload="none" src="${t.url}"></audio><button class="tbtn" onclick="useTrack(${i},this)">Use</button></div>`).join('')
   +'<div class="muted" style="margin-top:6px">Creative Commons music that allows use in videos. The credit line is added to your captions automatically (the licence requires it).</div>'; }
async function useTrack(i,btn){ btn.disabled=true; btn.textContent='Downloading...'; const r=await pywebview.api.use_music(window._tracks[i]);
  btn.disabled=false; btn.textContent='Use'; if(!r.ok){ alert(r.error); return; } music=r.path; musicCredit=r.credit; showMusic(); $('mcredit').textContent='Credit added to captions: '+r.credit; }
function showMusic(){ const el=document.getElementById('music'); if(music){ el.textContent=music.split(/[\\/]/).pop(); el.title=music; el.classList.add('has'); } else { el.textContent='No music'; el.title=''; el.classList.remove('has'); } }
async function pickMusic(){ const p=await pywebview.api.pick_audio(); if(p){ music=p; showMusic(); } }
function clearMusic(){ music=''; musicCredit=''; $('mcredit').textContent=''; showMusic(); }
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
    music, music_volume:$('mvol').value, duck:$('duck').checked, music_credit:musicCredit,
    content:$('content').value, caption_style:$('cstyle').value, captions_in:$('capEn').checked?'English':'',
    moments:[...document.querySelectorAll('#kinds input:checked')].map(c=>c.value).join(','),
    logo, logo_pos:$('lpos').value, logo_size:$('lsz').value, end_mode:$('endm').value, end_secs:$('ends').value,
    end_text:$('endt').value, end_handle:$('endh').value, end_file:endFile,
    voiceover:$('vomode').value, voice:$('voice').value, vo_script:$('voscript').value, vo_volume:$('vovol').value,
    trim_start:$('tstart').value, trim_end:$('tend').value, cuts:$('cuts').value});
  if(!r.ok){ alert(r.error); return; }
  $('go').disabled=true; $('review').disabled=true; $('openProj').disabled=true; $('openf').disabled=true;
  $('status').className='status'; $('status').textContent='Working... (the first run downloads the speech model, ~0.5 GB)';
  $('bar').style.width='3%'; clearInterval(timer); timer=setInterval(poll,700);
}
function progress(log){
  let total=0,m;
  if(m=log.match(/Rendering FULL video \((\d+) file/)) total+=+m[1];
  if(m=log.match(/SHORT clips -> (\d+) file/)) total+=+m[1];
  const done=(log.match(/\[ok\]/g)||[]).length;
  const stages=['Trimming','Cutting silences','Transcribing','Finding the best','Choosing highlight','Tracking','Recording the AI voice'];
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
      lastFolder=s.folder; $('review').disabled=false; $('openProj').disabled=false; toast('Done! Your project is ready.'); $('openf').disabled=false; refresh(); }
  }
}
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
  if(o.music_credit) { musicCredit=o.music_credit; $('mcredit').textContent='Credit added to captions: '+musicCredit; }
  if(o.content) $('content').value=o.content; contentChanged(false);
  if(o.moments!=null) document.querySelectorAll('#kinds input').forEach(i=>i.checked=o.moments.split(',').includes(i.value));
  if(o.caption_style) $('cstyle').value=o.caption_style; capPreview(); if(o.captions_in) $('capEn').checked=true;
  if(o.logo) setLogo(o.logo); if(o.logo_pos) $('lpos').value=o.logo_pos; if(o.logo_size){ $('lsz').value=o.logo_size; $('lszl').textContent=o.logo_size; }
  if(o.end_mode) $('endm').value=o.end_mode; if(o.end_secs) $('ends').value=o.end_secs; $('endt').value=o.end_text||''; $('endh').value=o.end_handle||'';
  if(o.end_file){ endFile=o.end_file; $('endf').textContent=endFile.split(/[\\/]/).pop(); $('endf').classList.add('has'); } endMode();
}
window.addEventListener('pywebviewready', async ()=>{ CH=await pywebview.api.choices();
  $('lang').innerHTML=Object.entries(CH.languages).map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
  $('cstyle').innerHTML=Object.entries(CH.styles).map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
  $('kinds').innerHTML=Object.entries(CH.kinds).map(([k,v])=>`<label><input type="checkbox" value="${k}" checked> ${v}</label>`).join('');
  contentChanged(false); endMode(); capPreview(); refresh(); shortsMode();
  restore((await pywebview.api.get_settings()).last_options); const s=await pywebview.api.poll();
  if(s.running||s.done){ timer=setInterval(poll,700); poll(); } });

// ---------------------------------------------------------------- navigation
function go(p){ document.querySelectorAll('.page').forEach(x=>x.classList.toggle('on',x.id==='p-'+p));
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.p===p));
  $('main').scrollTop=0;
  if(p==='dash') loadDash(); if(p==='proj'){ showList(); loadProjects(); } if(p==='set') loadSettings(); }
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>go(b.dataset.p));
function toast(t){ const e=$('toast'); e.textContent=t; e.classList.add('on'); clearTimeout(e._t); e._t=setTimeout(()=>e.classList.remove('on'),2600); }
function esc(s){ return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function ago(t){ const s=Date.now()/1000-t; if(s<90) return 'just now'; if(s<3600) return Math.round(s/60)+' min ago';
  if(s<86400) return Math.round(s/3600)+' h ago'; if(s<86400*30) return Math.round(s/86400)+' days ago'; return new Date(t*1000).toLocaleDateString(); }
const CONTENT_LBL={gameplay:'Gameplay',church:'Church',music:'Music',talk:'Talk',funny:'Comedy',auto:''};
function closeModal(id){ $(id).classList.remove('on'); const v=$(id).querySelector('video'); if(v){ v.pause(); } }

// ---------------------------------------------------------------- dashboard
let PROJ=[];
async function loadDash(){
  const h=new Date().getHours(); $('greet').textContent=(h<12?'Good morning':h<17?'Good afternoon':'Good evening')+' \u{1F44B}';
  PROJ=await pywebview.api.projects();
  $('stP').textContent=PROJ.length; $('stC').textContent=PROJ.reduce((a,p)=>a+p.shorts,0);
  $('stA').textContent=PROJ.reduce((a,p)=>a+p.approved,0); $('stS').textContent=PROJ.reduce((a,p)=>a+p.posted,0);
  $('dashRecent').innerHTML=PROJ.length?PROJ.slice(0,6).map(projCard).join(''):
    '<div class="empty" style="grid-column:1/-1"><b>No projects yet</b>Start one in the Workspace &ndash; it shows up here.</div>';
  const s=await pywebview.api.setup_status(); const pz=s.postiz;
  const rows=[
   [s.claude?'ok':'warn','Claude AI', s.claude?'Connected: AI titles, captions and best-moment picking':'Not set: simple built-in titles are used','set'],
   [pz?(pz.ok?'ok':'bad'):'', 'Postiz', pz?(pz.ok?`Connected &middot; ${pz.channels.filter(c=>!c.disabled).length} channel(s)`:'Connection problem &ndash; open Settings'):'Not connected (optional)','set'],
   [s.voice?'ok':'', 'AI voice (Kokoro)', s.voice?'Ready':'Not downloaded yet (120 MB)','set'],
   [s.whisper.length?'ok':'', 'Speech recognition', s.whisper.length?'Ready: '+s.whisper.join(', '):'Not downloaded yet (~0.5 GB)','set'],
   [s.ghana?'ok':'', 'Ga / Ewe / Fante model', s.ghana?'Ready':'Downloads when you pick one of those languages','set']];
  $('setupList').innerHTML=rows.map(r=>`<div class="check"><span class="dot ${r[0]}"></span><div class="tx"><b>${r[1]}</b><span>${r[2]}</span></div>${r[0]==='ok'?'':`<button class="sm" onclick="go('${r[3]}')">Set up</button>`}</div>`).join('');
}
function projCard(p){ const tags=[p.content&&CONTENT_LBL[p.content]?`<span class="pill acc">${CONTENT_LBL[p.content]}</span>`:''].join('');
  const st=p.posted?`<span class="pill ok">${p.posted} posted</span>`:p.approved?`<span class="pill warn">${p.approved} approved</span>`:'<span class="pill">Not reviewed</span>';
  return `<div class="pcard" onclick='openProject(${JSON.stringify(p.folder)})'><div class="th" style="background-image:url('${p.thumb}')"><div class="tag">${tags}</div></div>
   <div class="bd"><b title="${esc(p.name)}">${esc(p.name)}</b><span>${p.shorts} short${p.shorts==1?'':'s'}${p.full?' + full video':''} &middot; ${ago(p.made)}</span><div style="margin-top:8px">${st}</div></div></div>`; }

// ---------------------------------------------------------------- projects
let curProj='', curItems=[];
async function loadProjects(){ PROJ=await pywebview.api.projects(); drawProjects(); }
function drawProjects(){ const q=($('projQ').value||'').toLowerCase(); const list=PROJ.filter(p=>!q||(p.name+' '+p.title).toLowerCase().includes(q));
  $('projGrid').innerHTML=list.length?list.map(projCard).join(''):'<div class="empty" style="grid-column:1/-1"><b>'+(PROJ.length?'Nothing matches':'No projects yet')+'</b>'+(PROJ.length?'Try another word.':'Make one in the Workspace, or add a folder you made before.')+'</div>'; }
function showList(){ $('projList').style.display=''; $('projOne').style.display='none'; }
async function addProject(){ const r=await pywebview.api.add_project(); if(r.error) alert(r.error); if(r.ok){ await loadProjects(); openProject(r.folder); } }
async function forgetProject(){ if(!confirm('Remove this project from the list? The files stay on your computer.')) return; await pywebview.api.forget_project(curProj); go('proj'); }
async function openProject(f){ if(!f) return; go('proj'); $('projList').style.display='none'; $('projOne').style.display='';
  $('pjItems').innerHTML='<div class="muted">Loading&hellip;</div>'; curProj=f;
  const r=await pywebview.api.project(f); if(!r.ok){ $('pjItems').innerHTML='<div class="err">'+esc(r.error)+'</div>'; return; }
  const s=r.summary; $('pjName').textContent=s.name;
  $('pjMeta').innerHTML=`${CONTENT_LBL[s.content]?CONTENT_LBL[s.content]+' &middot; ':''}${s.shorts} short${s.shorts==1?'':'s'}${s.full?' + full video':''} &middot; made ${ago(s.made)} &middot; ${s.approved} approved, ${s.posted} posted`;
  curItems=r.items; $('pjItems').innerHTML=r.items.map(itemCard).join('') || '<div class="empty"><b>No videos in this project</b></div>'; }
const STATUS={new:['','Not reviewed'],approved:['warn','Approved'],posted:['ok','Posted'],rejected:['bad','Rejected']};
const PLAT={tiktok:'TikTok',instagram:'Reels',youtube:'YouTube',snapchat:'Snapchat',pinterest:'Pinterest',facebook:'Facebook',linkedin:'LinkedIn',twitter:'X'};
function scoreColor(s){ return s>=85?'#22c58b':s>=70?'#f5a524':'#8b91a8'; }
function itemCard(it,i){ const v=it.videos[0]; if(!v) return ''; const st=STATUS[it.status]||STATUS.new;
  const shapes=it.videos.length>1?`<div class="shapes">${it.videos.map((x,j)=>`<button class="${j?'':'on'}" onclick="shape(${i},${j},this)">${x.shape.replace('x',':').replace('_',' ')}</button>`).join('')}</div>`:'';
  return `<div class="vcard" id="vc${i}"><div class="vw"><video id="vv${i}" src="${v.url}" poster="${v.thumb}" controls preload="none"></video>${it.score?`<span class="score" style="color:${scoreColor(it.score)}">${it.score}/100</span>`:''}</div>
   <div class="vb"><div class="meta"><b style="font-size:13px">${esc(it.kind)}</b><span class="pill ${st[0]}">${st[1]}</span><span class="pill" id="vs${i}">${v.secs}s</span>${shapes}</div>
    <div class="muted" id="vp${i}">${v.platforms.map(p=>PLAT[p]||p).join(', ')}${it.moment?' &middot; '+esc(it.moment):''}</div>
    <input type="text" id="vt${i}" value="${esc(it.title)}">
    <textarea id="vcap${i}" rows="2">${esc(it.caption)}</textarea>
    <input type="text" id="vh${i}" value="${esc(it.hashtags)}">
    <div class="acts"><button class="sm" onclick="saveText(${i})">Save text</button><button class="sm" onclick="openTrim(${i})">&#9986; Trim</button><button class="sm" onclick="openVoice(${i})">&#127908; Voiceover</button>
     <button class="sm" id="vr${i}" onclick="restoreClip(${i})" style="${v.has_original?'':'display:none'}">Restore original</button></div></div></div>`; }
function curVid(i){ const c=$('vc'+i); return curItems[i].videos[+(c.dataset.j||0)]; }
function shape(i,j,btn){ const c=$('vc'+i); c.dataset.j=j; const v=curItems[i].videos[j];
  btn.parentNode.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b===btn));
  $('vv'+i).src=v.url; $('vv'+i).poster=v.thumb; $('vs'+i).textContent=v.secs+'s'; $('vp'+i).textContent=v.platforms.map(p=>PLAT[p]||p).join(', ');
  $('vr'+i).style.display=v.has_original?'':'none'; }
async function saveText(i){ const it=curItems[i]; await pywebview.api.update_item(curProj,it.id,$('vt'+i).value,$('vcap'+i).value,$('vh'+i).value); toast('Saved'); }
async function restoreClip(i){ const v=curVid(i); const r=await pywebview.api.restore_clip(curProj,v.rel); if(!r.ok){ alert(r.error); return; }
  v.url=r.url; v.secs=r.secs; v.has_original=false; $('vv'+i).src=r.url; $('vs'+i).textContent=r.secs+'s'; $('vr'+i).style.display='none'; toast('Original restored'); }
// trim modal
let TM={i:0,a:0,b:0,d:0,drag:null};
function openTrim(i){ const v=curVid(i); TM={i,a:0,b:v.secs,d:v.secs,drag:null}; const m=$('tmV'); m.src=v.url; $('mTrim').classList.add('on'); tmDraw(); }
$('tmV').addEventListener('loadedmetadata',()=>{ TM.d=$('tmV').duration; if(!TM.b||TM.b>TM.d) TM.b=TM.d; tmDraw(); });
$('tmV').addEventListener('timeupdate',()=>{ const v=$('tmV'); if(TM.d) $('tmPl').style.left=100*v.currentTime/TM.d+'%'; if(!v.paused&&v.currentTime>=TM.b) v.pause(); });
function tmDraw(){ const d=TM.d||1; $('tmA').style.left=100*TM.a/d+'%'; $('tmB').style.left=100*TM.b/d+'%';
  $('tmSel').style.left=100*TM.a/d+'%'; $('tmSel').style.width=100*(TM.b-TM.a)/d+'%';
  $('tmTxt').textContent=`Keep ${fmt(TM.a)} to ${fmt(TM.b)}  (${(TM.b-TM.a).toFixed(1)} s of ${d.toFixed(1)} s)`; }
function tmSet(k){ const t=$('tmV').currentTime; if(k==='a') TM.a=Math.min(t,TM.b-1); else TM.b=Math.max(t,TM.a+1); tmDraw(); }
$('tmR').addEventListener('pointerdown',e=>{ const k=e.target.dataset.k; const r=$('tmR').getBoundingClientRect(); const t=Math.max(0,Math.min(TM.d,(e.clientX-r.left)/r.width*TM.d));
  if(k){ TM.drag=k; $('tmR').setPointerCapture(e.pointerId); } else { $('tmV').currentTime=t; } });
$('tmR').addEventListener('pointermove',e=>{ if(!TM.drag) return; const r=$('tmR').getBoundingClientRect(); const t=Math.round(Math.max(0,Math.min(TM.d,(e.clientX-r.left)/r.width*TM.d))*10)/10;
  if(TM.drag==='a') TM.a=Math.min(t,TM.b-1); else TM.b=Math.max(t,TM.a+1); $('tmV').currentTime=TM.drag==='a'?TM.a:TM.b; tmDraw(); });
$('tmR').addEventListener('pointerup',()=>TM.drag=null);
async function saveTrim(){ const v=curVid(TM.i); if(TM.a<0.05&&TM.b>=TM.d-0.05){ closeModal('mTrim'); return; }
  $('tmSave').disabled=true; $('tmSave').textContent='Trimming...';
  const r=await pywebview.api.trim_clip(curProj,v.rel,TM.a,TM.b); $('tmSave').disabled=false; $('tmSave').textContent='Save trim';
  if(!r.ok){ alert(r.error); return; } v.url=r.url; v.secs=r.secs; v.has_original=true; closeModal('mTrim');
  $('vv'+TM.i).src=r.url; $('vs'+TM.i).textContent=r.secs+'s'; $('vr'+TM.i).style.display=''; toast('Trimmed to '+r.secs+' s'); }
// voiceover modal
let AV=0;
function openVoice(i){ AV=i; $('avText').value=curItems[i].title||''; $('mVoice').classList.add('on'); }
async function saveVoice(){ const v=curVid(AV); const t=$('avText').value.trim(); if(!t){ alert('Write what the voice should say.'); return; }
  $('avSave').disabled=true; $('avSave').textContent='Recording...';
  const r=await pywebview.api.add_voice(curProj,v.rel,t,$('avVoice').value,$('avVol').value);
  $('avSave').disabled=false; $('avSave').textContent='Add to video'; if(!r.ok){ alert(r.error); return; }
  v.url=r.url; v.has_original=true; $('vv'+AV).src=r.url; $('vr'+AV).style.display=''; closeModal('mVoice'); toast('Voiceover added'); }
async function previewVoice(btn,textId,voiceId){ const old=btn.innerHTML; btn.disabled=true; btn.textContent='Making voice...';
  const text=textId?$(textId).value:($('vomode').value==='script'&&$('voscript').value.trim()?$('voscript').value.slice(0,160):($('title').value||'Watch this insane moment!'));
  const r=await pywebview.api.voice_sample(text,$(voiceId||'voice').value); btn.disabled=false; btn.innerHTML=old;
  if(!r.ok){ alert(r.error); return; } const a=$('voAudio'); a.src=r.url; a.play(); }
function voMode(){ $('voScriptBox').style.display=$('vomode').value==='script'?'':'none'; }

// ---------------------------------------------------------------- settings
async function loadSettings(){ refresh(); const s=await pywebview.api.setup_status();
  $('voDot').className='dot '+(s.voice?'ok':''); $('voTitle').textContent=s.voice?'Voice model ready':'Voice model not downloaded yet';
  $('voSub').textContent=s.voice?'Kokoro 82M (8-bit), 12 voices':'120 MB, downloads the first time a voiceover is made';
  $('voBtn').innerHTML=s.voice?'&#9654; Listen':'Download'; loadModels();
  $('aboutVer').textContent='AI Social Video Editor '+(s.version==='dev'?'(development copy)':'v'+s.version);
  showPostiz((await pywebview.api.get_settings()).postiz_status); }
async function voiceButton(btn){ if($('voDot').className.indexOf('ok')<0){ getModels(['voice']); return; }
  btn.disabled=true; btn.textContent='Making voice...'; const r=await pywebview.api.voice_sample('Your voice is ready.','am_michael'); btn.disabled=false; btn.innerHTML='&#9654; Listen';
  if(!r.ok) alert(r.error); else { const a=$('voAudio'); a.src=r.url; a.play(); } }
/* AI models: download buttons and progress */
let mdTimer=null, mdRun=false;
const mb=n=>n>=1000?(n/1000).toFixed(1)+' GB':n+' MB';
async function getModels(ids){ const r=await pywebview.api.download_models(ids); if(!r.ok){ alert(r.error); return; } loadModels(); }
async function loadModels(){ const s=await pywebview.api.models(), M=s.models, left=f=>M.filter(m=>f(m)&&(m.state==='missing'||m.state==='error'));
  $('asrList').innerHTML=M.map(m=>{ const sub={ready:'Ready',downloading:`Downloading ${m.pct}% of ${mb(m.mb)}`,queued:'Waiting for its turn',missing:mb(m.mb),error:'Failed: '+esc(m.error)}[m.state];
    const btn=m.state==='missing'||m.state==='error'?`<button class="sm" onclick="getModels(['${m.id}'])">${m.state==='error'?'Try again':'Download'}</button>`:'';
    return `<div class="check"><span class="dot ${{ready:'ok',downloading:'warn',queued:'warn',error:'bad'}[m.state]||''}"></span><div class="tx"><b>${esc(m.name)}</b><span>${esc(m.about)}<br>${sub}</span>${m.state==='downloading'?`<div class="bar" style="margin-top:6px"><div style="width:${m.pct}%"></div></div>`:''}</div>${btn}</div>`; }).join('');
  const need=left(m=>m.needed), all=left(()=>true), sum=l=>mb(l.reduce((a,m)=>a+m.mb,0));
  $('mdNeed').style.display=need.length?'':'none'; $('mdNeed').textContent=`Download what I need (${sum(need)})`;
  $('mdAll').style.display=all.length?'':'none'; $('mdAll').textContent=`Download everything (${sum(all)})`;
  const cur=M.find(m=>m.state==='downloading');
  $('dashMd').style.display=need.length||s.running?'block':'none'; $('dashMdBtn').style.display=s.running?'none':'';
  $('dashMdTxt').textContent=s.running?(cur?`Downloading ${cur.name}: ${cur.pct}%`:'Starting the download'):`Get the AI models (${sum(need)}) so your first video starts right away`;
  clearTimeout(mdTimer); if(s.running) mdTimer=setTimeout(loadModels,1000);
  else if(mdRun){ toast(M.some(m=>m.state==='error')?'Some models could not be downloaded':'Models are ready'); loadDash(); loadSettings(); }
  mdRun=s.running; }
async function checkUpdate(btn){ if(btn) btn.disabled=true; $('updTxt').textContent='Checking GitHub...'; const r=await pywebview.api.check_update(); if(btn) btn.disabled=false;
  if(!r.ok){ $('updTxt').textContent=r.error; return r; }
  $('updBtn').style.display=r.newer?'':'none';
  $('updTxt').innerHTML=r.newer?`New: <b>${esc(r.latest)}</b> (you have ${esc(r.current)}). Click Update now.`:`You have the latest version${r.kind==='git'?' of the code':''}.`;
  if(r.error) $('updTxt').innerHTML+=' <span class="err">'+esc(r.error)+'</span>';
  return r; }
async function doUpdate(){ if(!confirm('Download and install the new version now? The app restarts when it is done.')) return;
  const r=await pywebview.api.apply_update(); $('updBox').style.display='block'; $('updBtn').disabled=true;
  const t=setInterval(async()=>{ let s; try{ s=await pywebview.api.update_status(); }catch(e){ $('updStep').textContent='Restarting...'; return; }
    $('updStep').textContent=s.error?('Update failed: '+s.error):s.step; $('updStep').className='status '+(s.error?'err':s.done?'ok':'');
    $('updBar').style.width=(s.pct||2)+'%';
    if(s.done){ clearInterval(t); $('updBtn').disabled=false; if(s.restart&&window.AISVE_WEB) setTimeout(waitBack,3000); } },1000); }
async function waitBack(){ $('updStep').textContent='Restarting the server...'; for(let i=0;i<120;i++){ await new Promise(r=>setTimeout(r,2000));
  try{ const r=await fetch('/api/v1/health'); if(r.ok){ location.reload(); return; } }catch(e){} } }
function showPostiz(st){ const el=$('pzres'); if(!st){ el.innerHTML='<div class="muted">Not connected.</div>'; return; }
  if(!st.ok){ el.innerHTML=`<div class="check" style="border:0"><span class="dot bad"></span><div class="tx"><b>Not connected</b><span>${esc(st.error)}</span></div></div>`; return; }
  const ch=st.channels||[];
  el.innerHTML=`<div class="check" style="border:0;padding-bottom:4px"><span class="dot ok"></span><div class="tx"><b>Connected</b><span>${esc(st.api)} &middot; checked ${ago(st.at)}</span></div></div>`+
   (ch.length?ch.map(c=>`<span class="chan" title="${esc(c.identifier)}">${c.picture?`<img src="${esc(c.picture)}" onerror="this.replaceWith(document.createElement('i'))">`:'<i></i>'}${esc(c.name)}${c.disabled?' (off)':''}${c.supported?'':' &middot; text only'}</span>`).join(''):'<div class="muted">No channels yet: connect TikTok, YouTube, Instagram&hellip; inside Postiz.</div>'); }
async function savePostiz(){ $('pzres').innerHTML='<div class="muted">Connecting...</div>'; const st=await pywebview.api.set_postiz($('pzurl').value,$('pzkey').value);
  $('pzkey').value=''; refresh(); showPostiz(st.error&&!st.api?{ok:false,error:st.error}:st); if(st.ok) toast('Postiz connected'); }
async function testPostiz(){ $('pzres').innerHTML='<div class="muted">Checking...</div>'; showPostiz(await pywebview.api.test_postiz()); }
async function clearPostiz(){ await pywebview.api.clear_postiz(); refresh(); showPostiz(null); }
async function openPostiz(){ const s=(await pywebview.api.get_settings()).postiz_status; pywebview.api.open_url((s&&s.ui)||'https://platform.postiz.com'); }

// replaces the old version: the recent list lives in Projects now
async function refresh(){ const s=await pywebview.api.get_settings();
  $('akeys').textContent=s.anthropic_key?'saved':'not set';
  $('pzs').textContent=s.postiz_key?'key saved':'not set'; if(document.activeElement!==$('pzurl')) $('pzurl').value=s.postiz_url||''; }

// the job in the sidebar and on the dashboard
setInterval(async()=>{ if(!window.pywebview||!pywebview.api) return; const s=await pywebview.api.poll(); const run=s.running;
  $('sideJob').style.display=run?'block':'none'; $('dashJob').style.display=run?'block':'none';
  if(run){ const p=progress(s.log); $('sideBar').style.width=$('dashJobBar').style.width=Math.max(3,p.pct)+'%'; $('sideTxt').textContent=$('dashJobTxt').textContent=p.text; } },1500);

window.addEventListener('pywebviewready', async ()=>{
  while(!CH) await new Promise(r=>setTimeout(r,50));
  const V=CH.voice; $('vomode').innerHTML=Object.entries(V.modes).map(([k,v])=>`<option value="${k}">${v}</option>`).join('');
  const vo=Object.entries(V.voices).map(([k,v])=>`<option value="${k}">${v}</option>`).join(''); $('voice').innerHTML=vo; $('avVoice').innerHTML=vo; $('voice').value=V.default;
  const o=(await pywebview.api.get_settings()).last_options||{};
  if(o.voiceover) $('vomode').value=o.voiceover; if(o.voice){ $('voice').value=o.voice; $('avVoice').value=o.voice; }
  if(o.vo_volume){ $('vovol').value=o.vo_volume; $('vovl').textContent=o.vo_volume; } voMode();
  $('verTxt').textContent=CH.version==='dev'?'development':'v'+CH.version; $('sideVer').textContent='';
  loadDash(); loadModels();
  setTimeout(async()=>{ try{ const r=await pywebview.api.check_update(); if(r.ok&&r.newer){ $('dashUpd').style.display='block';
    $('dashUpdTxt').textContent='Version '+r.latest+' is out'; } }catch(e){} },4000); });
</script></body></html>"""
