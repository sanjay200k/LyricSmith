"""LyricSmith SING-WORLD: TTS lines re-sung with the WORLD vocoder.

How: edge-tts says a WHOLE line (with word times) -> WORLD splits it into
pitch (f0), spectral envelope (sp) and aperiodicity (ap) -> we throw the
speech pitch away, stretch only the steady vowel core to the score, draw a new
pitch curve from the score -> WORLD re-synthesises the line -> vocal chain -> mix.

Needs Python 3.11 venv (pyworld has no 3.14 wheel):
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1b --backing
Flags: --voice en-US-GuyNeural (--voice list / list:en-US = show voices)
       --octave -1 (male range)  --formant 0.0 (-0.15..0.15)  --wiggle 0.2 (0 = off)
       --expression on|off (default on, settings in expression.json)  --gamaka  --expr-config PATH
       --split-test "moonlight little"  (print syllable splits, no song)
       --scale --seed --auto --beat  (same as sing_voice.py)
Output: sing_world{tag}.wav (24-bit stereo 44.1 kHz), score{tag}.json, delivery{tag}.txt
"""
import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, sys, time, wave
import numpy as np
import pyworld as pw
from scipy import signal
from scipy.ndimage import minimum_filter1d
import make_song as ms
import delivery as dv
import export as ex
from text_frontend import tamil
import expression as xp

SR = 44100
FP = 5.0                       # WORLD frame period, ms
FPS = 1000.0 / FP              # frames per second
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")
VOICE = "en-US-GuyNeural"
TAMIL_HOLD_CODA = 0.15                    # held Tamil syllable: coda only in the last 15 % of the note
CONS_CAP = 1.3                 # consonants never stretch more than this
CORE_DROP_DB = 7.0             # vowel core = frames within 7 dB of the syllable's vowel peak
BREATH_DB = -28.0              # breath level below the voice peak
F0_LO, F0_HI = 75.0, 400.0     # comfortable sung range for the TTS voices (Hz)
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


def list_voices(prefix=""):
    """Print edge-tts voices whose name starts with prefix (needs internet)."""
    import edge_tts
    vs = asyncio.run(edge_tts.list_voices())
    for v in sorted(vs, key=lambda v: v["ShortName"]):
        if v["ShortName"].lower().startswith(prefix.lower()):
            print(f"{v['ShortName']:40} {v['Gender']:7} {v['Locale']}")


# ---------- 2. word alignment ----------
def _norm(w):
    return re.sub(r"[^\w]", "", w.lower())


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


def snap_spans(spans, en, win_s=0.03):
    """Move touching word borders to the quietest frame within +-30 ms of edge's mark."""
    out, w = list(spans), int(win_s * FPS)
    onset = np.argmax(en > en.max() - 35) / FPS - 0.01    # edge says 0.1 s for word 1; snap to audio
    if onset > out[0][0]:
        out[0] = (min(onset, out[0][1] - 0.04), out[0][1])
    for i in range(1, len(out)):
        (ps, pe), (s, e) = out[i - 1], out[i]
        if s - pe > 0.035:                          # a real pause between words: keep it
            continue
        k = int(round(s * FPS))
        lo, hi = max(0, k - w), min(len(en), k + w + 1)
        if hi - lo < 3:
            continue
        ns = (lo + int(np.argmin(en[lo:hi]))) / FPS
        ns = min(max(ns, ps + 0.02), e - 0.02)
        out[i - 1], out[i] = (ps, ns), (ns, e)
    return out


# ---------- 3. WORLD analysis (cached) + frame features ----------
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


def kbin(nb, hz):
    """Spectrum bin index of hz (nb = bins in a WORLD frame)."""
    return int(hz / SR * 2 * (nb - 1))


def band_db(sp, lo, hi):
    return 10 * np.log10(sp[:, kbin(sp.shape[1], lo):kbin(sp.shape[1], hi)].sum(axis=1) + 1e-12)


def frame_energy(sp):
    """Low-band (<3 kHz) energy in dB: vowels high, fricatives (s, f, sh) low."""
    return np.convolve(band_db(sp, 0, 3000), np.ones(5) / 5, mode="same")   # 25 ms smooth


def vowel_like(f0, ap, thr=0.5):
    """Voiced AND periodic below 3 kHz (harvest alone also voices some fricatives)."""
    k = kbin(ap.shape[1], 3000)
    return (f0 > 0) & (ap[:, 1:k].mean(axis=1) < thr)


