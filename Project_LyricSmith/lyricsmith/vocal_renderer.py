"""Vocal renderer: TTS line -> WORLD analysis -> syllable cuts -> score pitch/timing -> WORLD
re-synthesis (dry vocal, 44.1 kHz).

Moved unchanged from sing_world.py in refactor day 1 (everything except the command line,
which is now lyricsmith/main.py). Edits: CACHE now goes one folder up (the module moved into
lyricsmith/; still Project_LyricSmith/cache), and ms.midi_hz / ms.syllables are imported
directly. Needs pyworld (Python 3.11 venv). sing_world.py re-exports every name.
"""
import asyncio, hashlib, json, os, re, subprocess
import numpy as np
import pyworld as pw
from scipy import signal
import expression as xp
from lyricsmith import tamil_prosody as tamil
from lyricsmith.audio_mixer import SR, WARN, warn, smooth, peaking
from lyricsmith.lyrics_parser import syllables
from lyricsmith.melody_generator import midi_hz


FP = 5.0                       # WORLD frame period, ms
FPS = 1000.0 / FP              # frames per second
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")
VOICE = "en-US-GuyNeural"
TAMIL_HOLD_CODA = 0.15                    # held Tamil syllable: coda only in the last 15 % of the note
CONS_CAP = 1.3                 # consonants never stretch more than this
CORE_DROP_DB = 7.0             # vowel core = frames within 7 dB of the syllable's vowel peak
BREATH_DB = -28.0              # breath level below the voice peak
F0_LO, F0_HI = 75.0, 400.0     # comfortable sung range for the TTS voices (Hz)
# --onset-fix (default on in the CLI; render_world(onset_fix=False) = old path, byte-identical)
CONS_MAX = 24                  # onset consonant: at most 120 ms is protected / led
CONS_MIN = 6                   # ... and at least 30 ms when the syllable does not start on a vowel
MURMUR_DB = 7.0                # voiced frames this far below the vowel peak = nasal/liquid murmur
XF = 2                         # crossfade frames on each side of a cut (2 x 5 ms = 10 ms)
# --geminate-fix (Tamil preset; off = old path, byte-identical). Needs the onset fix.
GEM_CLOSURE = (12, 24)         # stop closure = true silence, 60..120 ms ...
GEM_CLOSURE_FRAC = 0.2         # ... = 0.2 x the line's median syllable length (tempo-scaled)
GEM_QUIET_DB = 20.0            # closure frames: low-band energy this far below the vowel peaks
GEM_BURST_MAX = 10             # release burst copied raw (TTS samples 1:1): at most 50 ms
GEM_SON_SCALE = 1.75           # sonorant geminate (ம்ம ல்ல): consonant 1.75x longer
VOWEL_MIN = 6                  # the vowel before a closure keeps at least 30 ms
GEM_PRE_MAX = 30               # closure must start <= 150 ms after vowel i's core, with no other
GEM_PRE_VOWEL = (6, 6.0)       # vowel in between (>= 6 frames within 6 dB of the vowel peaks; ழ் etc. ok)
GEM_POST_MAX = GEM_BURST_MAX + 4   # ... and end <= 70 ms before vowel j's core, else: old mapping
RAW_RAMP_S = 0.002             # 2 ms edges on the raw burst


# ---------- 1. TTS (whole line, word times, cached) ----------
def _key(text, voice):
    return hashlib.sha1(f"{voice}|{text}".encode("utf-8")).hexdigest()[:16]


async def _edge(text, voice, mp3, rate=0):
    import edge_tts
    kw = {"rate": f"{int(rate):+d}%"} if rate else {}       # rate 0: the exact old call
    c = edge_tts.Communicate(text, voice, boundary="WordBoundary", **kw)
    audio, marks = bytearray(), []
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            marks.append([ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7])
    with open(mp3, "wb") as f:
        f.write(audio)
    return marks


RATE_MIN = -50                 # stretch cap: slowest edge-tts rate asked for (%)


