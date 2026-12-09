"""Prepare a singer reference for --renderer svc (Seed-VC). TEST ONLY: licence unknown.

   .venv311\\Scripts\\python.exe tools\\prepare_voice.py --in input_voice_data\\FILE --name NAME
          [--min-s 10] [--max-s 30] [--target-lufs -20] [--demucs] [--out-dir voices]

Steps: a) load any format -> mono 44.1 kHz (soundfile, else ffmpeg)
       b) music check (gaps, low/high band energy, percussive share, beat, unvoiced share)
       c) trim silence at the ends, clipping check, loudness -> about -20 LUFS (peak <= -1 dBTP)
       d) pick the best 10-30 s segment (voiced, steady pitch, low noise, no clipping) + top 3
       e) write voices/NAME_ref.wav, voices/NAME_candidates/1..3.wav, voices/NAME_full.wav
       f) write voices/NAME_info.json        g) print a short report
--demucs: if music is detected, split the vocal first with the Demucs already installed in
.venv311 (template engine, CPU; nothing is installed or downloaded by this script).
Never prints or uploads audio. Output folder voices/ is git-ignored.
Runs in .venv311 (pyworld pitch) and in the old .venv (numpy pitch fallback).
"""
import argparse, json, os, shutil, subprocess, sys
import numpy as np
from scipy import signal
from scipy.ndimage import median_filter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import audio_mixer as am                     # lufs, true_peak_db (BS.1770)
from lyricsmith.renderers import job as jb                    # write_wav_mono, resample
sys.path.insert(0, os.path.join(ROOT, "tools"))
from eval_svc import loo_scores  # noqa: E402,F401  (numpy-only helper; re-exported for tests)

SR = 44100
HOP_S = 0.010                       # analysis hop (10 ms)
WIN_S = 0.040                       # frame length for RMS
LICENCE = "unknown - test only"
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

# music check: (indicator, value that looks clean, value that looks like a mix). Each indicator is
# mapped 0 (clean) .. 1 (music) between the two; score = mean. Tuned on synthetic tests + one local
# song and its Demucs vocal stem; real thresholds are a best guess (see report "confidence").
MUSIC_MAP = {
    "active":   (0.70, 0.97),      # share of frames above the silence gate (a mix has no gaps)
    "low":      (0.02, 0.15),      # energy below 70 Hz / total (bass, kick)
    "high":     (0.01, 0.06),      # energy above 10 kHz / total (cymbals, hats)
    "beat":     (0.20, 0.50),      # onset envelope periodicity 0.25-1.5 s
    "unvoiced": (0.35, 0.70),      # active frames without a pitch
}
MUSIC_THR = 0.45
# "perc" (percussive share, median-filter HPSS) is reported but NOT scored: on the local test song
# the Demucs vocal stem scored higher (0.30) than the full mix (0.24): consonants look percussive.


# ---------- small helpers ----------
def hz_note(hz):
    if not hz or hz <= 0:
        return None
    m = int(round(69 + 12 * np.log2(hz / 440.0)))
    return f"{NOTE_NAMES[m % 12]}{m // 12 - 1}"


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-12))


def ffmpeg_exe():
    return shutil.which("ffmpeg")


