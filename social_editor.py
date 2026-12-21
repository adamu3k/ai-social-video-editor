"""
AI Social Video Editor
======================
Drop in one video. Get back:

  FULL/    the whole video, cleaned up, for YouTube, Facebook, LinkedIn, X
  SHORTS/  the best 15-60s highlight clips, vertical, for TikTok, Reels,
           YouTube Shorts, Snapchat, Pinterest
  posts.md a title, on-screen hook, post caption and hashtags for every file

Every video gets:
  * dead air / silences cut out (jump-cut style)
  * AI speech-to-text (Whisper) with animated word-by-word captions burned in
  * a title banner on screen for the first few seconds
  * face tracking to keep the speaker in frame when reshaping
    (blurred-background fit when there is no face, e.g. screen recordings)
  * loudness normalised to -14 LUFS and encoded to each platform's spec

Titles, captions, hashtags and the choice of highlight clips are written by
Claude when an Anthropic credential is available (ANTHROPIC_API_KEY or
`ant auth login`). Without one, a built-in fallback picks the clips and writes
simple titles/hashtags from the transcript.

Usage:
  python social_editor.py my_video.mp4
  python social_editor.py my_video.mp4 --clips 5
  python social_editor.py my_video.mp4 --only shorts
  python social_editor.py my_video.mp4 --platforms tiktok youtube
  python social_editor.py --list
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import sys
import tempfile
from collections import Counter
from pathlib import Path

import job_progress
import languages
import moments
import styles

# ---------------------------------------------------------------- platforms --

PLATFORMS = {
    # name:        (kind,    width, height, max_seconds, label)
    "tiktok":      ("short", 1080, 1920, 600,  "TikTok (9:16)"),
    "reels":       ("short", 1080, 1920, 180,  "Instagram Reels (9:16)"),
    "shorts":      ("short", 1080, 1920, 180,  "YouTube Shorts (9:16)"),
    "snapchat":    ("short", 1080, 1920, 60,   "Snapchat Spotlight (9:16)"),
    "pinterest":   ("short", 1000, 1500, 60,   "Pinterest (2:3)"),
    "youtube":     ("full",  1920, 1080, None, "YouTube (16:9)"),
    "facebook":    ("full",  1080, 1350, None, "Facebook Feed (4:5)"),
    "linkedin":    ("full",  1080, 1080, 900,  "LinkedIn (1:1)"),
    "x":           ("full",  1280, 720,  140,  "X / Twitter (16:9)"),
}

STOPWORDS = set("""a an the and or but if then so to of in on at for with by from
is are was were be been being it its this that these those i you he she we they
me him her us them my your his our their what which who whom how why when where
not no yes do does did done have has had just very really can could will would
should shall may might must also about into over than too there here all any
some more most such only own same as up out down off again once get got gonna
like um uh okay ok yeah well know think going want one thing things lot way
""".split())

# --------------------------------------------------------------- utilities --

def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise RuntimeError(why_failed(cmd, r.returncode, r.stderr))
    return r


def why_failed(cmd, code, err):
    if "No space left on device" in err:
        return ("The disk is full. Free some space, then make the video again: "
                "the parts already finished are kept.")
    return f"Command failed: {cmd[0]} (exit {code})"


def run_ffmpeg(cmd, secs, cwd=None):
    """Run ffmpeg and report how far it is; `secs` is the length of the result."""
    cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    with tempfile.TemporaryFile() as err:       # a file: a full pipe would block ffmpeg
        p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=err, text=True, encoding="utf-8", errors="replace")
        for line in p.stdout:
            m = re.match(r"out_time_us=(\d+)", line)
            if m and secs > 0:
                job_progress.tick(int(m.group(1)) / 1e6 / secs)
        code = p.wait()
        err.seek(0)
        text = err.read().decode("utf-8", "replace")
        if code:
            print(text[-3000:])
            raise RuntimeError(why_failed(cmd, code, text))
    return text


def probe(path):
    r = run(["ffprobe", "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(path)])
    info = json.loads(r.stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    has_audio = any(s["codec_type"] == "audio" for s in info["streams"])
    w, h = int(v["width"]), int(v["height"])
    for sd in v.get("side_data_list", []):
        if "rotation" in sd and abs(int(float(sd["rotation"]))) in (90, 270):
            w, h = h, w
    dur = float(info["format"]["duration"])
    rate = float(v.get("bit_rate") or 0) or Path(path).stat().st_size * 8 / max(dur, 0.1)
    if v.get("codec_name") not in ("h264", "mpeg4", "mpeg2video", "mjpeg"):
        rate *= 2                    # HEVC, VP9, AV1: the same quality needs more in H.264
    return {"w": w, "h": h, "dur": dur, "audio": has_audio, "rate": rate}


def rate_cap(src_rate, headroom, least):
    """Highest bitrate worth using: far above the original only fills the disk."""
    return int(max(least, src_rate * headroom))


def cap_args(cap):
    return ["-maxrate", str(cap), "-bufsize", str(cap * 2)]


def cut_cap(rate):
    return rate_cap(rate, 1.6, 8e6)


def out_cap(rate):
    return rate_cap(rate, 1.25, 6e6)


def file_key(path):
    st = Path(path).stat()
    return [str(Path(path).resolve()), st.st_size, int(st.st_mtime)]


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def check_space(folder, need):
    """Stop at the start, not hours later, when the videos can't fit on the disk."""
    free = shutil.disk_usage(folder).free
    if free < need * 0.7:            # the estimate is on the high side
        sys.exit(f"Not enough disk space: this video needs about {need / 1e9:.0f} GB and "
                 f"{free / 1e9:.0f} GB is free. Free some space, or choose fewer platforms "
                 f"(YouTube and Facebook each make a full-length video).")
    if free < need:
        print(f"    disk space is tight: about {need / 1e9:.0f} GB needed, {free / 1e9:.0f} GB free")


def step(msg):
    print(f"\n==> {msg}", flush=True)


def safe_name(s, n=40):
    s = re.sub(r"[^\w\- ]+", "", s).strip().replace(" ", "_")
    return (s[:n] or "clip").strip("_")

# ------------------------------------------------------ 0. trim / cut parts --

def parse_time(t):
    """'90', '1:30', '1:02:03', '1:30.5' -> seconds."""
    t = str(t).strip()
    if not t:
        raise ValueError("empty time")
    secs = 0.0
    for part in t.split(":"):
        secs = secs * 60 + float(part)
    if secs < 0:
        raise ValueError(f"negative time: {t}")
    return secs


def parse_cuts(text):
    """'1:20-1:45, 3:00-3:10' -> [(80, 105), (180, 190)]"""
    out = []
    for chunk in re.split(r"[,;\n]+", text or ""):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = re.fullmatch(r"\s*([\d:.]+)\s*(?:-|to|–)\s*([\d:.]+)\s*", chunk)
        if not m:
            raise ValueError(f"can't read the part to cut: '{chunk}' (use e.g. 1:20-1:45)")
        a, b = parse_time(m.group(1)), parse_time(m.group(2))
        if b <= a:
            raise ValueError(f"part to cut ends before it starts: '{chunk}'")
        out.append((a, b))
    return out


def keep_ranges(dur, start=0.0, end=None, cuts=()):
    """The parts of the video to keep: [start, end] minus every cut."""
    end = dur if end is None else min(end, dur)
    if end - start < 1.0:
        raise ValueError("the trimmed video would be shorter than 1 second")
    keep = [[max(0.0, start), end]]
    for a, b in sorted(cuts):
        nxt = []
        for x, y in keep:
            if b <= x or a >= y:
                nxt.append([x, y])
                continue
            if a > x:
                nxt.append([x, a])
            if b < y:
                nxt.append([b, y])
        keep = nxt
    keep = [[x, y] for x, y in keep if y - x >= 0.2]
    if not keep:
        raise ValueError("the cuts remove the whole video")
    return keep


def intersect(segs, keep):
    out = []
    for a, b in segs:
        for x, y in keep:
            lo, hi = max(a, x), min(b, y)
            if hi - lo >= 0.25:
                out.append([lo, hi])
    return out

# --------------------------------------------------------- 1. silence cut --

def find_speech_segments(src, dur, noise_db, min_silence, pad):
    log = run_ffmpeg(["ffmpeg", "-hide_banner", "-i", str(src), "-vn", "-af",
                      f"silencedetect=n={noise_db}dB:d={min_silence}", "-f", "null", "-"], dur)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    if len(ends) < len(starts):
        ends.append(dur)
    keep, cursor = [], 0.0
    for s, e in zip(starts, ends):
        if s > cursor:
            keep.append([cursor, s])
        cursor = e
    if cursor < dur:
        keep.append([cursor, dur])
    padded = []
    for a, b in keep:
        a, b = max(0.0, a - pad), min(dur, b + pad)
        if b - a < 0.25:
            continue
        if padded and a <= padded[-1][1] + 0.05:
            padded[-1][1] = b
        else:
            padded.append([a, b])
    return padded or [[0.0, dur]]


