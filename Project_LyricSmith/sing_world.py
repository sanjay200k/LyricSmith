"""LyricSmith SING-WORLD: TTS lines re-sung with the WORLD vocoder.

How: edge-tts says a WHOLE line (with word times) -> WORLD splits it into
pitch (f0), spectral envelope (sp) and aperiodicity (ap) -> we throw the
speech pitch away, stretch only vowels to the score, draw a new pitch curve
from the score -> WORLD re-synthesises the line -> vocal chain -> mix.

Needs Python 3.11 venv (pyworld has no 3.14 wheel):
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1b --backing
Flags: --voice en-US-GuyNeural  --octave -1 (male range)  --formant 0.0 (-0.15..0.15)
       --scale --seed --auto --beat  (same as sing_voice.py)
Output: sing_world{tag}.wav (24-bit stereo 44.1 kHz), score{tag}.json, delivery{tag}.txt
"""
import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, time, wave
import numpy as np
import pyworld as pw
from scipy import signal
from scipy.ndimage import minimum_filter1d
import make_song as ms
import delivery as dv

SR = 44100
FP = 5.0                       # WORLD frame period, ms
FPS = 1000.0 / FP              # frames per second
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
VOICE = "en-US-GuyNeural"
WARN = []                      # fallbacks / warnings, printed at the end


def warn(msg):
    WARN.append(msg)
    print("WARN:", msg)


# ---------- 1. TTS (whole line, word times, cached) ----------
def _key(text, voice):
    return hashlib.sha1(f"{voice}|{text}".encode("utf-8")).hexdigest()[:16]


async def _edge(text, voice, mp3):
    import edge_tts
    c = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    audio, marks = bytearray(), []
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            marks.append([ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7])
    with open(mp3, "wb") as f:
        f.write(audio)
    return marks


def _sapi(text, wav):
    """Fallback: Windows SAPI, no word times. Text + path passed via env vars (no injection)."""
    env = dict(os.environ, LS_TEXT=text, LS_WAV=os.path.abspath(wav))
    ps = ("Add-Type -AssemblyName System.Speech; "
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SetOutputToWaveFile($env:LS_WAV); $s.Speak($env:LS_TEXT); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env=env, check=True,
                   capture_output=True)