def load_audio(path):
    """-> (mono float64 @44.1k, info dict: orig_sr, channels, method)."""
    try:
        import soundfile as sf
        y, sr = sf.read(path, dtype="float64", always_2d=True)
        info = {"orig_sr": int(sr), "channels": int(y.shape[1]), "method": "soundfile"}
        return jb.resample(y.mean(axis=1), sr, SR), info
    except Exception:                                    # noqa: BLE001  (mp3/m4a, or no soundfile)
        pass
    ff = ffmpeg_exe()
    if not ff:
        raise SystemExit(f"cannot read {os.path.basename(path)} without ffmpeg.\n"
                         "  install: winget install --id Gyan.FFmpeg -e   (or give a .wav/.flac)")
    info = {"orig_sr": None, "channels": None, "method": "ffmpeg"}
    probe = shutil.which("ffprobe")
    if probe:
        r = subprocess.run([probe, "-v", "error", "-select_streams", "a:0", "-show_entries",
                            "stream=sample_rate,channels", "-of", "json", path],
                           capture_output=True, text=True)
        try:
            st = json.loads(r.stdout)["streams"][0]
            info["orig_sr"], info["channels"] = int(st["sample_rate"]), int(st["channels"])
        except Exception:                                # noqa: BLE001
            pass
    r = subprocess.run([ff, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR),
                        "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise SystemExit(f"ffmpeg could not decode {os.path.basename(path)}: "
                         f"{r.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(r.stdout, dtype="<f4").astype(np.float64), info


# ---------- frame analysis ----------
def frame_db(y, sr=SR):
    hop, win = int(HOP_S * sr), int(WIN_S * sr)
    n = max(1, 1 + (len(y) - win) // hop) if len(y) >= win else 1
    cs = np.concatenate([[0.0], np.cumsum(y ** 2)])
    st = np.arange(n) * hop
    en = np.minimum(st + win, len(y))
    ms = (cs[en] - cs[st]) / np.maximum(en - st, 1)
    return 10 * np.log10(ms + 1e-20)


def f0_track(y, sr=SR):
    """f0 per 10 ms frame (0 = unvoiced). pyworld dio+stonemask if installed, else autocorrelation."""
    try:
        import pyworld as pw
        x = np.ascontiguousarray(y, dtype=np.float64)
        f0, t = pw.dio(x, sr, f0_floor=70.0, f0_ceil=1000.0, frame_period=HOP_S * 1000)
        return pw.stonemask(x, f0, t, sr)
    except ImportError:
        return f0_autocorr(y, sr)


def f0_autocorr(y, sr=SR):
    """numpy fallback: normalised autocorrelation at 16 kHz, 40 ms frames."""
    s2 = 16000
    x = jb.resample(y, sr, s2)
    hop, win = int(HOP_S * s2), int(0.04 * s2)
    lo, hi = int(s2 / 1000), int(s2 / 70)
    n = int(np.ceil(len(y) / (HOP_S * sr)))
    f0 = np.zeros(n)
    xp = np.concatenate([x, np.zeros(win)])
    for i in range(n):
        fr = xp[i * hop:i * hop + win]
        fr = fr - fr.mean()
        e = np.dot(fr, fr)
        if e < 1e-8:
            continue
        ac = np.fft.irfft(np.abs(np.fft.rfft(fr, 2 * win)) ** 2)[:win] / e
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.5:
            f0[i] = s2 / k
    return f0


def stft_mag(y, sr=SR):
    """|STFT| at 22.05 kHz, 1024 window, 10 ms hop -> (freqs, mag[f, t])."""
    s2 = 22050
    x = jb.resample(y, sr, s2)
    f, _, Z = signal.stft(x, s2, nperseg=1024, noverlap=1024 - int(HOP_S * s2), boundary=None)
    return f, np.abs(Z)


def music_check(y, fdb, f0, gate):
    """-> (score 0..1, indicators dict). y should be trimmed at the ends."""
    active = fdb > gate
    ind = {"active": float(active.mean()) if len(active) else 0.0}
    voiced = active & (f0[:len(active)] > 0)
    ind["unvoiced"] = float(1 - voiced.sum() / max(active.sum(), 1))
    f, S = stft_mag(y)
    m = min(S.shape[1], len(active))
    S, act = S[:, :m], active[:m]
    P = S[:, act] ** 2 if act.any() else S ** 2
    tot = P[(f >= 20)].sum() + 1e-20
    ind["low"] = float(P[(f >= 20) & (f < 70)].sum() / tot)
    ind["high"] = float(P[f >= 10000].sum() / tot)
    H = median_filter(S, size=(1, 17))                  # smooth in time  -> harmonic
    Pc = median_filter(S, size=(17, 1))                 # smooth in freq  -> percussive
    pm = Pc ** 2 / (H ** 2 + Pc ** 2 + 1e-20)
    ind["perc"] = float((pm * S ** 2)[:, act].sum() / ((S ** 2)[:, act].sum() + 1e-20)) if act.any() else 0.0
    L = np.log1p(100 * S)
    flux = np.maximum(np.diff(L, axis=1), 0).sum(axis=0)
    flux = flux - median_filter(flux, size=51)
    flux = np.maximum(flux, 0)
    a, b = int(0.25 / HOP_S), int(1.5 / HOP_S)
    if len(flux) > 2 * b and flux.std() > 0:
        fz = flux - flux.mean()
        ac = np.correlate(fz, fz, "full")[len(fz) - 1:]
        ac = ac / (ac[0] + 1e-20)
        ind["beat"] = float(max(0.0, ac[a:b].max()))
    else:
        ind["beat"] = 0.0
    parts = {k: float(np.clip((ind[k] - lo) / (hi - lo), 0, 1)) for k, (lo, hi) in MUSIC_MAP.items()}
    return float(np.mean(list(parts.values()))), ind


def clip_frames(y, sr=SR, thr=0.999, run=3):
    """bool per 10 ms frame: contains >= run consecutive samples at |x| >= thr."""
    hot = np.abs(y) >= thr
    if not hot.any():
        return np.zeros(int(np.ceil(len(y) / (HOP_S * sr))), bool)
    k = np.convolve(hot.astype(int), np.ones(run, int), "same") >= run
    hop = int(HOP_S * sr)
    n = int(np.ceil(len(y) / hop))
    kp = np.concatenate([k, np.zeros(n * hop - len(k), bool)])
    return kp.reshape(n, hop).any(axis=1)


def trim_ends(fdb, gate, pad_s=0.15):
    """-> (first frame, last frame + 1) of the non-silent part, with a little padding."""
    on = np.flatnonzero(fdb > gate)
    if not len(on):
        return 0, len(fdb)
    p = int(pad_s / HOP_S)
    return max(0, on[0] - p), min(len(fdb), on[-1] + 1 + p)


# ---------- segment choice ----------
def window_stats(fdb, f0, clip, gate, a, b):
    seg_db, seg_f0 = fdb[a:b], f0[a:b]
    act = seg_db > gate
    v = act & (seg_f0 > 0)
    vr = float(v.mean())
    st = 12 * np.log2(np.maximum(seg_f0, 1.0))
    both = v[1:] & v[:-1]
    jump = np.abs(np.diff(st))[both]
    steady = float(np.median(jump)) if len(jump) else 3.0          # semitones per 10 ms
    sig = np.percentile(seg_db[v], 50) if v.any() else gate
    floor = np.percentile(seg_db, 5)
    snr = float(sig - floor)
    return {"voiced": vr, "steady_st": steady, "snr_db": snr, "clip": int(clip[a:b].sum())}


def score_window(s, length_s, min_s, max_s):
    if s["clip"]:
        return -1.0
    sc = 1.0 * s["voiced"] - 0.6 * min(s["steady_st"], 1.0) + 0.3 * min(max(s["snr_db"] - 20, 0) / 30, 1)
    return sc + 0.1 * (length_s - min_s) / max(max_s - min_s, 1)


def snap(fdb, i, reach):
    """move a frame index to the quietest frame within +-reach (cut between notes)."""
    a, b = max(0, i - reach), min(len(fdb), i + reach + 1)
    return a + int(np.argmin(fdb[a:b])) if b > a else i


def pick_segments(fdb, f0, clip, gate, min_s=10, max_s=30, top=3):
    """-> list of up to `top` dicts {a, b (frames), score, stats}, best first, overlap < 50 %."""
    n = len(fdb)
    total_s = n * HOP_S
    if total_s <= min_s:
        s = window_stats(fdb, f0, clip, gate, 0, n)
        return [{"a": 0, "b": n, "score": score_window(s, total_s, min_s, max_s), "stats": s}]
    lengths = sorted({min(L, total_s) for L in (min_s, 15, 20, 25, max_s) if min_s <= L <= max_s} | {min(max_s, total_s)})
    cands = []
    step = int(0.5 / HOP_S)
    for L in lengths:
        w = int(L / HOP_S)
        for a in range(0, n - w + 1, step):
            s = window_stats(fdb, f0, clip, gate, a, a + w)
            cands.append({"a": a, "b": a + w, "score": score_window(s, L, min_s, max_s), "stats": s})
    cands.sort(key=lambda c: -c["score"])
    out = []
    for c in cands:
        if all(min(c["b"], o["b"]) - max(c["a"], o["a"]) < 0.5 * min(c["b"] - c["a"], o["b"] - o["a"]) for o in out):
            out.append(c)
        if len(out) == top:
            break
    reach = int(0.3 / HOP_S)
    for c in out:                                       # cut in quiet spots, keep 10-30 s
        a2, b2 = snap(fdb, c["a"], reach), snap(fdb, c["b"] - 1, reach) + 1
        if min_s <= (b2 - a2) * HOP_S <= max_s or (b2 - a2) * HOP_S >= total_s:
            c["a"], c["b"] = a2, b2
    return out


def cut(y, a, b, fade_s=0.01):
    hop = int(HOP_S * SR)
    seg = y[a * hop:min(len(y), b * hop)].copy()
    k = min(int(fade_s * SR), len(seg) // 2)
    if k:
        r = np.linspace(0, 1, k)
        seg[:k] *= r; seg[-k:] *= r[::-1]
    return seg


def loud_gain(seg, target):
    """gain (dB) to reach target LUFS, lowered so true peak stays <= -1 dBTP."""
    L = am.lufs(seg[None], SR)
    g = target - L
    tp = am.true_peak_db(seg[None]) + g
    limited = tp > -1.0
    if limited:
        g -= tp + 1.0
    return g, L, limited


# ---------- reference quality report ----------
QUALITY_LIMITS = {"clip_pct": 1.0, "min_s": 20.0, "max_s": 60.0, "min_snr_db": 25.0, "min_speech": 0.5}


def quality_report(fdb, f0, clip, gate, length_s):
    """recording quality in plain numbers + plain-English advice.
    clipping % of frames, noise floor (5th percentile frame dB, dBFS), SNR = median voiced dB - floor,
    length (s, after trimming silence at the ends), speech ratio = voiced frames / all frames."""
    v = (fdb > gate) & (f0 > 0)
    floor = float(np.percentile(fdb, 5)) if len(fdb) else -120.0
    sig = float(np.percentile(fdb[v], 50)) if v.any() else floor
    q = {"clip_pct": round(100 * float(np.mean(clip)) if len(clip) else 0.0, 2),
         "noise_floor_dbfs": round(floor, 1), "snr_db": round(sig - floor, 1),
         "length_s": round(float(length_s), 1), "speech_ratio": round(float(v.mean()) if len(v) else 0.0, 3)}
    L, warn, advice = QUALITY_LIMITS, [], []
    if q["clip_pct"] > L["clip_pct"]:
        warn.append(f"clipping in {q['clip_pct']} % of frames (> {L['clip_pct']:g} %)")
        advice.append("The recording is too loud and distorts. Record again with the input gain lower, "
                      "or 10-20 cm further from the mic; peaks should stay below about -6 dBFS.")
    if q["length_s"] < L["min_s"]:
        warn.append(f"only {q['length_s']} s of voice (< {L['min_s']:g} s)")
        advice.append("Too short for a stable voice match. Sing 30-60 s: two verses or a chorus twice.")
    elif q["length_s"] > L["max_s"]:
        warn.append(f"{q['length_s']} s of voice (> {L['max_s']:g} s)")
        advice.append("Longer than needed. It still works (only the best 10-30 s are used), but 30-60 s of "
                      "your clearest singing is enough and quicker to check.")
    if q["snr_db"] < L["min_snr_db"]:
        warn.append(f"noisy: SNR {q['snr_db']} dB (< {L['min_snr_db']:g} dB), noise floor "
                    f"{q['noise_floor_dbfs']} dBFS")
        advice.append("Background noise is high. Record in a quiet room (soft furnishings, fan off), "
                      "close to the mic.")
    if q["speech_ratio"] < L["min_speech"]:
        warn.append(f"voice in only {100 * q['speech_ratio']:.0f} % of the time (< {100 * L['min_speech']:.0f} %)")
        advice.append("Long pauses or noise without voice. Cut long silences, or just sing continuously.")
    q["ok"] = not warn
    q["warnings"], q["advice"] = warn, advice
    return q


def spk_pick_subprocess(paths):
    """embed the candidate files with CAMPPlus in .venv_svs (tools/spk_pick.py) -> loo scores.
    Raises RuntimeError with the reason when .venv_svs/Seed-VC is not available."""
    jb.load_env()
    py = jb.svs_python()
    if not py:
        raise RuntimeError("no .venv_svs (SVS_PYTHON): speaker pick skipped")
    p = subprocess.run([py, os.path.join(ROOT, "tools", "spk_pick.py"), *paths], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=600)
    line = next((ln for ln in reversed(p.stdout.splitlines()) if ln.startswith("{")), None)
    if p.returncode != 0 or not line:
        raise RuntimeError(f"spk_pick failed (exit {p.returncode}): {(p.stderr or p.stdout)[-300:]}")
    return json.loads(line)["scores"]


# ---------- main ----------
def demucs_vocal(path_wav):
    """Vocal stem via the template engine's Demucs (already installed in .venv311; CPU)."""
    from lyricsmith.template_engine import analyze as an
    an.split_vocals(path_wav, use_demucs=True)
    vp = os.path.join(an.STEMS, an.sha16(path_wav), "vocals.wav")
    if not os.path.exists(vp):
        return None
    y, _ = load_audio(vp)
    return y


def prepare(src, name, out_dir, min_s=10.0, max_s=30.0, target=-20.0, use_demucs=False, quiet=False,
            spk_pick=spk_pick_subprocess):
    """spk_pick: callable(candidate wav paths) -> leave-one-out scores (CAMPPlus in .venv_svs by
    default); None = keep the signal-score order (candidate 1 = reference)."""
    say = (lambda *a: None) if quiet else print
    os.makedirs(out_dir, exist_ok=True)
    y, info = load_audio(src)
    if not len(y):
        raise SystemExit("empty audio")
    warns = []
    dur_in = len(y) / SR

    # b) music check on the end-trimmed signal
    fdb = frame_db(y)
    gate = max(-60.0, float(np.percentile(fdb, 95)) - 45)
    a0, b0 = trim_ends(fdb, gate)
    f0 = f0_track(y)[:len(fdb)]
    f0 = np.concatenate([f0, np.zeros(len(fdb) - len(f0))])
    hop = int(HOP_S * SR)
    yt = y[a0 * hop:b0 * hop]
    mscore, ind = music_check(yt, fdb[a0:b0], f0[a0:b0], gate)
    music = mscore >= MUSIC_THR
    separated = None
    full_p = os.path.join(out_dir, f"{name}_full.wav")
    if music and use_demucs:
        jb.write_wav_mono(full_p, y * min(1.0, 0.99 / (np.abs(y).max() + 1e-12)), SR)
        say("music detected -> Demucs vocal split (CPU, can take minutes)...")
        v = demucs_vocal(full_p)
        if v is not None:
            y, separated = v, "demucs htdemucs"
            fdb = frame_db(y)
            gate = max(-60.0, float(np.percentile(fdb, 95)) - 45)
            a0, b0 = trim_ends(fdb, gate)
            f0 = f0_track(y)[:len(fdb)]
            f0 = np.concatenate([f0, np.zeros(len(fdb) - len(f0))])
        else:
            warns.append("Demucs failed; using the mix")

    # c) trim + clipping
    clip = clip_frames(y)[:len(fdb)]
    clip = np.concatenate([clip, np.zeros(len(fdb) - len(clip), bool)])
    peak_in = float(db(np.abs(y).max()))
    clip_share = float(clip.mean())
    if clip.any():
        warns.append(f"clipping in {100 * clip_share:.2f} % of frames (segments with clipping are skipped)")
    fdb_t, f0_t, clip_t = fdb[a0:b0], f0[a0:b0], clip[a0:b0]
    off = a0 * HOP_S                                     # trimmed start in source seconds
    yt = y[a0 * hop:b0 * hop]
    dur_t = len(yt) / SR
    if dur_t < min_s:
        warns.append(f"only {dur_t:.1f} s of voice (< {min_s:g} s): reference is short")

    # d) segments
    segs = pick_segments(fdb_t, f0_t, clip_t, gate, min_s, max_s)
    if not segs or segs[0]["score"] < 0:
        warns.append("no clip-free segment found; best one has clipping")

    # e) write files (loudness per file)
    cdir = os.path.join(out_dir, f"{name}_candidates")
    os.makedirs(cdir, exist_ok=True)
    for old in os.listdir(cdir):
        if old.endswith(".wav"):
            os.remove(os.path.join(cdir, old))
    cand_info, cand_audio, cand_paths = [], [], []
    for k, c in enumerate(segs, 1):
        seg = cut(yt, c["a"], c["b"])
        g, L, lim = loud_gain(seg, target)
        seg = seg * 10 ** (g / 20)
        p = os.path.join(cdir, f"{k}.wav")
        jb.write_wav_mono(p, seg, SR)
        cand_paths.append(p)
        cand_audio.append((seg, L, lim))
        cand_info.append({"file": f"{name}_candidates/{k}.wav", "start_s": round(off + c["a"] * HOP_S, 2),
                          "end_s": round(off + c["b"] * HOP_S, 2), "score": round(c["score"], 3),
                          "voiced_ratio": round(c["stats"]["voiced"], 3),
                          "pitch_jitter_st": round(c["stats"]["steady_st"], 3),
                          "snr_db": round(c["stats"]["snr_db"], 1),
                          "lufs": round(am.lufs(seg[None], SR), 1), "peak_limited": bool(lim)})

    # e2) leave-one-out speaker pick among the clip-free candidates (CAMPPlus, .venv_svs)
    pick, pick_info = 0, {"method": "signal score (candidate 1)"}
    ok_idx = [i for i, c in enumerate(segs) if c["score"] >= 0]
    if spk_pick is None:
        pick_info["reason"] = "turned off (--no-spk-pick)"
    elif len(ok_idx) < 2:
        pick_info["reason"] = "fewer than 2 clip-free candidates"
    else:
        try:
            sc = [float(s) for s in spk_pick([cand_paths[i] for i in ok_idx])]
            best = max(range(len(ok_idx)), key=lambda t: (sc[t], -t))   # tie -> better signal score
            pick = ok_idx[best]
            for t, i in enumerate(ok_idx):
                cand_info[i]["spk_loo"] = round(sc[t], 4)
            pick_info = {"method": "leave-one-out speaker similarity (CAMPPlus)", "picked": pick + 1,
                         "scores": {str(i + 1): round(sc[t], 4) for t, i in enumerate(ok_idx)},
                         "changed": pick != 0}
        except Exception as e:                           # noqa: BLE001  (no .venv_svs etc.: keep order)
            pick_info["reason"] = str(e)[:300]
            say(f"speaker pick skipped: {str(e)[:200]}")
    ref, ref_lufs_in, ref_lim = cand_audio[pick]
    ref_p = os.path.join(out_dir, f"{name}_ref.wav")
    jb.write_wav_mono(ref_p, ref, SR)
    g_full, _, _ = loud_gain(yt, target)
    jb.write_wav_mono(full_p, yt * 10 ** (g_full / 20), SR)

    # f) info
    best = segs[pick]
    quality = quality_report(fdb_t, f0_t, clip_t, gate, dur_t)
    vf = f0_t[(fdb_t > gate) & (f0_t > 0)]
    bv = f0_t[best["a"]:best["b"]]
    bv = bv[(fdb_t[best["a"]:best["b"]] > gate) & (bv > 0)]

    def rng(v):
        if not len(v):
            return {"low_hz": None, "high_hz": None, "median_hz": None,
                    "low_note": None, "high_note": None, "median_note": None}
        lo, md, hi = np.percentile(v, [5, 50, 95])
        return {"low_hz": round(float(lo), 1), "high_hz": round(float(hi), 1), "median_hz": round(float(md), 1),
                "low_note": hz_note(lo), "high_note": hz_note(hi), "median_note": hz_note(md),
                "median_midi": round(float(69 + 12 * np.log2(md / 440)), 1)}

    margin = abs(mscore - MUSIC_THR)
    conf = "high" if margin > 0.25 else "medium" if margin > 0.1 else "low"
    if music and not separated:
        conf = "low"
    if dur_t < min_s or best["score"] < 0:
        conf = "low"
    info_j = {
        "name": name, "source_file": os.path.basename(src), "licence": LICENCE,
        "source": {"duration_s": round(dur_in, 2), "sample_rate": info["orig_sr"],
                   "channels": info["channels"], "decoder": info["method"], "peak_dbfs": round(peak_in, 2),
                   "clipped_frames_pct": round(100 * clip_share, 2)},
        "output": {"sample_rate": SR, "channels": 1, "ref_wav": os.path.basename(ref_p),
                   "full_wav": os.path.basename(full_p), "target_lufs": target},
        "music_detected": bool(music), "music_score": round(mscore, 3),
        "music_indicators": {k: round(v, 3) for k, v in ind.items()},
        "vocal_separation": separated,
        "trimmed": {"start_s": round(off, 2), "end_s": round(b0 * HOP_S, 2)},
        "chosen": {"candidate": pick + 1, "start_s": cand_info[pick]["start_s"], "end_s": cand_info[pick]["end_s"],
                   "duration_s": round(cand_info[pick]["end_s"] - cand_info[pick]["start_s"], 2)},
        "spk_pick": pick_info, "quality": quality,
        "pitch_range_all": rng(vf), "pitch_range_ref": rng(bv),
        "voiced_ratio": round(best["stats"]["voiced"], 3),
        "loudness": {"ref_lufs_before": round(ref_lufs_in, 1), "ref_lufs": cand_info[pick]["lufs"],
                     "ref_true_peak_dbtp": round(am.true_peak_db(ref[None]), 2), "peak_limited": bool(ref_lim)},
        "confidence": conf, "candidates": cand_info, "warnings": warns,
    }
    info_p = os.path.join(out_dir, f"{name}_info.json")
    with open(info_p, "w", encoding="utf-8") as f:
        json.dump(info_j, f, indent=2, ensure_ascii=False)
    info_j["_paths"] = {"ref": ref_p, "info": info_p, "candidates": cdir, "full": full_p}
    return info_j


def report(j, use_demucs):
    r, p = j["pitch_range_all"], j["_paths"]
    print(f"\n=== prepare_voice: {j['name']}  (TEST ONLY, licence: {j['licence']}) ===")
    s = j["source"]
    print(f"source   {j['source_file']}: {s['duration_s']} s, {s['sample_rate']} Hz, {s['channels']} ch "
          f"({s['decoder']}), peak {s['peak_dbfs']} dBFS")
    tag = "music detected" if j["music_detected"] else "clean vocal"
    print(f"check    {tag}  (score {j['music_score']}, threshold {MUSIC_THR})")
    print("         " + "  ".join(f"{k}={v}" for k, v in j["music_indicators"].items()))
    if j["music_detected"] and not j["vocal_separation"]:
        print("         Instruments seem mixed in. Option: rerun with --demucs (Demucs is ALREADY in")
        print("         .venv311 for the template engine, weights cached: 0 MB download; CPU, about")
        print("         1-2 min per minute of audio). Continuing with the mix; confidence low.")
    print(f"trim     {j['trimmed']['start_s']} .. {j['trimmed']['end_s']} s")
    c = j["chosen"]
    print(f"chosen   {c['start_s']} .. {c['end_s']} s ({c['duration_s']} s), voiced {j['voiced_ratio']}")
    if r["median_hz"]:
        print(f"pitch    {r['low_hz']}-{r['high_hz']} Hz ({r['low_note']}-{r['high_note']}), "
              f"median {r['median_hz']} Hz ({r['median_note']})")
    L = j["loudness"]
    print(f"loudness {L['ref_lufs_before']} -> {L['ref_lufs']} LUFS, true peak {L['ref_true_peak_dbtp']} dBTP"
          + ("  (limited by peak)" if L["peak_limited"] else ""))
    for k, ci in enumerate(j["candidates"], 1):
        print(f"cand {k}   {ci['start_s']:>7} .. {ci['end_s']:<7} score {ci['score']}  voiced {ci['voiced_ratio']}"
              f"  jitter {ci['pitch_jitter_st']} st  snr {ci['snr_db']} dB"
              + (f"  speaker {ci['spk_loo']}" if "spk_loo" in ci else "")
              + ("  <- reference" if k == j["chosen"].get("candidate", 1) else ""))
    sp = j.get("spk_pick", {})
    print(f"pick     {sp.get('method')}" + (f": {sp['reason']}" if sp.get("reason") else "")
          + (" (changed from candidate 1)" if sp.get("changed") else ""))
    q = j.get("quality")
    if q:
        print(f"quality  clipping {q['clip_pct']} %, noise floor {q['noise_floor_dbfs']} dBFS, SNR {q['snr_db']} dB, "
              f"length {q['length_s']} s, voice {100 * q['speech_ratio']:.0f} % of the time -> "
              + ("OK" if q["ok"] else "CHECK"))
        for w, adv in zip(q["warnings"], q["advice"]):
            print("WARN    ", w)
            print("  fix:  ", adv)
    for w in j["warnings"]:
        print("WARN    ", w)
    print(f"confidence {j['confidence']}")
    def rel(x):                                     # short path; absolute if on another drive
        try:
            return os.path.relpath(x, ROOT)
        except ValueError:
            return x
    print(f"wrote    {rel(p['ref'])}, {rel(p['candidates'])}\\1..{len(j['candidates'])}.wav,")
    print(f"         {rel(p['full'])}, {rel(p['info'])}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="src", required=True, help="audio file (mp3/m4a/wav/flac)")
    ap.add_argument("--name", required=True, help="voice name -> voices/NAME_ref.wav")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "voices"))
    ap.add_argument("--min-s", type=float, default=10.0)
    ap.add_argument("--max-s", type=float, default=30.0)
    ap.add_argument("--target-lufs", type=float, default=-20.0)
    ap.add_argument("--demucs", action="store_true",
                    help="if music is detected, split the vocal with Demucs (already in .venv311)")
    ap.add_argument("--no-spk-pick", action="store_true",
                    help="keep candidate 1 (signal score) as the reference; default: pick the candidate "
                         "most similar to the others (CAMPPlus speaker embedding, needs .venv_svs)")
    a = ap.parse_args(argv)
    if not os.path.isfile(a.src):
        raise SystemExit(f"not found: {a.src}")
    if not all(c.isalnum() or c in "_-" for c in a.name):
        raise SystemExit("--name: letters, digits, _ and - only")
    j = prepare(a.src, a.name, a.out_dir, a.min_s, a.max_s, a.target_lufs, a.demucs,
                spk_pick=None if a.no_spk_pick else spk_pick_subprocess)
    report(j, a.demucs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
