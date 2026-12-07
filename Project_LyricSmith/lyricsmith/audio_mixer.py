"""Audio mixer: backing (chords/bass/drums), vocal chain (EQ, de-ess, compressor, plate
reverb), loudness (LUFS, true peak, limiter), master and file writers.

Moved unchanged from sing_world.py (vocal chain + master + write_wav24/write_mp3, SR,
warn/WARN) and make_song.py (ROMAN, pick_chords, _add/_pad/_bass/_kick/_snare/_hat,
backing_audio, write_wav) in refactor day 1. Needs numpy + scipy only (no pyworld), so
make_song.py still runs in the old .venv. Old modules re-export every name.

Two sample rates: SR = 44100 (sing_world / WORLD renders) and PREVIEW_SR = 22050
(make_song preview, sing_voice; make_song.SR is this one).
warn/WARN live here because both the renderer and write_mp3 use them.
"""
import shutil, subprocess, wave
import numpy as np
from scipy import signal
from scipy.ndimage import minimum_filter1d
from lyricsmith.melody_generator import TONIC, SCALES, midi_hz


SR = 44100
PREVIEW_SR = 22050                                   # preview / sing_voice rate (sing_world: 44.1k)


WARN = []                      # fallbacks / warnings, printed at the end


def warn(msg):
    WARN.append(msg)
    print("WARN:", msg)


# ---------- 9. vocal chain ----------
def peaking(f0, gain_db, q=1.0):
    A = 10 ** (gain_db / 40); w = 2 * np.pi * f0 / SR; al = np.sin(w) / (2 * q)
    b = [1 + al * A, -2 * np.cos(w), 1 - al * A]
    a = [1 + al / A, -2 * np.cos(w), 1 - al / A]
    return np.array(b) / a[0], np.array(a) / a[0]


def env_follow(x_db, att_ms, rel_ms, step_ms=1.0):
    """Attack/release smoothing of a block dB curve (1 block = step_ms)."""
    ca, cr = np.exp(-step_ms / att_ms), np.exp(-step_ms / rel_ms)
    y = np.empty_like(x_db); v = x_db[0]
    for i, xi in enumerate(x_db):
        c = ca if xi > v else cr
        v = c * v + (1 - c) * xi
        y[i] = v
    return y


def block_db(x, blk):
    n = len(x) // blk * blk
    r = np.sqrt((x[:n].reshape(-1, blk) ** 2).mean(axis=1) + 1e-12)
    return 20 * np.log10(r), n


def deess(x, thr_db=-30, max_cut_db=6):
    sos = signal.butter(2, [6000, 8000], "bandpass", fs=SR, output="sos")
    band = signal.sosfilt(sos, x)
    blk = int(0.001 * SR)
    d, n = block_db(band, blk)
    d = env_follow(d, 1, 40)
    cut = np.clip(d - thr_db, 0, max_cut_db)
    g = 10 ** (-cut / 20)
    gs = np.interp(np.arange(len(x)), np.arange(len(g)) * blk + blk / 2, g)
    return x - band * (1 - gs)


def compress(x, thr_db=-18, ratio=3.0, att=5, rel=80):
    blk = int(0.001 * SR)
    d, n = block_db(x, blk)
    d = env_follow(d, att, rel)
    gr = np.clip(d - thr_db, 0, None) * (1 - 1 / ratio)
    g = 10 ** (-gr / 20)
    return x * np.interp(np.arange(len(x)), np.arange(len(g)) * blk + blk / 2, g)


