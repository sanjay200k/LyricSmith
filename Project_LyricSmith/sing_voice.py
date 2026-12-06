"""LyricSmith SING: real spoken words, bent to the score (talk-singing).
Needs make_song.py (v2) and delivery.py in same folder.

How: ONE voice for the whole song. edge (default) says each lyric LINE once,
edge word times cut it into words; sapi/espeak say each word alone (old way).
Each word -> same loudness -> stretched (drag), repeated (fa fa fa fa), shifted
to the melody note; joined syllables crossfade 15 ms. Words are audible.
Quality: talking-robot singing, not a real singer yet (sing_world.py is better).

Run (edge needs internet + edge-tts soundfile; lines are cached in cache/):
   py sing_voice.py --lyrics sing.txt --bpm 80 --tag _v1
   start sing_v1.wav
Voice: --voice NAME, else EDGE_VOICE in .env, else en-US-JennyNeural.
Offline / Windows voices:  py sing_voice.py --lyrics sing.txt --engine sapi
List Windows voices:   py sing_voice.py --list-voices
Tamil voice:           py sing_voice.py --lyrics sing.txt --voice ta-IN-PallaviNeural
Flags: --shift N (move all pitch N semitones)  --depth 0.7 (less melody bend)
       --shifter auto|vocoder|world  (auto = WORLD if pyworld is installed)
Caps: stretch max 3.0x per clip (longer = loop the steady vowel), pitch max +-4 st.
       --backing (add chords+drums)  --auto off  --scale  --seed  --tag
Same lyric markup as delivery.py:  love~~  fa*4  |  [slow]  word^
"""
import argparse, asyncio, hashlib, json, math, os, subprocess, sys, tempfile, wave
import numpy as np
import make_song as ms
import delivery as dv
import config

SR = ms.SR                    # one shared preview rate (22050)
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache")   # shared with sing_world
DEFAULT_EDGE = "en-US-JennyNeural"   # used when no --voice and no EDGE_VOICE in .env
TARGET_RMS = 10 ** (-20 / 20)        # every word clip gets this loudness before vol_db
XF = 0.015                           # crossfade between joined syllables/words, seconds
PITCH_FIX = 4.0                      # pull each word's speech pitch to the song centre, max +-st (0 = off)
MAX_STRETCH = 3.0                    # a clip is never time-stretched more than this; longer = vowel hold
MAX_SHIFT = 4.0                      # total pitch shift per clip, +- semitones (before --shift)
HOLD_XF = 0.030                      # crossfade between vowel-hold loops, seconds

try:                                 # WORLD keeps formants (voice character); needs pyworld (.venv311)
    import pyworld as pw
    import sing_world as sw
    HAVE_WORLD = True
except ImportError:
    HAVE_WORLD = False


# ---------- audio helpers ----------
def read_wav(path):
    with wave.open(path) as w:
        n, ch, sw, sr0 = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype={1: np.uint8, 2: np.int16, 4: np.int32}[sw]).astype(np.float64)
    if sw == 1:
        x -= 128
    x /= float(2 ** (8 * sw - 1))
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return resample(x, sr0)


def resample(x, sr0):
    if sr0 == SR or len(x) < 2:
        return x
    n = int(len(x) * SR / sr0)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)


def trim(x):
    if len(x) == 0:
        return np.zeros(int(0.1 * SR))
    idx = np.where(np.abs(x) > 0.03 * np.abs(x).max())[0]
    if len(idx) == 0:
        return x
    a, b = max(0, idx[0] - int(0.01 * SR)), min(len(x), idx[-1] + int(0.02 * SR))
    y = x[a:b]
    return y / max(1e-9, np.abs(y).max())


def est_f0(x, lo=70, hi=350, n=1024, hop=256, default=120.0):
    """Median pitch (Hz) of the loud voiced frames; `default` when none are found."""
    fr = [x[i:i + n] for i in range(0, max(1, len(x) - n), hop)]
    rms = np.array([np.sqrt((f ** 2).mean()) if len(f) else 0 for f in fr])
    if len(rms) == 0 or rms.max() == 0:
        return default
    out = []
    for f, r in zip(fr, rms):
        if len(f) < n or r < 0.3 * rms.max():
            continue
        f = f - f.mean()
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, 2 * n)) ** 2)[:n]
        a, b = int(SR / hi), int(SR / lo)
        k = a + int(np.argmax(ac[a:b]))
        if ac[0] > 0 and ac[k] / ac[0] > 0.3:
            out.append(SR / k)
    return float(np.median(out)) if out else default