def vowel_strength(sp, voiced):
    """dB score: 300-3500 Hz energy, minus a penalty when <400 Hz dominates
    (nasal / liquid murmur: m n l r w). Unvoiced frames get -60."""
    ev, lo = band_db(sp, 300, 3500), band_db(sp, 50, 400)
    vs = np.where(voiced, ev - 0.5 * np.maximum(0, lo - ev), -60.0)
    return smooth(vs, 3)


def spectral_flux(sp):
    """Mean change of the 300-4000 Hz log envelope (dB/frame): big at sound borders."""
    L = 10 * np.log10(sp[:, kbin(sp.shape[1], 300):kbin(sp.shape[1], 4000)] + 1e-12)
    fx = np.zeros(len(sp))
    fx[1:-1] = np.abs(L[2:] - L[:-2]).mean(axis=1) / 2
    return fx


def flatness(sp):
    """Spectral flatness 300-4000 Hz (0 = peaky/tonal, 1 = flat/noisy)."""
    s = sp[:, kbin(sp.shape[1], 300):kbin(sp.shape[1], 4000)] + 1e-12
    return np.exp(np.log(s).mean(axis=1)) / s.mean(axis=1)


def features(f0, sp, ap):
    vow = vowel_like(f0, ap)
    return dict(en=frame_energy(sp), vs=vowel_strength(sp, vow), fx=spectral_flux(sp),
                fl=flatness(sp), vow=vow)


# ---------- 4. syllables inside a word ----------
def find_nuclei(vs, a, b, n):
    """Up to n vowel peaks in [a,b): >= 40 ms apart, with a >= 2 dB dip between them."""
    seg, peaks = vs[a:b], []
    for i in np.argsort(seg)[::-1]:
        if seg[i] < seg.max() - 15 or len(peaks) == n:
            break
        if (i > 0 and seg[i] < seg[i - 1]) or (i < len(seg) - 1 and seg[i] < seg[i + 1]):
            continue                                 # not a local maximum
        ok = all(abs(p - i) >= 8 and seg[min(p, i):max(p, i) + 1].min() <= min(seg[p], seg[i]) - 2
                 for p in peaks)
        if ok:
            peaks.append(i)
    return sorted(a + p for p in peaks)


def has_coda(txt):
    return bool(re.search(r"[^aeiouy~]$", txt.lower()))


def has_onset(txt):
    return bool(re.match(r"[^aeiouy~]", txt.lower()))


def cut_in_valley(lo, hi, left, right, F):
    """Cut point in [lo,hi): inside the low 'vowel strength' valley, at a consonant border.
    Never in the middle of one consonant: start of valley if only the right syllable has a
    consonant, end if only the left one has, else the biggest spectral change (cluster border)."""
    vs, fx = F["vs"], F["fx"]
    if hi - lo < 2:
        return lo
    m = lo + int(np.argmin(vs[lo:hi]))
    r0, r1 = m, m + 1
    while r0 > lo and vs[r0 - 1] <= vs[m] + 3:
        r0 -= 1
    while r1 < hi and vs[r1] <= vs[m] + 3:
        r1 += 1
    coda, onset = has_coda(left), has_onset(right)
    if onset and not coda:
        return r0
    if coda and not onset:
        return r1
    if coda and onset and r1 - r0 >= 3:
        return r0 + int(np.argmax(fx[r0:r1]))
    return m


def cut_between(p, q, left, right, F):
    """Cut between vowel peaks p < q. The consonants between the two vowel cores go to the
    syllable that spells them; a cluster both spell (moo|n|light, u|n|der) is cut at its inner
    border: the letter-ratio point, moved to the biggest spectral change near it."""
    lc1 = vowel_core(p, q, F, p)[1]
    rc0 = vowel_core(p + 1, q + 1, F, q)[0]
    if rc0 - lc1 < 2:                                # vowel meets vowel: deepest dip
        return p + 1 + int(np.argmin(F["vs"][p + 1:q]))
    coda = re.search(r"[^aeiouy~]*$", left.lower()).group(0)
    onset = re.match(r"[^aeiouy~]*", right.lower()).group(0)
    if not coda:
        return lc1
    if not onset:
        return rc0
    g = lc1 + (rc0 - lc1) * len(coda) / (len(coda) + len(onset))
    w = max(1, int(0.25 * (rc0 - lc1)))
    lo, hi = max(lc1 + 1, int(g) - w), min(rc0 - 1, int(g) + w + 1)
    if hi <= lo:
        return int(round(g))
    i = np.arange(lo, hi)
    return int(i[np.argmax(F["fx"][lo:hi] - 0.05 * np.abs(i - g))])