CUT_FPS = 30


def any_of(terms):
    """Join ffmpeg expressions with +, grouped in halves. A plain a+b+c+... nests
    one level deeper per term, and ffmpeg refuses expressions nested too deep
    ("Cannot allocate memory"), so a long video with many cuts would fail."""
    if len(terms) == 1:
        return terms[0]
    mid = len(terms) // 2
    return f"({any_of(terms[:mid])}+{any_of(terms[mid:])})"


def cut_silences(src, dst, segments, has_audio, cap=None):
    """Keep only `segments`. Video is first made constant 30 fps and audio is
    split into 1/30 s blocks, and every cut is snapped to that same 1/30 s grid,
    so exactly as much sound as picture is kept at every cut: no A/V drift, even
    on variable-frame-rate phone videos. The filter goes in a file, because a
    long video can have hundreds of cuts - too long for one Windows command."""
    f = CUT_FPS
    snapped = []
    for a, b in segments:
        a, b = round(a * f) / f, round(b * f) / f
        if snapped and a <= snapped[-1][1]:
            snapped[-1][1] = max(snapped[-1][1], b)
        elif b > a:
            snapped.append([a, b])
    # keep a frame/block when a <= t < b; the limits sit half a frame early so
    # a frame time never lands right on a limit (no rounding off-by-one)
    h = 0.5 / f
    expr = any_of([f"gte(t,{a - h:.5f})*lt(t,{b - h:.5f})" for a, b in snapped])
    graph = f"[0:v]fps={f},select='{expr}',setpts=N/{f}/TB[v]"
    if has_audio:
        graph += (f";[0:a]aresample=48000,asetnsamples=n={48000 // f}:p=1,"
                  f"aselect='{expr}',asetpts=N/SR/TB[a]")
    script = Path(dst).with_suffix(".filter.txt")
    script.write_text(graph, encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-hide_banner", "-i", str(src),
           "-/filter_complex", str(script), "-map", "[v]"]
    if has_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "256k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            *(cap_args(cap) if cap else []), str(dst)]
    run_ffmpeg(cmd, sum(b - a for a, b in snapped))

# ------------------------------------------------------- 2. transcription --

def transcribe(src, model_size, language, custom_model=None):
    """Speech -> words with times. `language` is a code from languages.py
    (en, en-gh, tw, gaa, ee, ...) or any Whisper language code."""
    import numpy as np
    lang = languages.resolve(language)
    if lang["engine"] == "khaya":
        import ghana_asr
        print(f"    {lang['label']}: Khaya AI Southern Ghana speech model "
              f"(first time: downloads ~0.6 GB)")
        words = ghana_asr.transcribe(src, lang["lang"], log=print)
        print(f"    language: {lang['label']}, words: {len(words)}")
        return words, lang["code"]
    from faster_whisper import WhisperModel
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    model_id = custom_model or model_size
    if lang["engine"] == "akan" and not custom_model:
        model_id = languages.AKAN_MODEL
        print("    Twi / Akan: Ghana NLP Whisper model (first time: downloads ~1.6 GB)")

    def go(device, ctype):
        model = WhisperModel(model_id, device=device, compute_type=ctype)
        segs, info = model.transcribe(audio, word_timestamps=True, language=lang["lang"],
                                      initial_prompt=lang["prompt"], vad_filter=True)
        out = []
        for s in segs:                       # they come one by one, as they are heard
            out.append(s)
            job_progress.tick(s.end / max(info.duration, 0.1))
        return out, info
    try:
        segs, info = go("cuda", "float16")
    except Exception:
        segs, info = go("cpu", "int8")
    words = [{"start": w.start, "end": w.end, "text": w.word.strip()}
             for s in segs for w in (s.words or []) if w.word.strip()]
    shown = lang["label"] if lang["code"] != "auto" else info.language
    print(f"    language: {shown}, words: {len(words)}")
    return words, (lang["code"] if lang["code"] != "auto" else
                   info.language + ("?" if info.language_probability < 0.5 else ""))


def translate_words(words, target="English", model=None):
    """Captions in another language: Claude translates each phrase; the
    translated words share out the phrase's time so the highlight still moves."""
    try:
        import anthropic
    except ImportError:
        return None
    phrases = group_words(words, max_words=8, max_gap=0.8, max_len=4.0)
    out = []
    client = anthropic.Anthropic()
    schema = {"type": "object", "additionalProperties": False, "required": ["lines"],
              "properties": {"lines": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["i", "text"],
                  "properties": {"i": {"type": "integer"}, "text": {"type": "string"}}}}}}
    for b0 in range(0, len(phrases), 150):
        batch = phrases[b0:b0 + 150]
        lines = "\n".join(f"{b0 + k}: {' '.join(w['text'] for w in g)}" for k, g in enumerate(batch))
        try:
            resp = client.beta.messages.create(
                model=model or AI_MODEL, max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
                messages=[{"role": "user", "content":
                           f"These numbered lines are speech-to-text captions from a video (they "
                           f"may be Twi, Ga, Ewe, Pidgin, Hausa or another language, and may have "
                           f"recognition mistakes). Translate each line into natural, short "
                           f"{target} captions. Keep the numbering; one output line per input "
                           f"line; keep names, 'Amen', 'Hallelujah' and similar as they are.\n\n"
                           f"{lines}"}])
            got = {d["i"]: d["text"] for d in json.loads(
                next(b.text for b in resp.content if b.type == "text"))["lines"]}
        except Exception as e:
            print(f"    (translation failed: {str(e).splitlines()[0][:120]} - keeping the original words)")
            return None
        for k, g in enumerate(batch):
            text = (got.get(b0 + k) or "").split()
            if not text:
                continue
            a, b = g[0]["start"], g[-1]["end"]
            step = (b - a) / len(text)
            out += [{"start": a + i * step, "end": a + (i + 1) * step, "text": t}
                    for i, t in enumerate(text)]
    return out


def sentences_from_words(words):
    out, cur = [], []
    for w in words:
        cur.append(w)
        if w["text"][-1:] in ".?!" or len(cur) >= 30:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"start": s[0]["start"], "end": s[-1]["end"],
             "text": " ".join(w["text"] for w in s)} for s in out]


def group_words(words, max_words=3, max_gap=0.6, max_len=1.6):
    groups, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["start"] - cur[-1]["end"] > max_gap
                    or w["end"] - cur[0]["start"] > max_len
                    or cur[-1]["text"][-1:] in ".?!,"):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups

# ----------------------------------------- 3. AI: clips, titles, captions --

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "full": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "on_screen_title": {"type": "string"},
                "caption": {"type": "string"},
                "hashtags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "on_screen_title", "caption", "hashtags"],
            "additionalProperties": False,
        },
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "number"},
                    "end": {"type": "number"},
                    "title": {"type": "string"},
                    "on_screen_title": {"type": "string"},
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["start", "end", "title", "on_screen_title",
                             "caption", "hashtags"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["full", "clips"],
    "additionalProperties": False,
}


# Claude model for titles, captions and clip picking. A mid-size model is
# plenty for this and costs far less than the largest one. Override with the
# AISVE_MODEL environment variable, e.g. claude-opus-5-5 or claude-haiku-5-5.
AI_MODEL = os.environ.get("AISVE_MODEL", "claude-sonnet-5-5")

FULL_ONLY_SCHEMA = {
    "type": "object",
    "properties": {"full": PLAN_SCHEMA["properties"]["full"]},
    "required": ["full"],
    "additionalProperties": False,
}


