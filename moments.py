"""
Moment finder - finds the clips a human editor would pick
=========================================================
Works on any language, because most of what it listens and looks for is not
words:

  * singing      long, steady, pitched notes (praise & worship, a solo, a choir)
  * crowd        applause, cheering, a congregation shouting back
  * action       sharp sound hits (gunshots, explosions, hits), screen flashes,
                 fast motion, scene changes - the stuff of a kill or a fight
  * laughter     quick bursts of voiced sound, plus "haha" / (laughs) in the words
  * hype         someone shouting, and excited words ("let's go", "no way",
                 "hallelujah", "Awurade", "chale"...)
  * preaching    a speaker building up: louder, faster, higher, with responses

It builds a timeline (one row every half second), turns the peaks into
candidate moments, and shapes each one like an editor would: a few seconds of
build-up, the payoff, and the reaction after it, cut at a pause instead of in
the middle of a word or a note.

When a Claude key is set, Claude then looks at pictures from each candidate
(before / at / after the peak) plus what was said, picks the best ones, fixes
their start and end, and writes titles - like a person scrubbing through the
video. Without a key, the strongest candidates are used as they are.

Long videos (2-3 hour church services, streams) are read in small pieces, so
memory use stays low.
"""

import base64
import json
import math
import os
import re
import subprocess

import job_progress

HOP = 0.5                    # seconds per timeline row
SR = 16000
FRAME = 1024
FHOP = 500                   # 31.25 ms audio frames, 16 per row

KINDS = {
    "action":    "Action / kills / big plays",
    "funny":     "Funny moments / laughter",
    "reaction":  "Hype & reactions (shouting, cheering)",
    "song":      "Singing / worship songs",
    "preaching": "Sermon highlights (preacher at full power)",
    "crowd":     "Congregation / crowd responses",
    "talk":      "Best things said (needs speech)",
}

CONTENT_KINDS = {
    "gameplay": ["action", "funny", "reaction"],
    "church":   ["song", "preaching", "crowd", "talk"],
    "music":    ["song", "crowd", "reaction"],
    "funny":    ["funny", "reaction", "talk"],
    "talk":     ["talk", "funny", "reaction"],
}

HYPE_WORDS = {
    "gameplay": ["let's go", "lets go", "no way", "oh my god", "omg", "what the", "bro",
                 "clutch", "headshot", "got him", "got 'em", "killed", "kill", "dead",
                 "boom", "sheesh", "ace", "victory", "we won", "gg", "yes", "noo",
                 "chale", "herh", "ei", "eii", "omo", "chai", "wahala"],
    "church":   ["hallelujah", "halleluyah", "amen", "praise", "glory", "jesus", "holy ghost",
                 "holy spirit", "fire", "somebody shout", "shout", "clap", "lift your hands",
                 "say amen", "awurade", "yesu", "nyame", "onyame", "mawu", "nyonmo",
                 "thank you jesus", "receive", "breakthrough", "miracle", "testimony"],
}
LAUGH_RE = re.compile(r"\b(ha(ha)+|he(he)+|lol|lmao)\b|\((laughs?|laughter|chuckles)\)|\[(laughs?|laughter)\]",
                      re.I)


