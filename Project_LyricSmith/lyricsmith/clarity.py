"""Consonant protection after SVC (numpy/scipy only).

Seed-VC rebuilds the voice from content features. Short consonants (stops, taps, the Tamil
retroflexes) are the first thing it blurs, so words get lost even when the vowels sound fine.
The WORLD vocal still has those consonants (copied from the TTS). Two small repairs:

  onset_blend  at every word start, crossfade 20-40 ms of the WORLD consonant transient into the
               SVC vocal (amount 0..1, level-matched, raised-cosine edges)
  clarity_mix  add a little of the WORLD vocal, high-passed above 2 kHz (where consonant noise
               lives), under the whole SVC vocal (amount 0..0.3)

amount 0 returns the input array itself (byte-identical output; English default).
"""
import numpy as np

HOP_S, WIN_S = 0.005, 0.010
SEARCH = (-0.080, 0.040)          # look for the onset 80 ms before .. 40 ms after the word start
SPAN_MIN, SPAN_MAX = 0.020, 0.040
FADE_S = 0.006
ZCR_CONS = 0.08                   # zero-crossing rate per sample: vowels ~0.01-0.03, noise > 0.1
BLEND_MAX, MIX_MAX = 1.0, 0.3


def _frames(y, sr):
    h, w = max(1, int(HOP_S * sr)), max(2, int(WIN_S * sr))
    n = max(0, (len(y) - w) // h + 1)
    if n == 0:
        return np.zeros(0), np.zeros(0), h
    idx = np.arange(w)[None, :] + h * np.arange(n)[:, None]
    fr = y[idx]
    rms = np.sqrt((fr ** 2).mean(axis=1))
    zcr = (np.abs(np.diff(np.signbit(fr).astype(np.int8), axis=1)).sum(axis=1)) / (w - 1)
    return rms, zcr, h


def word_starts(score):
    """start_s of every word's first syllable (delivery 'sidx' == 0; all syllables if no sidx)."""
    out = []
    for ln in score:
        for s in ln.get("syllables", []):
            if "start_s" not in s or str(s.get("t", "")).startswith("~"):
                continue
            if s.get("sidx", 0) == 0:
                out.append(float(s["start_s"]))
    return sorted(out)


def find_onset(rms, zcr, h, sr, t):
    """one word start t (s) -> (a, b) consonant span in s. b = vowel onset (energy rises to half the
    local peak with a low zero-crossing rate); a = first noisy frame before it (high ZCR), clipped
    so the span is 20-40 ms. Nothing clear -> 30 ms centred on t."""
    n = len(rms)
    i0, i1 = max(0, int((t + SEARCH[0]) * sr / h)), min(n, int((t + SEARCH[1]) * sr / h) + 1)
    if i1 - i0 < 3:
        return t - 0.015, t + 0.015
    seg_r, seg_z = rms[i0:i1], zcr[i0:i1]
    peak = rms[i0:min(n, i1 + int(0.15 * sr / h))].max()
    if peak <= 1e-6:
        return t - 0.015, t + 0.015
    voiced = np.where((seg_r >= 0.5 * peak) & (seg_z < ZCR_CONS))[0]
    noisy = np.where((seg_z >= ZCR_CONS) & (seg_r >= 0.05 * peak))[0]
    if not len(voiced):
        return t - 0.015, t + 0.015
    vb = voiced[0]
    before = noisy[noisy < vb]
    b = (i0 + vb) * h / sr + WIN_S / 2
    a = (i0 + before[0]) * h / sr if len(before) else b - SPAN_MIN
    a = min(max(a, b - SPAN_MAX), b - SPAN_MIN)
    return a, b


def consonant_onsets(dry, sr, score):
    """WORLD vocal + score -> [(a_s, b_s)] consonant spans at word starts."""
    y = np.asarray(dry, dtype=np.float64)
    rms, zcr, h = _frames(y, sr)
    if not len(rms):
        return []
    spans = [find_onset(rms, zcr, h, sr, t) for t in word_starts(score)]
    return [(max(0.0, a), b) for a, b in spans if b > a]


def _match(dry, svc, a, b):
    """gain that brings dry[a:b] to svc[a:b]'s RMS (1.0 when either is silent)."""
    rd, rs = np.sqrt(np.mean(dry[a:b] ** 2)), np.sqrt(np.mean(svc[a:b] ** 2))
    return float(rs / rd) if rd > 1e-9 and rs > 1e-9 else 1.0


def onset_blend(svc, dry, spans, amount, sr):
    """crossfade the WORLD consonant into the SVC vocal at each span (amount 0..1)."""
    if amount <= 0 or not spans:
        return svc
    out = np.array(svc, dtype=np.float64)
    d = np.asarray(dry, dtype=np.float64)[:len(out)]
    f = max(1, int(FADE_S * sr))
    for a_s, b_s in spans:
        a, b = max(0, int(a_s * sr) - f), min(len(out), int(b_s * sr) + f)
        if b - a < 2 * f + 1:
            continue
        w = np.ones(b - a)
        ramp = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f))
        w[:f], w[-f:] = ramp, ramp[::-1]
        w *= amount
        g = _match(d, out, max(0, a - int(0.1 * sr)), min(len(out), b + int(0.1 * sr)))
        out[a:b] = out[a:b] * (1 - w) + d[a:b] * g * w
    return out


def clarity_mix(svc, dry, amount, sr, hp_hz=2000.0):
    """svc + amount * (WORLD vocal high-passed above hp_hz, level-matched to svc)."""
    if amount <= 0:
        return svc
    from scipy.signal import butter, sosfiltfilt
    s = np.asarray(svc, dtype=np.float64)
    d = np.asarray(dry, dtype=np.float64)[:len(s)]
    if len(d) < len(s):
        d = np.concatenate([d, np.zeros(len(s) - len(d))])
    g = _match(d, s, 0, len(s))
    hp = sosfiltfilt(butter(4, hp_hz / (sr / 2), btype="high", output="sos"), d * g)
    return s + amount * hp


def clamp(name, v, hi):
    """-> (value in 0..hi, warning or None)."""
    if v is None:
        return None, None
    c = float(np.clip(v, 0.0, hi))
    return c, (f"{name} {v:g} clipped to {c:g} (range 0..{hi:g})" if c != v else None)
