"""LyricSmith SING: real spoken words, bent to the score (talk-singing).
Needs make_song.py (v2) and delivery.py in same folder.

How: computer voice says each word -> program stretches it (drag), repeats it
(fa fa fa fa), shifts its pitch to the melody note. Words are audible.
Quality: talking-robot singing, not a real singer yet.

Run (Windows, nothing to install):
   py sing_voice.py --lyrics sing.txt --bpm 80 --tag _v1
   start sing_v1.wav
List Windows voices:   py sing_voice.py --list-voices
Pick a voice:          py sing_voice.py --lyrics sing.txt --voice "Microsoft Zira Desktop"
Better / Tamil voice (needs internet, pip install edge-tts soundfile):
   py sing_voice.py --lyrics sing.txt --engine edge --voice ta-IN-PallaviNeural
Flags: --shift N (move all pitch N semitones)  --depth 0.7 (less melody bend)
       --backing (add chords+drums)  --auto off  --scale  --seed  --tag
Same lyric markup as delivery.py:  love~~  fa*4  |  [slow]  word^
"""
import argparse, json, math, os, subprocess, sys, tempfile, wave
import numpy as np
import make_song as ms
import delivery as dv

SR = ms.SR                    # one shared preview rate (22050)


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


def est_f0(x, lo=70, hi=350, n=1024, hop=256):
    fr = [x[i:i + n] for i in range(0, max(1, len(x) - n), hop)]
    rms = np.array([np.sqrt((f ** 2).mean()) if len(f) else 0 for f in fr])
    if len(rms) == 0 or rms.max() == 0:
        return 120.0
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
    return float(np.median(out)) if out else 120.0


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


def shift_stretch(seg, L, semis):
    """Make seg exactly L samples long and `semis` semitones higher."""
    r = 2 ** (semis / 12)
    rate = float(np.clip(len(seg) / (L * r), 0.03, 4.0))
    y = stretch(seg, rate)
    pos = np.arange(0, len(y) - 1, r)
    out = np.interp(pos, np.arange(len(y)), y)
    if len(out) >= L:
        return out[:L]
    return np.pad(out, (0, L - len(out)))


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


# ---------- sing ----------
def render_sung(score, engine, voice, shift=0.0, depth=1.0):
    evs = [e for l in score for e in l["syllables"]]
    if not evs:                                         # empty lyrics: 1 s of silence
        return np.zeros(SR)
    with tempfile.TemporaryDirectory() as wd:
        clips = synth_all([e["word"] for e in evs], engine, voice, wd)
    f0 = {w: est_f0(c) for w, c in clips.items()}
    center = float(np.median([e["note"] for e in evs]))
    audio = np.zeros(int((max(e["start_s"] + e["dur_s"] for e in evs) + 1.5) * SR) + SR)
    groups = {}
    for e in evs:
        groups.setdefault(e["wid"], []).append(e)
    for ge in groups.values():
        ge.sort(key=lambda e: e["sidx"])
        clip = clips[ge[0]["word"].lower()]
        wts = [max(1, len(e["t"].replace("~", ""))) for e in ge]
        cut = np.round(np.cumsum([0] + wts) / sum(wts) * len(clip)).astype(int)
        for k, e in enumerate(ge):
            seg = clip[cut[k]:cut[k + 1]]
            if len(seg) < 64:
                seg = np.pad(seg, (0, 64 - len(seg)))
            L = max(64, int(e["dur_s"] * SR))
            st = float(np.clip((e["note"] - center) * depth + shift
                               + e.get("detune_cents", 0) / 100, -10, 10))
            y = shift_stretch(seg, L, st)
            tt = np.arange(L) / SR
            vc = e.get("vib_cents", 0)
            if vc:                                              # delayed vibrato
                ramp = np.clip((tt - e.get("vib_delay", 0.4) * e["dur_s"]) / 0.2, 0, 1)
                idx = np.cumsum(1 + (2 ** (vc / 1200) - 1) * ramp * np.sin(2 * np.pi * 5.5 * tt))
                y = np.interp(np.clip(idx - idx[0], 0, L - 1), np.arange(L), y)
            sound = e["dur_s"] * e.get("gate", 1.0)
            env = np.minimum(1, tt / 0.008) * np.clip((sound - tt) / 0.02, 0, 1)
            if e.get("shape") == "swell":
                env *= 0.6 + 0.4 * np.sin(np.pi * tt / e["dur_s"])
            elif e.get("shape") == "fade":
                env *= 1 - 0.6 * np.clip((tt / e["dur_s"] - 0.4) / 0.6, 0, 1)
            a = int(e["start_s"] * SR)
            audio[a:a + L] += y * env * 10 ** (e["vol_db"] / 20)
    return audio / max(1e-9, np.abs(audio).max())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="sing.txt")
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--auto", default="on", choices=["on", "off"])
    ap.add_argument("--engine", default="sapi" if os.name == "nt" else "espeak",
                    choices=["sapi", "edge", "espeak"])
    ap.add_argument("--voice", default="")
    ap.add_argument("--shift", type=float, default=0.0)
    ap.add_argument("--depth", type=float, default=1.0)
    ap.add_argument("--backing", action="store_true")
    ap.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap.add_argument("--list-voices", action="store_true")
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
    print("making voice, wait...")
    mix = render_sung(score, a.engine, a.voice, a.shift, a.depth)
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, len(mix), a.beat)
        mix = mix * 0.9 + back
        print("chords per bar:", " ".join(names))
    ms.write_wav(f"sing{a.tag}.wav", mix)
    print(f"wrote sing{a.tag}.wav delivery{a.tag}.txt score{a.tag}.json")
