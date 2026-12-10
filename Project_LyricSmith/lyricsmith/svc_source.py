"""--svc-source raw: feed Seed-VC the raw TTS (only time-warped), set the pitch afterwards.

Default path (--svc-source world):  TTS -> WORLD (time + pitch + resynthesis) -> Seed-VC
Raw path   (--svc-source raw):      TTS -> WSOLA time map (no vocoder, speech pitch kept)
                                        -> Seed-VC (timbre; f0-conditioned on the speech melody,
                                           shifted by whole semitones toward the song's range)
                                        -> ONE WORLD pass: f0 = the score melody (+ Seed-VC's own
                                           small pitch detail), spectrum kept from Seed-VC
So the voice goes through one vocoder (WORLD) instead of WORLD + Seed-VC re-synthesis of a
WORLD sound. Timing = exactly the WORLD path's time map (vocal_renderer render_world capture),
so the WORLD vocal can still be blended in by the clarity / focus step.

numpy + scipy; repitch() needs pyworld (.venv311).
"""
import numpy as np
from scipy import signal

SR = 44100
FP = 5.0                                   # WORLD frame period (ms) = vocal_renderer.FP
WIN, HS, TOL = 1024, 512, 256              # WSOLA grain, hop, alignment search (+- samples)
DETAIL_CLIP = 0.03                         # Seed-VC pitch detail kept: +-3 % (~ +-50 cents)


def _midi_hz(m):
    return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def wsola(x, src, gain=None, sr=SR, fp=FP):
    """time-warp x by a frame map (src = source frame per output frame of fp ms, -1 = silence)
    with WSOLA (Hann grains, hop HS, best overlap within +-TOL). gain: per-frame gain (optional).
    -> output of len(src) frames. Pure numpy/scipy, deterministic."""
    x = np.asarray(x, dtype=np.float64)
    hopf = sr * fp / 1000.0
    n_out = int(round(len(src) * hopf))
    out = np.zeros(n_out + WIN)
    norm = np.zeros(n_out + WIN)
    w = np.hanning(WIN + 1)[:WIN]
    xp = np.concatenate([np.zeros(WIN + TOL), x, np.zeros(2 * WIN + TOL)])
    off = WIN + TOL
    prev = None
    fr = np.arange(len(src))
    for k in range(0, n_out, HS):
        f = (k + WIN / 2) / hopf
        i = min(len(src) - 1, int(f))
        if src[i] < 0:
            prev = None
            continue
        live = src >= 0
        lo, hi = max(0, i - 1), min(len(src), i + 2)
        sf = float(np.interp(f, fr[lo:hi][live[lo:hi]], src[lo:hi][live[lo:hi]])) if live[lo:hi].any() else src[i]
        p = int(round(sf * hopf - WIN / 2)) + off
        if prev is not None:
            nat = xp[prev + HS:prev + HS + WIN]
            seg = xp[p - TOL:p + TOL + WIN]
            if len(seg) == WIN + 2 * TOL and len(nat) == WIN and np.any(nat):
                c = signal.correlate(seg, nat, mode="valid", method="fft")
                p = p - TOL + int(np.argmax(c))
        grain = xp[p:p + WIN]
        if len(grain) < WIN:
            break
        out[k:k + WIN] += grain * w
        norm[k:k + WIN] += w
        prev = p
    y = np.where(norm > 1e-3, out / np.maximum(norm, 1e-3), 0.0)[:n_out]
    y *= np.clip(norm[:n_out] / 0.5, 0, 1)                    # fade where grains are missing
    if gain is not None:
        g = np.interp(np.arange(n_out) / hopf, np.arange(len(gain)), gain)
        k = max(1, int(0.010 * sr))
        y *= np.convolve(g, np.ones(k) / k, mode="same")       # same 10 ms smoothing as synth_line
    return y


def build(captures, n_song, sr=SR, fp=FP):
    """render_world captures -> (raw source song audio, target midi per frame, target voiced per frame).
    Frames are fp ms on the song timeline; midi NaN where no note."""
    hopf = sr * fp / 1000.0
    y = np.zeros(n_song)
    nf = int(np.ceil(n_song / hopf)) + 1
    midi = np.full(nf, np.nan)
    voiced = np.zeros(nf, bool)
    for c in captures:
        part = wsola(c["x"], c["src"], c["gain"], sr, fp)
        a = max(0, int(c["t0"] * sr))
        n = min(len(part), n_song - a)
        if n > 0:
            y[a:a + n] += part[:n]
        f0 = int(round(c["t0"] * 1000 / fp))
        L = min(len(c["midi"]), nf - f0)
        if L > 0 and f0 >= 0:
            m = np.where(c["src"][:L] >= 0, c["midi"][:L], np.nan)
            midi[f0:f0 + L] = np.where(np.isnan(midi[f0:f0 + L]), m, midi[f0:f0 + L])
            voiced[f0:f0 + L] |= c["voiced"][:L]
    pk = np.abs(y).max()
    return (y / pk * 0.9 if pk > 0 else y), midi, voiced


def speech_semitone(y, midi, sr=SR, fp=FP):
    """whole semitones from the raw source's speech pitch (median) up/down to the song melody
    (median) -> Seed-VC semi_tone_shift, so the WORLD re-pitch afterwards is a small step."""
    import pyworld as pw
    f0, _ = pw.harvest(np.ascontiguousarray(y, dtype=np.float64), sr, f0_floor=60.0, f0_ceil=800.0,
                       frame_period=fp)
    v = f0[f0 > 0]
    m = midi[~np.isnan(midi)]
    if not len(v) or not len(m):
        return 0
    return int(round(float(np.median(m)) - (69 + 12 * np.log2(np.median(v) / 440.0))))


def repitch(y, midi, voiced, sr=SR, fp=FP):
    """ONE WORLD pass over the Seed-VC output: f0 = score melody x (Seed-VC f0 / its smoothed f0,
    clipped +-3 %) where both are voiced; Seed-VC's own f0 where only it is voiced; spectrum and
    aperiodicity from Seed-VC. -> audio, same length."""
    import pyworld as pw
    x = np.ascontiguousarray(y, dtype=np.float64)
    f0, t = pw.harvest(x, sr, f0_floor=60.0, f0_ceil=800.0, frame_period=fp)
    f0 = pw.stonemask(x, f0, t, sr)
    sp = pw.cheaptrick(x, f0, t, sr)
    ap = pw.d4c(x, f0, t, sr)
    n = len(f0)
    tm = np.full(n, np.nan)
    tv = np.zeros(n, bool)
    L = min(n, len(midi))
    tm[:L], tv[:L] = midi[:L], voiced[:L]
    v = f0 > 0
    lf = np.where(v, np.log(np.maximum(f0, 1e-6)), np.nan)
    idx = np.arange(n)
    if v.any():
        fill = np.interp(idx, idx[v], lf[v])
        k = 21
        smooth = np.convolve(np.pad(fill, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
        detail = np.clip(np.exp(fill - smooth), 1 - DETAIL_CLIP, 1 + DETAIL_CLIP)
    else:
        detail = np.ones(n)
    use = v & tv & ~np.isnan(tm)
    f_new = np.where(use, _midi_hz(np.nan_to_num(tm, nan=60.0)) * detail, np.where(v, f0, 0.0))
    out = pw.synthesize(np.ascontiguousarray(f_new), sp, ap, sr, fp)
    out = out[:len(y)] if len(out) >= len(y) else np.concatenate([out, np.zeros(len(y) - len(out))])
    pk = np.abs(out).max()
    return out / pk * 0.9 if pk > 0 else out
