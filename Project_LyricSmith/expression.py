"""Phase A expression rules: make the sung line less robotic.

Only touches what goes INTO WORLD: pitch curve (cents), note timing, per-frame volume (dB),
and breaths. All numbers come from expression.json (see DEFAULTS / LIMITS below).
Used by sing_world.py when --expression on (default). numpy + scipy only.

Frames are WORLD frames: 5 ms, FPS = 200.
"""
import copy, json, os
import numpy as np
from scipy import signal

FPS = 200.0
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "expression.json")
LIGHT_HELD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "expr_light_held.json")   # --expression light

DEFAULTS = {
    "scoop":    {"on": True, "cents_min": 30, "cents_max": 80, "ms_min": 60, "ms_max": 120},
    "drift":    {"on": True, "min_note_ms": 300, "cents_min": 5, "cents_max": 15},
    "jitter":   {"on": True, "cents_min": 2, "cents_max": 5, "lowpass_hz": 25},
    "vibrato":  {"on": True, "min_note_ms": 400, "start_frac": 0.4, "rate_min": 5.0, "rate_max": 6.0,
                 "depth_cents": 30, "ramp_frac": 0.35},
    "glide":    {"on": True, "ms_min": 40, "ms_max": 80},
    "release":  {"on": True, "fall_cents_min": 20, "fall_cents_max": 40, "fall_ms": 150,
                 "fade_ms": 100, "fade_db": -12},
    "breath":   {"on": True, "min_gap_s": 0.12, "max_len_s": 0.25, "level_db": -28, "sample": None},
    "dynamics": {"on": True, "start_db": -3, "peak_db": 2, "end_db": -1.5},
    "humanize": {"on": True, "ms_min": 10, "ms_max": 25},
    "gamaka":   {"step_st": 2, "width_frac": 0.3},
    "phrase_gap_s": 0.1,
}

# safe range per number: (section, key) -> (lo, hi). Values outside are clamped.
LIMITS = {
    ("scoop", "cents_min"): (0, 80), ("scoop", "cents_max"): (0, 80),
    ("scoop", "ms_min"): (20, 120), ("scoop", "ms_max"): (20, 120),
    ("drift", "min_note_ms"): (300, 2000), ("drift", "cents_min"): (0, 15), ("drift", "cents_max"): (0, 15),
    ("jitter", "cents_min"): (0, 5), ("jitter", "cents_max"): (0, 5), ("jitter", "lowpass_hz"): (5, 60),
    ("vibrato", "min_note_ms"): (400, 3000), ("vibrato", "start_frac"): (0.4, 0.9),
    ("vibrato", "rate_min"): (5.0, 6.0), ("vibrato", "rate_max"): (5.0, 6.0),
    ("vibrato", "depth_cents"): (0, 30), ("vibrato", "ramp_frac"): (0.05, 0.6),
    ("glide", "ms_min"): (40, 80), ("glide", "ms_max"): (40, 80),
    ("release", "fall_cents_min"): (0, 40), ("release", "fall_cents_max"): (0, 40),
    ("release", "fall_ms"): (50, 300), ("release", "fade_ms"): (20, 100), ("release", "fade_db"): (-30, 0),
    ("breath", "min_gap_s"): (0.05, 2.0), ("breath", "max_len_s"): (0.05, 0.4),
    ("breath", "level_db"): (-40, -15),
    ("dynamics", "start_db"): (-3, 3), ("dynamics", "peak_db"): (-3, 3), ("dynamics", "end_db"): (-3, 3),
    ("humanize", "ms_min"): (0, 25), ("humanize", "ms_max"): (0, 25),
    ("gamaka", "step_st"): (0.5, 3), ("gamaka", "width_frac"): (0.1, 0.6),
}


