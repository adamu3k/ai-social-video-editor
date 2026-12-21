"""
Ga, Ewe, Fante, Dangme, Nzema (and Twi) speech-to-text
======================================================
Runs Khaya AI's DONDO Southern Ghana model
(KhayaAI/w2v-bert-ada_ewe_fat_fra_gaa_nzi_twi_en, Apache-2.0, by Paul Azunre,
Naafi Ibrahim, Joel Budu and Lawrence Adu-Gyamfi; arXiv:2607.21540) through
ONNX Runtime, so no PyTorch is needed. The model was converted to ONNX and
shrunk to 8-bit (about 4x smaller, same output in our checks) and is
downloaded once, the first time you use one of these languages.

The model is told which language to listen for (one model, many languages).
It was trained mostly on read Bible text, so church speech suits it well;
casual talk and loud music make it less accurate.
"""

import json
import os
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import job_progress

MODEL_URL = ("https://github.com/adamu3k/ai-social-video-editor/releases/download/"
             "models-v1/{name}")
FILES = ("khaya_int8.onnx", "khaya_vocab.json")
LANGUAGE_MAP = {"Adangme": 0, "Akuapem Twi": 1, "Asante Twi": 2, "Ewe": 5, "African English": 6,
                "Fante": 7, "French": 8, "Ga": 9, "Nzema": 24}
SR = 16000


def model_dir():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    d = base / "ai-social-video-editor" / "models" / "khaya-dondo-v1"
    d.mkdir(parents=True, exist_ok=True)
    return d


_download_lock = threading.Lock()


def ensure_model(log=print):
    with _download_lock:
        return _ensure_model(log)


def _ensure_model(log):
    d = model_dir()
    for name in FILES:
        dest = d / name
        if dest.exists() and dest.stat().st_size > 1000:
            continue
        url = MODEL_URL.format(name=name)
        log(f"    downloading {name} (once) ...")
        tmp = dest.with_suffix(dest.suffix + ".part")
        req = urllib.request.Request(url, headers={"User-Agent": "AI-Social-Video-Editor"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, -10
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                pct = int(got * 100 / total) if total else 0
                if total and pct >= last + 10:
                    log(f"      {pct}% of {total / 1e6:.0f} MB")
                    last = pct
        tmp.replace(dest)
    return d


def _assets():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets"


def features(audio):
    """Same numbers as transformers' SeamlessM4TFeatureExtractor (Kaldi-style
    80-bin log-mel, per-bin normalised, two frames stacked -> 160 values)."""
    import numpy as np
    fb = np.load(_assets() / "khaya_fbank.npz")
    mel, window = fb["mel"], fb["window"]
    x = audio.astype(np.float64) * 32768.0
    n = 1 + (len(x) - 400) // 160 if len(x) >= 400 else 0
    if n <= 0:
        return np.zeros((0, 160), np.float32)
    idx = np.arange(n)[:, None] * 160 + np.arange(400)[None, :]
    fr = x[idx]
    fr = fr - fr.mean(axis=1, keepdims=True)                       # remove DC
    fr = np.concatenate([fr[:, :1] * (1 - 0.97), fr[:, 1:] - 0.97 * fr[:, :-1]], axis=1)
    fr = fr * window
    spec = np.abs(np.fft.rfft(fr, 512, axis=1)) ** 2               # (n, 257)
    feats = np.log(np.maximum(spec @ mel, 1.192092955078125e-07))   # (n, 80)
    feats = (feats - feats.mean(0)) / np.sqrt(feats.var(0, ddof=1) + 1e-7)
    n2 = (len(feats) // 2) * 2
    return feats[:n2].reshape(n2 // 2, 160).astype(np.float32)


def _with_language(feats, lang_id):
    import numpy as np
    pre = np.zeros((1, feats.shape[1]), np.float32)
    pre[0, lang_id % feats.shape[1]] = 1.0
    return np.concatenate([pre, feats], axis=0)


def _chunks(audio, target=20.0, lo=12.0, hi=28.0):
    """Split long audio at the quietest point between lo and hi seconds."""
    import numpy as np
    out, start, n = [], 0, len(audio)
    hop = SR // 50                                               # 20 ms
    while n - start > hi * SR:
        a, b = start + int(lo * SR), start + int(hi * SR)
        seg = audio[a:b]
        m = len(seg) // hop
        e = (seg[: m * hop].reshape(m, hop) ** 2).mean(axis=1)
        e = np.convolve(e, np.ones(10) / 10, "same")           # 200 ms smoothing
        cut = a + int(e.argmin()) * hop
        out.append((start, cut))
        start = cut
    out.append((start, n))
    return out


def transcribe(src, language="Ga", log=print):
    """Video/audio file -> [{start, end, text}] words."""
    import numpy as np
    import onnxruntime as ort
    if language not in LANGUAGE_MAP:
        raise ValueError(f"the Southern Ghana model doesn't know {language}")
    d = ensure_model(log)
    vocab = json.loads((d / "khaya_vocab.json").read_text(encoding="utf-8"))
    inv = {v: k for k, v in vocab.items()}
    blank = vocab.get("[PAD]", 37)
    sep = vocab.get("|", 0)
    skip = {blank, vocab.get("<s>", -1), vocab.get("</s>", -1), vocab.get("[UNK]", -1)}
    so = ort.SessionOptions()
    so.intra_op_num_threads = max(1, (os.cpu_count() or 2) - 1)
    sess = ort.InferenceSession(str(d / "khaya_int8.onnx"), so, providers=["CPUExecutionProvider"])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True).stdout
    audio = np.frombuffer(raw, np.float32)
    words, total = [], len(audio) / SR
    lang_id = LANGUAGE_MAP[language]
    done_at = 0
    for a, b in _chunks(audio):
        job_progress.tick(a / max(len(audio), 1))
        seg = audio[a:b]
        if len(seg) < SR * 0.5 or np.sqrt((seg ** 2).mean()) < 1e-3:
            continue
        f = _with_language(features(seg), lang_id)
        logits = sess.run(None, {"input_features": f[None]})[0][0]
        ids = logits.argmax(-1)
        sec = (len(seg) / SR) / len(ids)                         # seconds per output frame
        cur, cur_s, cur_e, prev = "", None, None, None
        for i, t in enumerate(ids):
            if t != prev and t not in skip:
                if t == sep:
                    if cur:
                        words.append({"start": a / SR + cur_s, "end": a / SR + cur_e, "text": cur})
                    cur, cur_s = "", None
                else:
                    ch = inv.get(int(t), "")
                    if ch not in ("[", "]"):
                        cur += ch
                        cur_s = i * sec if cur_s is None else cur_s
                        cur_e = (i + 1) * sec
            elif t == prev and t not in skip and t != sep and cur:
                cur_e = (i + 1) * sec
            prev = t
        if cur:
            words.append({"start": a / SR + cur_s, "end": a / SR + cur_e, "text": cur})
        if b / SR - done_at > 120:
            log(f"      {b / SR / 60:.0f} of {total / 60:.0f} min")
            done_at = b / SR
    # neat sentence-ish capitals for captions
    for i, w in enumerate(words):
        if i == 0 or words[i - 1]["end"] < w["start"] - 0.8:
            w["text"] = w["text"][:1].upper() + w["text"][1:]
    return words