def to_sr(x, sr0):
    if sr0 == SR:
        return x
    g = np.gcd(int(sr0), SR)
    return signal.resample_poly(x, SR // g, int(sr0) // g)


def tts_line(text, voice):
    """-> (audio at 44.1 kHz, marks [[word, start_s, end_s], ...] or None)."""
    import soundfile as sf
    os.makedirs(CACHE, exist_ok=True)
    base = os.path.join(CACHE, _key(text, voice))
    mp3, js = base + ".mp3", base + ".json"
    marks = None
    if not (os.path.exists(mp3) and os.path.exists(js)):
        try:
            marks = asyncio.run(_edge(text, voice, mp3))
            with open(js, "w", encoding="utf-8") as f:
                json.dump(marks, f)
        except Exception as ex:                    # no internet etc.
            warn(f"edge-tts failed ({ex.__class__.__name__}); SAPI fallback, no word times")
            wav = base + "_sapi.wav"
            _sapi(text, wav)
            x, sr0 = sf.read(wav, dtype="float64")
            return to_sr(x if x.ndim == 1 else x.mean(axis=1), sr0), None
    else:
        with open(js, encoding="utf-8") as f:
            marks = json.load(f)
    x, sr0 = sf.read(mp3, dtype="float64")
    if x.ndim > 1:
        x = x.mean(axis=1)
    return to_sr(x, sr0), marks


# ---------- 2. word alignment ----------
def _norm(w):
    return re.sub(r"[^0-9a-z]", "", w.lower())


def align_words(marks, words, total_s):
    """-> list of (start_s, end_s), one per score word."""
    if marks and len(marks) == len(words):
        if any(_norm(m[0]) != _norm(w) for m, w in zip(marks, words)):
            warn(f"word text mismatch, matched by position: {[m[0] for m in marks]}")
        spans = [(m[1], m[2]) for m in marks]
    else:
        if marks is not None:
            warn(f"{len(marks or [])} marks for {len(words)} words; spread by letters")
        a, b = (marks[0][1], marks[-1][2]) if marks else (0.0, total_s)
        wts = np.array([max(1, len(_norm(w))) for w in words], float)
        cut = a + (b - a) * np.concatenate([[0], np.cumsum(wts)]) / wts.sum()
        spans = list(zip(cut[:-1], cut[1:]))
    out = []                                        # let word end run into gap (max 30 ms)
    for i, (s, e) in enumerate(spans):
        nxt = spans[i + 1][0] if i + 1 < len(spans) else total_s
        out.append((s, max(e, min(nxt, e + 0.03))))
    return out


# ---------- 3. WORLD analysis (cached) ----------
def analyse(x, key):
    npz = os.path.join(CACHE, key + "_world.npz")
    if os.path.exists(npz):
        d = np.load(npz)
        return d["f0"], d["sp"], d["ap"]
    x = np.ascontiguousarray(x, dtype=np.float64)
    f0, t = pw.harvest(x, SR, f0_floor=60.0, f0_ceil=400.0, frame_period=FP)
    f0 = pw.stonemask(x, f0, t, SR)
    sp = pw.cheaptrick(x, f0, t, SR)
    ap = pw.d4c(x, f0, t, SR)
    np.savez_compressed(npz, f0=f0, sp=sp, ap=ap)
    return f0, sp, ap


def frame_energy(sp):
    """Low-band (<3 kHz) energy in dB: vowels high, fricatives (s, f, sh) low."""
    k = int(3000 / SR * 2 * (sp.shape[1] - 1))
    e = 10 * np.log10(sp[:, :k].sum(axis=1) + 1e-12)
    return np.convolve(e, np.ones(5) / 5, mode="same")      # 25 ms smooth


def vowel_like(f0, ap, thr=0.5):
    """Voiced AND periodic below 3 kHz (harvest alone also voices some fricatives)."""
    k = int(3000 / SR * 2 * (ap.shape[1] - 1))
    return (f0 > 0) & (ap[:, 1:k].mean(axis=1) < thr)


# ---------- 4. syllables inside a word (energy/voicing) ----------
def split_syllables(a, b, nsy, en, voiced):
    """Word frames [a,b) -> list of (onset0, vowel0, vowel1, coda1) per syllable."""
    b = max(b, a + 2 * nsy)
    cuts = list(np.linspace(a, b, nsy + 1).round().astype(int))
    w = (b - a) / nsy
    for k in range(1, nsy):                          # move cut to nearest energy valley
        lo, hi = int(cuts[k] - 0.35 * w), int(cuts[k] + 0.35 * w) + 1
        lo, hi = max(cuts[k - 1] + 1, lo), min(b - 1, hi)
        if hi > lo:
            cuts[k] = lo + int(np.argmin(en[lo:hi]))
    segs = []
    for k in range(nsy):
        s0, s1 = cuts[k], max(cuts[k + 1], cuts[k] + 2)
        e = en[s0:s1]
        good = np.where(voiced[s0:s1] & (e >= e.max() - 15))[0]
        if len(good) < 4:                            # short vowel: take all voiced frames
            good = np.where(voiced[s0:s1])[0]
        if len(good) >= 2:
            v0, v1 = s0 + good[0], s0 + good[-1] + 1
        else:                                        # fallback: middle half is "vowel"
            q = (s1 - s0) // 4
            v0, v1 = s0 + q, max(s0 + q + 1, s1 - q)
        segs.append((s0, v0, v1, s1))
    return segs


# ---------- 5. time map (only vowels stretch) ----------
def map_syllable(seg, T):
    """Fractional source frame index for T output frames."""
    s0, v0, v1, s1 = seg
    n_on, n_v, n_co = v0 - s0, v1 - v0, s1 - v1
    cons = n_on + n_co
    min_v = max(2, min(n_v, T // 3))
    c = 1.0 if cons + min_v <= T else max(0.3, (T - min_v) / max(1, cons))
    c = min(c, 1.3)                                  # consonant stretch cap
    o_on, o_co = int(round(n_on * c)), int(round(n_co * c))
    o_v = max(1, T - o_on - o_co)
    u = np.arange(o_v) / o_v
    if o_v >= 2 * n_v:                               # long hold: steady vowel, glide at end
        u = np.where(u < 0.8, u * 0.5 / 0.8, 0.5 + (u - 0.8) * 0.5 / 0.2)
    parts = [np.linspace(s0, v0, o_on, endpoint=False),
             v0 + u * n_v,
             np.linspace(v1, s1, o_co, endpoint=False)]
    return np.concatenate(parts)[:T]


def interp_frames(m, src):
    """Linear interpolation of rows of m at fractional indices src."""
    src = np.clip(src, 0, len(m) - 1)
    i = np.floor(src).astype(int)
    j = np.minimum(i + 1, len(m) - 1)
    f = (src - i)[:, None]
    return m[i] * (1 - f) + m[j] * f


# ---------- 6. pitch from the score ----------
def smooth(x, n):
    if n < 2:
        return x
    k = np.ones(n) / n
    return np.convolve(np.pad(x, (n // 2, n - 1 - n // 2), mode="edge"), k, mode="valid")


def score_midi(syls, offs, N, octave, rng):
    """Per-frame MIDI curve for a line (continuous, legato)."""
    base = np.full(N, np.nan)
    for e, o in zip(syls, offs):
        T = max(1, int(round(e["dur_s"] * FPS)))
        tt = np.arange(T) / FPS
        m = np.full(T, e["note"] + 12 * octave + e.get("detune_cents", 0) / 100.0)
        g = e.get("glide_from")
        if g is not None:                            # portamento ~60 ms
            p = np.clip(tt / 0.06, 0, 1)
            m += (g - e["note"]) * (1 - p * p * (3 - 2 * p))
        if e.get("bend_start_st"):                   # scoop
            m += e["bend_start_st"] * np.exp(-tt / 0.05)
        if e.get("bend_end_st"):                     # fall
            m += e["bend_end_st"] * np.clip((tt / e["dur_s"] - 0.7) / 0.3, 0, 1)
        base[o:o + T] = m[:max(0, N - o)]
    idx = np.where(~np.isnan(base))[0]               # hold pitch through gaps
    base = np.interp(np.arange(N), idx, base[idx])
    base = smooth(base, 5)                            # 25 ms note-to-note transition
    for e, o in zip(syls, offs):                      # vibrato on top
        vc = e.get("vib_cents", 0)
        if not vc:
            continue
        T = max(1, int(round(e["dur_s"] * FPS)))
        tt = np.arange(min(T, N - o)) / FPS
        ramp = np.clip((tt - e.get("vib_delay", 0.4) * e["dur_s"]) / 0.2, 0, 1)
        base[o:o + len(tt)] += ramp * (vc / 100) * np.sin(2 * np.pi * 5.5 * tt)
    drift = smooth(rng.standard_normal(N + 80), 60)[:N]   # slow +-3 cent drift
    drift = np.clip(drift / (drift.std() + 1e-9) * 1.5, -3, 3) / 100
    return base + drift


# ---------- 7. formant warp ----------
def warp_formant(sp, alpha):
    if not alpha:
        return sp
    k = np.arange(sp.shape[1]) / (1 + alpha)          # alpha>0: formants up (brighter)
    return interp_frames(sp.T, k).T


# ---------- 8. render one line ----------
def line_words(line):
    """Score words of a line in order: [(word, [syllables])]."""
    out, seen = [], {}
    for e in line["syllables"]:
        if e["wid"] not in seen:
            seen[e["wid"]] = len(out)
            out.append((e["word"], []))
        out[seen[e["wid"]]][1].append(e)
    for _, sy in out:
        sy.sort(key=lambda e: e["sidx"])
    return out


def render_line(line, voice, octave, formant, rng):
    """-> (audio, start_s) for one line, ONE WORLD synthesis."""
    words = line_words(line)
    text = " ".join(w for w, _ in words)
    x, marks = tts_line(text, voice)
    f0s, sp, ap = analyse(x, _key(text, voice))
    en, voiced = frame_energy(sp), f0s > 0
    vow = vowel_like(f0s, ap)
    spans = align_words(marks, [w for w, _ in words], len(x) / SR)
    onset = np.argmax(en > en.max() - 35) / FPS - 0.01    # edge says 0.1 s for word 1; snap to audio
    if onset > spans[0][0]:
        spans[0] = (min(onset, spans[0][1] - 0.04), spans[0][1])
    syls = [e for _, sy in words for e in sy]
    t0 = syls[0]["start_s"]
    t1 = max(e["start_s"] + e["dur_s"] for e in syls)
    N = int(np.ceil((t1 - t0) * FPS)) + 4
    src = np.full(N, -1.0)                            # -1 = silence
    gain = np.zeros(N)
    vmask = np.zeros(N, bool)                         # inside a vowel -> force voiced
    offs = []
    for (w, sy), (ws, we) in zip(words, spans):
        a = int(ws * FPS)
        b = min(len(f0s), max(int(np.ceil(we * FPS)), a + 2 * len(sy)))
        segs = split_syllables(a, b, len(sy), en, vow)
        for e, seg in zip(sy, segs):
            o = int(round((e["start_s"] - t0) * FPS)); offs.append(o)
            T = max(2, int(round(e["dur_s"] * e.get("gate", 1.0) * FPS)))
            T = min(T, N - o)
            m = map_syllable(seg, T)
            src[o:o + len(m)] = m
            vm = (m >= seg[1]) & (m < seg[2])
            vmask[o:o + len(m)] |= vm
            tt = np.arange(len(m)) / FPS
            g = np.full(len(m), 10 ** (e["vol_db"] / 20))
            if e.get("shape") == "swell":
                g *= 0.6 + 0.4 * np.sin(np.pi * tt / e["dur_s"])
            elif e.get("shape") == "fade":
                g *= 1 - 0.6 * np.clip((tt / e["dur_s"] - 0.4) / 0.6, 0, 1)
            gain[o:o + len(m)] = g
    live = src >= 0
    s2 = np.where(live, src, 0)
    f_sp = np.exp(interp_frames(np.log(sp + 1e-16), s2))
    f_ap = interp_frames(ap, s2)
    breath = max(e.get("breath", 0) for e in syls)
    if breath:                                         # whisper lines: breathier
        f_ap = f_ap * (1 - 0.5 * breath) + 0.5 * breath
    f_ap[~live] = 1.0
    f_sp = warp_formant(f_sp, formant)
    v_src = vowel_like(f0s, ap, 0.6)[np.clip(np.round(s2).astype(int), 0, len(voiced) - 1)]
    v_out = live & (v_src | vmask)
    v_out = np.convolve(v_out, np.ones(3), "same") >= 2   # fill 1-frame holes
    v_out &= live
    midi = score_midi(syls, offs, N, octave, rng)
    f0 = np.where(v_out, ms.midi_hz(midi), 0.0)
    y = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(f_sp),
                      np.ascontiguousarray(f_ap), SR, FP)
    gs = np.interp(np.arange(len(y)) / SR * FPS, np.arange(N), gain)
    gs = smooth(gs, int(0.010 * SR))                  # 10 ms gain smoothing
    return y * gs, t0, breath


def breath_noise(rng, level=0.02):
    """~150 ms band-passed breath."""
    n = int(0.15 * SR)
    sos = signal.butter(2, [900, 5000], "bandpass", fs=SR, output="sos")
    x = signal.sosfilt(sos, rng.standard_normal(n))
    env = np.sin(np.pi * np.arange(n) / n) ** 2
    return x / (np.abs(x).max() + 1e-9) * env * level


def render_world(score, voice=VOICE, octave=-1, formant=0.0, seed=1):
    """Score -> dry mono voice at 44.1 kHz."""
    rng = np.random.default_rng(seed)
    lines = [l for l in score if l["syllables"]]
    end = max(e["start_s"] + e["dur_s"] for l in lines for e in l["syllables"])
    out = np.zeros(int((end + 2.5) * SR))
    prev_end = 0.0
    for li, line in enumerate(lines):
        y, t0, br = render_line(line, voice, octave, formant, rng)
        a = int(t0 * SR)
        out[a:a + len(y)] += y[:len(out) - a]
        if br or (li > 0 and t0 - prev_end > 0.35):      # breath before line
            b = breath_noise(rng, 0.03 if br else 0.012)
            s = max(0, a - len(b) - int(0.02 * SR))
            out[s:s + len(b)] += b[:len(out) - s] * (np.abs(y).max() + 1e-9)
        prev_end = t0 + len(y) / SR
        print(f"  line {li + 1}/{len(lines)} done")
    return out / (np.abs(out).max() + 1e-9) * 0.9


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
def _biquad_shelf(f0, gain_db, q=0.707, sr=SR):
    A = 10 ** (gain_db / 40); w = 2 * np.pi * f0 / sr; al = np.sin(w) / (2 * q); c = np.cos(w)
    b = [A * ((A + 1) + (A - 1) * c + 2 * np.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c),
         A * ((A + 1) + (A - 1) * c - 2 * np.sqrt(A) * al)]
    a = [(A + 1) - (A - 1) * c + 2 * np.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c),
         (A + 1) - (A - 1) * c - 2 * np.sqrt(A) * al]
    return np.array(b) / a[0], np.array(a) / a[0]


def lufs(st, sr=SR):
    """Approx integrated loudness (BS.1770 K-weight + gating). st: (ch, n)."""
    st = np.atleast_2d(st)
    b1, a1 = _biquad_shelf(1681, 4.0, sr=sr)
    hp = signal.butter(2, 38, "highpass", fs=sr, output="sos")
    k = np.array([signal.sosfilt(hp, signal.lfilter(b1, a1, c)) for c in st])
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    if k.shape[1] < blk:
        return -70.0
    ms_ = np.array([(k[:, i:i + blk] ** 2).mean(axis=1).sum()
                    for i in range(0, k.shape[1] - blk, hop)])
    L = -0.691 + 10 * np.log10(ms_ + 1e-12)
    g = ms_[L > -70]
    if not len(g):
        return -70.0
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    g = ms_[(L > -70) & (L > rel)]
    return float(-0.691 + 10 * np.log10(g.mean()))


def limit(st, ceil_db=-1.0, look_ms=5):
    """Lookahead brickwall limiter (vectorised)."""
    thr = 10 ** (ceil_db / 20)
    peak = np.abs(st).max(axis=0)
    req = np.minimum(1.0, thr / np.maximum(peak, 1e-9))
    L = int(look_ms / 1000 * SR)
    g = minimum_filter1d(req, 2 * L + 1)
    g = smooth(g, L + 1)
    return np.clip(st * g, -thr, thr)


def master(voice_st, back=None, target=-14.0):
    mix = voice_st
    if back is not None:
        back = np.pad(back, (0, max(0, voice_st.shape[1] - len(back))))[:voice_st.shape[1]]
        bst = np.stack([back, back])
        gb = 10 ** ((lufs(voice_st) - 3.0 - lufs(bst)) / 20)   # voice 3 dB above backing
        mix = voice_st + bst * gb
    mix = mix * 10 ** ((target - lufs(mix)) / 20)
    return limit(mix)


def write_wav24(path, st):
    st = np.clip(st, -1, 1)
    q = np.ascontiguousarray((st.T * (2 ** 23 - 1)).round().astype("<i4"))
    raw = q.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(path, "wb") as wf:
        wf.setnchannels(st.shape[0]); wf.setsampwidth(3); wf.setframerate(SR)
        wf.writeframes(raw)


def write_mp3(wav):
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found on PATH, MP3 skipped")
        return None
    mp3 = wav[:-4] + ".mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-b:a", "192k", mp3], check=True)
    return mp3


# ---------- main ----------
if __name__ == "__main__":
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--lyrics", default="sing.txt")
    ap_.add_argument("--bpm", type=int, default=80)
    ap_.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--tag", default="")
    ap_.add_argument("--auto", default="on", choices=["on", "off"])
    ap_.add_argument("--voice", default=VOICE, help="edge-tts voice (default en-US-GuyNeural)")
    ap_.add_argument("--backing", action="store_true")
    ap_.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap_.add_argument("--formant", type=float, default=0.0, help="-0.15..0.15 envelope warp")
    ap_.add_argument("--octave", type=int, default=-1, help="shift score octaves (-1 = male range)")
    a = ap_.parse_args()
    if not -0.15 <= a.formant <= 0.15:
        a.formant = float(np.clip(a.formant, -0.15, 0.15)); warn(f"--formant clipped to {a.formant}")
    T0 = time.time()
    with open(a.lyrics, encoding="utf-8-sig") as f:
        lines = ms.parse(f.read())
    score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on")
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
    print(f"singing {len(score)} lines with {a.voice} (WORLD), wait...")
    dry = render_world(score, a.voice, a.octave, a.formant, a.seed)
    st = vocal_chain(dry)
    back = None
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, st.shape[1], a.beat, sr=SR)
        print("chords per bar:", " ".join(names))
    out = master(st, back)
    wav = f"sing_world{a.tag}.wav"
    write_wav24(wav, out)
    mp3 = write_mp3(wav)
    print(f"render time {time.time() - T0:.1f} s | peak {20 * np.log10(np.abs(out).max()):.1f} dBFS"
          f" | {lufs(out):.1f} LUFS")
    if WARN:
        print("fallbacks/warnings:", *WARN, sep="\n  - ")
    print("wrote", *[os.path.abspath(p) for p in (wav, mp3, f"score{a.tag}.json",
                                                  f"delivery{a.tag}.txt") if p], sep="\n  ")