# ---------- config ----------
def load_config(path=None):
    """expression.json -> dict. Missing file/keys = DEFAULTS; numbers clamped to LIMITS;
    each *_min <= *_max. Returns (cfg, notes) where notes lists what was fixed."""
    cfg, notes = copy.deepcopy(DEFAULTS), []
    path = path or CONFIG
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            user = json.load(f)
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    else:
        notes.append(f"{path} not found, using built-in defaults")
    for (sec, key), (lo, hi) in LIMITS.items():
        v = cfg[sec][key]
        if not lo <= v <= hi:
            cfg[sec][key] = min(hi, max(lo, v))
            notes.append(f"{sec}.{key}={v} clamped to {cfg[sec][key]}")
    for sec, d in cfg.items():
        if not isinstance(d, dict):
            continue
        for key in [k for k in d if k.endswith("_min")]:
            mx = key[:-4] + "_max"
            if mx in d and d[key] > d[mx]:
                d[key], d[mx] = d[mx], d[key]
                notes.append(f"{sec}.{key} > {mx}, swapped")
    s = cfg["breath"].get("sample")
    if s and not os.path.isabs(s):
        cfg["breath"]["sample"] = os.path.join(os.path.dirname(os.path.abspath(path)), s)
    cfg["phrase_gap_s"] = float(min(1.0, max(0.05, cfg["phrase_gap_s"])))
    return cfg, notes


class Expr:
    """Expression settings + its own random stream (seeded, separate from the renderer's)."""

    def __init__(self, cfg, seed=1, gamaka=False):
        self.cfg, self.gamaka = cfg, gamaka
        self.rng = np.random.default_rng([abs(int(seed)), 0xE5])
        self.stats = dict(scoops=0, drifts=0, vibratos=0, glides=0, releases=0, gamakas=0,
                          breaths=0, phrases=0, shifted=0)

    def summary(self):
        return " | ".join(f"{k} {v}" for k, v in self.stats.items())


# ---------- helpers ----------
def _u(rng, lo, hi):
    return float(rng.uniform(lo, hi)) if hi > lo else float(lo)


def _smooth(x, n):
    if n < 2 or len(x) < 2:
        return x
    k = np.ones(n) / n
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")


def _smoothstep(p):
    p = np.clip(p, 0, 1)
    return p * p * (3 - 2 * p)


def phrases(syls, gap_s):
    """Index runs of syllables; a new phrase starts after a time gap >= gap_s
    (that is where '|' or '...' put a pause inside a line)."""
    runs = [[0]] if syls else []
    for i in range(1, len(syls)):
        p = syls[i - 1]
        if syls[i]["start_s"] - (p["start_s"] + p["dur_s"]) >= gap_s:
            runs.append([])
        runs[-1].append(i)
    return runs


def phrase_ends(syls, gap_s):
    return {r[-1] for r in phrases(syls, gap_s)}


# ---------- 9. timing ----------
def humanize(syls, cfg, rng, stats=None):
    """Copies of syls with note starts moved +-ms_min..ms_max ms (random sign).
    Joined notes: the border moves (previous note gets longer/shorter, nothing overlaps).
    After a gap: only the start moves. Note ends stay. |shift| <= 30 % of the notes involved."""
    h = cfg["humanize"]
    out = [dict(e) for e in syls]
    if not h["on"]:
        return out
    for i, e in enumerate(out):
        dt = _u(rng, h["ms_min"], h["ms_max"]) / 1000 * (1 if rng.random() < 0.5 else -1)
        lim = 0.3 * e["dur_s"]
        joined = False
        if i > 0:
            p = out[i - 1]
            joined = abs(p["start_s"] + p["dur_s"] - e["start_s"]) < 0.002
            if joined:
                lim = min(lim, 0.3 * p["dur_s"])
            else:                                       # after a gap: never before the previous end
                lim = min(lim, e["start_s"] - (p["start_s"] + p["dur_s"])) if dt < 0 else lim
        dt = float(np.clip(dt, -lim, lim))
        if e["start_s"] + dt < 0:
            dt = -e["start_s"]
        end = e["start_s"] + e["dur_s"]
        e["start_s"] = e["start_s"] + dt
        e["dur_s"] = end - e["start_s"]
        if joined:
            out[i - 1]["dur_s"] = e["start_s"] - out[i - 1]["start_s"]
        e["_dt"] = dt
        if stats is not None and dt:
            stats["shifted"] += 1
    return out


