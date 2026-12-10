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


def find_onset(rms, zcr, h, sr, t, search="v1"):
    """one word start t (s) -> (a, b) consonant span in s. b = vowel onset (energy rises to half the
    local peak with a low zero-crossing rate); a = first noisy frame before it (high ZCR), clipped
    so the span is 20-40 ms. Nothing clear -> 30 ms centred on t.
    search="v2" (2026-12-10): when the window STARTS inside a vowel (the previous word still
    sounding, legato), that first voiced run belongs to the previous word: skip it and take the
    first voiced frame after a dip. v1 took the window start (-80 ms) for ~30 % of words."""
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
    lo = 0
    if search == "v2" and voiced[0] == 0:
        cond = (seg_r >= 0.5 * peak) & (seg_z < ZCR_CONS)
        if cond.all():                                  # one vowel through the window: no onset to find
            return t - 0.015, t + 0.015
        lo = int(np.argmax(~cond))                      # first frame after the previous word's vowel
        voiced = voiced[voiced > lo]
        if not len(voiced):
            return t - 0.015, t + 0.015
    vb = voiced[0]
    before = noisy[(noisy < vb) & (noisy >= lo)]
    b = (i0 + vb) * h / sr + WIN_S / 2
    a = (i0 + before[0]) * h / sr if len(before) else b - SPAN_MIN
    a = min(max(a, b - SPAN_MAX), b - SPAN_MIN)
    return a, b


def consonant_onsets(dry, sr, score, search="v1"):
    """WORLD vocal + score -> [(a_s, b_s)] consonant spans at word starts (search: find_onset)."""
    y = np.asarray(dry, dtype=np.float64)
    rms, zcr, h = _frames(y, sr)
    if not len(rms):
        return []
    spans = [find_onset(rms, zcr, h, sr, t, search) for t in word_starts(score)]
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


# ---------------------------------------------------------------- focus (per-word time mask)
# --focus on: clarity only where it matters (lyricsmith/importance.py classes). The global
# onset_blend / clarity_mix above stay unchanged (focus off = old output).
#   key words    strong onset blend over the first 60-90 ms (consonant burst + frication from the
#                WORLD vocal = S1, time-aligned, energy-matched to SVC, 15-25 ms ramps), plus a body
#                blend of the WORLD vocal over the FIRST syllable only (0.35-0.5); in Tamil words
#                the onset of a syllable after a cluster / geminate is protected the same way
#   normal words the old Tamil defaults: onset blend (0.4) + clarity mix (0.15, > 2 kHz) on the word
#   soft words   nothing: fully SVC (natural; may smear a little, like a real singer)
# Held vowels: no mask after HOLD_KEEP_S of a held syllable's vowel (the sustain stays SVC).
# Auto-repair: a key / normal word whose burst did not survive (word_metrics.burst_kept vs the
# WORLD vocal) gets a stronger, longer onset blend; at most REPAIR_PASSES passes.
HELD_S = 0.45
HOLD_KEEP_S = 0.15
REPAIR_PASSES = 2
REPAIR_STEP = 0.25


def focus_params(strength):
    """strength 0..1 -> key-word numbers (0.7 = default: onset 0.88 over 81 ms, ramp 22 ms, body 0.455)."""
    s = float(np.clip(strength, 0.0, 1.0))
    return {"onset_amt": min(1.0, 0.6 + 0.4 * s), "onset_len": 0.060 + 0.030 * s,
            "ramp": 0.015 + 0.010 * s, "body_amt": 0.35 + 0.15 * s}


def _cluster_onsets(w):
    """start times of syllables inside a Tamil word that follow a cluster / geminate."""
    from lyricsmith import tamil_prosody as tamil
    tx, st = w.get("texts", []), w.get("syllables", [])
    return [st[j] for j in range(1, min(len(tx), len(st)))
            if tamil.has_tamil(tx[j]) and tamil.junction(tx[j - 1], tx[j]) is not None]