def tts_for_line(text, voice, syls, stretch_cap=None):
    """TTS for one sung line -> (audio, marks, analysis cache key). stretch_cap (e.g. 2.0, Tamil
    preset): when the sung line is more than stretch_cap x longer than the spoken line, ask edge-tts
    to speak slower (steps of 10 %, at most RATE_MIN) so vowels are stretched less (less smear).
    None = the old path exactly."""
    x, marks = tts_line(text, voice)
    key = _key(text, voice)
    if not stretch_cap or not marks:
        return x, marks, key
    sung = max(e["start_s"] + e["dur_s"] for e in syls) - min(e["start_s"] for e in syls)
    speech = max(1e-3, marks[-1][2] - marks[0][1])
    f = sung / speech / float(stretch_cap)
    if f <= 1.0:
        return x, marks, key
    rate = -min(-RATE_MIN, int(np.ceil((1 - 1 / f) * 10)) * 10)
    x2, m2 = tts_line(text, voice, rate)
    if not m2:                                     # SAPI fallback has no word times: keep normal speed
        return x, marks, key
    print(f"  stretch cap {stretch_cap:g}x: sung {sung:.2f} s vs spoken {speech:.2f} s -> TTS rate {rate:+d} %")
    return x2, m2, tts_key(text, voice, rate)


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


def tts_key(text, voice, rate=0):
    """cache key of a TTS line; rate 0 = the old key (old cache files stay valid)."""
    return _key(text, voice) if not rate else _key(text, voice) + f"_r{int(rate):+d}"


def tts_line(text, voice, rate=0):
    """-> (audio at 44.1 kHz, marks [[word, start_s, end_s], ...] or None). rate = edge-tts speaking
    rate in % (e.g. -30 = slower); 0 = normal."""
    import soundfile as sf
    os.makedirs(CACHE, exist_ok=True)
    base = os.path.join(CACHE, tts_key(text, voice, rate))
    mp3, js = base + ".mp3", base + ".json"
    marks = None
    if not (os.path.exists(mp3) and os.path.exists(js)):
        try:
            marks = asyncio.run(_edge(text, voice, mp3, rate))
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


