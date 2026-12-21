"""How far the current job is, for the progress bar.

The editor lists its steps with a weight each (about how long the step takes, in
seconds of work per second of video), and reports how much of the step is done.
One job runs at a time, so one shared state is enough."""
import threading

_lock = threading.Lock()
_s = {}


def reset():
    with _lock:
        _s.clear()
        _s.update(steps=[], cur=-1, frac=0.0, lo=0.0, hi=1.0, pct=0.0, note="")


reset()


def plan(steps):
    """steps: [(name, label, weight)] in the order they will run."""
    reset()
    with _lock:
        _s["steps"] = [[n, label, max(0.0, float(w))] for n, label, w in steps]


def weigh(name, weight):
    """A better guess of a step's weight, once it is known."""
    with _lock:
        for s in _s["steps"]:
            if s[0] == name:
                s[2] = max(0.0, float(weight))


def start(name):
    with _lock:
        for i, s in enumerate(_s["steps"]):
            if s[0] == name:
                _s.update(cur=i, frac=0.0, lo=0.0, hi=1.0, note="")


def part(lo, hi, note=""):
    """The next ticks (0-1) cover only lo..hi of the step (one file of many)."""
    with _lock:
        _s.update(lo=lo, hi=hi, frac=max(_s["frac"], min(1.0, lo)), note=note)


def tick(f):
    """f: how much of the step (or of its current part) is done, 0-1."""
    with _lock:
        f = min(1.0, max(0.0, f))
        _s["frac"] = max(_s["frac"], min(1.0, _s["lo"] + (_s["hi"] - _s["lo"]) * f))


def snapshot():
    """{pct: whole job 0-99.9, text: what is happening now}. Never goes back."""
    with _lock:
        steps, cur = _s["steps"], _s["cur"]
        if cur < 0 or not steps:
            return {"pct": 0.0, "text": "Getting ready..."}
        total = sum(s[2] for s in steps) or 1.0
        done = sum(s[2] for s in steps[:cur]) + steps[cur][2] * _s["frac"]
        _s["pct"] = max(_s["pct"], min(99.9, 100 * done / total))
        note = f" ({_s['note']})" if _s["note"] else ""
        return {"pct": round(_s["pct"], 1),
                "text": f"{steps[cur][1]}{note}: {int(100 * _s['frac'])}%"}