def _z(x, win):
    """Score against the surroundings (rolling median / spread), so a moment
    stands out from what is around it, not from the whole video."""
    import numpy as np
    n = len(x)
    if n == 0:
        return x
    k = max(3, int(win))
    pad = np.pad(x, (k // 2, k - k // 2 - 1), mode="edge")
    try:
        from numpy.lib.stride_tricks import sliding_window_view
        wins = sliding_window_view(pad, k)[:: max(1, k // 16)]
        med_s = np.median(wins, axis=1)
        mad_s = np.median(np.abs(wins - med_s[:, None]), axis=1)
        idx = np.minimum(np.arange(n) // max(1, k // 16), len(med_s) - 1)
        med, mad = med_s[idx], mad_s[idx]
    except Exception:
        med, mad = np.median(x), np.median(np.abs(x - np.median(x)))
    return (x - med) / (1.4826 * mad + 1e-6)


def _smooth(x, k):
    import numpy as np
    if k <= 1 or len(x) == 0:
        return x
    return np.convolve(np.pad(x, (k // 2, k - k // 2 - 1), mode="edge"), np.ones(k) / k, "valid")

# ------------------------------------------------------------------ audio --


def audio_timeline(src, dur, log=print):
    """One row per 0.5 s: loudness, sound hits, noisiness, voicing, pitch."""
    import numpy as np
    rows = int(math.ceil(dur / HOP)) + 1
    per_row = int(HOP * SR / FHOP)                      # 16 frames per row
    nfr = rows * per_row
    rms = np.zeros(nfr, np.float32)
    flux = np.zeros(nfr, np.float32)
    flat = np.zeros(nfr, np.float32)
    harm = np.zeros(nfr, np.float32)
    pitch = np.zeros(nfr, np.float32)
    win = np.hanning(FRAME).astype(np.float32)
    freqs = np.fft.rfftfreq(FRAME, 1 / SR)
    band = (freqs > 100) & (freqs < 6000)
    lag_lo, lag_hi = SR // 1000, SR // 80              # 80-1000 Hz voices
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1",
                          "-ar", str(SR), "-f", "f32le", "-"], stdout=subprocess.PIPE)
    buf = np.zeros(0, np.float32)
    fi, prev = 0, None
    chunk = SR * 30 * 4
    while fi < nfr:
        data = p.stdout.read(chunk)
        if data:
            buf = np.concatenate([buf, np.frombuffer(data, np.float32)])
        n = (len(buf) - FRAME) // FHOP + 1 if len(buf) >= FRAME else 0
        if not data and n <= 0:
            break
        n = min(n, nfr - fi)
        if n <= 0:
            continue
        idx = np.arange(n)[:, None] * FHOP + np.arange(FRAME)[None, :]
        fr = buf[idx] * win
        spec = np.abs(np.fft.rfft(fr, axis=1)) + 1e-9
        pw = spec ** 2
        rms[fi:fi + n] = 10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-10)
        logm = np.log(spec[:, band])
        lp = np.vstack([prev[None, :] if prev is not None else logm[:1], logm])
        flux[fi:fi + n] = np.maximum(0, np.diff(lp, axis=0)).mean(axis=1)
        prev = logm[-1]
        flat[fi:fi + n] = np.exp(np.log(pw[:, band]).mean(axis=1)) / pw[:, band].mean(axis=1)
        ac = np.fft.irfft(np.abs(np.fft.rfft(fr, 2 * FRAME, axis=1)) ** 2, axis=1)
        seg = ac[:, lag_lo:lag_hi]
        best = seg.argmax(axis=1)
        harm[fi:fi + n] = seg[np.arange(n), best] / (ac[:, 0] + 1e-9)
        pitch[fi:fi + n] = SR / (best + lag_lo)
        fi += n
        job_progress.tick(fi / nfr)
        buf = buf[n * FHOP:]
    p.stdout.close()
    p.wait()
    used = fi
    rms[used:] = rms[:used].min() if used else -100
    loud = rms.max() if used else 0

    def agg(a, how):
        a = a[: rows * per_row].reshape(rows, per_row)
        return getattr(np, how)(a, axis=1)

    floor = np.percentile(rms[:used], 20) if used else -60
    voiced = (harm > 0.45) & (rms > floor + 6)
    # sustained voicing: length of the voiced run each frame belongs to
    run = np.zeros(nfr, np.float32)
    i = 0
    while i < nfr:
        if voiced[i]:
            j = i
            while j < nfr and voiced[j]:
                j += 1
            run[i:j] = (j - i) * FHOP / SR
            i = j
        else:
            i += 1
    # pitch steadiness inside voiced frames
    lp = np.log2(np.maximum(pitch, 1))
    dp = np.abs(np.diff(lp, prepend=lp[:1]))
    steady = voiced & (dp < 0.06)
    # laughter-like: voiced bursts that pulse 3.5-7 times a second
    env = 10 ** (rms / 20)
    tl = {
        "rms": agg(rms, "mean"), "peak": agg(rms, "max"),
        "flux": agg(flux, "max"), "flux_mean": agg(flux, "mean"),
        "flat": agg(flat, "mean"), "voiced": agg(voiced.astype(np.float32), "mean"),
        "run": agg(run, "mean"), "steady": agg(steady.astype(np.float32), "mean"),
        "pitch": agg(np.where(voiced, pitch, 0), "max"), "env": env, "loudest": loud,
    }
    rows_env = env[: rows * per_row].reshape(rows, per_row)
    pulse = np.zeros(rows, np.float32)
    for r in range(2, rows - 2):
        e = rows_env[r - 2:r + 2].ravel()               # 2 s of envelope, 64 Hz
        e = e - e.mean()
        f = np.abs(np.fft.rfft(e)) ** 2
        fq = np.fft.rfftfreq(len(e), FHOP / SR)
        tot = f[(fq > 0.5) & (fq < 15)].sum() + 1e-12
        pulse[r] = f[(fq >= 3.5) & (fq <= 7)].sum() / tot
    tl["pulse"] = pulse
    log(f"    listened to {used * FHOP / SR / 60:.1f} min of sound")
    return tl

# ----------------------------------------------------------------- picture --


def video_timeline(src, dur, log=print, fast=None):
    """One small grey picture every 0.5 s: motion, scene cuts, flashes.
    Long videos (fast=True, default over 10 min) decode only keyframes, which
    is 5-10x quicker; the pictures in between repeat the last keyframe."""
    import numpy as np
    rows = int(math.ceil(dur / HOP)) + 1
    W, H = 160, 90
    motion = np.zeros(rows, np.float32)
    cut = np.zeros(rows, np.float32)
    bright = np.zeros(rows, np.float32)
    fast = dur > 600 if fast is None else fast
    pre = ["-skip_frame", "nokey"] if fast else []
    p = subprocess.Popen(["ffmpeg", "-v", "error", *pre, "-i", str(src), "-an", "-vf",
                          f"scale={W}:{H}:flags=fast_bilinear,fps={1 / HOP},format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    prev, prev_h, i = None, None, 0
    while i < rows:
        data = p.stdout.read(W * H)
        if len(data) < W * H:
            break
        f = np.frombuffer(data, np.uint8).astype(np.float32)
        h = np.histogram(f, 32, (0, 256))[0] / f.size
        bright[i] = f.mean()
        if prev is not None:
            m = np.abs(f - prev).mean()
            if fast and m == 0 and i:
                motion[i] = motion[i - 1]
            else:
                motion[i] = m
                cut[i] = 0.5 * np.abs(h - prev_h).sum()
        prev, prev_h = f, h
        i += 1
        job_progress.tick(i / rows)
    p.stdout.close()
    p.wait()
    flash = np.maximum(0, bright - _smooth(bright, 9))
    return {"motion": motion, "cut": cut, "flash": flash, "bright": bright}

# ------------------------------------------------------------ scoring --


def word_hits(words, rows, content):
    import numpy as np
    hype = np.zeros(rows, np.float32)
    laugh = np.zeros(rows, np.float32)
    talk = np.zeros(rows, np.float32)
    keys = HYPE_WORDS.get(content, []) + HYPE_WORDS["gameplay"][:12]
    for i, w in enumerate(words):
        r = min(rows - 1, int(w["start"] / HOP))
        t = w["text"].lower()
        talk[r] += 1
        if LAUGH_RE.search(t):
            laugh[r] += 1
        if t.endswith("!"):
            hype[r] += 0.5
        two = (t + " " + words[i + 1]["text"].lower()) if i + 1 < len(words) else t
        tt = re.sub(r"[^\w' ]", "", two)
        if any(tt.startswith(k) or re.sub(r"[^\w']", "", t) == k for k in keys):
            hype[r] += 1
    return hype, laugh, talk


def score_timeline(atl, vtl, words, content):
    import numpy as np
    rows = len(atl["rms"])
    vt = {k: (v[:rows] if len(v) >= rows else np.pad(v, (0, rows - len(v)))) for k, v in vtl.items()} \
        if vtl else {k: np.zeros(rows) for k in ("motion", "cut", "flash", "bright")}
    ctx = int(60 / HOP)                                     # compare with the last/next minute
    loud = np.clip(_z(atl["rms"], ctx), -3, 6)
    hits = np.clip(_z(atl["flux"], ctx), -3, 8)
    motion = np.clip(_z(vt["motion"], ctx), -3, 6)
    flash = np.clip(vt["flash"] / 12, 0, 3)
    hype, laugh_w, talk = word_hits(words, rows, content)
    hype = _smooth(hype, 5) * 5
    laugh_w = _smooth(laugh_w, 5) * 5
    voiced, run, steady = atl["voiced"], atl["run"], atl["steady"]
    # singing: lots of voicing, in long steady notes (speech is short syllables)
    sing = np.clip((voiced - 0.35) * 2, 0, 1) * np.clip((run - 0.18) * 4, 0, 1) \
        * np.clip(steady * 2.5, 0, 1)
    sing = _smooth(sing, int(6 / HOP))
    # crowd: noisy (applause / cheering), loud for the moment, many small hits
    crowd = np.clip(atl["flat"] * 6 - 0.4, 0, 2) * np.clip(loud, 0, None) \
        * np.clip(_z(atl["flux_mean"], ctx), 0, 4)
    crowd = _smooth(crowd, 3)
    # someone shouting: loud, voiced, high
    shout = np.clip(loud - 1, 0, None) * np.clip(voiced * 2, 0, 1) \
        * np.clip((atl["pitch"] - 180) / 150, 0, 1.5)
    laugh_a = np.clip((atl["pulse"] - 0.35) * 3, 0, 1) * np.clip(voiced * 2, 0, 1) \
        * np.clip(loud + 0.5, 0, 3)
    action = 0.45 * np.clip(hits, 0, None) + 0.25 * np.clip(loud, 0, None) \
        + 0.2 * np.clip(motion, 0, None) + 0.6 * flash + 0.3 * np.clip(_z(vt["cut"], ctx), 0, 3)
    action = _smooth(action, 3)
    speech = _smooth(np.clip(talk, 0, 4), int(4 / HOP))
    preach = np.clip(loud, 0, None) * np.clip(speech / 2, 0, 1) * (1 - np.clip(sing * 2, 0, 1)) \
        + 0.5 * crowd
    preach = _smooth(preach, int(4 / HOP))
    # with almost no talking, "laughter" from sound alone is usually game or
    # crowd noise, so trust it much less
    if len(words) < rows * HOP / 60 * 10:
        laugh_a = laugh_a * 0.2
    return {
        "action": action, "funny": _smooth(laugh_a * 1.5 + laugh_w, 3),
        "reaction": _smooth(shout * 1.5 + hype + crowd * 0.5, 3),
        "song": sing, "preaching": preach, "crowd": crowd, "talk": speech,
        "quiet": -np.clip(loud, -3, 3) - np.clip(hits, -3, 3) * 0.5,
        "voiced": voiced, "speechiness": speech,
    }

# ----------------------------------------------------------- content type --


def guess_content(sc, words, dur):
    import numpy as np
    wpm = len(words) / max(dur / 60, 0.1)
    sing_share = float((sc["song"] > 0.4).mean())
    act = float(np.percentile(sc["action"], 90))
    if sing_share > 0.2:
        return "church" if wpm > 25 else "music"
    if wpm < 40 and act > 1.2:
        return "gameplay"
    if wpm < 15:
        return "gameplay" if act > 0.8 else "music"
    return "talk"

# --------------------------------------------------------------- shaping --


def _snap(t, lo, hi, gaps, prefer):
    """Move a cut to the nearest pause between words (or quiet spot) in [lo, hi]."""
    ok = [g for g in gaps if lo <= g <= hi]
    return min(ok, key=lambda g: abs(g - prefer)) if ok else min(max(prefer, lo), hi)


def _runs(mask, min_len):
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i]:
            j = i
            while j < n and mask[j]:
                j += 1
            if j - i >= min_len:
                out.append((i, j))
            i = j
        else:
            i += 1
    return out


def candidates(sc, words, dur, kinds, n_want, clip_min, clip_max):
    """Peaks of the wanted kinds -> clip windows shaped like an editor would."""
    import numpy as np
    rows = len(sc["action"])
    gaps = [(words[i]["end"] + words[i + 1]["start"]) / 2 for i in range(len(words) - 1)
            if words[i + 1]["start"] - words[i]["end"] >= 0.3]
    quiet_rows = sc["quiet"]
    if not words:                                      # no speech: cut at quiet spots
        gaps = [i * HOP for i in range(1, rows - 1)
                if quiet_rows[i] >= quiet_rows[i - 1] and quiet_rows[i] >= quiet_rows[i + 1]]
    cands = []
    L = lambda f: max(clip_min, min(clip_max, f))
    for kind in kinds:
        s = sc.get(kind)
        if s is None or not len(s):
            continue
        if kind == "song":
            # each song is a run of singing; take its strongest stretch
            for a, b in _runs(s > 0.35, int(15 / HOP)):
                seg_len = (b - a) * HOP
                length = L(min(seg_len, clip_max))
                w = max(1, int(length / HOP))
                if b - a > w:
                    energy = np.convolve(s[a:b] + 0.3 * sc["crowd"][a:b], np.ones(w), "valid")
                    k = a + int(energy.argmax())
                else:
                    k = a
                st, en = k * HOP, min(dur, k * HOP + length)
                cands.append({"kind": kind, "peak": (st + en) / 2, "start": st, "end": en,
                              "score": float(s[a:b].mean()) * 3 + min(seg_len, 300) / 300,
                              "why": f"singing for {seg_len / 60:.1f} min"})
            continue
        if kind == "talk" and not words:
            continue
        thr = np.percentile(s, 92) if len(s) > 50 else s.max() * 0.6
        thr = max(thr, 0.6 if kind != "talk" else 0.3)
        sep = int(max(clip_min, 20) / HOP)
        order = np.argsort(s)[::-1]
        taken = []
        for i in order[: min(len(order), 4000)]:
            if s[i] < thr or len(taken) >= n_want * 4:
                break
            if any(abs(i - t) < sep for t in taken):
                continue
            taken.append(i)
            peak = i * HOP
            if kind in ("action", "reaction", "funny"):
                # build-up first, then the payoff and the reaction after it
                length = L(min(clip_max, max(clip_min, 28)))
                pre, post = 0.62 * length, 0.38 * length
            elif kind in ("crowd", "preaching"):
                # the line that got the response, then the response
                length = L(min(clip_max, max(clip_min, 40)))
                pre, post = 0.72 * length, 0.28 * length
            else:
                length = L((clip_min + clip_max) / 2)
                pre, post = 0.5 * length, 0.5 * length
            st, en = peak - pre, peak + post
            if st < 0:                       # near the start: keep the length, move later
                st, en = 0.0, min(dur, en - st)
            if en > dur:                     # near the end: move earlier
                st, en = max(0.0, st - (en - dur)), dur
            st = _snap(st, max(0, st - 3), max(0, min(peak - 2, st + 3)), gaps, st)
            en = _snap(en, max(peak + 2, en - 3), min(dur, en + 4), gaps, en)
            if en - st < min(clip_min, dur) * 0.8:
                continue
            what = {"action": "big sound hits / flashes / motion",
                    "reaction": "shouting / hype words / cheering",
                    "funny": "laughter", "crowd": "crowd or congregation response",
                    "preaching": "speaker building up with responses",
                    "talk": "dense speech"}[kind]
            cands.append({"kind": kind, "peak": peak, "start": round(st, 2), "end": round(en, 2),
                          "score": float(s[i]), "why": what})
    # strongest first, but no two overlapping and spread across the video
    for c in cands:
        c["norm"] = c["score"] / (max(x["score"] for x in cands if x["kind"] == c["kind"]) or 1)
        c["norm"] += {"action": 0.15, "song": 0.15, "funny": 0.1, "preaching": 0.1}.get(c["kind"], 0)
    cands.sort(key=lambda c: -c["norm"])
    picked = []
    for c in cands:
        if all(c["end"] <= p["start"] or c["start"] >= p["end"] for p in picked):
            picked.append(c)
    return picked

# ---------------------------------------------------------- AI pick (vision) --


def grab_frames(src, times, width=480):
    out = []
    for t in times:
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", str(src),
                            "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "6",
                            "-f", "image2pipe", "-vcodec", "mjpeg", "-"], capture_output=True)
        if r.stdout:
            out.append(base64.standard_b64encode(r.stdout).decode())
    return out


PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "full": {
            "type": "object",
            "properties": {
                "title": {"type": "string"}, "on_screen_title": {"type": "string"},
                "caption": {"type": "string"},
                "hashtags": {"type": "array", "items": {"type": "string"}},
                "music_mood": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "on_screen_title", "caption", "hashtags", "music_mood"],
            "additionalProperties": False,
        },
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "candidate": {"type": "integer"},
                    "start": {"type": "number"}, "end": {"type": "number"},
                    "moment": {"type": "string"},
                    "score": {"type": "integer"},
                    "title": {"type": "string"}, "on_screen_title": {"type": "string"},
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["candidate", "start", "end", "moment", "score", "title", "on_screen_title",
                             "caption", "hashtags"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["full", "clips"],
    "additionalProperties": False,
}

CONTENT_NOTES = {
    "gameplay": ("a gameplay recording or stream. Look for kills and eliminations (kill feed, "
                 "'ELIMINATED', hit markers, a body dropping), clutch plays, boss kills, wins, "
                 "big fails, funny glitches and the player's reaction. Skip menus, loading "
                 "screens, walking around and looting."),
    "church":   ("a church service or live stream (it may be in Twi, Ga, Ewe, English or a mix). "
                 "Look for the strongest praise & worship moments (a lead singer or choir at "
                 "full power, the congregation singing along), the most powerful lines of the "
                 "sermon, testimonies, prayer and altar-call moments, and the congregation "
                 "responding. Skip announcements, offering logistics, silence and sound checks."),
    "music":    "a music performance. Look for the best sung or played parts: the chorus, a "
                "high note, a solo, the crowd joining in.",
    "funny":    "a funny video. Look for the biggest laughs and the setup that leads to them.",
    "talk":     "a talking video (podcast, vlog, interview, preaching). Look for strong, "
                "quotable, standalone moments and funny bits.",
}


def ai_pick(src, cands, words, dur, content, n_clips, clip_min, clip_max, model, log=print,
            max_cands=12, language_note=""):
    """Claude looks at frames + words for each candidate and picks like an editor."""
    try:
        import anthropic
    except ImportError:
        return None
    cands = cands[:max_cands]
    if not cands:
        return None
    content_blocks = []
    intro = (f"You are a top social-media video editor. This {dur / 60:.0f}-minute video is "
             f"{CONTENT_NOTES.get(content, CONTENT_NOTES['talk'])}{language_note}\n\n"
             f"Software that listens to the sound and watches the picture found "
             f"{len(cands)} candidate moments. For each one you get three pictures (a few "
             f"seconds before the peak, at the peak, and just after) and the words spoken in "
             f"it (speech-to-text, may have mistakes, may be in a local language).\n")
    content_blocks.append({"type": "text", "text": intro})
    for i, c in enumerate(cands):
        a, b, p = c["start"], c["end"], c["peak"]
        said = " ".join(w["text"] for w in words if a <= w["start"] < b)[:900] or "(no speech)"
        content_blocks.append({"type": "text", "text":
                               f"\nCANDIDATE {i}: {a:.1f}s-{b:.1f}s, peak at {p:.1f}s. "
                               f"Detected: {c['why']}. Words: {said}"})
        for img in grab_frames(src, [max(a, p - 4), p, min(b - 0.5, p + 3)]):
            content_blocks.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/jpeg", "data": img}})
    content_blocks.append({"type": "text", "text": f"""
Pick the best {n_clips} moments for TikTok / Reels / Shorts, best first. Think like a
human editor: would a stranger scrolling stop for this? Skip candidates that are not
actually interesting (a loud menu, a sound check, background noise). For each pick:
- candidate: its number
- start / end in seconds: you may move them (within 15 s of the candidate) so the clip
  starts just before the action or the line begins and ends after the payoff or
  reaction. Keep it {clip_min}-{clip_max} seconds.
- moment: what happens, in a few words (e.g. "double kill with the sniper",
  "choir hits the high note", "pastor: 'your season has changed'")
- title (max 60 chars), on_screen_title (max 6 words, punchy), caption (1-2 short
  sentences with a call to action), 4-6 hashtags
Also give "full": packaging for the whole video (title max 70 chars, on_screen_title
max 6 words, a 2-4 sentence caption, 5-8 hashtags) and music_mood: 3 one-word moods
for background music that fits (e.g. epic, gospel, lofi).
Write titles and captions in English unless the words are clearly in another language
the audience speaks; Ghanaian / Nigerian expressions are welcome where they fit."""})
    try:
        client = anthropic.Anthropic()
        resp = client.beta.messages.create(
            model=model, max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": PICK_SCHEMA}},
            messages=[{"role": "user", "content": content_blocks}],
        )
        if resp.stop_reason == "refusal":
            log("    (Claude declined - using the strongest moments as they are)")
            return None
        plan = json.loads(next(b.text for b in resp.content if b.type == "text"))
    except Exception as e:
        msg = str(e).splitlines()[0][:160]
        if any(k in msg.lower() for k in ("auth", "api_key", "credential")):
            log("    (no Claude key - using the strongest moments as they are)")
        else:
            log(f"    (Claude request failed: {msg} - using the strongest moments as they are)")
        return None
    clips = []
    for c in plan.get("clips", [])[:n_clips]:
        i = c.get("candidate", -1)
        if not 0 <= i < len(cands):
            continue
        base = cands[i]
        a = max(0.0, base["start"] - 15, min(float(c["start"]), base["peak"] - 1))
        b = min(dur, base["end"] + 15, max(float(c["end"]), base["peak"] + 1))
        if b - a < min(clip_min, dur) * 0.6:
            a, b = base["start"], base["end"]
        if b - a > clip_max + 5:
            b = a + clip_max
        c.update(start=a, end=b, kind=base["kind"],
                 score=int(max(1, min(100, c.get("score") or base.get("pct", 70)))))
        if all(b <= x["start"] or a >= x["end"] for x in clips):
            clips.append(c)
    plan["clips"] = sorted(clips, key=lambda c: c["start"])
    return plan


TITLES = {
    "action": ("This moment was insane", "INSANE MOMENT", ["#gaming", "#clutch", "#gameplay"]),
    "funny": ("I couldn't stop laughing", "WAIT FOR IT", ["#funny", "#comedy", "#lol"]),
    "reaction": ("The reaction says it all", "THE REACTION", ["#reaction", "#hype"]),
    "song": ("Powerful worship moment", "PRAISE & WORSHIP", ["#worship", "#gospel", "#praise"]),
    "preaching": ("This word is for you", "THIS WORD IS FOR YOU", ["#sermon", "#church", "#faith"]),
    "crowd": ("The whole church responded", "THE CHURCH ERUPTED", ["#church", "#praise"]),
    "talk": ("You need to hear this", "LISTEN TO THIS", ["#motivation", "#viral"]),
}


def add_scores(cands):
    """0-100 score for each candidate, from how strong it is next to the best one."""
    top = max((c.get("norm", 0) for c in cands), default=0) or 1
    for c in cands:
        c["pct"] = int(round(55 + 44 * max(0.0, c.get("norm", 0)) / top))
    return cands


def plain_plan(cands, words, n_clips):
    """No AI: the strongest candidates with simple titles."""
    chosen = sorted(cands[:n_clips], key=lambda c: c["start"])
    clips = []
    for c in chosen:
        title, hook, tags = TITLES.get(c["kind"], TITLES["talk"])
        said = [w["text"] for w in words if c["start"] <= w["start"] < c["end"]]
        if said and c["kind"] in ("talk", "preaching"):
            first = " ".join(said[:10]).rstrip(",.") + ("..." if len(said) > 10 else "")
            title = first[:60]
        clips.append({"start": c["start"], "end": c["end"], "kind": c["kind"],
                      "moment": c["why"], "score": c.get("pct", 70),
                      "title": title, "on_screen_title": hook,
                      "caption": f"{title}. Follow for more!", "hashtags": tags + ["#fyp"]})
    return clips


def find(src, dur, words, content="auto", kinds=None, n_clips=3, clip_min=20, clip_max=60,
         use_ai=True, model="claude-sonnet-5-5", log=print, language_note="", visual=True):
    """Returns (plan_or_None, clips, content). plan has 'full' when Claude ran."""
    log("    listening for singing, crowd, laughter, shouting and action...")
    job_progress.part(0, 0.5)
    atl = audio_timeline(src, dur, log)
    job_progress.part(0.5, 0.9)
    vtl = None
    if visual:
        log("    watching for motion, scene changes and flashes...")
        vtl = video_timeline(src, dur, log)
    sc = score_timeline(atl, vtl, words, content if content != "auto" else "gameplay")
    if content == "auto":
        content = guess_content(sc, words, dur)
        log(f"    looks like: {content}")
        sc = score_timeline(atl, vtl, words, content)
    kinds = [k for k in (kinds or CONTENT_KINDS.get(content, CONTENT_KINDS["talk"])) if k in KINDS]
    cands = add_scores(candidates(sc, words, dur, kinds, n_clips, clip_min, clip_max))
    counts = {}
    for c in cands:
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
    log("    candidates: " + (", ".join(f"{v} {KINDS[k].split(' (')[0].lower()}"
                                       for k, v in counts.items()) or "none"))
    plan = None
    if use_ai and cands:
        log(f"    Claude is watching the top {min(len(cands), 12)} candidates to pick the best...")
        plan = ai_pick(src, cands, words, dur, content, n_clips, clip_min, clip_max, model,
                       log, language_note=language_note)
    if plan and plan["clips"]:
        return plan, plan["clips"], content
    return None, plain_plan(cands, words, n_clips), content
