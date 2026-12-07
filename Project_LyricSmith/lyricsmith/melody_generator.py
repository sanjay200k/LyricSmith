"""Melody generator: scales, note helpers, speed levels, melody squeeze into a pitch window.

Moved unchanged from make_song.py (TONIC, SCALES, midi_hz) and delivery.py (BEAT_UNIT,
LEVELS, PITCH_WINDOW, speed_level, squeeze_notes, NOTE_NAMES, note_name, level_summary)
in refactor day 1. The note-choosing loops themselves are still inside delivery.build_score
and make_song.annotate (each does several jobs; to be split later with a golden check).
"""
import numpy as np


TONIC = 62                                           # D4

SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10],
          "major": [0, 2, 4, 5, 7, 9, 11],
          "pentatonic": [0, 2, 4, 7, 9]}



def midi_hz(m):
    return 440 * 2 ** ((m - 69) / 12)


# ---- speed levels: EVERY syllable gets one of these 4 lengths (in beats x BEAT_UNIT) ----
BEAT_UNIT = 0.5                    # 0.5 = today's tempo; 1.0 = "exact" grid (songs 2x slower)

LEVELS = {1: ("fast", 0.5), 2: ("normal", 1.0), 3: ("slow", 1.5), 4: ("hold", 2.5)}

PITCH_WINDOW = 4                   # melody squeezed into centre +- this many semitones



def speed_level(w, is_func, final_syl, tags):
    """-> 1..4. repeat / small word = 1, normal = 2, slow word = 3, drag: x1 -> 3, x2+ -> 4.
    [slow] / [fast] at line start move one level. Never beyond 4."""
    if w["rep"] > 1 or is_func:
        lvl = 1
    elif final_syl and w["drag"]:
        lvl = 3 if w["drag"] == 1 else 4
    elif w["slow"]:
        lvl = 3
    else:
        lvl = 2
    lvl += ("slow" in tags) - ("fast" in tags)
    return max(1, min(4, lvl))



def squeeze_notes(score, scale):
    """Fit the melody into centre +- PITCH_WINDOW semitones, keep contour + key.
    centre = median note (snapped to the scale). Notes move to the nearest scale note."""
    evs = [e for l in score for e in l["syllables"]]
    if not evs:
        return None
    iv = SCALES[scale]
    ok = lambda m: (m - TONIC) % 12 in iv
    med = float(np.median([e["note"] for e in evs]))
    c = min((m for m in range(int(med) - 2, int(med) + 3) if ok(m)), key=lambda m: abs(m - med))
    inside = [m for m in range(c - PITCH_WINDOW, c + PITCH_WINDOW + 1) if ok(m)]
    dev = max(abs(e["note"] - c) for e in evs)
    k = min(1.0, PITCH_WINDOW / dev) if dev else 1.0
    fit = lambda n: min(inside, key=lambda m: (abs(m - (c + (n - c) * k)), m))
    for e in evs:
        e["note"] = fit(e["note"])
        if e.get("glide_from") is not None:
            e["glide_from"] = fit(e["glide_from"])
            if e["glide_from"] == e["note"]:
                del e["glide_from"]
                e["tricks"] = [t for t in e["tricks"] if t != "portamento"]
    return c



NOTE_NAMES = "C C# D D# E F F# G G# A A# B".split()



def note_name(m):
    """MIDI 62 -> 'D4'."""
    return f"{NOTE_NAMES[int(m) % 12]}{int(m) // 12 - 1}"



def level_summary(score):
    """Plain text: syllables per speed level + pitch range around the centre."""
    evs = [e for l in score for e in l["syllables"]]
    if not evs:
        return "speed levels: (no syllables)"
    cnt = {k: sum(1 for e in evs if e.get("speed") == k) for k in LEVELS}
    c = int(np.median([e["note"] for e in evs]))
    lo, hi = min(e["note"] for e in evs) - c, max(e["note"] for e in evs) - c
    return ("speed levels: " + " | ".join(f"{k} {LEVELS[k][0]} {cnt[k]}" for k in LEVELS)
            + f"\npitch: centre {note_name(c)}, "
              f"range {lo:+d}..{hi:+d} st (window +-{PITCH_WINDOW})")
