"""
Background music suggestions from the web
=========================================
Searches ccMixter and Openverse (openverse.org) for Creative Commons
music, keeps only licences that allow use in a video posted on social media
(CC0, CC BY, CC BY-SA: no "NonCommercial", no "NoDerivatives"), and downloads
the one you pick. The credit line ("Music: Title by Artist, CC BY 4.0") is
added to every post caption, which these licences require.
"""

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openverse.org/v1/audio/"
UA = "AI-Social-Video-Editor/1.0 (+https://github.com/adamu3k/ai-social-video-editor)"
OK_LICENSES = {"cc0", "by", "by-sa", "pdm"}

# moods to try for each kind of video (several short searches work much
# better on Openverse than one long one)
MOODS = {
    "gameplay": ["epic", "action", "battle", "electronic", "dubstep", "rock"],
    "church":   ["gospel", "worship", "choir", "hymn", "piano", "inspirational"],
    "music":    ["acoustic", "piano", "inspirational", "ambient"],
    "funny":    ["funny", "comedy", "quirky", "ukulele"],
    "talk":     ["lofi", "chill", "ambient", "corporate", "acoustic"],
    "african":  ["afrobeat", "highlife", "african", "afro"],
}


def cache_dir():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    elif os.uname().sysname == "Darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    d = base / "ai-social-video-editor" / "music"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url, timeout=20, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == tries - 1:     # 4xx (e.g. rate limit): don't hammer
                raise
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
        time.sleep(1.5 * (i + 1))


def _license_name(lic, ver):
    if lic in ("cc0", "pdm"):
        return "CC0 (public domain)"
    return f"CC {lic.upper()} {ver or ''}".strip()


def _ccmixter(word, per_query):
    # small pages: one bad listing makes ccMixter fail the whole page (502)
    rows, ok = [], False
    for offset in range(0, per_query, 5):
        q = urllib.parse.urlencode({"f": "json", "tags": word, "limit": 5,
                                    "offset": offset, "lic": "by,sa"})
        try:
            rows += json.loads(_get(f"https://ccmixter.org/api/query?{q}", tries=2))
            ok = True
        except urllib.error.HTTPError:
            continue
    if not ok:
        raise RuntimeError("ccMixter is not answering")
    out = []
    for r in rows:
        lic_url = (r.get("license_url") or "").lower()
        if "-nc" in lic_url or "-nd" in lic_url or "sampling" in lic_url:
            continue
        mp3 = next((f for f in r.get("files", [])
                    if (f.get("download_url") or "").lower().endswith(".mp3")), None)
        if not mp3:
            continue
        ps = (mp3.get("file_format_info") or {}).get("ps") or "0:00"
        try:
            m, s = ps.split(":")[-2:]
            secs = int(m) * 60 + int(s)
        except ValueError:
            secs = 0
        lic = "by-sa" if "/by-sa/" in lic_url else "by"
        ver = re.search(r"/(\d\.\d)/", lic_url)
        out.append({"id": f"ccm{r.get('upload_id')}", "title": r.get("upload_name") or "Untitled",
                    "creator": r.get("user_real_name") or r.get("user_name") or "unknown artist",
                    "lic": lic, "ver": ver.group(1) if ver else "", "license_url": r.get("license_url") or "",
                    "page": r.get("file_page_url") or "", "url": mp3["download_url"],
                    "secs": secs, "source": "ccMixter"})
    return out


def _openverse(words, per_query):
    q = urllib.parse.urlencode({"q": " | ".join(words), "page_size": per_query,
                                "license_type": "commercial", "category": "music"})
    out = []
    for r in json.loads(_get(f"{API}?{q}")).get("results", []):
        out.append({"id": r["id"], "title": r.get("title") or "Untitled",
                    "creator": r.get("creator") or "unknown artist",
                    "lic": (r.get("license") or "").lower(), "ver": r.get("license_version") or "",
                    "license_url": r.get("license_url") or "", "page": r.get("foreign_landing_url") or "",
                    "url": r.get("url"), "secs": round((r.get("duration") or 0) / 1000),
                    "source": f"Openverse/{r.get('source') or r.get('provider') or ''}"})
    return out


def search(words, per_query=12, limit=12, min_secs=30, max_secs=600):
    """words: list of search words. Returns tracks (dicts), best mix of moods first.
    Results are cached for a day (Openverse allows only a few searches a day)."""
    words = [w.strip().lower() for w in words if w.strip()][:6]
    key = hashlib.sha1("|".join(words).encode()).hexdigest()[:12]
    cache = cache_dir() / f"search_{key}.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
        return json.loads(cache.read_text(encoding="utf-8"))
    raw, errors = [], []
    for w in words[:4]:
        try:
            raw += [dict(t, mood=w) for t in _ccmixter(w, per_query)]
        except Exception as e:
            errors.append(f"ccMixter: {e}")
    if len(raw) < limit:
        try:
            raw += [dict(t, mood=words[0] if words else "") for t in _openverse(words, 20)]
        except Exception as e:
            errors.append(f"Openverse: {e}")
    seen, out = set(), []
    for t in raw:
        if t["lic"] not in OK_LICENSES or not t.get("url") or t["url"] in seen:
            continue
        if t["secs"] and not (min_secs <= t["secs"] <= max_secs):
            continue
        seen.add(t["url"])
        t["title"], t["creator"] = t["title"].strip(), t["creator"].strip()
        t["license"] = _license_name(t["lic"], t["ver"])
        t["credit"] = f'Music: "{t["title"]}" by {t["creator"]} ({t["license"]})'
        out.append(t)
    if not out and errors:
        raise RuntimeError("; ".join(errors))
    by_mood = {}
    for t in out:
        by_mood.setdefault(t["mood"], []).append(t)
    mixed = []
    while any(by_mood.values()) and len(mixed) < limit:
        for m in list(by_mood):
            if by_mood[m] and len(mixed) < limit:
                mixed.append(by_mood[m].pop(0))
    if mixed:
        cache.write_text(json.dumps(mixed), encoding="utf-8")
    return mixed


def suggest(content="talk", extra_words=()):
    words = [w for w in extra_words if w][:2] + MOODS.get(content, MOODS["talk"])
    return search(list(dict.fromkeys(w.lower() for w in words)))


def download(track):
    """Saves the track in the cache folder and returns its path."""
    ext = Path(urllib.parse.urlparse(track["url"]).path).suffix.lower()
    if ext not in (".mp3", ".ogg", ".wav", ".flac", ".m4a", ".oga"):
        ext = ".mp3"
    name = re.sub(r"[^\w\- ]+", "", track["title"])[:40].strip() or "music"
    h = hashlib.sha1(track["url"].encode()).hexdigest()[:8]
    path = cache_dir() / f"{name}_{h}{ext}"
    if not path.exists() or path.stat().st_size < 10000:
        data = _get(track["url"], timeout=120)
        if len(data) < 10000:
            raise RuntimeError("the music download was empty - try another track")
        path.write_bytes(data)
    path.with_suffix(".credit.txt").write_text(track["credit"], encoding="utf-8")
    return str(path)


def credit_for(path):
    """The credit line saved next to a downloaded track, or ''."""
    try:
        return Path(path).with_suffix(".credit.txt").read_text(encoding="utf-8").strip()
    except Exception:
        return ""


if __name__ == "__main__":
    import sys
    for t in suggest(sys.argv[1] if len(sys.argv) > 1 else "talk"):
        print(f"{t['secs']:4d}s  {t['mood']:10s} {t['title'][:40]:40s} {t['creator'][:20]:20s} {t['license']}")