def syllable_cuts(a, b, texts, F):
    """-> (cut frames [a, ..., b], vowel peaks or None per syllable)."""
    n = len(texts)
    if n == 1:
        return [a, b], [None]
    peaks = find_nuclei(F["vs"], a, b, n)
    if len(peaks) == n:                              # one clear vowel per syllable
        cuts = [a] + [cut_between(p, q, texts[k], texts[k + 1], F)
                      for k, (p, q) in enumerate(zip(peaks, peaks[1:]))] + [b]
        return cuts, peaks
    wts = np.array([max(1, len(t)) for t in texts], float)       # fallback: letter count
    guess = a + (b - a) * np.cumsum(wts)[:-1] / wts.sum()
    half = 0.35 * (b - a) / n
    cuts = [a]
    for k, g in enumerate(guess):
        lo, hi = max(cuts[-1] + 2, int(g - half)), min(b - 2, int(g + half) + 1)
        cuts.append(cut_in_valley(lo, hi, texts[k], texts[k + 1], F) if hi > lo else int(g))
    return cuts + [b], [None] * n


def vowel_core(s0, s1, F, peak=None):
    """Steady vowel part of syllable [s0,s1): grow from the vowel peak while frames stay
    within CORE_DROP_DB of it, the envelope is stable (flux < 6 dB) and not noisy."""
    vs, fx, fl = F["vs"], F["fx"], F["fl"]
    if peak is None or not s0 <= peak < s1:
        peak = s0 + int(np.argmax(vs[s0:s1]))
    if vs[peak] <= -50:                              # nothing voiced: middle half is "vowel"
        q = (s1 - s0) // 4
        return s0 + q, max(s0 + q + 1, s1 - q)
    thr = vs[peak] - CORE_DROP_DB
    ok = lambda i: vs[i] >= thr and fx[i] < 6 and fl[i] < 0.5
    v0, v1 = peak, peak + 1
    while v0 > s0 and ok(v0 - 1):
        v0 -= 1
    while v1 < s1 and ok(v1):
        v1 += 1
    while v1 - v0 < 3 and (v0 > s0 or v1 < s1):      # at least 15 ms of core
        if v0 > s0:
            v0 -= 1
        if v1 - v0 < 3 and v1 < s1:
            v1 += 1
    return v0, v1


def split_syllables(a, b, texts, F):
    """Word frames [a,b) -> [(onset0, core0, core1, coda1)] per syllable."""
    b = max(b, a + 3 * len(texts))
    cuts, peaks = syllable_cuts(a, b, texts, F)
    segs = []
    for k in range(len(texts)):
        s0, s1 = cuts[k], max(cuts[k + 1], cuts[k] + 2)
        segs.append((s0, *vowel_core(s0, s1, F, peaks[k]), s1))
    return segs


# ---------- 5. time map (only the vowel core stretches) ----------
def drift_walk(n, amp, rng):
    """Slow random walk, peak +-amp (frames): keeps a held vowel from sounding frozen."""
    w = np.cumsum(rng.standard_normal(n))
    w -= np.linspace(w[0], w[-1], n)
    w = smooth(w, 40)
    return w / (np.abs(w).max() + 1e-9) * amp