def _stft(x, n=1024, hop=256):
    win = np.hanning(n)
    x = np.pad(x, (n // 2, n // 2))
    if len(x) < n + 2 * hop:
        x = np.pad(x, (0, n + 2 * hop - len(x)))
    fr = np.array([x[i:i + n] * win for i in range(0, len(x) - n, hop)])
    return np.fft.rfft(fr, axis=1)


def _istft(S, n=1024, hop=256):
    win = np.hanning(n)
    fr = np.fft.irfft(S, axis=1) * win
    out = np.zeros(hop * (len(fr) - 1) + n)
    norm = np.zeros_like(out)
    for i, f in enumerate(fr):
        out[i * hop:i * hop + n] += f
        norm[i * hop:i * hop + n] += win ** 2
    return (out / np.maximum(norm, 1e-8))[n // 2:-(n // 2)]


def stretch(x, rate, n=1024, hop=256):
    """Phase vocoder time stretch. rate<1 = longer."""
    S = _stft(x, n, hop)
    steps = np.arange(0, S.shape[0] - 1, rate)
    omega = 2 * np.pi * hop * np.arange(S.shape[1]) / n
    phase = np.angle(S[0])
    out = []
    for st in steps:
        i = int(st); fr = st - i
        mag = (1 - fr) * np.abs(S[i]) + fr * np.abs(S[i + 1])
        out.append(mag * np.exp(1j * phase))
        d = np.angle(S[i + 1]) - np.angle(S[i]) - omega
        d -= 2 * np.pi * np.round(d / (2 * np.pi))
        phase = phase + omega + d
    return _istft(np.array(out), n, hop)


def hold_vowel(seg, need):
    """Make seg at least `need` samples long by looping its steady middle (30-70 %)
    with HOLD_XF crossfades. Start (onset) and end (coda) stay as they are."""
    n = len(seg)
    if n >= need or n < 64:
        return seg
    a, b = int(0.3 * n), int(0.7 * n)
    mid = seg[a:b]
    xf = max(8, min(int(HOLD_XF * SR), len(mid) // 3))
    fi = _fade(xf)
    body = mid.copy()
    while a + len(body) + (n - b) < need:
        body = np.concatenate([body[:-xf], body[-xf:] * fi[::-1] + mid[:xf] * fi, mid[xf:]])
    return np.concatenate([seg[:a], body, seg[b:]])


def shift_stretch(seg, L, semis):
    """Make seg exactly L samples long and `semis` semitones higher.
    Stretch is capped at MAX_STRETCH; more length comes from hold_vowel."""
    r = 2 ** (semis / 12)
    seg = hold_vowel(seg, int(np.ceil(L * r / MAX_STRETCH)))
    rate = float(np.clip(len(seg) / (L * r), 1 / MAX_STRETCH, 4.0))
    y = stretch(seg, rate)
    pos = np.arange(0, len(y) - 1, r)
    out = np.interp(pos, np.arange(len(y)), y)
    if len(out) >= L:
        return out[:L]
    return np.pad(out, (0, L - len(out)))


def world_shift_stretch(seg, L, semis):
    """Formant-safe version: WORLD analysis at 44.1 kHz, f0 x 2^(semis/12), spectral
    envelope (formants) kept. Time: consonants barely stretch, the vowel core is held
    (sing_world.map_syllable). -> exactly L samples at SR."""
    up = sw.SR / SR
    x = np.ascontiguousarray(np.interp(np.arange(int(len(seg) * up)) / up, np.arange(len(seg)), seg))
    f0, t = pw.harvest(x, sw.SR, f0_floor=60.0, f0_ceil=500.0, frame_period=sw.FP)
    sp = pw.cheaptrick(x, f0, t, sw.SR)
    ap = pw.d4c(x, f0, t, sw.SR)
    nf = len(f0)
    F = sw.features(f0, sp, ap)
    v0, v1 = sw.vowel_core(0, nf, F)
    T = max(2, int(round(L / SR * sw.FPS)))
    src, _ = sw.map_syllable((0, v0, v1, nf), T)
    src = np.clip(src, 0, nf - 1)
    f_sp = np.exp(sw.interp_frames(np.log(sp + 1e-16), src))
    f_ap = sw.interp_frames(ap, src)
    voiced = f0[np.round(src).astype(int)] > 0
    vf = f0[f0 > 0]
    base = float(np.median(vf)) if len(vf) else 120.0
    g = np.interp(src, np.arange(nf), np.where(f0 > 0, f0, base))     # no 0-Hz dips inside
    f_out = np.where(voiced, g * 2 ** (semis / 12), 0.0)
    y = pw.synthesize(np.ascontiguousarray(f_out), np.ascontiguousarray(f_sp),
                      np.ascontiguousarray(f_ap), sw.SR, sw.FP)
    y = np.interp(np.arange(L) * up, np.arange(len(y)), y, right=0.0)
    pk = np.abs(y).max()
    return y / pk * np.abs(seg).max() if pk > 0 else y


def pick_shifter(shifter):
    """auto -> world if pyworld is there, else vocoder."""
    if shifter == "world" and not HAVE_WORLD:
        sys.exit("--shifter world needs pyworld (use .venv311; no wheel for Python 3.14)")
    return "world" if shifter == "world" or (shifter == "auto" and HAVE_WORLD) else "vocoder"


# ---------- voices ----------
def _ps(script, env=None):
    """Run a FIXED PowerShell script. User values (voice, paths) go in env vars, never in
    the script text, so a ' or ; in them cannot break or inject commands."""
    return subprocess.run(["powershell", "-NoProfile", "-Command", script],
                          capture_output=True, text=True, env=env)


def list_voices():
    r = _ps("Add-Type -AssemblyName System.Speech; "
            "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
            "ForEach-Object { $_.VoiceInfo.Name + ' | ' + $_.VoiceInfo.Culture }")
    print(r.stdout or r.stderr)


def synth_all(words, engine, voice, workdir):
    uniq = sorted({w.lower() for w in words})
    clips = {}
    if engine == "sapi":
        wf = os.path.join(workdir, "words.txt")
        with open(wf, "w", encoding="utf-8") as f:
            f.write("\n".join(uniq))
        env = dict(os.environ, LS_VOICE=voice or "", LS_DIR=workdir, LS_WORDS=wf)
        script = ("Add-Type -AssemblyName System.Speech; "
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "if ($env:LS_VOICE) { try { $s.SelectVoice($env:LS_VOICE) } "
                  "catch { Write-Host 'voice not found, default used' } }; $i = 0; "
                  "foreach ($w in (Get-Content -LiteralPath $env:LS_WORDS -Encoding UTF8)) { "
                  "$s.SetOutputToWaveFile((Join-Path $env:LS_DIR \"w$i.wav\")); $s.Speak($w); "
                  "$s.SetOutputToNull(); $i++ }; $s.Dispose()")
        r = _ps(script, env)
        if r.stdout.strip():
            print(r.stdout.strip())
        if r.returncode != 0:
            sys.exit("SAPI error: " + r.stderr)
        for i, w in enumerate(uniq):
            clips[w] = trim(read_wav(os.path.join(workdir, f"w{i}.wav")))
    elif engine == "espeak":
        for i, w in enumerate(uniq):
            p = os.path.join(workdir, f"w{i}.wav")
            subprocess.run(["espeak-ng", "-v", voice or "en", "-s", "130", "-w", p, w],
                           check=True, capture_output=True)
            clips[w] = trim(read_wav(p))
    elif engine == "edge":
        try:
            import asyncio, edge_tts, soundfile as sf
        except ImportError:
            sys.exit("run:  py -m pip install edge-tts soundfile")

        async def one(word, path):
            await edge_tts.Communicate(word, voice or "en-US-GuyNeural").save(path)
        for i, w in enumerate(uniq):
            p = os.path.join(workdir, f"w{i}.mp3")
            asyncio.run(one(w, p))
            x, sr0 = sf.read(p, dtype="float64")
            if x.ndim > 1:
                x = x.mean(axis=1)
            clips[w] = trim(resample(x, sr0))
    return clips


# ---------- one voice: whole lines, word times ----------
def pick_voice(engine, voice):
    """The ONE voice for the whole song. edge: --voice, else EDGE_VOICE (.env), else Jenny."""
    if voice:
        return voice
    if engine == "edge":
        config.load_env()
        return os.environ.get("EDGE_VOICE") or DEFAULT_EDGE
    return "default"


def _key(text, voice):                    # same cache key/format as sing_world.py
    return hashlib.sha1(f"{voice}|{text}".encode("utf-8")).hexdigest()[:16]


async def _edge(text, voice, mp3):
    import edge_tts                       # edge-tts 7.x: word times only with WordBoundary
    c = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    audio, marks = bytearray(), []
    async for ch in c.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            marks.append([ch["text"], ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7])
    if not audio:
        raise RuntimeError("edge-tts sent no audio")
    with open(mp3, "wb") as f:
        f.write(audio)
    return marks


def edge_line(text, voice):
    """Say a whole line once. -> (audio at SR, marks [[word, start_s, end_s], ...])."""
    import soundfile as sf
    os.makedirs(CACHE, exist_ok=True)
    base = os.path.join(CACHE, _key(text, voice))
    mp3, js = base + ".mp3", base + ".json"
    if os.path.exists(mp3) and os.path.exists(js):
        with open(js, encoding="utf-8") as f:
            marks = json.load(f)
    else:
        marks = asyncio.run(_edge(text, voice, mp3))
        with open(js, "w", encoding="utf-8") as f:
            json.dump(marks, f)
    x, sr0 = sf.read(mp3, dtype="float64")
    if x.ndim > 1:
        x = x.mean(axis=1)
    return resample(x, sr0), marks


def word_spans(marks, n, total_s):
    """One edge mark per word -> (start_s, end_s) list. Word end may run 30 ms into a gap."""
    if not marks or len(marks) != n:
        return None
    spans = [(m[1], m[2]) for m in marks]
    out = []
    for i, (s, e) in enumerate(spans):
        nxt = spans[i + 1][0] if i + 1 < n else total_s
        out.append((s, min(total_s, max(e, min(nxt, e + 0.03)))))
    return out


def split_by_silence(x, n, wts=None):
    """No word times: cut at the n-1 longest quiet gaps (10 ms frames). Too few gaps ->
    spread the sound part by letter weights. -> (start_s, end_s) list."""
    hop = int(0.01 * SR)
    m = len(x) // hop
    if m < 2:
        return [(0.0, len(x) / SR)] * n
    env = np.sqrt((x[:m * hop].reshape(m, hop) ** 2).mean(axis=1))
    db = 20 * np.log10(env + 1e-9)
    loud = db > db.max() - 35
    on, off = int(np.argmax(loud)), m - int(np.argmax(loud[::-1]))
    quiet = db < db.max() - 30
    runs, i = [], on
    while i < off:                                    # quiet runs strictly inside the sound
        if quiet[i]:
            j = i
            while j < off and quiet[j]:
                j += 1
            if j < off:
                runs.append((j - i, (i + j) // 2))
            i = j
        else:
            i += 1
    if len(runs) >= n - 1:
        cuts = sorted(c for _, c in sorted(runs, reverse=True)[:n - 1])
    else:
        w = np.array(wts if wts else [1] * n, float)
        cuts = list((on + (off - on) * np.cumsum(w)[:-1] / w.sum()).astype(int))
    b = [on] + cuts + [off]
    return [(b[k] * hop / SR, b[k + 1] * hop / SR) for k in range(n)]


def rms_norm(x, target=TARGET_RMS):
    """Same loudness for every word: RMS of the sounding frames -> target (max +26 dB)."""
    if len(x) == 0:
        return x
    hop = int(0.01 * SR)
    m = len(x) // hop
    if m >= 1:
        env = np.sqrt((x[:m * hop].reshape(m, hop) ** 2).mean(axis=1))
        act = env[env > 0.25 * env.max()] if env.max() > 0 else env
        r = np.sqrt((act ** 2).mean()) if len(act) else 0.0
    else:
        r = np.sqrt((x ** 2).mean())
    return x * min(20.0, target / max(r, 1e-9))


def line_words(line):
    """Score line -> [(wid, word), ...] in singing order (a repeat fa*4 = 4 wids)."""
    seen, out = set(), []
    for e in line["syllables"]:
        if e["wid"] not in seen:
            seen.add(e["wid"]); out.append((e["wid"], e["word"]))
    return out


def edge_clips(score, voice):
    """Each lyric line = ONE edge utterance, cut into word clips. -> ({wid: clip}, all audio)."""
    clips, allx = {}, []
    for li, line in enumerate(score):
        ws = line_words(line)
        if not ws:
            continue
        x, marks = edge_line(" ".join(w for _, w in ws), voice)
        allx.append(x)
        spans = word_spans(marks, len(ws), len(x) / SR)
        if spans is None:
            print(f"WARN: line {line.get('id', li + 1)}: {len(marks or [])} word times for "
                  f"{len(ws)} words -> split by silence")
            spans = split_by_silence(x, len(ws), [max(1, len(w)) for _, w in ws])
        for (wid, _), (s, e) in zip(ws, spans):
            seg = x[int(s * SR):max(int(s * SR) + 64, int(e * SR))]
            clips[wid] = seg
    return clips, (np.concatenate(allx) if allx else np.zeros(SR))


def _fade(n):                                 # raised-cosine 0 -> 1 over n samples
    return 0.5 - 0.5 * np.cos(np.pi * np.arange(n) / max(1, n))


# ---------- sing ----------
def render_sung(score, engine, voice, shift=0.0, depth=1.0, shifter="auto"):
    """One engine + one voice for the whole song. edge: each line is ONE utterance, cut
    into words by edge word times; sapi/espeak: old per-word synthesis. Every word clip gets
    the same RMS, joined syllables crossfade (XF), one pitch centre for the song."""
    evs = [e for l in score for e in l["syllables"]]
    if not evs:                                         # empty lyrics: 1 s of silence
        return np.zeros(SR)
    shifter = pick_shifter(shifter)
    name = pick_voice(engine, voice)
    print(f"engine: {engine}, voice: {name} (single voice)")
    clips = None
    if engine == "edge":
        try:
            clips, allx = edge_clips(score, name)
        except Exception as ex:                         # offline etc: whole song falls back,
            print(f"WARN: edge-tts failed ({ex.__class__.__name__}: {ex})")   # never mixed
            engine = "sapi" if os.name == "nt" else "espeak"
            print(f"engine: {engine}, voice: default (single voice, fallback)")
            name = "default"
    if clips is None:                                   # old per-word method
        with tempfile.TemporaryDirectory() as wd:
            byword = synth_all([e["word"] for e in evs], engine,
                               "" if name == "default" else name, wd)
        clips = {e["wid"]: byword[e["word"].lower()] for e in evs}
        allx = np.concatenate(list(byword.values()))
    clips = {w: rms_norm(c) for w, c in clips.items()}
    f0 = est_f0(allx)                                   # ONE pitch centre for the song
    fix = {}                                            # wid -> semitones to reach the centre
    for w, c in clips.items():
        fw = est_f0(c, default=None) if PITCH_FIX else None
        fix[w] = float(np.clip(12 * np.log2(f0 / fw), -PITCH_FIX, PITCH_FIX)) if fw else 0.0
    print(f"voice pitch centre: {f0:.0f} Hz (words pulled to it, max +-{PITCH_FIX:g} st)")
    center = float(np.median([e["note"] for e in evs]))
    audio = np.zeros(int((max(e["start_s"] + e["dur_s"] for e in evs) + 1.5) * SR) + SR)
    joined_prev = set()                                 # ids of events glued to the one before
    joined_next = set()
    for l in score:
        sy = sorted(l["syllables"], key=lambda e: e["start_s"])
        for p, q in zip(sy, sy[1:]):
            if p.get("gate", 1.0) >= 0.999 and abs(q["start_s"] - p["start_s"] - p["dur_s"]) < 0.005:
                joined_next.add(id(p)); joined_prev.add(id(q))
    nx = int(XF * SR)
    stats = dict(stretch=0.0, holds=0, shift=0.0, clipped=0)
    groups = {}
    for e in evs:
        groups.setdefault(e["wid"], []).append(e)
    for ge in groups.values():
        ge.sort(key=lambda e: e["sidx"])
        clip = clips[ge[0]["wid"]]
        wts = [max(1, len(e["t"].replace("~", ""))) for e in ge]
        cut = np.round(np.cumsum([0] + wts) / sum(wts) * len(clip)).astype(int)
        for k, e in enumerate(ge):
            seg = clip[cut[k]:cut[k + 1]]
            if len(seg) < 64:
                seg = np.pad(seg, (0, 64 - len(seg)))
            L = max(64, int(e["dur_s"] * SR))
            tail = nx if id(e) in joined_next else 0    # overlap into the next syllable
            raw = (e["note"] - center) * depth + fix[e["wid"]] + e.get("detune_cents", 0) / 100
            capped = float(np.clip(raw, -MAX_SHIFT, MAX_SHIFT))
            stats["clipped"] += abs(raw) > MAX_SHIFT + 1e-9
            st = capped + shift                         # --shift moves the whole song, outside the cap
            stats["shift"] = max(stats["shift"], abs(capped))
            need = (L + tail) * 2 ** (st / 12) / len(seg)
            stats["holds"] += need > MAX_STRETCH
            stats["stretch"] = max(stats["stretch"], min(need, MAX_STRETCH))
            if shifter == "world" and len(seg) >= int(0.06 * SR):
                y = world_shift_stretch(seg, L + tail, st)
            else:                                       # vocoder (also for clips < 60 ms)
                y = shift_stretch(seg, L + tail, st)
            tt = np.arange(L + tail) / SR
            vc = e.get("vib_cents", 0)
            if vc:                                              # delayed vibrato
                ramp = np.clip((tt - e.get("vib_delay", 0.4) * e["dur_s"]) / 0.2, 0, 1)
                idx = np.cumsum(1 + (2 ** (vc / 1200) - 1) * ramp * np.sin(2 * np.pi * 5.5 * tt))
                y = np.interp(np.clip(idx - idx[0], 0, L + tail - 1), np.arange(L + tail), y)
            env = np.ones(L + tail)
            if id(e) in joined_prev:                    # crossfade in
                env[:nx] = _fade(nx)[:L + tail]
            else:
                env *= np.minimum(1, tt / 0.008)
            if tail:                                    # crossfade out after the note end
                env[L:] *= _fade(tail)[::-1]
            else:
                sound = e["dur_s"] * e.get("gate", 1.0)
                env *= np.clip((sound - tt) / 0.02, 0, 1)
            if e.get("shape") == "swell":
                env *= 0.6 + 0.4 * np.sin(np.pi * np.minimum(tt, e["dur_s"]) / e["dur_s"])
            elif e.get("shape") == "fade":
                env *= 1 - 0.6 * np.clip((tt / e["dur_s"] - 0.4) / 0.6, 0, 1)
            a = int(e["start_s"] * SR)
            audio[a:a + L + tail] += y * env * 10 ** (e["vol_db"] / 20)
    print(f"shifter {shifter}, max stretch {stats['stretch']:.2f}x (cap {MAX_STRETCH:g}), "
          f"vowel-hold {stats['holds']}, max pitch shift {stats['shift']:.1f} st (cap {MAX_SHIFT:g}), "
          f"clipped {stats['clipped']}" + (f", plus --shift {shift:+g}" if shift else ""))
    return audio / max(1e-9, np.abs(audio).max())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="sing.txt")
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--auto", default="on", choices=["on", "off"])
    ap.add_argument("--engine", default="edge",
                    choices=["sapi", "edge", "espeak"])
    ap.add_argument("--voice", default="")
    ap.add_argument("--shift", type=float, default=0.0)
    ap.add_argument("--depth", type=float, default=1.0)
    ap.add_argument("--backing", action="store_true")
    ap.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap.add_argument("--list-voices", action="store_true")
    ap.add_argument("--shifter", default="auto", choices=["auto", "vocoder", "world"],
                    help="pitch shifter: world keeps formants (needs pyworld); auto = world if installed")
    ap.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    a = ap.parse_args()
    ms.utf8_console()
    if a.list_voices:
        list_voices(); sys.exit()
    lines = ms.read_lyrics(a.lyrics)
    score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle)
    ms.require_notes(score, a.lyrics)
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
            print(f"L{r['line']}: {r['output']}")
    print(dv.level_summary(score))
    print("making voice, wait...")
    mix = render_sung(score, a.engine, a.voice, a.shift, a.depth, a.shifter)
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, len(mix), a.beat)
        mix = mix * 0.9 + back
        print("chords per bar:", " ".join(names))
    ms.write_wav(f"sing{a.tag}.wav", mix)
    print(f"wrote sing{a.tag}.wav delivery{a.tag}.txt score{a.tag}.json")