def focus_regions(table, dry, sr, strength=0.7, onset_blend=0.4, clarity_mix=0.15, boost=None, search="v1"):
    """importance table + WORLD vocal -> list of regions dict(w, kind, a, b, amt, ramp) in seconds.
    kind: 'blend' (WORLD replaces SVC by amt) or 'hp' (WORLD > 2 kHz added, amt).
    boost: {word index: extra onset amount} from auto-repair."""
    y = np.asarray(dry, dtype=np.float64)
    rms, zcr, h = _frames(y, sr)
    P = focus_params(strength)
    boost = boost or {}
    regs, wi = [], -1
    for row in table:
        for w in row["words"]:
            wi += 1
            cls = w["class"]
            if cls == "soft" or not len(rms):
                continue
            a, b = find_onset(rms, zcr, h, sr, w["start"], search)
            end = w["end"]
            fs_end = w.get("first_syllable_end", end)
            if w.get("held"):                           # never into a held vowel's sustain
                end = min(end, b + HOLD_KEEP_S) if fs_end - w["start"] >= HELD_S else end
                fs_end = min(fs_end, b + HOLD_KEEP_S)
            extra = boost.get(wi, 0.0)
            if cls == "key":
                amt = min(1.0, P["onset_amt"] + extra)
                L = P["onset_len"] + 0.02 * (extra > 0)
                regs.append(dict(w=wi, kind="blend", a=a - 0.005, b=a + L, amt=amt, ramp=P["ramp"]))
                if fs_end > b:                          # body: high band only (no second voice's vowel)
                    regs.append(dict(w=wi, kind="hp", a=b, b=fs_end, amt=P["body_amt"], ramp=P["ramp"]))
                for t in _cluster_onsets(w):
                    a2, _ = find_onset(rms, zcr, h, sr, t, search)
                    regs.append(dict(w=wi, kind="blend", a=a2 - 0.005, b=a2 + P["onset_len"], amt=amt,
                                     ramp=P["ramp"]))
            else:                                       # normal
                amt = min(1.0, onset_blend + extra)
                if amt > 0:
                    regs.append(dict(w=wi, kind="blend", a=a, b=max(b, a + 0.02 + 0.02 * (extra > 0)),
                                     amt=amt, ramp=FADE_S))
                if clarity_mix > 0:
                    regs.append(dict(w=wi, kind="hp", a=a, b=end, amt=clarity_mix, ramp=0.015))
    return regs


def region_mask(regs, n, sr, kind):
    """per-sample mask 0..1: max over regions of amt x (raised-cosine ramps in, flat, ramps out)."""
    m = np.zeros(n)
    for r in regs:
        if r["kind"] != kind:
            continue
        f = max(1, int(r["ramp"] * sr))
        a, b = int(round(r["a"] * sr)), int(round(r["b"] * sr))
        lo, hi = max(0, a - f), min(n, b + f)
        if hi <= lo:
            continue
        t = np.arange(lo, hi)
        up = np.clip((t - (a - f)) / f, 0, 1)
        dn = np.clip(((b + f) - t) / f, 0, 1)
        w = 0.5 - 0.5 * np.cos(np.pi * np.minimum(up, dn))
        m[lo:hi] = np.maximum(m[lo:hi], r["amt"] * w)
    return m


def word_gains(regs, svc, dry, sr):
    """per-sample gain that brings the WORLD vocal to the SVC level, word by word (blend regions)."""
    g = np.ones(len(svc))
    spans = {}
    for r in regs:
        a, b = spans.get(r["w"], (r["a"], r["b"]))
        spans[r["w"]] = (min(a, r["a"]), max(b, r["b"]))
    for wi, (a, b) in spans.items():
        i, j = max(0, int((a - 0.1) * sr)), min(len(svc), int((b + 0.1) * sr))
        if j > i:
            g[i:j] = _match(dry, svc, i, j)
    return g


