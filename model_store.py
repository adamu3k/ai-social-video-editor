"""
The AI models the app uses, and the Download buttons for them.

Every model still downloads by itself the first time it's needed; this lets
you fetch them beforehand (Settings > AI models, or the tick box in the
Windows installer), one after another, with progress. Whisper models go in the
Hugging Face cache, the others in the app's cache folder: the same places the
editor looks in. Stopping half way is safe, just press Download again.
"""
import threading
import time
from pathlib import Path

import ghana_asr
import languages
import voiceover

# id -> (name, what it's for, download size in bytes, Hugging Face repo)
MODELS = {
    "whisper-small": ("Whisper Balanced", "Speech to text for captions, most languages. Used by default",
                      486_000_000, "Systran/faster-whisper-small"),
    "voice": ("AI voices (Kokoro)", "12 voices for voiceovers", 120_600_000, None),
    "whisper-base": ("Whisper Fast", "Quicker, less accurate captions",
                     148_000_000, "Systran/faster-whisper-base"),
    "whisper-medium": ("Whisper Best", "The most accurate captions, slow without a strong graphics card",
                       1_530_600_000, "Systran/faster-whisper-medium"),
    "akan": ("Twi / Akan", "Speech to text for Twi (Ghana NLP)", 1_621_700_000, languages.AKAN_MODEL),
    "khaya": ("Ga, Ewe, Fante, Dangme, Nzema", "Speech to text for these languages (Khaya AI)",
              609_510_000, None),
}
NEEDED = ("whisper-small", "voice")       # enough to make videos with the normal settings

_lock = threading.Lock()
_queue = []
_state = {"current": "", "errors": {}, "running": False}


def _repo_dir(repo):
    from huggingface_hub import constants
    return Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--"))


def _size(folder, pattern="*"):
    total = 0
    for f in folder.glob(pattern) if folder.exists() else ():
        try:
            total += f.stat().st_size
        except OSError:                   # renamed while we looked
            pass
    return total


def is_ready(mid):
    if mid == "voice":
        return voiceover.is_ready()
    if mid == "khaya":
        d = ghana_asr.model_dir()
        return all((d / n).exists() for n in ghana_asr.FILES)
    snaps = _repo_dir(MODELS[mid][3]) / "snapshots"
    return any((s / "model.bin").exists() and (s / "config.json").exists()
               and (s / "tokenizer.json").exists() for s in snaps.glob("*"))


def _got(mid):
    if mid == "voice":
        return _size(voiceover.cache_dir())
    if mid == "khaya":
        return _size(ghana_asr.model_dir())
    return _size(_repo_dir(MODELS[mid][3]) / "blobs")


def _fetch(mid):
    quiet = lambda *a: None
    if mid == "voice":
        voiceover.ensure_model(quiet)
    elif mid == "khaya":
        ghana_asr.ensure_model(quiet)
    else:
        from faster_whisper.utils import download_model
        download_model(MODELS[mid][3])


def _work():
    while True:
        with _lock:
            if not _queue:
                _state.update(current="", running=False)
                return
            mid = _queue.pop(0)
            _state["current"] = mid
        for attempt in range(3):          # a short internet drop shouldn't end it
            try:
                _fetch(mid)
                if not is_ready(mid):
                    raise RuntimeError("the download is incomplete")
                break
            except Exception as e:
                if attempt == 2:
                    _state["errors"][mid] = f"{e}".strip()[:300] or type(e).__name__
                else:
                    time.sleep(5)


def start(ids):
    """Queue models to download. Ones already here or already queued are skipped."""
    unknown = [i for i in ids if i not in MODELS]
    if unknown:
        return {"ok": False, "error": "Unknown model: " + ", ".join(map(str, unknown))}
    todo = [i for i in ids if not is_ready(i)]
    with _lock:
        for mid in todo:
            _state["errors"].pop(mid, None)
            if mid != _state["current"] and mid not in _queue:
                _queue.append(mid)
        if _queue and not _state["running"]:
            _state["running"] = True
            threading.Thread(target=_work, daemon=True).start()
    return {"ok": True}


def status():
    with _lock:
        cur, queued, running = _state["current"], list(_queue), _state["running"]
        errors = dict(_state["errors"])
    out = []
    for mid, (name, about, size, _repo) in MODELS.items():
        ready = mid != cur and is_ready(mid)
        st = ("ready" if ready else "downloading" if mid == cur else "queued" if mid in queued
              else "error" if mid in errors else "missing")
        pct = min(99, int(100 * _got(mid) / size)) if st == "downloading" else 0
        out.append({"id": mid, "name": name, "about": about, "mb": round(size / 1e6), "state": st,
                    "pct": pct, "error": errors.get(mid, ""), "needed": mid in NEEDED})
    return {"models": out, "running": running}