def _comb(x, D, fb, damp):
    """Freeverb comb (feedback lowpass), processed in blocks of D samples."""
    n = -(-len(x) // D) * D
    xb = np.pad(x, (0, n - len(x))).reshape(-1, D)
    y = np.zeros_like(xb); zi = np.zeros(1); prev = np.zeros(D)
    for k in range(len(xb)):
        lp, zi = signal.lfilter([1 - damp], [1, -damp], prev, zi=zi)
        y[k] = xb[k] + fb * lp
        prev = y[k]
    # Freeverb output = delayed buffer -> shift by D
    return np.concatenate([np.zeros(D), y.ravel()])[:len(x)]


def _allpass(x, D, g=0.5):
    n = -(-len(x) // D) * D
    xb = np.pad(x, (0, n - len(x))).reshape(-1, D)
    v = np.zeros_like(xb); prev = np.zeros(D)
    for k in range(len(xb)):
        v[k] = xb[k] + g * prev
        prev = v[k]
    vd = np.concatenate([np.zeros(D), v.ravel()])[:len(x)]
    return vd - x


COMBS = [1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617]

ALLP = [556, 441, 341, 225]


def plate_reverb(x, fb=0.84, damp=0.3, spread=23, predelay_ms=20):
    """Freeverb-style; ~1.2 s decay. -> (left, right) wet."""
    x = np.concatenate([np.zeros(int(predelay_ms / 1000 * SR)), x])[:len(x)]
    x = signal.sosfilt(signal.butter(2, 200, "highpass", fs=SR, output="sos"), x)
    outs = []
    for sp in (0, spread):
        y = sum(_comb(x, c + sp, fb, damp) for c in COMBS)
        for a in ALLP:
            y = _allpass(y, a + sp)
        outs.append(y)
    return outs


def vocal_chain(x, wet=0.15):
    """mono dry voice -> stereo (2, n)."""
    x = signal.sosfilt(signal.butter(2, 80, "highpass", fs=SR, output="sos"), x)
    b, a = peaking(3000, 2.0, 1.0)
    x = signal.lfilter(b, a, x)
    x = deess(x)
    x = compress(x)
    x = x / (np.abs(x).max() + 1e-9) * 0.9
    wl, wr = plate_reverb(x)
    r = np.sqrt((x ** 2).mean()) / (np.sqrt((wl ** 2).mean()) + 1e-12)
    wl, wr = wl * r, wr * r
    return np.stack([(1 - wet) * x + wet * wl, (1 - wet) * x + wet * wr])


# ---------- 10. loudness, limiter, mix, write ----------
def k_weighting(sr):
    """ITU-R BS.1770-4 K-weighting (shelf + high-pass) for any sample rate.
    Constants are the analog prototype of the standard's 48 kHz filters."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * f0 / sr); Vh = 10 ** (G / 20); Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    shelf = ([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0],
             [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = np.tan(np.pi * f0 / sr); a0 = 1 + K / Q + K * K
    hp = ([1.0, -2.0, 1.0], [1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    return shelf, hp


def lufs(st, sr=SR):
    """Integrated loudness, ITU-R BS.1770-4 / EBU R128: K-weighting, 400 ms blocks with
    75 % overlap, absolute gate -70 LUFS, relative gate -10 LU. st: (ch, n), L/R weight 1."""
    st = np.atleast_2d(st)
    (b1, a1), (b2, a2) = k_weighting(sr)
    k = np.array([signal.lfilter(b2, a2, signal.lfilter(b1, a1, c)) for c in st])
    blk, hop = int(round(0.4 * sr)), int(round(0.1 * sr))
    if k.shape[1] < blk:
        return -70.0
    cs = np.concatenate([np.zeros((len(k), 1)), np.cumsum(k ** 2, axis=1)], axis=1)
    starts = np.arange(0, k.shape[1] - blk + 1, hop)
    z = ((cs[:, starts + blk] - cs[:, starts]) / blk).sum(axis=0)      # mean square per block
    L = -0.691 + 10 * np.log10(z + 1e-20)
    g = z[L > -70]
    if not len(g):
        return -70.0
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g = z[(L > -70) & (L > rel)]
    return float(-0.691 + 10 * np.log10(g.mean()))


def true_peak_track(st, os_=4):
    """Per-sample true peak (max over channels of a 4x oversampled signal)."""
    st = np.atleast_2d(st)
    up = np.array([signal.resample_poly(c, os_, 1) for c in st])
    return np.abs(up).max(axis=0)[:st.shape[1] * os_].reshape(-1, os_).max(axis=1)


def true_peak_db(st):
    return float(20 * np.log10(true_peak_track(st).max() + 1e-12))


def limit(st, ceil_db=-1.0, look_ms=5):
    """Lookahead limiter on TRUE peak (4x oversampled check), ceiling ceil_db dBTP."""
    thr = 10 ** (ceil_db / 20)
    L = int(look_ms / 1000 * SR)
    for _ in range(4):                                # gain changes can move inter-sample peaks
        req = np.minimum(1.0, thr / np.maximum(true_peak_track(st), 1e-9))
        if req.min() >= 1.0:
            break
        g = smooth(minimum_filter1d(req, 2 * L + 1), L + 1)
        st = st * np.minimum(g, 1.0)
    tp = true_peak_track(st).max()
    if tp > thr:                                      # last resort: trim the whole mix
        st = st * (thr / tp)
    return st


def master(voice_st, back=None, target=-14.0):
    mix = voice_st
    if back is not None:
        back = np.pad(back, (0, max(0, voice_st.shape[1] - len(back))))[:voice_st.shape[1]]
        bst = np.stack([back, back])
        gb = 10 ** ((lufs(voice_st) - 3.0 - lufs(bst)) / 20)   # voice 3 dB above backing
        mix = voice_st + bst * gb
    gain = target - lufs(mix)
    for _ in range(3):                                # limiting lowers loudness: top it up
        out = limit(mix * 10 ** (gain / 20))
        miss = target - lufs(out)
        if abs(miss) < 0.1:
            break
        gain += miss
    return out


def write_wav24(path, st):
    st = np.clip(st, -1, 1)
    q = np.ascontiguousarray((st.T * (2 ** 23 - 1)).round().astype("<i4"))
    raw = q.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(path, "wb") as wf:
        wf.setnchannels(st.shape[0]); wf.setsampwidth(3); wf.setframerate(SR)
        wf.writeframes(raw)


def write_mp3(wav):
    """320 kbit/s MP3 next to the wav, only if ffmpeg is on PATH."""
    if not shutil.which("ffmpeg"):
        warn("ffmpeg not found on PATH, MP3 skipped. Install it with:  winget install Gyan.FFmpeg"
             "  (then open a NEW terminal)")
        return None
    mp3 = wav[:-4] + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-b:a", "320k", mp3], check=True)
    return mp3


# ---------- 4. backing: chords + bass + drums ----------
ROMAN = {"minor": ["i", "ii°", "III", "iv", "v", "VI", "VII"],
         "major": ["I", "ii", "iii", "IV", "V", "vi", "vii°"]}


def pick_chords(score, bpm, scale):
    """One chord per bar. Choose triad that fits melody notes in that bar."""
    key = "minor" if scale == "minor" else "major"
    sc = SCALES[key]
    triads = []
    for d in range(7):
        third = sc[(d + 2) % 7] + (12 if d + 2 >= 7 else 0)
        fifth = sc[(d + 4) % 7] + (12 if d + 4 >= 7 else 0)
        triads.append([sc[d], third, fifth])
    syl = [(s["start_s"], s["dur_s"], s["note"]) for l in score for s in l["syllables"]]
    bar = 4 * 60 / bpm
    if not syl:                                        # nothing sung: one home chord
        return [0], triads, bar, key
    total = max(a + b for a, b, _ in syl)
    nbars = int(total / bar) + 1
    prog = [0, 5, 2, 6] if key == "minor" else [0, 4, 5, 3]   # i VI III VII / I V vi IV
    chords, prev = [], 0
    for b in range(nbars):
        lo, hi = b * bar, (b + 1) * bar
        w = [0.0] * 7
        for st, d, nt in syl:
            ov = min(hi, st + d) - max(lo, st)
            if ov <= 0:
                continue
            pc = (nt - TONIC) % 12
            for k, tr in enumerate(triads):
                if pc in [x % 12 for x in tr]:
                    w[k] += ov
        if sum(w) == 0:
            chords.append(prev)
            continue
        w[prog[b % 4]] += 0.6 * bar                    # pop progression wins ties
        prev = max(range(7), key=lambda k: w[k])
        chords.append(prev)
    chords[-1] = 0                                     # end on home chord
    return chords, triads, bar, key


def _add(audio, sig, start_s, sr, gain):
    a = int(start_s * sr)
    n = min(len(sig), len(audio) - a)
    if n > 0 and a >= 0:
        audio[a:a + n] += sig[:n] * gain


def _pad(freq, dur, sr):
    n = int(dur * sr); tt = np.arange(n) / sr
    w = sum(np.sin(2 * np.pi * freq * k * tt) / k for k in (1, 2, 3, 4))
    w += sum(np.sin(2 * np.pi * freq * 1.004 * k * tt) / k for k in (1, 2, 3))
    env = np.minimum(1, tt / 0.12) * np.clip((dur - tt) / 0.3, 0, 1)
    return w * env


def _bass(freq, dur, sr):
    n = int(dur * sr); tt = np.arange(n) / sr
    w = np.sin(2 * np.pi * freq * tt) + 0.4 * np.sin(2 * np.pi * 2 * freq * tt)
    env = np.minimum(1, tt / 0.01) * np.exp(-tt / 0.9) * np.clip((dur - tt) / 0.05, 0, 1)
    return w * env


def _kick(sr):
    n = int(0.28 * sr); tt = np.arange(n) / sr
    ph = 2 * np.pi * np.cumsum(45 + 95 * np.exp(-tt / 0.035)) / sr
    return np.sin(ph) * np.exp(-tt / 0.10)


def _snare(sr, rng):
    n = int(0.22 * sr); tt = np.arange(n) / sr
    return (rng.standard_normal(n) * np.exp(-tt / 0.06) * 0.7
            + np.sin(2 * np.pi * 190 * tt) * np.exp(-tt / 0.05) * 0.5)


def _hat(sr, rng):
    n = int(0.07 * sr); tt = np.arange(n) / sr
    return np.diff(rng.standard_normal(n + 1)) * np.exp(-tt / 0.015)


def backing_audio(score, bpm, scale, length, beat_style="pop", sr=PREVIEW_SR):
    rng = np.random.default_rng(1)
    chords, triads, bar, key = pick_chords(score, bpm, scale)
    beat = bar / 4
    audio = np.zeros(length)
    for b, deg in enumerate(chords):
        t0 = b * bar
        tr = triads[deg]
        for semi in tr:                                # pad chord, whole bar
            _add(audio, _pad(midi_hz(TONIC - 12 + semi), bar, sr), t0, sr, 0.05)
        root = midi_hz(TONIC - 24 + tr[0])
        _add(audio, _bass(root, 1.9 * beat, sr), t0, sr, 0.35)         # beat 1
        _add(audio, _bass(root, 1.9 * beat, sr), t0 + 2 * beat, sr, 0.28)  # beat 3
        if beat_style == "none":
            continue
        kick, snare, hat = _kick(sr), _snare(sr, rng), _hat(sr, rng)
        if beat_style == "pop":
            for bt in (0, 2):
                _add(audio, kick, t0 + bt * beat, sr, 0.45)
            if b % 2 == 1:
                _add(audio, kick, t0 + 3.5 * beat, sr, 0.3)
            for bt in (1, 3):
                _add(audio, snare, t0 + bt * beat, sr, 0.28)
            for k in range(8):
                _add(audio, hat, t0 + k * beat / 2, sr, 0.10 if k % 2 == 0 else 0.06)
        else:                                          # ballad
            _add(audio, kick, t0, sr, 0.38)
            _add(audio, snare, t0 + 2 * beat, sr, 0.18)
            for bt in range(4):
                _add(audio, hat, t0 + bt * beat, sr, 0.05)
    names = [ROMAN[key][c] for c in chords]
    return audio, names


def write_wav(path, audio, sr=PREVIEW_SR):
    audio = audio / max(1e-9, np.abs(audio).max())
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((audio * 0.8 * 32767).astype(np.int16).tobytes())


# ---------- 6. pitch from the score ----------
def smooth(x, n):
    if n < 2:
        return x
    k = np.ones(n) / n
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")
