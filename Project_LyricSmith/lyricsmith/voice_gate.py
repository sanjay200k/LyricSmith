"""One song = one voice: helpers for the SVC renderer (client side; numpy, pyworld only in shift_dry).

Bug found 2026-12-10 (focus A/B pack): pitch match sends Seed-VC e.g. -12 semitones (a female TTS
voice converted to a lower target voice), but the clarity steps (onset blend, clarity mix, focus)
mixed in the UNSHIFTED WORLD vocal: an octave higher, in the TTS voice = a second singer inside the
line. And every SVC failure fell back to that same unshifted WORLD vocal.

  shift_dry(dry, semitone)   the WORLD vocal moved by the pitch-match semitones (one WORLD pass);
                             semitone 0 -> the same array (old output)
  fill_fallback(y, src, ranges)   chunks the worker's voice gate gave up on -> shifted WORLD vocal,
                             40 ms crossfades (never the raw TTS voice)
  worker_code_hash()         the worker's code hash (server restart + cache key)
  client_settings(...)       every client flag that shapes the song, for the cache key / render.json
"""
import hashlib, importlib.util, json, os
import numpy as np

SR = 44100
FP = 5.0
XF_S = 0.04
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKER = os.path.join(ROOT, "workers", "svc_worker.py")


def shift_dry(dry, semitone, sr=SR, fp=FP):
    """WORLD vocal moved by `semitone` (f0 x 2^(st/12), spectral envelope + aperiodicity kept).
    semitone 0 (or near) -> the input object itself, untouched."""
    if abs(float(semitone or 0)) < 1e-6:
        return dry
    import pyworld as pw
    x = np.ascontiguousarray(dry, dtype=np.float64)
    if not np.any(x):
        return dry
    f0, t = pw.harvest(x, sr, f0_floor=60.0, f0_ceil=900.0, frame_period=fp)
    f0 = pw.stonemask(x, f0, t, sr)
    sp = pw.cheaptrick(x, f0, t, sr)
    ap = pw.d4c(x, f0, t, sr)
    y = pw.synthesize(f0 * 2 ** (float(semitone) / 12.0), sp, ap, sr, fp)
    y = y[:len(x)] if len(y) >= len(x) else np.concatenate([y, np.zeros(len(x) - len(y))])
    pk, p0 = np.abs(y).max(), np.abs(x).max()
    return y / pk * p0 if pk > 0 else y


def fill_fallback(y, src, ranges, sr=SR, xf_s=XF_S):
    """replace [(a_s, b_s), ...] of y by src (level-matched to y around the range), equal-power
    40 ms crossfades at both ends. -> new array."""
    out = np.asarray(y, dtype=np.float64).copy()
    s = np.asarray(src, dtype=np.float64)
    n = max(1, int(xf_s * sr))
    for a_s, b_s in ranges:
        a, b = max(0, int(a_s * sr)), min(len(out), int(b_s * sr))
        if b - a <= 2 * n:
            continue
        ctx = np.concatenate([out[max(0, a - sr):a], out[b:b + sr]])
        r_y, r_s = np.sqrt(np.mean(ctx ** 2)) if len(ctx) else 0.0, np.sqrt(np.mean(s[a:b] ** 2))
        g = float(np.clip(r_y / r_s, 0.25, 4.0)) if r_y > 1e-6 and r_s > 1e-6 else 1.0
        w = np.ones(b - a)
        x = (np.arange(n) + 0.5) / n
        w[:n], w[-n:] = np.sin(0.5 * np.pi * x), np.cos(0.5 * np.pi * x)
        wo = np.sqrt(np.clip(1 - w ** 2, 0, 1))
        out[a:b] = out[a:b] * wo + s[a:b] * g * w
    return out


def worker_code_hash(path=WORKER):
    """code_hash() of workers/svc_worker.py (stdlib module, imported from its file)."""
    spec = importlib.util.spec_from_file_location("svc_worker_hash", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.code_hash()


def _plain(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in sorted(v.items())}
    if hasattr(v, "cfg"):                          # expression.Expr: its settings, not its rng object
        return {"expr_cfg": settings_hash(_plain(v.cfg)), "gamaka": bool(getattr(v, "gamaka", False))}
    return type(v).__name__                        # never an object address (keys must be stable)


def client_settings(voice, opts, **flags):
    """every client-side setting that shapes the converted song (cache key + render.json).
    opts = the WORLD render options (octave, expr, onset_fix, stretch_cap, geminate_fix, ...)."""
    d = {"voice": voice}
    for k, v in sorted((opts or {}).items()):
        if k in ("capture",):
            continue
        d[k] = _plain(v)
    d.update({k: _plain(v) for k, v in sorted(flags.items())})
    return d


def settings_hash(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def wav_head_sha(y, sr=SR, seconds=3.0):
    """sha256 (16 hex) of the first `seconds` of a signal (float32) = proof of what Seed-VC got."""
    a = np.asarray(y, dtype=np.float32)[:int(seconds * sr)]
    return hashlib.sha256(a.tobytes()).hexdigest()[:16]


def importance_hash(score):
    from lyricsmith import importance as im
    tab = im.word_table([ln for ln in score if ln.get("syllables")])
    return settings_hash([[w["word"], w["class"]] for r in tab for w in r["words"]])


def wav_sha(y):
    """sha256 (16 hex) of a whole signal (float32): proof of exactly what Seed-VC got."""
    return hashlib.sha256(np.asarray(y, dtype=np.float32).tobytes()).hexdigest()[:16]