def map_syllable(seg, T, rng=None, coda_frac=None, coda_scale=None):
    """-> (fractional source frame per output frame [T], (out onset, out core, out coda)).
    coda_frac: optional cap, coda <= this share of T (played faster, never stretched). None = off.
    coda_scale: --geminate-fix sonorant geminate: coda = n_co x this (not squeezed; the vowel gives
    the time, keeping >= 2 frames). None = off."""
    s0, v0, v1, s1 = seg
    n_on, n_v, n_co = v0 - s0, v1 - v0, s1 - v1
    cons = n_on + n_co
    min_v = max(2, min(n_v, T // 3))
    c = 1.0 if cons + min_v <= T else max(0.3, (T - min_v) / max(1, cons))
    c = min(c, CONS_CAP)
    o_on, o_co = int(round(n_on * c)), int(round(n_co * c))
    if coda_scale is not None:
        o_co = max(0, min(int(round(n_co * coda_scale)), T - o_on - 2))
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


def onset_consonant(seg, F, text=None):
    """End frame k of the ONSET consonant of syllable seg = (s0, v0, v1, s1): frames from s0
    that are not vowel-like (unvoiced / noisy) or are voiced murmur (m n l r y v zh: vowel
    strength > MURMUR_DB below the vowel peak). k = s0 when the syllable starts on a vowel.
    At least CONS_MIN frames (if any consonant), at most CONS_MAX, never past the core v0.
    text (romanized syllable, optional): starts with a vowel -> no consonant (k = s0)."""
    s0, v0, v1, _ = seg
    if v0 <= s0 or (text and text[0].lower() in "aeiou"):
        return s0
    vow, vs = F["vow"], F["vs"]
    ref = float(np.max(vs[v0:max(v1, v0 + 1)]))
    is_cons = lambda i: (not vow[i]) or vs[i] < ref - MURMUR_DB
    if not is_cons(s0):
        return s0
    k = s0
    while k < v0 and k - s0 < CONS_MAX and is_cons(k):
        k += 1
    return int(min(max(k, s0 + CONS_MIN), s0 + CONS_MAX, v0))


def map_syllable_fix(seg, k, T, rng=None, coda_frac=None, coda_scale=None):
    """--onset-fix: consonant frames s0..k-1 copied 1:1 (no time scaling, no interpolation),
    then map_syllable on the rest (k, v0, v1, s1) in T frames (only the vowel core stretches).
    -> (consonant source frames, vowel-part source frames, (out onset, out core, out coda))."""
    s0, v0, v1, s1 = seg
    if coda_scale is None:                         # the exact old call
        m, parts = map_syllable((k, v0, v1, s1), T, rng, coda_frac)
    else:
        m, parts = map_syllable((k, v0, v1, s1), T, rng, coda_frac, coda_scale)
    return np.arange(s0, k, dtype=float), m, parts


def stop_spans(seg_i, seg_j, F):
    """--geminate-fix: stop closure between two syllables of one word (சிரிப்|பு, சத்|தம், கேட்|கு).
    Looks between vowel core i and vowel core j for the FIRST run of quiet frames (low-band energy
    GEM_QUIET_DB below both vowel peaks). -> (closure start, burst start) source frames; the burst
    runs from burst start up to core j. None = no clear closure (caller keeps the old mapping):
    no quiet run, the closure starts > GEM_PRE_MAX after vowel i or another vowel lies before it,
    or more than GEM_POST_MAX frames lie between the closure and vowel j (the syllable cut is off)."""
    _, v0, v1, _ = seg_i
    _, w0, w1, _ = seg_j
    if w0 - v1 < 3:
        return None
    en = F["en"]
    ref = max(float(en[v0:max(v1, v0 + 1)].max()), float(en[w0:max(w1, w0 + 1)].max()))
    quiet = en[v1:w0] < ref - GEM_QUIET_DB
    idx = np.where(quiet)[0]
    if not len(idx):
        return None
    s = int(idx[0])
    e = s
    while e + 1 < len(quiet) and quiet[e + 1]:
        e += 1
    if s > GEM_PRE_MAX or (w0 - (v1 + e + 1)) > GEM_POST_MAX:
        return None
    vs = F["vs"]
    vref = max(float(vs[v0:max(v1, v0 + 1)].max()), float(vs[w0:max(w1, w0 + 1)].max()))
    run, (n_min, db) = 0, GEM_PRE_VOWEL
    for f in range(v1 + 2, v1 + s):                # an extra vowel before the closure -> wrong cut
        run = run + 1 if vs[f] >= vref - db else 0
        if run >= n_min:
            return None
    c0 = v1 + s
    b0 = max(c0, min(v1 + e, w0 - 2))              # 1 frame inside the (25 ms smoothed) quiet run
    return c0, b0


def consonant_leads(n_cons, offs, Ts, first_room, caps=None):
    """Frames each onset consonant is placed BEFORE its note start (vowel on the beat).
    lead <= consonant length, <= CONS_MAX; it uses the rest before the note first, then may
    take at most half of the previous note (that note is shortened). First note of a line:
    lead <= first_room (never before 0 s). caps: optional per-note lead cap (default CONS_MAX).
    -> (leads, new Ts)."""
    Ts = list(Ts)
    leads = []
    for i, n in enumerate(n_cons):
        L = min(int(n), CONS_MAX if caps is None else caps[i])
        if i == 0:
            L = min(L, max(0, int(first_room)))
        else:
            gap = offs[i] - (offs[i - 1] + Ts[i - 1])
            L = min(L, max(0, gap) + Ts[i - 1] // 2)
            steal = max(0, L - max(0, gap))
            Ts[i - 1] -= steal
        leads.append(max(0, L))
    return leads, Ts


def smooth_cuts(lsp, ap, src, xf=XF):
    """Crossfade WORLD parameters (log-spectrum, aperiodicity) at every cut where the source
    frame jumps (> 1.5 frames) between two live frames: xf frames each side, the left part
    is continued (held) and faded into the right part. In place."""
    live = src >= 0
    cuts = [i for i in range(1, len(src)) if live[i] and live[i - 1] and abs(src[i] - src[i - 1]) > 1.5]
    for m in (lsp, ap):
        orig = m.copy()
        for i in cuts:
            a, b = max(0, i - xf), min(len(src), i + xf)
            if not (live[a:b].all()):
                continue
            j = np.arange(a, b)
            w = ((j - a + 0.5) / (b - a))[:, None]
            left = np.where((j < i)[:, None], orig[a:b], orig[i - 1])
            right = np.where((j >= i)[:, None], orig[a:b], orig[i])
            m[a:b] = (1 - w) * left + w * right
    return cuts


def cons_glide(midi, spans):
    """--onset-fix: f0 over each onset consonant [ca, cb) = cosine path from the previous
    pitch into the new note, arriving at vowel onset cb. Line start: the note itself."""
    for ca, cb in spans:
        if cb <= ca or cb >= len(midi):
            continue
        if ca >= 1:
            bridge(midi, ca, cb)
        else:
            midi[ca:cb] = midi[cb]


def interp_frames(m, src):
    """Linear interpolation of rows of m at fractional indices src."""
    src = np.clip(src, 0, len(m) - 1)
    i = np.floor(src).astype(int)
    j = np.minimum(i + 1, len(m) - 1)
    f = (src - i)[:, None]
    return m[i] * (1 - f) + m[j] * f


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


def plan_line(line, voice, octave, rng, expr=None, stretch_cap=None):
    """Everything WORLD needs for one line, plus per-syllable frame info.
    expr (--expression on): note starts humanized, phrase dynamics + release fade on the gain."""
    words = line_words(line)
    if expr is not None:                              # 9. humanize timing (render only, score unchanged)
        flat = xp.humanize([e for _, sy in words for e in sy], expr.cfg, expr.rng, expr.stats)
        it = iter(flat)
        words = [(w, [next(it) for _ in sy]) for w, sy in words]
    text = " ".join(w for w, _ in words)
    x, marks, akey = tts_for_line(text, voice, [e for _, sy in words for e in sy], stretch_cap)
    f0s, sp, ap = analyse(x, akey)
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


def plan_geminates(items, F, stats):
    """--geminate-fix: Tamil geminates / stop clusters inside a word (tamil_prosody.junction).
    items: [(word, e, seg, k, word start, word index)] -> changes them in place and returns
    (give, recv): give[i] = "stop" | "son" for the boundary i -> i+1 (syllable i gives its coda),
    recv[j] = "burst" | "son" (syllable j's onset consonant).
      stop / cluster: syllable i loses its coda (closure frames), syllable j's consonant starts at
                      the burst (raw copy), the closure becomes silence in plan_line_fix
      sonorant:       syllable i's coda and syllable j's onset are both GEM_SON_SCALE x longer"""
    give, recv = {}, {}
    for i in range(len(items) - 1):
        w, e, seg, k, a, wi = items[i]
        w2, e2, seg2, k2, a2, wi2 = items[i + 1]
        if wi != wi2:
            continue
        kind = tamil.junction(e["t"], e2["t"])
        if kind is None:
            continue
        if kind == "gem_son":
            give[i], recv[i + 1] = "son", "son"
            stats["son"] += 1
            if k2 - seg2[0] < CONS_MIN:               # murmur not found (l is vowel-like): use the
                c = seg2[0]                           # vowel-strength dip at the cut as the consonant
                lo, hi = max(seg[1] + 1, c - 4), min(seg2[2] - 4, c + 5)
                if hi > lo:
                    dip = lo + int(np.argmin(F["vs"][lo:hi]))
                    k2n = dip + 3
                    if k2n < seg2[2] - 2:
                        items[i + 1] = (w2, e2, (dip - 2, max(seg2[1], k2n), seg2[2], seg2[3]), k2n, a2, wi2)
                        stats["son_dip"] = stats.get("son_dip", 0) + 1
            continue
        sp = stop_spans(seg, seg2, F)
        if sp is None:
            stats["fallback"] += 1
            continue
        c0, b0 = sp
        s0, v0, v1, _ = seg
        items[i] = (w, e, (s0, v0, v1, c0), min(k, v0), a, wi)       # coda = vowel release only
        _, w0, w1, s1b = seg2
        items[i + 1] = (w2, e2, (b0, w0, w1, s1b), max(b0 + 1, min(w0, b0 + GEM_BURST_MAX)), a2, wi2)
        give[i], recv[i + 1] = "stop", "burst"
        stats["cluster" if kind == "stop_cluster" else "stop"] += 1
    return give, recv


def new_gem_stats():
    return {"stop": 0, "son": 0, "cluster": 0, "fallback": 0, "short": 0}


def plan_line_fix(line, voice, octave, rng, expr=None, stretch_cap=None, geminate_fix=False,
                  gem_stats=None):
    """--onset-fix version of plan_line: onset consonants copied 1:1 and placed BEFORE the note
    start (lead <= 120 ms), so the vowel starts on the beat; expression 'cores' start at vowel
    onset (scoop / vibrato / drift / bridges anchor there); consonants keep their aperiodicity.
    geminate_fix (Tamil): stop geminates/clusters get a silent closure + raw burst; sonorant
    geminates a longer consonant (plan_geminates). False = the old path exactly."""
    words = line_words(line)
    if expr is not None:
        flat = xp.humanize([e for _, sy in words for e in sy], expr.cfg, expr.rng, expr.stats)
        it = iter(flat)
        words = [(w, [next(it) for _ in sy]) for w, sy in words]
    text = " ".join(w for w, _ in words)
    x, marks, akey = tts_for_line(text, voice, [e for _, sy in words for e in sy], stretch_cap)
    f0s, sp, ap = analyse(x, akey)
    F = features(f0s, sp, ap)
    spans = snap_spans(align_words(marks, [w for w, _ in words], len(x) / SR), F["en"])
    syls = [e for _, sy in words for e in sy]
    items = []                                        # (word, e, seg, k, word start frame)
    for wi, ((w, sy), (ws, we)) in enumerate(zip(words, spans)):
        a = int(ws * FPS)
        b = min(len(f0s), max(int(np.ceil(we * FPS)), a + 3 * len(sy)))
        for e, seg in zip(sy, split_syllables(a, b, [s.get("rom", s["t"]) for s in sy], F)):
            items.append((w, e, seg, onset_consonant(seg, F, e.get("rom", e["t"])), a, wi))
    give, recv = {}, {}
    if geminate_fix:
        if gem_stats is None:
            gem_stats = new_gem_stats()
        give, recv = plan_geminates(items, F, gem_stats)
    gem = bool(give)
    items = [it[:5] for it in items]
    t_first = syls[0]["start_s"]
    offs0 = [int(round((e["start_s"] - t_first) * FPS)) for e in syls]
    Ts0 = [max(2, int(round(e["dur_s"] * e.get("gate", 1.0) * FPS))) for e in syls]
    n_cons = [k - seg[0] for _, _, seg, k, _ in items]
    caps = None
    if gem:
        caps = [CONS_MAX] * len(items)
        for j, kind in recv.items():
            if kind == "son":                         # sonorant geminate: longer onset, may lead more
                n_cons[j] = int(round(n_cons[j] * GEM_SON_SCALE))
                caps[j] = 2 * CONS_MAX
    leads, Ts = consonant_leads(n_cons, offs0, Ts0, int(t_first * FPS), caps)
    tcap = {}
    if gem:                                           # stop closure: silence taken from note i's tail
        med = float(np.median([e["dur_s"] for e in syls]))
        C0 = int(np.clip(round(GEM_CLOSURE_FRAC * med * FPS), *GEM_CLOSURE))
        for i, kind in give.items():
            if kind != "stop":
                continue
            j = i + 1
            o2_i = offs0[i] - leads[i] + n_cons[i]    # vowel onset of note i (L0 cancels out)
            room = offs0[j] - leads[j] - o2_i - VOWEL_MIN
            C = C0 if room >= C0 else max(0, room)
            if C < GEM_CLOSURE[0]:
                gem_stats["short"] += 1
            tcap[i] = max(2, offs0[j] - leads[j] - C - o2_i)
    L0 = leads[0]
    t0 = t_first - L0 / FPS
    N = int(np.ceil((max(e["start_s"] + e["dur_s"] for e in syls) - t0) * FPS)) + 4
    P = dict(src=np.full(N, -1.0), gain=np.zeros(N), air=np.zeros(N), core=np.zeros(N, bool),
             cons=np.zeros(N, bool), cons_spans=[], onset_fix=True,
             offs=[], cores=[], info=[], syls=syls, t0=t0, N=N, f0s=f0s, sp=sp, ap=ap, expr=expr)
    prev_end = 0
    if gem:
        P["x"], P["raw"], P["closures"] = x, [], []
    for i, (w, e, seg, k, a) in enumerate(items):
        o = offs0[i] + L0                             # note start (beat) in this buffer
        L = leads[i]
        nc = n_cons[i]
        late = max(0, nc - L)                         # consonant frames that did not fit before the beat
        T = min(max(2, Ts[i] - late), N - o - late)
        if i in tcap:
            T = min(T, tcap[i])
        hold_cap = TAMIL_HOLD_CODA if e.get("coda") and e.get("style") == "hold" else None
        if give.get(i) == "son":
            cons, m, (o_on, o_v, o_co) = map_syllable_fix(seg, k, max(2, T), rng, hold_cap, GEM_SON_SCALE)
        else:
            cons, m, (o_on, o_v, o_co) = map_syllable_fix(seg, k, max(2, T), rng, hold_cap)
        if recv.get(i) == "son":                      # stretched murmur (steady: interpolation is fine)
            cons = np.linspace(seg[0], k, nc, endpoint=False)
        ca = o - L
        if recv.get(i) == "burst":                    # raw burst: TTS samples 1:1 at ca
            P["raw"].append((ca, seg[0], nc))
            P["closures"].append((prev_end, ca))      # silence: previous vowel end .. burst
        o2 = ca + nc                                  # vowel onset (= o when the lead fits)
        P["src"][ca:o2] = cons
        P["cons"][ca:o2] = True
        n = len(m)
        P["src"][o2:o2 + n] = m
        g = syllable_gain(e, nc + n, rng)
        P["gain"][ca:o2 + n] = g[:len(P["gain"][ca:o2 + n])]
        P["air"][o2:o2 + n] = edge_air(n)
        c1 = min(N, o2 + o_on + o_v)
        P["core"][o2 + o_on:c1] = True
        P["offs"].append(o2); P["cores"].append((o2, c1)); P["cons_spans"].append((ca, o2))
        s0, v0, v1, s1 = seg
        P["info"].append(dict(word=w, t=e["t"], src=(v0 - s0, v1 - v0, s1 - v1),
                              out=(o_on, o_v, o_co), ms=((s0 - a) * FP, (s1 - a) * FP),
                              cons_ms=((s0 - a) * FP, (k - a) * FP), core_ms=((v0 - a) * FP, (v1 - a) * FP),
                              lead=L, note=o, vowel=o2))
        if gem:
            P["info"][-1]["gem"] = (give.get(i), recv.get(i))
            prev_end = o2 + n
    if expr is not None:
        g = xp.gain_db_parts(syls, P["offs"], N, expr.cfg)
        P["gain"] *= 10 ** ((g["dynamics"] + g["fade"]) / 20)
        expr.stats["phrases"] += len(xp.phrases(syls, expr.cfg["phrase_gap_s"]))
    return P


def fill_f0(f0):
    """speech f0 with unvoiced frames filled (log-linear between voiced neighbours); all 0 -> 0."""
    f0 = np.asarray(f0, dtype=np.float64)
    v = np.where(f0 > 0)[0]
    if not len(v):
        return f0.copy()
    return np.exp(np.interp(np.arange(len(f0)), v, np.log(f0[v])))


def synth_line(P, octave, formant, rng):
    """WORLD synthesis of a planned line -> (audio, start_s, breath)."""
    src, N, syls = P["src"], P["N"], P["syls"]
    f0s, sp, ap = P["f0s"], P["sp"], P["ap"]
    live = src >= 0
    s2 = np.where(live, src, 0)
    fix = P.get("onset_fix", False)
    lsp = interp_frames(np.log(sp + 1e-16), s2)
    f_ap = interp_frames(ap, s2)
    if fix:                                            # 10 ms crossfade at every cut
        smooth_cuts(lsp, f_ap, src)
    f_sp = np.exp(lsp)
    f_ap = f_ap + P["air"][:, None] * (1 - f_ap)          # airy note edges
    breath = max(e.get("breath", 0) for e in syls)
    if breath:                                         # whisper lines: breathier
        blend = f_ap * (1 - 0.5 * breath) + 0.5 * breath
        f_ap = np.where(P["cons"][:, None], f_ap, blend) if fix else blend
    f_ap[~live] = 1.0
    f_sp = warp_formant(f_sp, formant)
    v_src = vowel_like(f0s, ap, 0.6)[np.clip(np.round(s2).astype(int), 0, len(f0s) - 1)]
    v_out = live & (v_src | P["core"])
    v_out = np.convolve(v_out, np.ones(3), "same") >= 2   # fill 1-frame holes
    v_out &= live
    if fix:                                            # consonants keep the source voicing
        v_out[P["cons"]] = v_src[P["cons"]]
    midi = pitch_curve(syls, P["offs"], P["cores"], N, octave, rng, P.get("expr"))
    if fix:
        cons_glide(midi, P["cons_spans"])
    if P.get("ablate") == "speechpitch":              # ablation D only (lyricsmith/ablation.py)
        f0 = np.where(v_out, fill_f0(f0s)[np.clip(np.round(s2).astype(int), 0, len(f0s) - 1)], 0.0)
    else:
        f0 = np.where(v_out, midi_hz(midi), 0.0)
    y = pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(f_sp),
                      np.ascontiguousarray(f_ap), SR, FP)
    gs = np.interp(np.arange(len(y)) / SR * FPS, np.arange(N), P["gain"])
    gs = smooth(gs, int(0.010 * SR))                  # 10 ms gain smoothing
    y = y * gs
    if P.get("raw"):                                  # --geminate-fix: raw TTS bursts
        splice_raw(y, P)
    return y, P["t0"], breath


def splice_raw(y, P):
    """--geminate-fix: replace the WORLD output over each stop burst by the TTS samples 1:1
    (no stretch, no smoothing; 2 ms edges only), times the plan's (unsmoothed) gain. In place."""
    x, hop = P["x"], SR * FP / 1000.0
    r = max(1, int(RAW_RAMP_S * SR))
    for fo, fs, n in P["raw"]:
        a, sa = int(round(fo * hop)), int(round(fs * hop))
        L = min(int(round((fo + n) * hop)) - a, len(x) - sa, len(y) - a)
        if a < 0 or sa < 0 or L < 2 * r + 1:
            continue
        w = np.ones(L)
        w[:r] = np.linspace(0, 1, r)
        w[-r:] = np.linspace(1, 0, r)
        g = float(P["gain"][min(len(P["gain"]) - 1, fo + n // 2)])
        y[a:a + L] = y[a:a + L] * (1 - w) + x[sa:sa + L] * g * w


def render_line(line, voice, octave, formant, rng, expr=None, onset_fix=False, stretch_cap=None,
                geminate_fix=False, gem_stats=None):
    """-> (audio, start_s, breath) for one line, ONE WORLD synthesis."""
    if onset_fix and geminate_fix:
        P = plan_line_fix(line, voice, octave, rng, expr, stretch_cap, True, gem_stats)
        return synth_line(P, octave, formant, rng)
    plan = plan_line_fix if onset_fix else plan_line
    return synth_line(plan(line, voice, octave, rng, expr, stretch_cap), octave, formant, rng)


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


def render_world(score, voice=VOICE, octave=-1, formant=0.0, seed=1, expr=None, onset_fix=False,
                 stretch_cap=None, geminate_fix=False):
    """Score -> dry mono voice at 44.1 kHz. expr = expression.Expr (None = no expression rules).
    onset_fix: consonants protected + led before the beat (plan_line_fix); False = old path.
    stretch_cap: slower TTS when a line would stretch more than this (tts_for_line); None = old path.
    geminate_fix: Tamil geminates / stop clusters (needs onset_fix); False = old path."""
    if geminate_fix and not onset_fix:
        warn("--geminate-fix needs --onset-fix on: geminate fix skipped")
        geminate_fix = False
    gst = new_gem_stats() if geminate_fix else None
    rng = np.random.default_rng(seed)
    lines = [l for l in score if l["syllables"]]
    if not lines:
        raise ValueError("score has no syllables to sing (empty lyrics?)")
    end = max(e["start_s"] + e["dur_s"] for l in lines for e in l["syllables"])
    out = np.zeros(int((end + 2.5) * SR))
    breaths, prev_end, inner = [], None, []
    for li, line in enumerate(lines):
        if geminate_fix:
            y, t0, br = render_line(line, voice, octave, formant, rng, expr, onset_fix, stretch_cap,
                                    True, gst)
        else:
            y, t0, br = render_line(line, voice, octave, formant, rng, expr, onset_fix, stretch_cap)
        if expr is not None:
            inner += xp.breath_marks(line["syllables"], expr.cfg)
        a = max(0, int(t0 * SR))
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
    if gst is not None:
        print(f"  geminate fix: {gst['stop']} stop, {gst['son']} sonorant, {gst['cluster']} cluster, "
              f"{gst['fallback']} fallback, {gst['short']} short closure")
    return out / (np.abs(out).max() + 1e-9) * 0.9


# ---------- 8b. checks + diagnostics ----------
def check_range(score, octave):
    """Warn when sung notes leave the comfortable TTS range (F0_LO..F0_HI Hz)."""
    notes = [e["note"] + 12 * octave for l in score for e in l["syllables"]]
    if not notes:
        return
    lo, hi = midi_hz(min(notes) - 0.5), midi_hz(max(notes) + 0.5)   # +-vibrato/bend margin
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
        texts = syllables(w)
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