FOCUS_HP_HZ = 2500.0             # focus: high band of the WORLD vocal (consonant noise, no vowel body)
VOICED_HP_MAX = 0.5              # inside an onset region, voiced WORLD frames add only their high band


def voiced_mask(d, sr, ramp_s=0.01):
    """per-sample 0..1: 1 where the WORLD vocal is voiced (word_metrics.voicing, 10 ms frames), ramped."""
    from lyricsmith import word_metrics as wm
    v = wm.voicing(d, sr).astype(np.float64)
    if not len(v):
        return np.zeros(len(d))
    m = np.repeat(v, int(0.010 * sr))
    m = np.concatenate([m, np.full(max(0, len(d) - len(m)), m[-1])])[:len(d)]
    k = max(1, int(ramp_s * sr))
    return np.convolve(m, np.ones(k) / k, mode="same")


def apply_focus(svc, dry, regs, sr, hp_hz=FOCUS_HP_HZ):
    """blend regions replace SVC by the WORLD vocal only where the WORLD frame is UNvoiced (burst,
    frication, closure); voiced frames in a blend region add only the WORLD high band (<= 0.5), and hp
    regions add the high band. So the converted voice keeps its own vowels (2026-12-10: one voice)."""
    from scipy.signal import butter, sosfiltfilt
    s = np.asarray(svc, dtype=np.float64)
    d = np.asarray(dry, dtype=np.float64)[:len(s)]
    if len(d) < len(s):
        d = np.concatenate([d, np.zeros(len(s) - len(d))])
    mb, mh = region_mask(regs, len(s), sr, "blend"), region_mask(regs, len(s), sr, "hp")
    if mb.any():
        v = voiced_mask(d, sr)
        mh = np.maximum(mh, np.minimum(mb * v, VOICED_HP_MAX))
        mb = mb * (1 - v)
    out = s * (1 - mb) + d * word_gains(regs, s, d, sr) * mb
    if mh.any():
        hp = sosfiltfilt(butter(4, hp_hz / (sr / 2), btype="high", output="sos"), d * _match(d, s, 0, len(s)))
        out = out + mh * hp
    return out


def focus_mix(svc, dry, table, sr, strength=0.7, onset_blend=0.4, clarity_mix=0.15,
              burst_check=None, passes=REPAIR_PASSES, search="v1"):
    """-> (output, report). burst_check(ref, y) -> True / False / None (default
    word_metrics.burst_kept). Words whose burst is lost get +REPAIR_STEP onset blend, re-mixed,
    at most `passes` times (always ends)."""
    from lyricsmith import word_metrics as wm
    check = burst_check or (lambda r, y: wm.burst_kept(r, y, sr))
    flat = [w for row in table for w in row["words"]]
    boost, repaired, rounds = {}, set(), 0
    regs = focus_regions(table, dry, sr, strength, onset_blend, clarity_mix, search=search)
    out = apply_focus(svc, dry, regs, sr)
    for _ in range(passes):
        lost = []
        for wi, w in enumerate(flat):
            if w["class"] == "soft" or boost.get(wi, 0) >= 1.0:
                continue
            i, j = max(0, int((w["start"] - 0.12) * sr)), min(len(out), int((w["start"] + 0.15) * sr))
            if j - i < int(0.05 * sr):
                continue
            if check(np.asarray(dry[i:j]), out[i:j]) is False:
                lost.append(wi)
        if not lost:
            break
        rounds += 1
        for wi in lost:
            boost[wi] = boost.get(wi, 0.0) + REPAIR_STEP
            repaired.add(wi)
        regs = focus_regions(table, dry, sr, strength, onset_blend, clarity_mix, boost, search)
        out = apply_focus(svc, dry, regs, sr)
    cls = [w["class"] for w in flat]
    rep = {"strength": strength, "words": len(flat), "key": cls.count("key"), "normal": cls.count("normal"),
           "soft": cls.count("soft"), "regions": len(regs), "repair_passes": rounds,
           "repaired": [flat[i]["word"] for i in sorted(repaired)]}
    return out, rep