def map_syllable(seg, T, rng=None, coda_frac=None):
    """-> (fractional source frame per output frame [T], (out onset, out core, out coda)).
    coda_frac: optional cap, coda <= this share of T (played faster, never stretched). None = off."""
    s0, v0, v1, s1 = seg
    n_on, n_v, n_co = v0 - s0, v1 - v0, s1 - v1
    cons = n_on + n_co
    min_v = max(2, min(n_v, T // 3))
    c = 1.0 if cons + min_v <= T else max(0.3, (T - min_v) / max(1, cons))
    c = min(c, CONS_CAP)
    o_on, o_co = int(round(n_on * c)), int(round(n_co * c))
    if coda_frac is not None:
        o_co = min(o_co, int(T * coda_frac))
    o_v = max(1, T - o_on - o_co)
    u = np.arange(o_v) / o_v
    if o_v >= 2 * n_v:                               # long hold: 85 % of time on first 70 % of core
        u = np.where(u < 0.85, u * 0.7 / 0.85, 0.7 + (u - 0.85) * 0.3 / 0.15)
    core = v0 + u * n_v
    if rng is not None and o_v >= 1.5 * n_v and n_v >= 3:     # envelope drift on stretched vowels
        core = np.clip(core + drift_walk(o_v, min(1.5, 0.2 * n_v), rng), v0, v1 - 1)
    parts = [np.linspace(s0, v0, o_on, endpoint=False), core,
             np.linspace(v1, s1, o_co, endpoint=False)]
    return np.concatenate(parts)[:T], (o_on, o_v, o_co)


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


def note_midi(e, n, octave):
    """MIDI curve over the n core frames of one note: note + detune + scoop + fall."""
    tt = np.arange(n) / FPS
    m = np.full(n, e["note"] + 12 * octave + e.get("detune_cents", 0) / 100.0)
    if e.get("bend_start_st"):                       # scoop into the vowel
        m += e["bend_start_st"] * np.exp(-tt / 0.05)
    if e.get("bend_end_st"):                         # fall at the end
        m += e["bend_end_st"] * np.clip((np.arange(n) / max(1, n - 1) - 0.7) / 0.3, 0, 1)
    return m


def bridge(base, a, b):
    """Cosine slide from base[a-1] to base[b] over frames [a, b)."""
    y0, y1 = base[a - 1], base[b]
    p = (np.arange(b - a) + 1) / (b - a + 1)
    base[a:b] = y0 + (y1 - y0) * (1 - np.cos(np.pi * p)) / 2


def transition(c_prev, c_next, glide):
    """Frames [a,b) where the pitch moves between two vowel cores.
    Normal: last 60 ms before the next vowel (= its onset consonant), min 40 ms.
    glide_from (portamento): 80 ms, may slide into the start of the next vowel."""
    a, b = c_prev[1], c_next[0]
    if b - a > 12:
        a = b - 12
    need = 16 if glide else 8
    if b - a < need:
        extra = need - (b - a)
        if glide:
            b += min(extra, (c_next[1] - c_next[0]) // 3)
        else:
            a -= min(extra // 2, (c_prev[1] - c_prev[0]) // 4)
            b += min(extra - extra // 2, (c_next[1] - c_next[0]) // 4)
    return a, b


def add_vibrato(base, syls, offs, cores, rng):
    """Vibrato on the vowel core only; depth grows from 60 % to 100 % over the note."""
    for e, o, (c0, c1) in zip(syls, offs, cores):
        vc = e.get("vib_cents", 0)
        if not vc or c1 <= c0:
            continue
        tt = (np.arange(c0, c1) - o) / FPS
        d0 = e.get("vib_delay", 0.4) * e["dur_s"]
        ramp = np.clip((tt - d0) / 0.2, 0, 1)
        grow = 0.6 + 0.4 * np.clip((tt - d0) / max(0.3, e["dur_s"] - d0), 0, 1)
        tail = np.clip((c1 - np.arange(c0, c1)) / 4, 0, 1)        # fade out, no pitch step
        rate = 5.5 + rng.uniform(-0.3, 0.3)
        base[c0:c1] += ramp * grow * tail * vc / 100 * np.sin(2 * np.pi * rate * tt)


def pitch_curve(syls, offs, cores, N, octave, rng, expr=None):
    """Per-frame MIDI for a line. Notes sit on vowel cores; pitch moves on consonants.
    expr = expression.Expr (--expression on) -> pitch_curve_expr; None = the old curve."""
    if expr is not None:
        return pitch_curve_expr(syls, offs, cores, N, octave, expr)
    base = np.full(N, np.nan)
    for e, (c0, c1) in zip(syls, cores):
        base[c0:c1] = note_midi(e, c1 - c0, octave)
    for i in range(len(cores) - 1):
        a, b = transition(cores[i], cores[i + 1], syls[i + 1].get("glide_from") is not None)
        if 1 <= a < b < N and not np.isnan(base[a - 1]) and not np.isnan(base[b]):
            bridge(base, a, b)
    idx = np.where(~np.isnan(base))[0]               # hold pitch through rests
    base = smooth(np.interp(np.arange(N), idx, base[idx]), 3)
    add_vibrato(base, syls, offs, cores, rng)
    drift = smooth(rng.standard_normal(N + 80), 60)[:N]   # slow +-3 cent drift
    drift = np.clip(drift / (drift.std() + 1e-9) * 1.5, -3, 3) / 100
    return base + drift


def pitch_curve_expr(syls, offs, cores, N, octave, X):
    """--expression on: note + scoop/release/gamaka, bridges (glide only inside a word),
    then drift + jitter + late vibrato. Replaces the old vibrato and +-3 cent drift."""
    parts = xp.pitch_parts(syls, offs, cores, N, X.cfg, X.rng, X.gamaka, X.stats)
    shape = (parts["scoop"] + parts["release"] + parts["gamaka"]) / 100
    base = np.full(N, np.nan)
    for e, (c0, c1) in zip(syls, cores):
        base[c0:c1] = note_midi(e, c1 - c0, octave) + shape[c0:c1]
    idx = np.where(~np.isnan(base))[0]               # consonants/rests hold the previous note
    base = base[idx][np.clip(np.searchsorted(idx, np.arange(N), side="right") - 1, 0, None)]
    for i in range(len(cores) - 1):
        if syls[i + 1].get("wid") == syls[i].get("wid") and X.cfg["glide"]["on"]:
            a, b = xp.glide_span(cores[i], cores[i + 1], X.cfg, X.rng)
            X.stats["glides"] += 1
        else:
            a, b = xp.word_start_span(cores[i], cores[i + 1])
        if 1 <= a < b < N:
            bridge(base, a, b)
    base = smooth(base, 3)
    return base + (parts["drift"] + parts["jitter"] + parts["vibrato"]) / 100


# ---------- 7. formant warp + note "life" ----------
def warp_formant(sp, alpha):
    if not alpha:
        return sp
    k = np.arange(sp.shape[1]) / (1 + alpha)          # alpha>0: formants up (brighter)
    return interp_frames(sp.T, k).T


def shimmer(n, rng, db=0.35):
    """Slow random loudness wobble (3-6 Hz), peak +-db dB (stays under 0.5 dB)."""
    if n < 60:
        return np.ones(n)
    sos = signal.butter(2, [3, 6], "bandpass", fs=FPS, output="sos")
    s = signal.sosfilt(sos, rng.standard_normal(n + 100))[100:]
    return 10 ** (db * s / (np.abs(s).max() + 1e-9) / 20)


def edge_air(n):
    """Extra aperiodicity at note start (30 ms) and end (50 ms): softer, natural edges."""
    k = np.arange(n)
    return 0.10 * np.clip(1 - k / 6, 0, 1) + 0.12 * np.clip(1 - (n - 1 - k) / 10, 0, 1)


def syllable_gain(e, n, rng):
    tt = np.arange(n) / FPS
    g = np.full(n, 10 ** (e["vol_db"] / 20))
    if e.get("shape") == "swell":
        g *= 0.6 + 0.4 * np.sin(np.pi * tt / e["dur_s"])
    elif e.get("shape") == "fade":
        g *= 1 - 0.6 * np.clip((tt / e["dur_s"] - 0.4) / 0.6, 0, 1)
    return g * shimmer(n, rng)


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


def plan_line(line, voice, octave, rng, expr=None):
    """Everything WORLD needs for one line, plus per-syllable frame info.
    expr (--expression on): note starts humanized, phrase dynamics + release fade on the gain."""
    words = line_words(line)
    if expr is not None:                              # 9. humanize timing (render only, score unchanged)
        flat = xp.humanize([e for _, sy in words for e in sy], expr.cfg, expr.rng, expr.stats)
        it = iter(flat)
        words = [(w, [next(it) for _ in sy]) for w, sy in words]
    text = " ".join(w for w, _ in words)
    x, marks = tts_line(text, voice)
    f0s, sp, ap = analyse(x, _key(text, voice))
    F = features(f0s, sp, ap)
    spans = snap_spans(align_words(marks, [w for w, _ in words], len(x) / SR), F["en"])
    syls = [e for _, sy in words for e in sy]
    t0 = syls[0]["start_s"]
    N = int(np.ceil((max(e["start_s"] + e["dur_s"] for e in syls) - t0) * FPS)) + 4
    P = dict(src=np.full(N, -1.0), gain=np.zeros(N), air=np.zeros(N), core=np.zeros(N, bool),
             offs=[], cores=[], info=[], syls=syls, t0=t0, N=N, f0s=f0s, sp=sp, ap=ap, expr=expr)
    for (w, sy), (ws, we) in zip(words, spans):
        a = int(ws * FPS)
        b = min(len(f0s), max(int(np.ceil(we * FPS)), a + 3 * len(sy)))
        # Tamil syllables carry "rom": its Latin vowels guide the cut (alignment hint only)
        for e, seg in zip(sy, split_syllables(a, b, [s.get("rom", s["t"]) for s in sy], F)):
            o = int(round((e["start_s"] - t0) * FPS))
            T = min(max(2, int(round(e["dur_s"] * e.get("gate", 1.0) * FPS))), N - o)
            hold_cap = TAMIL_HOLD_CODA if e.get("coda") and e.get("style") == "hold" else None
            m, (o_on, o_v, o_co) = map_syllable(seg, T, rng, hold_cap)
            n = len(m)
            P["src"][o:o + n] = m
            P["gain"][o:o + n] = syllable_gain(e, n, rng)
            P["air"][o:o + n] = edge_air(n)
            c0, c1 = o + o_on, min(N, o + o_on + o_v)
            P["core"][c0:c1] = True
            P["offs"].append(o); P["cores"].append((c0, c1))
            s0, v0, v1, s1 = seg
            P["info"].append(dict(word=w, t=e["t"], src=(v0 - s0, v1 - v0, s1 - v1),
                                  out=(o_on, o_v, o_co), ms=((s0 - a) * FP, (s1 - a) * FP)))
    if expr is not None:                              # 8. phrase dynamics + 6. release fade
        g = xp.gain_db_parts(syls, P["offs"], N, expr.cfg)
        P["gain"] *= 10 ** ((g["dynamics"] + g["fade"]) / 20)
        expr.stats["phrases"] += len(xp.phrases(syls, expr.cfg["phrase_gap_s"]))
    return P


def synth_line(P, octave, formant, rng):
    """WORLD synthesis of a planned line -> (audio, start_s, breath)."""
    src, N, syls = P["src"], P["N"], P["syls"]
    f0s, sp, ap = P["f0s"], P["sp"], P["ap"]
    live = src >= 0
    s2 = np.where(live, src, 0)
    f_sp = np.exp(interp_frames(np.log(sp + 1e-16), s2))
    f_ap = interp_frames(ap, s2)
    f_ap = f_ap + P["air"][:, None] * (1 - f_ap)          # airy note edges
    breath = max(e.get("breath", 0) for e in syls)
    if breath:                                         # whisper lines: breathier
        f_ap = f_ap * (1 - 0.5 * breath) + 0.5 * breath
    f_ap[~live] = 1.0
    f_sp = warp_formant(f_sp, formant)
    v_src = vowel_like(f0s, ap, 0.6)[np.clip(np.round(s2).astype(int), 0, len(f0s) - 1)]
    v_out = live & (v_src | P["core"])
    v_out = np.convolve(v_out, np.ones(3), "same") >= 2   # fill 1-frame holes
    v_out &= live
    midi = pitch_curve(syls, P["offs"], P["cores"], N, octave, rng, P.get("expr"))
    f0 = np.where(v_out, ms.midi_hz(midi), 0.0)
    y = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(f_sp),
                      np.ascontiguousarray(f_ap), SR, FP)
    gs = np.interp(np.arange(len(y)) / SR * FPS, np.arange(N), P["gain"])
    gs = smooth(gs, int(0.010 * SR))                  # 10 ms gain smoothing
    return y * gs, P["t0"], breath


def render_line(line, voice, octave, formant, rng, expr=None):
    """-> (audio, start_s, breath) for one line, ONE WORLD synthesis."""
    return synth_line(plan_line(line, voice, octave, rng, expr), octave, formant, rng)


def breath_noise(rng, dur):
    """Inhale-like breath, peak 1: noise through two soft resonances, rise 60 % / fall 40 %."""
    n = int(dur * SR)
    x = signal.sosfilt(signal.butter(2, [500, 6000], "bandpass", fs=SR, output="sos"),
                       rng.standard_normal(n))
    for fc, g in ((rng.uniform(1000, 1500), 6.0), (rng.uniform(2300, 2900), 4.0)):
        b, a = peaking(fc, g, 2.0)
        x = signal.lfilter(b, a, x)
    x = signal.sosfilt(signal.butter(1, 3500, "lowpass", fs=SR, output="sos"), x)
    k = np.arange(n) / n
    env = np.where(k < 0.6, np.sin(np.pi * k / 1.2) ** 2, np.cos(np.pi * (k - 0.6) / 0.8) ** 2)
    y = x * env
    return y / (np.abs(y).max() + 1e-9)


def add_breaths(out, marks, rng, clip=None):
    """Breath before lines after a gap >= 0.3 s (150-300 ms long, BREATH_DB below voice peak).
    clip(rng, dur) -> breath; None = breath_noise (expression on + breath.sample set -> the sample)."""
    peak = np.abs(out).max() + 1e-9
    for t0, gap, whisper in marks:
        dur = float(np.clip(gap - 0.06, 0.15, 0.30)) if gap >= 0.3 else 0.2
        lvl = 10 ** ((-22.0 if whisper else BREATH_DB) / 20) * peak
        b = (clip or breath_noise)(rng, dur) * lvl
        s = max(0, int((t0 - 0.03) * SR) - len(b))
        out[s:s + len(b)] += b[:len(out) - s]


def add_phrase_breaths(out, marks, expr):
    """7. Soft breath before each phrase INSIDE a line that follows a pause ('|' or '...').
    Length: gap - 40 ms, at most breath.max_len_s; level breath.level_db below the voice peak."""
    peak = np.abs(out).max() + 1e-9
    bc = expr.cfg["breath"]
    for t0, gap in marks:
        dur = float(min(bc["max_len_s"], max(0.06, gap - 0.04)))
        b = xp.breath_clip(expr.rng, dur, expr.cfg, breath_noise, SR) * 10 ** (bc["level_db"] / 20) * peak
        s = max(0, int((t0 - 0.02) * SR) - len(b))
        out[s:s + len(b)] += b[:len(out) - s]
        expr.stats["breaths"] += 1


def render_world(score, voice=VOICE, octave=-1, formant=0.0, seed=1, expr=None):
    """Score -> dry mono voice at 44.1 kHz. expr = expression.Expr (None = no expression rules)."""
    rng = np.random.default_rng(seed)
    lines = [l for l in score if l["syllables"]]
    if not lines:
        raise ValueError("score has no syllables to sing (empty lyrics?)")
    end = max(e["start_s"] + e["dur_s"] for l in lines for e in l["syllables"])
    out = np.zeros(int((end + 2.5) * SR))
    breaths, prev_end, inner = [], None, []
    for li, line in enumerate(lines):
        y, t0, br = render_line(line, voice, octave, formant, rng, expr)
        if expr is not None:
            inner += xp.breath_marks(line["syllables"], expr.cfg)
        a = int(t0 * SR)
        out[a:a + len(y)] += y[:len(out) - a]
        gap = t0 - prev_end if prev_end is not None else 0.0
        if br or gap >= 0.3:
            breaths.append((t0, gap, br))
        prev_end = max(e["start_s"] + e["dur_s"] for e in line["syllables"])
        print(f"  line {li + 1}/{len(lines)} done")
    if expr is None:
        add_breaths(out, breaths, rng)
    else:
        clip = None
        if expr.cfg["breath"].get("sample") and os.path.exists(expr.cfg["breath"]["sample"]):
            clip = lambda r, d: xp.breath_clip(r, d, expr.cfg, breath_noise, SR)
        add_breaths(out, breaths, rng, clip)
        expr.stats["breaths"] += len(breaths)
        add_phrase_breaths(out, inner, expr)
    return out / (np.abs(out).max() + 1e-9) * 0.9


# ---------- 8b. checks + diagnostics ----------
def check_range(score, octave):
    """Warn when sung notes leave the comfortable TTS range (F0_LO..F0_HI Hz)."""
    notes = [e["note"] + 12 * octave for l in score for e in l["syllables"]]
    if not notes:
        return
    lo, hi = ms.midi_hz(min(notes) - 0.5), ms.midi_hz(max(notes) + 0.5)   # +-vibrato/bend margin
    print(f"sung range {lo:.0f}-{hi:.0f} Hz (octave {octave:+d})")
    if lo < F0_LO or hi > F0_HI:
        warn(f"sung range {lo:.0f}-{hi:.0f} Hz is outside {F0_LO:.0f}-{F0_HI:.0f} Hz; "
             f"try --octave {octave + 1 if lo < F0_LO else octave - 1}")


def split_test(words, voice):
    """Print how each word (said alone by TTS) is split into syllables."""
    for w in words:
        x, marks = tts_line(w, voice)
        f0, sp, ap = analyse(x, _key(w, voice))
        F = features(f0, sp, ap)
        (ws, we), = snap_spans(align_words(marks, [w], len(x) / SR), F["en"])
        a, b = int(ws * FPS), min(len(f0), int(np.ceil(we * FPS)))
        texts = ms.syllables(w)
        segs = split_syllables(a, b, [tamil.romanize(t) for t in texts], F)   # no-op for English
        print(f"{w:10} " + " | ".join(
            f"{t} {(s0 - a) * FP:.0f}-{(s1 - a) * FP:.0f} ms (core {(v0 - a) * FP:.0f}-{(v1 - a) * FP:.0f})"
            for t, (s0, v0, v1, s1) in zip(texts, segs)))


def frame_report(score, voice, octave, names, seed=1):
    """Source vs output frame counts (onset/core/coda) for the first syllables of these words."""
    rng, rows, want = np.random.default_rng(seed), [], {n.lower() for n in names}
    for line in score:
        if not want & {e["word"].lower() for e in line["syllables"]}:
            continue
        for d in plan_line(line, voice, octave, rng)["info"]:
            if d["word"].lower() in want:
                rows.append(d)
        want -= {d["word"].lower() for d in rows}
        if not want:
            break
    return rows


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


# ---------- main ----------
if __name__ == "__main__":
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--lyrics", default="sing.txt")
    ap_.add_argument("--bpm", type=int, default=80)
    ap_.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--tag", default="")
    ap_.add_argument("--auto", default="on", choices=["on", "off"])
    ap_.add_argument("--voice", default=VOICE,
                     help="edge-tts voice (default en-US-GuyNeural); 'list' or 'list:en-US' shows voices")
    ap_.add_argument("--backing", action="store_true")
    ap_.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap_.add_argument("--formant", type=float, default=0.0, help="-0.15..0.15 envelope warp")
    ap_.add_argument("--octave", type=int, default=-1, help="shift score octaves (-1 = male range)")
    ap_.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    ap_.add_argument("--split-test", help="words to split and print, e.g. \"moonlight little\"")
    ap_.add_argument("--expression", default="on", choices=["on", "off"],
                     help="phase A expression rules: scoop, drift, jitter, late vibrato, glide, release, "
                          "breaths, phrase dynamics, humanized timing (off = old output)")
    ap_.add_argument("--gamaka", action="store_true",
                     help="gamaka v0: held nedil notes get one step up-and-back mid-note (needs --expression on)")
    ap_.add_argument("--expr-config", default=xp.CONFIG, help="expression settings (default expression.json)")
    dv.add_tamil_flags(ap_)
    a = ap_.parse_args()
    ms.utf8_console()
    if a.voice.lower().startswith("list"):
        list_voices(a.voice.split(":", 1)[1] if ":" in a.voice else ""); sys.exit()
    if a.split_test:
        split_test(a.split_test.split(), a.voice); sys.exit()
    if not -0.15 <= a.formant <= 0.15:
        a.formant = float(np.clip(a.formant, -0.15, 0.15)); warn(f"--formant clipped to {a.formant}")
    a.wiggle = float(np.clip(a.wiggle, 0.0, 1.0))
    T0 = time.time()
    lines = ms.read_lyrics(a.lyrics)
    score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle,
                                   heavy_coda_hold=a.heavy_coda_hold)
    ms.require_notes(score, a.lyrics)
    if a.dump_syllables:
        print(dv.dump_syllables(score)); sys.exit()
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
    check_range(score, a.octave)
    expr = None
    if a.expression == "on":
        cfg, notes = xp.load_config(a.expr_config)
        for n_ in notes:
            warn("expression: " + n_)
        expr = xp.Expr(cfg, a.seed, a.gamaka)
    elif a.gamaka:
        warn("--gamaka ignored: needs --expression on")
    print(f"singing {len(score)} lines with {a.voice} (WORLD, expression {a.expression}"
          f"{' + gamaka' if expr and a.gamaka else ''}), wait...")
    dry = render_world(score, a.voice, a.octave, a.formant, a.seed, expr)
    if expr is not None:
        print("expression:", expr.summary())
    st = vocal_chain(dry)
    back = None
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, st.shape[1], a.beat, sr=SR)
        print("chords per bar:", " ".join(names))
    out = master(st, back)
    wav = f"sing_world{a.tag}.wav"
    write_wav24(wav, out)
    mp3 = write_mp3(wav)
    mid = ex.write_midi(f"sing_world{a.tag}.mid", score, a.bpm, a.octave)
    lrc = ex.write_lrc(f"sing_world{a.tag}.lrc", score, os.path.basename(a.lyrics))
    print(f"render time {time.time() - T0:.1f} s | sample peak {20 * np.log10(np.abs(out).max()):.1f} dBFS"
          f" | true peak {true_peak_db(out):.1f} dBTP | {lufs(out):.1f} LUFS")
    if WARN:
        print("fallbacks/warnings:", *WARN, sep="\n  - ")
    print("wrote", *[os.path.abspath(p) for p in (wav, mp3, mid, lrc, f"score{a.tag}.json",
                                                  f"delivery{a.tag}.txt") if p], sep="\n  ")
