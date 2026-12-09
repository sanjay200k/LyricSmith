"""Pitch gap between the song (what the WORLD voice sings) and the reference voice (what the
SVC target voice is comfortable with) -> a suggested --svc-semitone. numpy only.

Seed-VC keeps the song's melody (+ --svc-semitone). A song far from the reference voice's own
range makes the converted voice strain or sound thin. suggest() says how many semitones to move.

Shifting only the voice by N semitones moves it OUT OF KEY with the backing track unless N is a
whole number of octaves (12). So with backing, the in-key choice is the nearest multiple of 12.
"""
import numpy as np

MAX_ST = 12


def hz_midi(hz):
    return float(69 + 12 * np.log2(hz / 440.0))


def suggest_semitone(song_midi, ref_midi, max_st=MAX_ST):
    """whole semitones that move the song's median onto the reference median, clipped to +-max_st."""
    if song_midi is None or ref_midi is None:
        return None
    return int(np.clip(round(ref_midi - song_midi), -max_st, max_st))


def in_key(semitones):
    """nearest shift that keeps the key with the backing: a multiple of 12 (0 when |st| < 6)."""
    if semitones is None:
        return None
    return int(12 * round(semitones / 12.0))


def median_f0(y, sr, lo=70.0, hi=1000.0, frame_s=0.04, hop_s=0.01, thr=0.5):
    """median f0 (Hz) of voiced frames by normalised autocorrelation; None if nothing voiced."""
    y = np.asarray(y, dtype=np.float64)
    if y.ndim > 1:
        y = y.mean(axis=1)
    n, h = int(frame_s * sr), int(hop_s * sr)
    if len(y) < n:
        return None
    lag_lo, lag_hi = max(1, int(sr / hi)), min(n - 1, int(sr / lo))
    peak = np.abs(y).max() + 1e-12
    f0s = []
    for s in range(0, len(y) - n, h):
        fr = y[s:s + n] - y[s:s + n].mean()
        if np.sqrt((fr ** 2).mean()) < 0.02 * peak:
            continue
        ac = np.correlate(fr, fr, mode="full")[n - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        seg = ac[lag_lo:lag_hi]
        if not len(seg):
            continue
        k = int(np.argmax(seg))
        if seg[k] < thr:
            continue
        lag = k + lag_lo
        if 0 < k < len(seg) - 1:                         # parabolic refinement
            a, b, c = seg[k - 1], seg[k], seg[k + 1]
            d = a - 2 * b + c
            if d:
                lag += 0.5 * (a - c) / d
        f0s.append(sr / lag)
    return float(np.median(f0s)) if f0s else None


def wav_median_midi(path):
    """median MIDI of a WAV file (reference voice without an info.json), None if unknown."""
    try:
        import soundfile as sf
        y, sr = sf.read(path, dtype="float32", always_2d=True)
    except Exception:                                    # noqa: BLE001
        return None
    f = median_f0(y.mean(axis=1)[: int(60 * sr)], sr)
    return hz_midi(f) if f else None


def gap_report(song_midi, ref_midi, semitone=0.0, backing=False):
    """-> dict with the numbers and the suggestion, or None when a median is unknown."""
    sug = suggest_semitone(song_midi, ref_midi)
    if sug is None:
        return None
    key = in_key(sug)
    use = key if backing else sug
    return {"song_midi": round(song_midi, 1), "ref_midi": round(ref_midi, 1),
            "gap_st": round(ref_midi - song_midi, 1), "current": float(semitone),
            "suggest": sug, "in_key": key, "apply": use, "backing": bool(backing)}


def describe(r):
    if r is None:
        return "pitch gap unknown (no reference pitch)"
    s = (f"song centre MIDI {r['song_midi']}, reference voice centre {r['ref_midi']} "
         f"({r['gap_st']:+.1f} st): suggest --svc-semitone {r['suggest']:+d}")
    if r["suggest"] != r["in_key"]:
        s += f" (with backing, in key: {r['in_key']:+d})"
    return s