# ---------- pitch parts (all in cents, per frame) ----------
def pitch_parts(syls, offs, cores, N, cfg, rng, gamaka=False, stats=None):
    """-> dict name -> cents[N]. 'shape' parts (scoop, release, gamaka) go into the note before
    the bridges; 'life' parts (drift, jitter, vibrato) are added on top of the whole curve."""
    st = stats if stats is not None else {}
    z = {k: np.zeros(N) for k in ("scoop", "drift", "jitter", "vibrato", "release", "gamaka")}
    ends = phrase_ends(syls, cfg["phrase_gap_s"])
    sc, dr, vb, rl, gm = cfg["scoop"], cfg["drift"], cfg["vibrato"], cfg["release"], cfg["gamaka"]
    for i, (e, o, (c0, c1)) in enumerate(zip(syls, offs, cores)):
        n = c1 - c0
        if n < 2:
            continue
        k = np.arange(n)
        prev = syls[i - 1] if i > 0 else None
        same_word = prev is not None and prev.get("wid") == e.get("wid")
        # 1. scoop: from below, only at a word start, not on a repeated note
        if sc["on"] and not (prev is not None and prev["note"] == e["note"]) \
                and not (same_word and cfg["glide"]["on"]) \
                and e["dur_s"] * 1000 >= sc.get("min_note_ms", 0):      # key absent = every note (old)
            c = _u(rng, sc["cents_min"], sc["cents_max"])
            L = min(int(round(_u(rng, sc["ms_min"], sc["ms_max"]) / 1000 * FPS)), max(2, int(n * 0.6)))
            p = np.arange(L) / L
            z["scoop"][c0:c0 + L] = -c * (0.5 + 0.5 * np.cos(np.pi * p))
            st["scoops"] = st.get("scoops", 0) + 1
        # 2. drift: slow wander on long notes, zero at the edges
        if dr["on"] and e["dur_s"] * 1000 > dr["min_note_ms"] and n >= 8:
            w = np.cumsum(rng.standard_normal(n))
            w -= np.linspace(w[0], w[-1], n)
            w = _smooth(w, 30)
            edge = np.minimum(1, np.minimum(k, n - 1 - k) / 6)
            w = w * edge
            z["drift"][c0:c1] = w / (np.abs(w).max() + 1e-9) * _u(rng, dr["cents_min"], dr["cents_max"])
            st["drifts"] = st.get("drifts", 0) + 1
        # 4. late vibrato on long notes
        if vb["on"] and e["dur_s"] * 1000 > vb["min_note_ms"]:
            tt = (np.arange(c0, c1) - o) / FPS
            d0 = vb["start_frac"] * e["dur_s"]
            ramp = np.clip((tt - d0) / max(0.05, vb["ramp_frac"] * e["dur_s"]), 0, 1)
            tail = np.clip((n - k) / 4, 0, 1)
            rate = _u(rng, vb["rate_min"], vb["rate_max"])
            z["vibrato"][c0:c1] = (tt >= d0) * ramp * tail * vb["depth_cents"] * \
                np.sin(2 * np.pi * rate * np.maximum(0, tt - d0))
            if (tt >= d0).any():
                st["vibratos"] = st.get("vibratos", 0) + 1
        # 6. release: phrase-end note falls at the very end
        if rl["on"] and i in ends:
            L = min(n, int(round(rl["fall_ms"] / 1000 * FPS)))
            p = (np.arange(L) + 1) / L
            z["release"][c1 - L:c1] = -_u(rng, rl["fall_cents_min"], rl["fall_cents_max"]) * _smoothstep(p)
            st["releases"] = st.get("releases", 0) + 1
        # 10. gamaka v0: held nedil -> one step up and back, mid-note
        if gamaka and e.get("style") == "hold" and e.get("length") == "nedil" and n >= 20:
            W = max(4, int(gm["width_frac"] * n))
            a = c0 + n // 2 - W // 2
            q = np.arange(W) / (W - 1)
            z["gamaka"][a:a + W] = gm["step_st"] * 100 * (0.5 - 0.5 * np.cos(2 * np.pi * q))
            st["gamakas"] = st.get("gamakas", 0) + 1
    # 3. jitter: tiny fast noise over the whole line
    jt = cfg["jitter"]
    if jt["on"] and N >= 16:
        sos = signal.butter(2, jt["lowpass_hz"], "lowpass", fs=FPS, output="sos")
        j = signal.sosfilt(sos, rng.standard_normal(N + 50))[50:]
        z["jitter"] = j / (np.abs(j).max() + 1e-9) * _u(rng, jt["cents_min"], jt["cents_max"])
    return z