def ai_plan(sentences, dur, n_clips, clip_min, clip_max, want_clips=True):
    """Ask Claude for highlight clips + titles/captions. Returns dict or None.
    want_clips=False (the 'whole video in parts' mode) asks only for the
    full-video title/caption: the parts are cut by time, so picking highlight
    clips there would be paid for and then thrown away."""
    try:
        import anthropic
    except ImportError:
        print("    (anthropic package not installed - using built-in fallback)")
        return None
    transcript = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}"
                           for s in sentences)
    clips_task = f"""

2. "clips": pick up to {n_clips} of the strongest standalone moments for
   TikTok / Reels / Shorts. Each clip must be {clip_min}-{clip_max} seconds,
   start at the beginning of a sentence and end at the end of one, make sense
   without the rest of the video, open with a hook, and not overlap other clips.
   Use the transcript timestamps for start and end. For each clip give a title
   (max 60 chars), on_screen_title (max 6 words, punchy), caption (1-2 short
   sentences with a call to action) and 4-6 hashtags.
   If the video is shorter than {clip_min} seconds, return one clip covering it.""" \
        if want_clips else ""
    prompt = f"""You are a social media video editor. Below is the timestamped
transcript (seconds) of a {dur:.0f}-second video.

1. "full": packaging for the full-length video on YouTube, Facebook, LinkedIn and X:
   - title: a click-worthy but honest title, max 70 characters
   - on_screen_title: a short hook shown on screen for the first seconds, max 6 words
   - caption: a 2-4 sentence post description that makes people want to watch
   - hashtags: 5-8 relevant hashtags, each starting with #{clips_task}

Write everything in the same language as the transcript.

TRANSCRIPT:
{transcript}"""
    try:
        client = anthropic.Anthropic()
        resp = client.beta.messages.create(
            model=AI_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium",
                           "format": {"type": "json_schema",
                                      "schema": PLAN_SCHEMA if want_clips
                                      else FULL_ONLY_SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        )
        if resp.stop_reason == "refusal":
            print("    (Claude declined this transcript - using built-in fallback)")
            return None
        text = next(b.text for b in resp.content if b.type == "text")
        plan = json.loads(text)
        plan.setdefault("clips", [])
        return plan
    except Exception as e:
        msg = str(e).splitlines()[0][:160]
        if "auth" in msg.lower() or "api_key" in msg.lower() or "credential" in msg.lower():
            print("    (no Claude key yet - using built-in titles. For AI titles add your"
                  " Claude key under Accounts in the app, or set ANTHROPIC_API_KEY)")
        else:
            print(f"    (Claude request failed: {msg} - using built-in fallback)")
        return None


def hashtags_from(text, n=6):
    words = [w.lower() for w in re.findall(r"[^\W\d_]{4,}", text)]
    common = [w for w, _ in Counter(w for w in words if w not in STOPWORDS).most_common(n)]
    return [f"#{w}" for w in common] + ["#fyp", "#viral"][: max(0, 8 - len(common))]


def short_title(text, words=8):
    t = re.sub(r"\s+", " ", text).strip().rstrip(".!?,")
    parts = t.split()
    return " ".join(parts[:words]) + ("..." if len(parts) > words else "")


def action_clips(src, dur, n_clips, clip_min, clip_max):
    """No speech (gameplay, music, sport): pick the loudest, busiest windows."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1",
                          "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    hop = 4000                                    # 0.5 s blocks
    n = len(audio) // hop
    if n == 0:
        return [(0.0, min(dur, clip_max))]
    rms = np.sqrt((audio[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    length = min(dur, (clip_min + clip_max) / 2)
    win = max(1, int(length / 0.5))
    if win >= n:
        return [(0.0, min(dur, clip_max))]
    scores = np.convolve(rms, np.ones(win) / win, "valid")
    picked = []
    for i in np.argsort(scores)[::-1]:
        a = i * 0.5
        b = a + length
        if all(b <= x or a >= y for x, y in picked):
            picked.append((a, b))
        if len(picked) >= n_clips:
            break
    return sorted(picked)


def fallback_plan(sentences, dur, n_clips, clip_min, clip_max):
    """No AI available: pick the densest-talking windows, title from first line."""
    all_text = " ".join(s["text"] for s in sentences)
    first = sentences[0]["text"] if sentences else "New video"
    plan = {"full": {"title": short_title(first, 10),
                     "on_screen_title": short_title(first, 5),
                     "caption": " ".join(s["text"] for s in sentences[:2])[:280],
                     "hashtags": hashtags_from(all_text)},
            "clips": []}
    if not sentences or dur <= clip_min:
        s0 = sentences[0]["text"] if sentences else "Watch this"
        plan["clips"].append({"start": 0, "end": min(dur, clip_max),
                              "title": short_title(s0, 8),
                              "on_screen_title": short_title(s0, 5),
                              "caption": short_title(s0, 20) + " Follow for more!",
                              "hashtags": hashtags_from(all_text, 4)})
        return plan
    target = (clip_min + clip_max) / 2
    cands = []
    for i, s in enumerate(sentences):
        j, end, n_words = i, s["end"], 0
        while j < len(sentences) and sentences[j]["end"] - s["start"] <= clip_max:
            end = sentences[j]["end"]
            n_words += len(sentences[j]["text"].split())
            j += 1
            if end - s["start"] >= target:
                break
        length = end - s["start"]
        if length >= min(clip_min, dur * 0.9):
            cands.append((n_words / length, s["start"], end, i))
    cands.sort(reverse=True)
    chosen = []
    for score, a, b, i in cands:
        if all(b <= c["start"] or a >= c["end"] for c in chosen):
            txt = " ".join(x["text"] for x in sentences if a <= x["start"] < b)
            chosen.append({"start": a, "end": b,
                           "title": short_title(sentences[i]["text"], 8),
                           "on_screen_title": short_title(sentences[i]["text"], 5),
                           "caption": short_title(sentences[i]["text"], 20) + " Follow for more!",
                           "hashtags": hashtags_from(txt, 4)})
        if len(chosen) >= n_clips:
            break
    plan["clips"] = sorted(chosen, key=lambda c: c["start"])
    return plan


def split_parts(dur, sentences, words, part_max):
    """Cover the WHOLE video with back-to-back parts, each at most part_max
    seconds, of about equal length, cut at the end of a sentence where
    possible (else at a pause between words) so no part stops mid-speech."""
    import math
    part_max = max(10.0, float(part_max))
    if dur <= part_max + 0.5:
        return [(0.0, dur)]
    sent_ends = sorted({round(s["end"], 2) for s in sentences})
    pauses = [(words[i]["end"] + words[i + 1]["start"]) / 2 for i in range(len(words) - 1)
              if words[i + 1]["start"] - words[i]["end"] >= 0.25]
    word_ends = [w["end"] for w in words]
    parts, start = [], 0.0
    while dur - start > part_max + 0.5:
        left = math.ceil((dur - start) / part_max)           # parts still needed
        target = start + (dur - start) / left                 # equal split
        lo = max(start + 5.0, dur - (left - 1) * part_max)    # rest must still fit
        hi = start + part_max
        cut = None
        for cands in (sent_ends, pauses, word_ends):
            ok = [c for c in cands if lo <= c <= hi]
            if ok:
                cut = min(ok, key=lambda c: abs(c - target))
                break
        cut = cut if cut is not None else min(hi, max(lo, target))
        parts.append((start, cut))
        start = cut
    parts.append((start, dur))
    return parts


def parts_plan(plan, dur, sentences, words, part_max, quote=True):
    full = plan["full"]
    spans = split_parts(dur, sentences, words, part_max)
    n = len(spans)
    clips = []
    for i, (a, b) in enumerate(spans, 1):
        first = next((s["text"] for s in sentences if s["start"] >= a - 0.05 and s["start"] < b),
                     "") if quote else ""
        label = f"Part {i}/{n}" if n > 1 else ""
        title = f"{full['title']} ({label})" if label else full["title"]
        hook = short_title(f"{label}: {full['on_screen_title']}" if label else full["on_screen_title"], 6)
        cap = (short_title(first, 20) + " ") if first else ""
        cap += (f"Part {i} of {n}." + (" Follow for the next part!" if i < n else " Follow for more!")) \
            if label else full["caption"]
        clips.append({"start": a, "end": b, "title": title, "on_screen_title": hook,
                      "caption": cap, "hashtags": list(full["hashtags"])[:6]})
    plan["clips"] = clips
    return plan


# languages Whisper finds by itself but writes down badly (the ones with their own
# model, like Twi, are fine once they are chosen in the app)
ROUGH_LANGS = {"yo", "ha", "ln", "sn", "so", "am", "mg", "haw", "mi", "la", "jw", "su",
               "sa", "sd", "bo", "my", "km", "lo", "tk", "tt", "ba", "fo", "yi", "ht", "nn"}
PLAIN = {"church": ("Church service", ["#church", "#worship", "#faith", "#gospel"]),
         "music": ("Live music", ["#music", "#live", "#performance"]),
         "gameplay": ("Gameplay", ["#gaming", "#gameplay", "#gamer"]),
         "funny": ("Funny moments", ["#funny", "#comedy", "#lol"])}


def plain_titles(plan, content):
    """Simple titles, for speech too badly recognised to quote."""
    name, tags = PLAIN.get(content, ("New video", ["#video"]))
    plan["full"].update(title=name, on_screen_title=name, caption=f"{name}. Follow for more!",
                        hashtags=tags + ["#fyp", "#viral"])
    for c in plan["clips"]:
        if c.get("kind") in ("talk", "preaching"):
            title, hook, t = moments.TITLES[c["kind"]]
        elif c.get("kind"):
            continue                 # these never quote the speech
        else:
            title, hook, t = name, name, tags
        c.update(title=title, on_screen_title=hook, caption=f"{title}. Follow for more!",
                 hashtags=t + ["#fyp"])


def clean_plan(plan, dur, clip_max):
    clips = []
    for c in plan.get("clips", []):
        a = max(0.0, float(c["start"]) - 0.1)
        b = min(dur, float(c["end"]) + 0.3)
        if b - a < 3:
            continue
        if b - a > clip_max + 10:
            b = a + clip_max
        c["start"], c["end"] = a, b
        c["hashtags"] = [h if h.startswith("#") else "#" + h for h in c["hashtags"]]
        clips.append(c)
    plan["clips"] = clips
    f = plan["full"]
    f["hashtags"] = [h if h.startswith("#") else "#" + h for h in f["hashtags"]]
    return plan

# ----------------------------------------------------------- 4. subtitles --

# bold caption font: Arial Black on Windows, Liberation Sans (Arial-compatible,
# installed by the Omarchy installer) on Linux
FONT = "Arial Black" if os.name == "nt" else "Liberation Sans"

def ass_time(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_escape(s):
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""


def write_ass(words, title, title_secs, W, H, path, style=None, offset=0.0):
    """Captions in the chosen style (styles.py) + a title banner at the top."""
    st = styles.get(style)
    vertical = H > W
    base = min(W, H) * (1.0 if vertical else 0.8)
    size = int(base * st["size"])
    tsize = int(min(W, H) * (0.07 if vertical else 0.055))
    align, margin_v = {"low": (2, int(H * (0.28 if vertical else 0.08))),
                       "middle": (5, 0),
                       "bottom": (2, int(H * 0.06))}[st["pos"]]
    title_v = int(H * (0.12 if vertical else 0.06))
    side = int(W * 0.07)
    karaoke = st["hl_mode"] == "karaoke"
    prim, sec = (st["hl"], st["text"]) if karaoke else (st["text"], st["text"])
    ow, sw = max(2, int(size * st["outline_w"])), int(size * st["shadow_w"])
    header = ASS_HEAD.format(W=W, H=H) + (
        f"Style: Cap,{st['font']},{size},{prim},{sec},{st['outline']},{st['back']},0,0,0,0,"
        f"100,100,0,0,{st['border']},{ow},{sw},{align},{side},{side},{margin_v},1\n"
        f"Style: Title,{st['font'] if st['font'] != 'Bebas Neue' else 'Anton'},{tsize},"
        f"&H00000000,&H00000000,&H0000D7FF,&H0000D7FF,0,0,0,0,100,100,0,0,3,"
        f"{max(8, tsize // 4)},0,8,{side},{side},{title_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    up = (lambda s: s.upper()) if st["upper"] else (lambda s: s)
    lines = []
    if title:
        lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(title_secs)},Title,,0,0,0,,"
                     f"{{\\fad(250,350)}}{ass_escape(title.upper())}")
    groups = group_words(words, max_words=st["max_words"])
    hl = st["hl"].replace("&H00", "&H")
    for gi, g in enumerate(groups):
        next_start = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else 1e9
        g_end = min(g[-1]["end"] + 0.15, next_start)
        if karaoke or st["hl_mode"] == "none":
            if karaoke:
                txt = " ".join(f"{{\\kf{max(1, int(round(((g[j + 1]['start'] if j + 1 < len(g) else x['end']) - x['start']) * 100)))}}}"
                               f"{ass_escape(up(x['text']))}" for j, x in enumerate(g))
                # lead-in so the fill starts when the first word does
                txt = f"{{\\k0}}{txt}"
            else:
                txt = ass_escape(up(" ".join(x["text"] for x in g)))
            lines.append(f"Dialogue: 0,{ass_time(g[0]['start'])},{ass_time(g_end)},Cap,,0,0,0,,"
                         f"{{\\fad(80,80)}}{txt}")
            continue
        for i, w in enumerate(g):
            end = g[i + 1]["start"] if i + 1 < len(g) else w["end"] + 0.15
            end = min(end, next_start)          # never overlap the next phrase
            if end - w["start"] < 0.05:
                continue
            parts = []
            for j, x in enumerate(g):
                t = ass_escape(up(x["text"]))
                if j != i:
                    parts.append(t)
                elif st["hl_mode"] == "glow":
                    parts.append(f"{{\\c{hl}&\\3c{hl}&\\blur4\\fscx110\\fscy110}}{t}{{\\r}}")
                else:
                    parts.append(f"{{\\c{hl}&\\fscx108\\fscy108}}{t}{{\\r}}")
            pop = "{\\t(0,80,\\fscx110\\fscy110)\\t(80,160,\\fscx100\\fscy100)}" \
                if st["pop"] and i == 0 else ""
            lines.append(f"Dialogue: 0,{ass_time(w['start'])},{ass_time(end)},Cap,,0,0,0,,"
                         f"{pop}{' '.join(parts)}")
    Path(path).write_text(header + "\n".join(lines) + "\n", encoding="utf-8")


def write_end_ass(W, H, secs, text, handle, path, style=None, has_logo=False):
    """Text for the generated end screen: a big line and your @handle."""
    st = styles.get(style)
    big = int(min(W, H) * 0.11)
    small = int(min(W, H) * 0.05)
    y_big = int(H * (0.62 if has_logo else 0.45))
    header = ASS_HEAD.format(W=W, H=H) + (
        f"Style: Big,Anton,{big},&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,"
        f"100,100,0,0,1,{max(3, big // 14)},{max(2, big // 24)},5,40,40,0,1\n"
        f"Style: Small,Poppins Bold,{small},{st['hl'] if st['hl'] != '&H00FFFFFF' else '&H0000D7FF'},"
        f"&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{max(2, small // 14)},0,5,40,40,0,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = [f"Dialogue: 0,{ass_time(0.15)},{ass_time(secs)},Big,,0,0,0,,"
          f"{{\\an5\\pos({W // 2},{y_big})\\fad(250,200)\\fscx80\\fscy80\\t(0,220,\\fscx100\\fscy100)}}"
          f"{ass_escape((text or 'Thanks for watching').upper())}"]
    if handle:
        ev.append(f"Dialogue: 0,{ass_time(0.5)},{ass_time(secs)},Small,,0,0,0,,"
                  f"{{\\an5\\pos({W // 2},{y_big + int(big * 1.25)})\\fad(300,200)}}"
                  f"{ass_escape(handle)}")
    Path(path).write_text(header + "\n".join(ev) + "\n", encoding="utf-8")

# --------------------------------------------------------- 5. face track --

def track_faces(src, sample_fps=2.0):
    """Returns list of (time, cx_norm, cy_norm) for the main face, or []."""
    import cv2
    if not hasattr(cv2, "CascadeClassifier"):
        print("    (this OpenCV has no face detector - run: pip install \"opencv-python<5\")")
        return []
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades +
                                    "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step_n = max(1, int(round(fps / sample_fps)))
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    pts, idx, sampled = [], 0, 0
    while cap.grab():
        if frames > 0 and idx % 300 == 0:
            job_progress.tick(idx / frames)
        if idx % step_n == 0:
            ok, frame = cap.retrieve()
            if ok:
                sampled += 1
                h, w = frame.shape[:2]
                scale = 480 / max(w, h)
                small = cv2.resize(frame, (int(w * scale), int(h * scale)))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                faces = cascade.detectMultiScale(gray, 1.1, 5, minSize=(24, 24))
                if len(faces):
                    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                    pts.append((idx / fps, (x + fw / 2) / small.shape[1],
                                (y + fh / 2) / small.shape[0]))
        idx += 1
    cap.release()
    if len(pts) < 0.25 * max(sampled, 1):     # face in <25% of frames: don't trust
        return []
    return pts


def smooth_track(pts, dur, interval=0.5, deadzone=0.04):
    """Face centre on a fixed time grid, smoothed, with a dead-zone so the
    virtual camera only moves when the speaker actually moves."""
    if not pts:
        return []
    import numpy as np
    ts = np.array([p[0] for p in pts])
    grid = np.arange(0, dur + interval, interval)
    gx = np.interp(grid, ts, [p[1] for p in pts])
    gy = np.interp(grid, ts, [p[2] for p in pts])
    k = 5
    kern = np.ones(k) / k
    gx = np.convolve(np.pad(gx, k // 2, mode="edge"), kern, "valid")
    gy = np.convolve(np.pad(gy, k // 2, mode="edge"), kern, "valid")
    out, lx, ly = [], None, None
    for t, x, y in zip(grid, gx, gy):
        if lx is None or abs(x - lx) > deadzone or abs(y - ly) > deadzone:
            lx, ly = x, y
        out.append((float(t), float(lx), float(ly)))
    return out


def slice_track(track, a, b):
    if not track:
        return []
    part = [(t - a, x, y) for t, x, y in track if a <= t <= b]
    if not part:
        t, x, y = min(track, key=lambda p: abs(p[0] - a))
        part = [(0.0, x, y)]
    return part

# ------------------------------------------------------------ 6. render --

def build_video_filter(src_w, src_h, W, H, track, workdir, tag, inp="0:v", out="vb"):
    """Reshape the picture to W x H (follow the face, or blurred-background fit).
    Ends in [out]; captions, logo and end screen are added by render()."""
    tgt_ar, src_ar = W / H, src_w / src_h
    tail = f",setsar=1[{out}]"
    if abs(tgt_ar - src_ar) < 0.01:
        return f"[{inp}]scale={W}:{H}" + tail
    if track:
        if src_ar > tgt_ar:
            cw, ch = int(src_h * tgt_ar) // 2 * 2, src_h
        else:
            cw, ch = src_w, int(src_w / tgt_ar) // 2 * 2
        cmds, first = [], None
        for t, fx, fy in track:
            x = int(min(max(fx * src_w - cw / 2, 0), src_w - cw))
            y = int(min(max(fy * src_h - ch * 0.38, 0), src_h - ch))  # face in upper third
            first = first or (x, y)
            cmds.append(f"{t:.2f} crop x {x}, crop y {y};")
        (workdir / f"crop_{tag}.cmd").write_text("\n".join(cmds), encoding="utf-8")
        return (f"[{inp}]sendcmd=f=crop_{tag}.cmd,crop={cw}:{ch}:{first[0]}:{first[1]},"
                f"scale={W}:{H}" + tail)
    return fit_blurred(inp, W, H, out)


def fit_blurred(inp, W, H, out):
    """Whole picture on top of a blurred, zoomed copy of itself."""
    return (f"[{inp}]split[{out}a][{out}b];"
            f"[{out}a]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,"
            f"crop={W // 4}:{H // 4},boxblur=8:2,eq=brightness=-0.08,"
            f"scale={W}:{H},setsar=1[{out}bg];"
            f"[{out}b]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[{out}fg];"
            f"[{out}bg][{out}fg]overlay=(W-w)/2:(H-h)/2,setsar=1[{out}]")


def audio_graph(has_audio, music, length, total=None, voice=None):
    """Audio part of the filter graph, ending in [a]. `total` (with an end
    screen) pads the video's sound with silence to the full length. Music is
    looped, faded in/out, set to its volume and, if duck is on, pushed down
    while the video's own sound (speech) plays. A voiceover (`voice`: input,
    delay, volume) goes on top, and everything else is pushed down under it."""
    total = total or length
    norm = "loudnorm=I=-14:TP=-1:LRA=11"
    pad = f",apad=whole_dur={total:.3f}" if total > length + 0.01 else ""
    parts = []
    if has_audio:
        parts.append(f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo{pad}[v0]")
    base = "v0" if has_audio else None
    if music:
        mi = music.get("input", 1)
        fade_out = max(0.0, total - 2.0)
        parts.append(f"[{mi}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                     f"volume={music['volume']:.3f},afade=t=in:d=1.0,"
                     f"afade=t=out:st={fade_out:.2f}:d=2.0,atrim=0:{total:.3f}[mu]")
        if not base:
            base = "mu"
        elif music["duck"]:
            parts.append("[v0]asplit=2[vo][sc];[mu][sc]sidechaincompress=threshold=0.005:"
                         "ratio=20:attack=15:release=400[md];"
                         "[vo][md]amix=inputs=2:duration=first:normalize=0[bm]")
            base = "bm"
        else:
            parts.append("[v0][mu]amix=inputs=2:duration=first:normalize=0[bm]")
            base = "bm"
    if voice:
        d = int(float(voice.get("delay", 0.3)) * 1000)
        parts.append(f"[{voice['input']}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                     f"volume={float(voice.get('volume', 1.0)):.2f},adelay={d}|{d},"
                     f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[vx]")
        if base:
            parts.append(f"[vx]asplit=2[vx1][vsc];[{base}][vsc]sidechaincompress=threshold=0.01:"
                         f"ratio=12:attack=20:release=500[bd];"
                         f"[bd][vx1]amix=inputs=2:duration=first:normalize=0[am]")
            base = "am"
        else:
            base = "vx"
    if not base:
        return None
    parts.append(f"[{base}]{norm}[a]")
    return ";".join(parts)


IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


def logo_chain(idx, W, H, pos, size_pct, opacity, base, out, scale_w=None):
    """Put the logo (input idx) on [base] -> [out]."""
    lw = int(scale_w or W * size_pct / 100) // 2 * 2
    m = int(min(W, H) * 0.035)
    xy = {"top-left": (f"{m}", f"{m}"), "top-right": (f"W-w-{m}", f"{m}"),
          "bottom-left": (f"{m}", f"H-h-{m}"), "bottom-right": (f"W-w-{m}", f"H-h-{m}"),
          "center": ("(W-w)/2", "(H-h)/2"), "end": ("(W-w)/2", f"H*0.40-h")}[pos]
    return (f"[{idx}:v]format=rgba,scale={lw}:-2,colorchannelmixer=aa={opacity:.2f}[lg{out}];"
            f"[{base}][lg{out}]overlay={xy[0]}:{xy[1]}:format=auto[{out}]")


def render(platform, src, meta, a, b, track, words, title, title_secs,
           workdir, out_path, captions, music=None, brand=None, style=None,
           voice=None, fmt_label=None):
    """voice: {path, delay, volume} - a voiceover laid over the start.
    brand: {logo, logo_pos, logo_size, logo_opacity,
               end: {mode: 'card'|'file', file, text, handle, secs}}"""
    kind, W, H, max_s, label = PLATFORMS[platform]
    brand = brand or {}
    end = brand.get("end") or {}
    end_secs = float(end.get("secs") or 0) if end.get("mode") else 0.0
    length = b - a
    if max_s and length + end_secs > max_s:            # the end screen counts too
        length = max(1.0, max_s - end_secs)
        b = a + length
    total = length + end_secs
    tag = f"{platform}_{int(a * 10)}"
    clip_words = [{"start": w["start"] - a, "end": w["end"] - a, "text": w["text"]}
                  for w in words if w["start"] >= a and w["start"] < b] if captions else []
    ass_file = f"sub_{tag}.ass"
    write_ass(clip_words, title, title_secs, W, H, workdir / ass_file, style)

    inputs = ["-ss", f"{a:.3f}", "-t", f"{length:.3f}", "-i", str(Path(src).resolve())]
    n_in = 1
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(Path(music["path"]).resolve())]
        music = dict(music, input=n_in)
        n_in += 1
    if voice and voice.get("path"):
        inputs += ["-i", str(Path(voice["path"]).resolve())]
        voice = dict(voice, input=n_in)
        n_in += 1
    else:
        voice = None
    logo_in = None
    if brand.get("logo"):
        inputs += ["-i", str(Path(brand["logo"]).resolve())]
        logo_in, n_in = n_in, n_in + 1

    g = [build_video_filter(meta["w"], meta["h"], W, H, slice_track(track, a, b),
                            workdir, tag, "0:v", "vb")]
    cur = "vb"
    if logo_in is not None and brand.get("logo_pos", "top-right") != "end-only":
        g.append(logo_chain(logo_in, W, H, brand.get("logo_pos", "top-right"),
                            float(brand.get("logo_size", 12)),
                            float(brand.get("logo_opacity", 90)) / 100, cur, "vl"))
        cur = "vl"
    g.append(f"[{cur}]ass=filename={ass_file}:fontsdir=fonts,fps=30,format=yuv420p,setsar=1[vm]")
    vout = "vm"
    if end_secs:
        # background: your image / video, or the last moment of the clip, blurred
        if end["mode"] == "file" and end.get("file"):
            f = str(Path(end["file"]).resolve())
            if f.lower().endswith(IMAGE_EXT):
                inputs += ["-loop", "1", "-framerate", "30", "-t", f"{end_secs:.3f}", "-i", f]
            else:
                inputs += ["-t", f"{end_secs:.3f}", "-i", f]
            g.append(fit_blurred(f"{n_in}:v", W, H, "ve0"))
        else:
            last = workdir / f"last_{tag}.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(a, b - 0.3):.3f}", "-i",
                 str(Path(src).resolve()), "-frames:v", "1", str(last)])
            inputs += ["-loop", "1", "-framerate", "30", "-t", f"{end_secs:.3f}", "-i", str(last.resolve())]
            g.append(f"[{n_in}:v]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,"
                     f"crop={W // 4}:{H // 4},boxblur=6:2,eq=brightness=-0.25:saturation=0.8,"
                     f"scale={W}:{H},setsar=1[ve0]")
        n_in += 1
        cur = "ve0"
        if end["mode"] == "card":
            if logo_in is not None:
                g.append(logo_chain(logo_in, W, H, "end", 0, 1.0, cur, "ve1",
                                    scale_w=min(W, H) * 0.34))
                cur = "ve1"
            end_ass = f"end_{tag}.ass"
            write_end_ass(W, H, end_secs, end.get("text"), end.get("handle"),
                          workdir / end_ass, style, has_logo=logo_in is not None)
            g.append(f"[{cur}]ass=filename={end_ass}:fontsdir=fonts[ve2]")
            cur = "ve2"
        g.append(f"[{cur}]fps=30,format=yuv420p,setsar=1,trim=duration={end_secs:.3f},"
                 f"setpts=PTS-STARTPTS[ve]")
        g.append("[vm][ve]concat=n=2:v=1:a=0[vc]")
        vout = "vc"
    ag = audio_graph(meta["audio"], music, length, total, voice)
    graph = ";".join(g) + (f";{ag}" if ag else "")
    script = workdir / f"graph_{tag}.txt"
    script.write_text(graph, encoding="utf-8")
    cmd = ["ffmpeg", "-y", "-hide_banner", *inputs, "-/filter_complex", script.name,
           "-map", f"[{vout}]"]
    if ag:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            *cap_args(out_cap(meta["rate"])),
            "-profile:v", "high", "-r", "30", "-movflags", "+faststart",
            str(out_path.resolve())]
    # made by an earlier run that was stopped, with exactly these settings: keep it
    made_file = workdir / "made.json"
    made = load_json(made_file) or {}
    texts = [(workdir / f).read_text(encoding="utf-8")
             for f in (ass_file, f"end_{tag}.ass", f"crop_{tag}.cmd") if (workdir / f).exists()]
    used = [file_key(p) for p in (src, (music or {}).get("path"), (voice or {}).get("path"),
                                  brand.get("logo"), end.get("file")) if p]
    key = hashlib.sha1(json.dumps([cmd, graph, texts, used]).encode()).hexdigest()
    if made.get(out_path.name) == key and out_path.exists():
        print("    (made before the last stop, kept)")
    else:
        run_ffmpeg(cmd, total, cwd=workdir)
        made[out_path.name] = key
        made_file.write_text(json.dumps(made), encoding="utf-8")
    job_progress.tick(1)
    note = f"  (trimmed to {max_s}s - platform limit)" if max_s and total >= max_s - 0.01 and kind == "full" else ""
    print(f"    [ok] {fmt_label or label:26s} {total:5.1f}s -> {out_path.parent.name}/{out_path.name}{note}")

# ------------------------------------------------------------- posts.md --

def write_posts(outdir, stem, plan, full_files, clip_files):
    f = plan["full"]
    md = [f"# Posts for {stem}\n", "## Full video\n",
          f"**Title:** {f['title']}  ", f"**On-screen hook:** {f['on_screen_title']}\n",
          "**Caption:**\n", f"{f['caption']}\n\n{' '.join(f['hashtags'])}\n",
          "**Files:** " + ", ".join(f"`FULL/{p.name}`" for p in full_files) + "\n"]
    for i, (c, files) in enumerate(zip(plan["clips"], clip_files), 1):
        md += [f"## Short {i}  ({c['start']:.0f}s - {c['end']:.0f}s of the cleaned video)\n",
               f"**Title:** {c['title']}  ", f"**On-screen hook:** {c['on_screen_title']}\n",
               "**Caption:**\n", f"{c['caption']}\n\n{' '.join(c['hashtags'])}\n",
               "**Files:** " + ", ".join(f"`SHORTS/{p.name}`" for p in files) + "\n"]
    (outdir / "posts.md").write_text("\n".join(md), encoding="utf-8")
    (outdir / "posts.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False),
                                       encoding="utf-8")

# -------------------------------------------------------------------- main --

def main(argv=None):
    ap = argparse.ArgumentParser(description="AI auto-editor for social media")
    ap.add_argument("video", nargs="?", help="input video file")
    ap.add_argument("--platforms", nargs="+", default=["all"],
                    help="which platforms (default: all). See --list")
    ap.add_argument("--only", choices=["full", "shorts"], help="make only full or only shorts")
    ap.add_argument("--shorts", choices=["parts", "highlights"], default="parts",
                    help="parts: cut the WHOLE video into back-to-back shorts (default); "
                         "highlights: pick only the best moments (--clips of them)")
    ap.add_argument("--clips", type=int, default=3, help="highlights mode: how many clips")
    ap.add_argument("--clip-min", type=int, default=20, help="shortest clip, seconds")
    ap.add_argument("--clip-max", type=int, default=60, help="longest clip, seconds")
    ap.add_argument("--out", default=None, help="output folder (default: <video>_social)")
    ap.add_argument("--keep-silence", action="store_true", help="don't cut dead air")
    ap.add_argument("--start", help="trim: start the video here (e.g. 0:12)")
    ap.add_argument("--end", help="trim: end the video here (e.g. 4:30)")
    ap.add_argument("--cut", help='scenes to remove, e.g. "1:20-1:45, 3:00-3:10"')
    ap.add_argument("--no-captions", action="store_true", help="no burned-in subtitles")
    ap.add_argument("--no-title", action="store_true", help="no on-screen title banner")
    ap.add_argument("--no-ai", action="store_true", help="don't call Claude; use built-in titles")
    ap.add_argument("--title", help="your own title (overrides the generated one)")
    ap.add_argument("--hook", help="your own on-screen banner text (short)")
    ap.add_argument("--caption", help="your own post caption")
    ap.add_argument("--hashtags", help='your own hashtags, e.g. "#gaming #boss"')
    ap.add_argument("--music", help="background music file (mp3, wav, m4a...), looped to fit")
    ap.add_argument("--music-volume", type=float, default=15,
                    help="music volume in percent of full (default 15)")
    ap.add_argument("--no-duck", action="store_true",
                    help="keep music at the same level even while someone talks")
    ap.add_argument("--no-tracking", action="store_true", help="no face tracking (blurred fit)")
    ap.add_argument("--model", default="small", help="Whisper: tiny, base, small, medium, large-v3")
    ap.add_argument("--speech-model", help="your own faster-whisper model (Hugging Face id or folder)")
    ap.add_argument("--language", default=None,
                    help="spoken language: auto, en, en-gh (Ghanaian English), en-ng, tw (Twi), "
                         "gaa (Ga), ee (Ewe), fat (Fante), ada (Dangme), nzi (Nzema), ha, yo, "
                         "sw, fr or any Whisper code")
    ap.add_argument("--captions-in", default="",
                    help='write the captions in another language, e.g. "English" (uses Claude)')
    ap.add_argument("--content", default="auto",
                    choices=["auto", "talk", "gameplay", "church", "music", "funny"],
                    help="what kind of video it is: tells the moment finder what to look for")
    ap.add_argument("--moments", default="",
                    help="highlights to look for, comma separated: " + ", ".join(moments.KINDS))
    ap.add_argument("--caption-style", default=styles.DEFAULT, choices=list(styles.STYLES),
                    help="look of the captions")
    ap.add_argument("--logo", help="your logo (PNG with a transparent background is best)")
    ap.add_argument("--logo-pos", default="top-right",
                    choices=["top-right", "top-left", "bottom-right", "bottom-left", "end-only"])
    ap.add_argument("--logo-size", type=float, default=12, help="logo width, %% of the video width")
    ap.add_argument("--logo-opacity", type=float, default=90, help="logo opacity, %%")
    ap.add_argument("--end-screen", choices=["none", "card", "file"], default="none",
                    help="card: your logo + text over the last moment, blurred; file: your own "
                         "image or short video (--end-file)")
    ap.add_argument("--end-file", help="end screen image or video")
    ap.add_argument("--end-text", default="Thanks for watching", help="end card big text")
    ap.add_argument("--end-handle", default="", help='end card small line, e.g. "@mychannel - Follow for more"')
    ap.add_argument("--end-secs", type=float, default=4, help="end screen length, seconds")
    ap.add_argument("--music-credit", default="",
                    help="credit line added to every caption (needed for Creative Commons music)")
    ap.add_argument("--voiceover", choices=["none", "hook", "script"], default="none",
                    help="Kokoro AI voice: hook = read each video's hook at the start; "
                         "script = read --vo-script over the full video")
    ap.add_argument("--voice", default="am_michael", help="Kokoro voice, e.g. am_michael, af_heart, bm_george")
    ap.add_argument("--vo-script", default="", help="text the voice reads over the full video")
    ap.add_argument("--vo-volume", type=float, default=100, help="voiceover volume, %%")
    ap.add_argument("--silence-db", type=float, default=-35, help="silence threshold dB")
    ap.add_argument("--min-silence", type=float, default=0.5, help="shortest pause to cut, s")
    ap.add_argument("--list", action="store_true", help="list platforms and exit")
    a = ap.parse_args(argv)

    if a.list:
        for k, (kind, w, h, m, label) in PLATFORMS.items():
            print(f"  {k:10s} {kind:6s} {label:26s} {w}x{h}  max {m or 'none'}s")
        return
    if not a.video:
        ap.error("give a video file")
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg is not installed / not on PATH")

    src = Path(a.video)
    platforms = list(PLATFORMS) if "all" in a.platforms else a.platforms
    bad = [p for p in platforms if p not in PLATFORMS]
    if bad:
        sys.exit(f"unknown platform(s): {bad}. Use --list")
    full_p = [p for p in platforms if PLATFORMS[p][0] == "full" and a.only != "shorts"]
    short_p = [p for p in platforms if PLATFORMS[p][0] == "short" and a.only != "full"]

    outdir = Path(a.out) if a.out else src.resolve().parent / f"{src.stem}_social"
    workdir = outdir / ".work"
    workdir.mkdir(parents=True, exist_ok=True)

    for f, what in ((a.logo, "logo"), (a.end_file if a.end_screen == "file" else None, "end screen")):
        if f and not Path(f).exists():
            sys.exit(f"{what} file not found: {f}")
    if a.end_screen == "file" and not a.end_file:
        sys.exit("end screen: choose an image or video file (--end-file)")
    shutil.copytree(styles.fonts_dir(), workdir / "fonts", dirs_exist_ok=True)
    brand = {"logo": a.logo, "logo_pos": a.logo_pos, "logo_size": a.logo_size,
             "logo_opacity": a.logo_opacity,
             "end": {"mode": a.end_screen, "file": a.end_file, "text": a.end_text,
                     "handle": a.end_handle, "secs": max(1.0, min(a.end_secs, 15))}
             if a.end_screen != "none" else {}}
    lang = languages.resolve(a.language)

    meta = probe(src)
    orig_dur = meta["dur"]
    src_rate = meta["rate"]
    print(f"Input: {src.name}  {meta['w']}x{meta['h']}  {orig_dur:.1f}s")

    # the steps for the progress bar, weighted by how long each one takes
    def shapes(plats):
        return len({PLATFORMS[p][1] / PLATFORMS[p][2] for p in plats})
    full_secs = sum(min(orig_dur, PLATFORMS[p][3] or orig_dur) for p in full_p)
    short_secs = shapes(short_p) * (orig_dur if a.shorts == "parts" else
                                    min(orig_dur, a.clips * (a.clip_min + a.clip_max) / 2))
    job_progress.plan([
        ("cut", "Cutting the silences", 0.45 * orig_dur),
        ("speech", "Listening to the speech", 0.3 * orig_dur if meta["audio"] else 0),
        ("moments", "Finding the best moments",
         0.08 * orig_dur if a.shorts == "highlights" and short_p else 0.01 * orig_dur),
        ("faces", "Following the speaker's face", 0 if a.no_tracking else 0.15 * orig_dur),
        ("voice", "Recording the AI voice", 0 if a.voiceover == "none" else 60),
        ("full", "Making the full videos", 0.75 * full_secs),
        ("shorts", "Making the short videos", 0.75 * short_secs)])

    # 0. your trim and scene cuts, then 1. silence removal - done in one pass
    try:
        keep = keep_ranges(orig_dur,
                           parse_time(a.start) if a.start else 0.0,
                           parse_time(a.end) if a.end else None,
                           parse_cuts(a.cut))
    except ValueError as e:
        sys.exit(f"Trim / cut: {e}")
    edited = keep != [[0.0, orig_dur]]
    if edited:
        step("Trimming and cutting out the parts you chose")
        for x, y in keep:
            print(f"    keep {x:.1f}s - {y:.1f}s")
    segs = keep
    if not a.keep_silence and meta["audio"]:
        step("Cutting silences / dead air")
        job_progress.start("cut")
        job_progress.part(0, 0.05)
        speech = intersect(find_speech_segments(src, orig_dur, a.silence_db,
                                                a.min_silence, 0.12), keep)
        if speech and sum(e - s for s, e in speech) < sum(y - x for x, y in keep) - 0.5:
            segs = speech
        else:
            print("    no meaningful silence found")
    work_src, cut_done = src, False
    if edited or segs is not keep:
        work_src = workdir / "cut.mp4"
        cut_key = [file_key(src), [[round(x, 3), round(y, 3)] for x, y in segs]]
        cut_done = work_src.exists() and load_json(workdir / "cut.json") == cut_key
    if not cut_done:                 # after a stop, the disk already holds the cut and some videos
        need = (full_secs + short_secs) * min(out_cap(src_rate), 10e6) / 8
        if work_src != src:
            need += sum(y - x for x, y in segs) * min(cut_cap(src_rate), 15e6 * max(
                1.0, meta["w"] * meta["h"] / (1920 * 1080))) / 8
            if work_src.exists():    # an old one: it is replaced, so its space comes back
                need -= work_src.stat().st_size
        check_space(outdir, need)
    if work_src != src:
        if cut_done:
            print("    already cut before the last stop - carrying on from there")
        else:
            for old in ("cut.json", "words.json", "made.json"):
                (workdir / old).unlink(missing_ok=True)
            job_progress.start("cut")
            job_progress.part(0.05, 1)
            cut_silences(src, work_src, segs, meta["audio"], cut_cap(src_rate))
            (workdir / "cut.json").write_text(json.dumps(cut_key), encoding="utf-8")
        meta = probe(work_src)
        meta["rate"] = src_rate
        print(f"    removed {orig_dur - meta['dur']:.1f}s -> {meta['dur']:.1f}s")

    # 2. transcription
    words, sentences = [], []
    rough = False                    # speech the model only half understands
    if meta["audio"]:
        job_progress.start("speech")
        step(f"Transcribing speech ({lang['label']}; first run downloads the model)")
        words_key = [file_key(work_src), a.model, a.language, a.speech_model]
        saved = load_json(workdir / "words.json") or {}
        if saved.get("key") == words_key:
            words, spoken = saved["words"], saved["lang"]
            print("    already done before the last stop")
        else:
            words, spoken = transcribe(work_src, a.model, a.language, a.speech_model)
            (workdir / "words.json").write_text(json.dumps(
                {"key": words_key, "words": words, "lang": spoken}, default=float), encoding="utf-8")
        rough = lang["code"] == "auto" and (spoken in ROUGH_LANGS or spoken.endswith("?"))
        sentences = sentences_from_words(words)
        if words:
            def srt_t(t):
                return f"{int(t//3600):02d}:{int(t%3600//60):02d}:{int(t%60):02d},{int(t%1*1000):03d}"
            with open(outdir / "subtitles_full.srt", "w", encoding="utf-8") as f:
                for i, g in enumerate(group_words(words, max_words=7, max_len=3.5), 1):
                    f.write(f"{i}\n{srt_t(g[0]['start'])} --> {srt_t(g[-1]['end'])}\n"
                            f"{' '.join(w['text'] for w in g)}\n\n")
            (outdir / "transcript.txt").write_text(
                "\n".join(s["text"] for s in sentences), encoding="utf-8")

    # 3. AI plan
    job_progress.start("moments")
    step("Choosing highlight clips and writing titles + captions")
    content = a.content
    plan = None
    by_ai = False
    use_finder = a.shorts == "highlights" and bool(short_p) and (
        content != "talk" or not sentences)
    if use_finder:
        step("Finding the best moments (listening + watching like an editor)")
        kinds = [k.strip() for k in a.moments.split(",") if k.strip()] or None
        note = "" if lang["code"] in ("auto", "en") else \
            f" The speech is {lang['label']}; the speech-to-text may be rough."
        mplan, mclips, content = moments.find(
            work_src, meta["dur"], words, content, kinds, a.clips, a.clip_min, a.clip_max,
            use_ai=not a.no_ai, model=AI_MODEL, log=print, language_note=note)
        if mplan:
            plan, by_ai = mplan, True
            print("    moments picked by Claude after watching them")
        else:
            base = (ai_plan(sentences, meta["dur"], 0, a.clip_min, a.clip_max, want_clips=False)
                    if sentences and not a.no_ai else None)
            by_ai = bool(base)
            base = base or fallback_plan(sentences, meta["dur"], 0, a.clip_min, a.clip_max)
            plan = {"full": base["full"], "clips": mclips}
            print("    strongest moments picked by sound and picture")
        for c in plan["clips"]:
            print(f"    - {c['start']:.0f}-{c['end']:.0f}s  [{c.get('kind', '')}] {c.get('moment', '')}")
        if plan["full"].get("music_mood"):
            print("    music that would fit: " + ", ".join(plan["full"]["music_mood"]))
    if not plan:
        plan = None if a.no_ai or not sentences else ai_plan(
            sentences, meta["dur"], a.clips, a.clip_min, a.clip_max,
            want_clips=(a.shorts == "highlights" and bool(short_p)))
    if plan and not use_finder:
        by_ai = True
        print("    written by Claude")
    elif not plan:
        plan = fallback_plan(sentences, meta["dur"], a.clips, a.clip_min, a.clip_max)
        print("    written by built-in fallback")
        if not sentences and meta["audio"]:
            print("    no speech found - picking the loudest / most action-packed moments")
            plan["clips"] = [{"start": s, "end": e, "title": "Watch this",
                              "on_screen_title": "Watch this",
                              "caption": "Follow for more!", "hashtags": ["#fyp", "#viral"]}
                             for s, e in action_clips(work_src, meta["dur"], a.clips,
                                                      a.clip_min, a.clip_max)]
    plan = clean_plan(plan, meta["dur"], a.clip_max)
    if rough and not by_ai:
        print("    the speech was hard to understand - using plain titles, not its words")
        plain_titles(plan, content)
    if a.shorts == "parts":
        # never longer than the strictest chosen platform, so no part gets trimmed
        limits = [PLATFORMS[p][3] for p in short_p if PLATFORMS[p][3]]
        part_max = min([a.clip_max] + limits)
        plan = parts_plan(plan, meta["dur"], sentences, words, part_max, quote=by_ai or not rough)
        print(f"    whole video {meta['dur']:.0f}s -> {len(plan['clips'])} part(s) "
              f"of up to {part_max:.0f}s each")

    # your own title / caption / hashtags always win over the generated ones
    tags = a.hashtags.split() if a.hashtags else None
    if tags:
        tags = [t if t.startswith("#") else "#" + t for t in tags]
    if a.title or a.caption or tags or a.hook:
        f = plan["full"]
        f["title"] = a.title or f["title"]
        f["on_screen_title"] = a.hook or (short_title(a.title, 6) if a.title else f["on_screen_title"])
        f["caption"] = a.caption or f["caption"]
        f["hashtags"] = tags or f["hashtags"]
        multi = len(plan["clips"]) > 1
        for i, c in enumerate(plan["clips"], 1):
            if a.title:
                n_all = len(plan["clips"])
                c["title"] = f"{a.title} (Part {i}/{n_all})" if multi else a.title
            c["on_screen_title"] = a.hook or (short_title(a.title, 6) if a.title else c["on_screen_title"])
            if a.shorts == "parts" and multi and (a.hook or a.title):
                c["on_screen_title"] = short_title(f"Part {i}/{len(plan['clips'])}: {c['on_screen_title']}", 6)
            c["caption"] = a.caption or c["caption"]
            c["hashtags"] = tags or c["hashtags"]
    credit = a.music_credit.strip()
    if a.music and not credit:
        try:
            import music as music_mod
            credit = music_mod.credit_for(a.music)
        except Exception:
            credit = ""
    if credit:
        for c in [plan["full"]] + plan["clips"]:
            if credit not in c["caption"]:
                c["caption"] = f"{c['caption']}\n\n{credit}"
    # captions in another language (e.g. Twi speech, English captions)
    if a.captions_in.strip() and words and not a.no_captions and not a.no_ai:
        step(f"Translating the captions into {a.captions_in.strip()}")
        tw = translate_words(words, a.captions_in.strip())
        if tw:
            words = tw
            print(f"    {len(words)} caption words")
    print(f"    full title: {plan['full']['title']}")
    for i, c in enumerate(plan["clips"], 1):
        print(f"    short {i}: {c['start']:.1f}-{c['end']:.1f}s  {c['title']}")

    # 4. face tracking
    track = []
    if content in ("gameplay",) and not a.no_tracking:
        print("\n==> Gameplay: no face tracking (the whole game picture is kept, on a blurred background)")
    elif not a.no_tracking:
        job_progress.start("faces")
        step("Tracking the speaker's face")
        track = smooth_track(track_faces(work_src), meta["dur"])
        print("    face found - smart reframing on" if track
              else "    no steady face - using blurred-background fit")

    captions = not a.no_captions
    full_files, clip_files = [], []

    # background music
    music = None
    if a.music:
        mp = Path(a.music)
        if not mp.exists():
            sys.exit(f"music file not found: {mp}")
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                            "stream=codec_type", "-of", "csv=p=0", str(mp)],
                           capture_output=True, text=True)
        if "audio" not in r.stdout:
            sys.exit(f"no audio found in music file: {mp.name}")
        duck = bool(words) and not a.no_duck      # duck only under real speech
        music = {"path": str(mp), "volume": max(0.0, min(a.music_volume, 100)) / 100,
                 "duck": duck}
        step("Adding background music")
        print(f"    {mp.name} at {a.music_volume:.0f}% volume"
              + (", lowered while someone talks" if duck else ""))

    # voiceover (Kokoro): a WAV per video, laid over its start
    voices = {}
    if a.voiceover != "none":
        job_progress.start("voice")
        step("Recording the AI voiceover (Kokoro)")
        try:
            import voiceover as vo
            jobs = []
            generic = plan["full"]["title"].strip().lower() in ("new video", "")
            if full_p and (a.voiceover == "script" and a.vo_script.strip() or not generic):
                jobs.append(("full", a.vo_script if a.voiceover == "script" and a.vo_script.strip()
                             else plan["full"]["title"]))
            for i, c in enumerate(plan["clips"], 1):
                jobs.append((f"clip{i}", c.get("title") or c.get("on_screen_title", "")))
            for key, text in jobs:
                wav = workdir / f"vo_{key}.wav"
                secs = vo.synth(text, wav, a.voice, log=print)
                voices[key] = {"path": str(wav), "delay": 0.3,
                               "volume": max(0.0, a.vo_volume) / 100}
                print(f"    {key}: {secs:4.1f}s  \"{vo.speakable(text)[:70]}\"")
        except Exception as e:
            print(f"    voiceover skipped: {e}")
            voices = {}

    # Platforms that take the same picture shape share ONE file: 10 clips give
    # 10 vertical videos, not 10 x (TikTok + Reels + Shorts + Snapchat).
    def shape_groups(plats, length):
        import math
        end_s = float(brand.get("end", {}).get("secs") or 0) if brand.get("end") else 0
        groups = {}
        for p in plats:
            _k, W, H, max_s, _l = PLATFORMS[p]
            g = math.gcd(W, H)
            ratio = f"{W // g}x{H // g}"
            eff = round(min(length + end_s, max_s) if max_s else length + end_s, 1)
            groups.setdefault((ratio, eff), []).append(p)
        longest = {}
        for (ratio, eff) in groups:
            longest[ratio] = max(longest.get(ratio, 0), eff)
        out = []
        for (ratio, eff), ps in sorted(groups.items(), key=lambda g: -g[0][1]):
            rep = max(ps, key=lambda p: PLATFORMS[p][1])        # biggest picture of that shape
            tag = ratio if eff >= longest[ratio] else f"{ratio}_{int(eff)}s"
            label = f"{tag.replace('x', ':', 1)} for " + ", ".join(
                PLATFORMS[p][4].split(" (")[0] for p in ps)
            out.append((rep, ps, tag, label))
        return out

    def secs_of(ps, length):         # how long a file will be: its share of the bar
        return min([length] + [PLATFORMS[p][3] for p in ps if PLATFORMS[p][3]])

    # now the exact number and length of the files is known
    per = [shape_groups(short_p, c["end"] - c["start"]) for c in plan["clips"]] if short_p else []
    short_secs = sum(secs_of(ps, c["end"] - c["start"])
                     for c, gs in zip(plan["clips"], per) for _r, ps, _t, _l in gs)
    job_progress.weigh("shorts", 0.75 * short_secs)

    # 5. full-length versions
    if full_p:
        groups = shape_groups(full_p, meta["dur"])
        full_secs = sum(secs_of(ps, meta["dur"]) for _r, ps, _t, _l in groups)
        job_progress.weigh("full", 0.75 * full_secs)
        job_progress.start("full")
        made_secs = 0.0
        step(f"Rendering FULL video ({len(groups)} file{'s' if len(groups) > 1 else ''}, "
             f"for {len(full_p)} platform{'s' if len(full_p) > 1 else ''})")
        (outdir / "FULL").mkdir(exist_ok=True)
        title = None if a.no_title else plan["full"]["on_screen_title"]
        plan["full"]["files"] = {}
        for n, (rep, ps, tag, label) in enumerate(groups, 1):
            out = outdir / "FULL" / f"{src.stem}_FULL_{tag}.mp4"
            secs = secs_of(ps, meta["dur"])
            job_progress.part(made_secs / full_secs, (made_secs + secs) / full_secs,
                              f"{n} of {len(groups)}")
            made_secs += secs
            render(rep, work_src, meta, 0.0, meta["dur"], track, words, title, 5.0,
                   workdir, out, captions, music, brand, a.caption_style,
                   voice=voices.get("full"), fmt_label=label)
            full_files.append(out)
            for p in ps:
                plan["full"]["files"][p] = f"FULL/{out.name}"

    # 6. short clips
    if short_p and plan["clips"]:
        n_files = sum(len(g) for g in per)
        job_progress.start("shorts")
        made_secs, n = 0.0, 0
        step(f"Rendering {len(plan['clips'])} SHORT clips -> {n_files} files "
             f"(each shape made once and shared by your platforms)")
        (outdir / "SHORTS").mkdir(exist_ok=True)
        for i, (c, groups) in enumerate(zip(plan["clips"], per), 1):
            files = []
            title = None if a.no_title else c["on_screen_title"]
            c["files"] = {}
            for rep, ps, tag, label in groups:
                out = outdir / "SHORTS" / f"short{i}_{safe_name(c['title'], 30)}_{tag}.mp4"
                secs, n = secs_of(ps, c["end"] - c["start"]), n + 1
                job_progress.part(made_secs / short_secs, (made_secs + secs) / short_secs,
                                  f"{n} of {n_files}")
                made_secs += secs
                render(rep, work_src, meta, c["start"], c["end"], track, words, title,
                       3.5, workdir, out, captions, music, brand, a.caption_style,
                       voice=voices.get(f"clip{i}"), fmt_label=label)
                files.append(out)
                for p in ps:
                    c["files"][p] = f"SHORTS/{out.name}"
            clip_files.append(files)

    plan["name"] = src.stem
    plan["source"] = str(src.resolve())
    plan["made"] = time.time()
    plan["content"] = content
    write_posts(outdir, src.stem, plan, full_files, clip_files)
    shutil.rmtree(workdir, ignore_errors=True)
    print(f"\nDone! Videos + posts.md (titles, captions, hashtags) are in:\n  {outdir.resolve()}")
    return outdir.resolve()


if __name__ == "__main__":
    main()
