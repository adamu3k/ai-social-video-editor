"""
Voiceovers with Kokoro TTS (Kokoro-82M, Apache-2.0), run on this PC with onnxruntime.

The model (92 MB, 8-bit) and the voices (28 MB) are downloaded the first time a
voiceover is made and kept in the app's cache folder. No account or key is needed.
"""
import json
import os
import sys
import threading
import urllib.request
import wave
from pathlib import Path

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{name}"
FILES = {"kokoro-v1.0.int8.onnx": 88_000_000, "voices-v1.0.bin": 26_000_000}

# voice id -> (label, kokoro language code)
VOICES = {
    "am_michael": ("Michael - American man, warm", "en-us"),
    "am_echo": ("Echo - American man, cinematic", "en-us"),
    "am_fenrir": ("Fenrir - American man, deep hype", "en-us"),
    "am_puck": ("Puck - American man, upbeat", "en-us"),
    "af_heart": ("Heart - American woman, warm", "en-us"),
    "af_bella": ("Bella - American woman, bright", "en-us"),
    "af_nicole": ("Nicole - American woman, soft", "en-us"),
    "bm_george": ("George - British man, narrator", "en-gb"),
    "bm_fable": ("Fable - British man, storyteller", "en-gb"),
    "bf_emma": ("Emma - British woman, clear", "en-gb"),
    "ef_dora": ("Dora - Spanish woman", "es"),
    "ff_siwis": ("Siwis - French woman", "fr-fr"),
}
DEFAULT_VOICE = "am_michael"

MODES = {"none": "No voiceover",
         "hook": "Read each video's hook at the start",
         "script": "Read my own script over the full video (shorts get their hook read)"}


def cache_dir():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "ai-social-video-editor" / "models" / "kokoro-v1.0"


def is_ready():
    d = cache_dir()
    return all((d / n).exists() and (d / n).stat().st_size > size for n, size in FILES.items())


_download_lock = threading.Lock()


def ensure_model(log=print):
    with _download_lock:
        return _ensure_model(log)


def _ensure_model(log):
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, size in FILES.items():
        f = d / name
        if f.exists() and f.stat().st_size > size:
            continue
        log(f"    downloading the voice model {name} (first time only)...")
        tmp = f.with_suffix(f.suffix + ".part")
        req = urllib.request.Request(MODEL_URL.format(name=name),
                                     headers={"User-Agent": "ai-social-video-editor"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as out:
            total = int(r.headers.get("Content-Length") or 0)
            got, last = 0, -10
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                pct = int(100 * got / total) if total else 0
                if pct >= last + 10:
                    log(f"      {pct}%")
                    last = pct
        tmp.replace(f)
    return d


_engine = None


def _kokoro(log=print):
    global _engine
    if _engine is None:
        d = ensure_model(log)
        from kokoro_onnx import Kokoro
        _engine = Kokoro(str(d / "kokoro-v1.0.int8.onnx"), str(d / "voices-v1.0.bin"))
    return _engine


def speakable(text):
    """Banner text is often ALL CAPS with emoji: make it something to read aloud."""
    t = " ".join((text or "").replace("#", " ").split())
    t = "".join(ch for ch in t if ch.isalnum() or ch in " ,.!?'’-:&%$")
    if t.isupper():
        t = t.capitalize()
    return t.strip()


def synth(text, out_path, voice=DEFAULT_VOICE, speed=1.0, log=print):
    """Write a 24 kHz mono WAV of `text` read by `voice`. Returns its length in seconds."""
    text = speakable(text)
    if not text:
        raise ValueError("nothing to read")
    voice = voice if voice in VOICES else DEFAULT_VOICE
    k = _kokoro(log)
    samples, sr = k.create(text, voice=voice, speed=float(speed), lang=VOICES[voice][1])
    import numpy as np
    pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return len(pcm) / sr


def choices():
    return {"voices": {k: v[0] for k, v in VOICES.items()}, "modes": MODES,
            "default": DEFAULT_VOICE}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Make a voiceover WAV with Kokoro")
    ap.add_argument("text")
    ap.add_argument("out")
    ap.add_argument("--voice", default=DEFAULT_VOICE, choices=list(VOICES))
    a = ap.parse_args()
    print(json.dumps({"seconds": round(synth(a.text, a.out, a.voice), 2)}))