def glide_span(c_prev, c_next, cfg, rng):
    """5. Portamento inside a word: G = 40-80 ms, ends a little inside the next vowel core."""
    G = int(round(_u(rng, cfg["glide"]["ms_min"], cfg["glide"]["ms_max"]) / 1000 * FPS))
    b = c_next[0] + min(G // 2, (c_next[1] - c_next[0]) // 3)
    a = max(b - G, c_prev[0] + (c_prev[1] - c_prev[0]) // 2)
    return a, b


def word_start_span(c_prev, c_next):
    """No glide at a new word: pitch moves only on the consonant gap (max 60 ms), never in a core."""
    a, b = c_prev[1], c_next[0]
    return (b - 12, b) if b - a > 12 else (a, b)


# ---------- volume parts (dB, per frame) ----------
def gain_db_parts(syls, offs, N, cfg):
    """-> dict(dynamics=dB[N], fade=dB[N]). 8. phrase arc start -> peak (middle) -> end.
    6. release fade: last fade_ms of each phrase-end note."""
    dyn, fade = np.zeros(N), np.zeros(N)
    dy, rl = cfg["dynamics"], cfg["release"]
    lens = [max(2, int(round(e["dur_s"] * e.get("gate", 1.0) * FPS))) for e in syls]
    for run in phrases(syls, cfg["phrase_gap_s"]):
        a = offs[run[0]]
        b = min(N, offs[run[-1]] + lens[run[-1]])
        if dy["on"] and b - a >= 2:
            p = np.arange(b - a) / (b - a - 1)
            s2 = np.sin(np.pi * p) ** 2
            dyn[a:b] = np.where(p < 0.5, dy["start_db"] + (dy["peak_db"] - dy["start_db"]) * s2,
                                dy["end_db"] + (dy["peak_db"] - dy["end_db"]) * s2)
        if rl["on"]:
            L = min(b - offs[run[-1]], int(round(rl["fade_ms"] / 1000 * FPS)))
            if L >= 2:
                fade[b - L:b] = rl["fade_db"] * _smoothstep((np.arange(L) + 1) / L)
    return dict(dynamics=dyn, fade=fade)


# ---------- 7. breaths inside a line ----------
def breath_marks(syls, cfg):
    """(start_s of the phrase, gap_s) for every phrase INSIDE a line that follows a pause."""
    b = cfg["breath"]
    if not b["on"]:
        return []
    out = []
    for i in range(1, len(syls)):
        p = syls[i - 1]
        gap = syls[i]["start_s"] - (p["start_s"] + p["dur_s"])
        if gap >= b["min_gap_s"]:
            out.append((syls[i]["start_s"], gap))
    return out


def breath_clip(rng, dur, cfg, noise_fn, sr):
    """Breath of dur seconds, peak 1. Uses breath.sample (a wav) if it exists, else noise_fn."""
    path = cfg["breath"].get("sample")
    n = max(2, int(dur * sr))
    if path and os.path.exists(path):
        import soundfile as sf
        x, sr0 = sf.read(path, always_2d=True)
        x = x.mean(axis=1)
        if sr0 != sr:
            g = np.gcd(int(sr0), int(sr))
            x = signal.resample_poly(x, sr // g, sr0 // g)
        x = x[:n]
        f = min(len(x) // 4, int(0.02 * sr))
        if f > 1:
            x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
        return x / (np.abs(x).max() + 1e-9)
    return noise_fn(rng, n / sr)
