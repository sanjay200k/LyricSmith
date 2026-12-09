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


# ---------- automatic pitch match before SVC (--svc-pitch-match, default on) ----------
TOL_ST = 4.0          # the reference voice is "comfortable" within +-4 st of its own centre


def plan_match(song_midi, ref_midi, backing=False, tol=TOL_ST):
    """How to move the song into the reference voice's range for the conversion.
    -> dict, or None when a centre is unknown:
      convert     semitones given to Seed-VC (its f0 condition: the voice is MADE in this range)
      shift_back  always 0 (kept in the report): see below
      centre      where the final vocal's centre ends up (MIDI)
      note        one-line reason; warn = text when the key could not be kept
    Rules: |gap| <= tol -> no shift. Else the nearest whole octave when that lands within +-tol (or
    always with backing: in key). Otherwise whole semitones = the gap, and the vocal stays in the
    reference range (warning).
    Why no shift back after conversion: shifting the non-octave part back lands the voice on
    song + octave. That is within +-tol only when the octave itself is, and then we already
    convert at the octave. So a second (WORLD) pitch pass, with its artefacts, is never needed."""
    if song_midi is None or ref_midi is None:
        return None
    gap = float(ref_midi) - float(song_midi)
    r = {"song_midi": round(float(song_midi), 1), "ref_midi": round(float(ref_midi), 1),
         "gap_st": round(gap, 1), "convert": 0, "shift_back": 0, "warn": None, "backing": bool(backing)}
    if abs(gap) <= tol:
        r.update(centre=r["song_midi"], note=f"gap {gap:+.1f} st is within +-{tol:g}: no shift")
        return r
    octv = in_key(gap)
    if backing or abs(gap - octv) <= tol:
        k = octv
    else:
        k = int(round(gap))
    back = 0
    if k - in_key(k):                          # non-octave shift: the song key moves
        r["warn"] = (f"kept the reference range: shifting back {in_key(k) - k:+d} st to the song key would "
                     f"leave the voice's comfortable range (+-{tol:g} st); no backing, so no key clash")
    if backing and abs(gap - k) > tol:
        r["warn"] = (f"with --backing only whole octaves keep the key: after {k:+d} st the voice is still "
                     f"{gap - k:+.1f} st from its centre")
    r.update(convert=int(k), shift_back=int(back), centre=round(float(song_midi) + k + back, 1),
             note=f"gap {gap:+.1f} st -> convert at {k:+d}, shift back {back:+d}")
    return r


def describe_match(r):
    if r is None:
        return "svc pitch match: unknown (no reference pitch); no shift"
    return (f"svc pitch match: song {r['song_midi']}, ref {r['ref_midi']}, {r['note']} "
            f"(voice centre {r['centre']})")


# ---------- --source-voice auto: TTS voice + octave closest to the reference voice ----------
SOURCE_VOICES = {"ta": {"female": "ta-IN-PallaviNeural", "male": "ta-IN-ValluvarNeural"},
                 "en": {"female": "en-US-JennyNeural", "male": "en-US-GuyNeural"}}
MALE_BELOW = 60.0     # reference centre below middle C (~262 Hz) -> a male TTS envelope fits better


def pick_source(score_midi, ref_midi, lang="en", octaves=(0, -1)):
    """score_midi = median score note at --octave 0. -> (voice, octave, reason) or None.
    The melody comes from the score, the TTS voice gives the vowel colour (envelope): pick the
    octave whose centre is nearest the reference, and the TTS gender that matches its range."""
    if score_midi is None or ref_midi is None:
        return None
    voices = SOURCE_VOICES.get(lang, SOURCE_VOICES["en"])
    sex = "male" if ref_midi < MALE_BELOW else "female"
    best = min(octaves, key=lambda o: (abs(ref_midi - (score_midi + 12 * o)), abs(o)))
    centre = score_midi + 12 * best
    reason = (f"reference centre MIDI {ref_midi:.1f} ({'below' if sex == 'male' else 'at/above'} "
              f"{MALE_BELOW:g} -> {sex} TTS); octave {best:+d} puts the song centre at {centre:.1f} "
              f"({ref_midi - centre:+.1f} st from the reference)")
    return voices[sex], int(best), reason
