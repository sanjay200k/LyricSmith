"""Pattern transfer source B (2026-12-11): audio (wav/mp3) + KNOWN lyrics -> pattern json. .venv311 only
(numpy, scipy, soundfile, librosa pYIN). No forced aligner is installed (no whisper/whisperx/ctc; the
torchaudio MMS_FA weights ~1.2 GB are NOT downloaded - needs the owner's OK), so this is the fallback the
task asks for: energy + pitch onsets SNAPPED to the known syllable count, with a confidence per line.

Steps
  1 load -> mono 16 kHz (soundfile; mp3 through librosa/audioread)
  2 --separate: Demucs htdemucs via template_engine.analyze.split_vocals (installed, weights cached);
    default = the input must already be a dry vocal
  3 lines: the (L-1) longest silences inside the sung region become line breaks (L = lyric lines)
  4 syllables per line: novelty = spectral-flux onset strength + pitch jumps (> 0.8 st) + energy dips;
    the (k-1) strongest peaks >= 60 ms apart become syllable starts (k = known syllables); missing peaks
    -> the longest pieces are split in half (confidence goes down)
  5 per syllable: pYIN median pitch (note_midi), loudness vs the line median, pause = unvoiced run
    >= 120 ms before the next onset, hold = voiced stretch > 1.5 x the song's median syllable
Confidence per line 0..1 = how clear the line break was x how strong the chosen onsets are vs the
next unchosen one x share of syllables that found a real onset. < 0.5 -> flag "low_confidence".
Tamil: aksharas from the normal front-end; quality is NOT proven on real Tamil singing (heuristic).
"""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from lyricsmith import pattern_schema as ps                    # noqa: E402

SR = 16000
HOP = 160                       # 10 ms frames
MIN_GAP_S = 0.06                # syllable onsets at least 60 ms apart
PAUSE_S = 0.12                  # unvoiced run inside a line that counts as a pause
LINE_GAP_S = 0.20               # a silence shorter than this is a weak line break


def load_mono(path, sr=SR):
    import soundfile as sf
    from scipy import signal
    try:
        y, s = sf.read(path, dtype="float32", always_2d=True)
        y = y.mean(axis=1)
    except Exception:                                          # noqa: BLE001  (mp3 etc.)
        import librosa
        y, s = librosa.load(path, sr=None, mono=True)
    if s != sr:
        g = np.gcd(int(s), int(sr))
        y = signal.resample_poly(y, sr // g, s // g).astype(np.float32)
    return y.astype(np.float32)


def lyric_syllables(text):
    """known lyrics -> [[(syllable, word_start), ...] per line] with the project's own splitter."""
    from lyricsmith.lyrics_parser import parse, build_line, syllables
    import re
    out = []
    for _, line, _, _ in parse(text):
        clean = re.sub(r"[~^_|*]|\[[a-z]+\]", " ", line)
        phrases, _ = build_line(clean)
        syl = []
        for ph in phrases:
            for w in ph:
                for k, s in enumerate(syllables(w)):
                    syl.append((s, k == 0))
        if syl:
            out.append(syl)
    return out


def frames(y):
    n = 1 + max(0, len(y) - 400) // HOP
    idx = np.arange(400)[None, :] + HOP * np.arange(n)[:, None]
    seg = np.pad(y, (0, 400))[idx]
    return 20 * np.log10(np.sqrt(np.mean(seg ** 2, axis=1)) + 1e-9)


def runs(mask):
    """True runs -> [(start, end)] frame indices (end exclusive)."""
    m = np.concatenate([[False], mask, [False]]).astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def analyse(y):
    import librosa
    db = frames(y)
    n = len(db)
    f0, vflag, _ = librosa.pyin(y, fmin=70, fmax=900, sr=SR, frame_length=1024, hop_length=HOP)
    f0 = np.asarray(f0)[:n]; vflag = np.asarray(vflag)[:n]
    if len(f0) < n:
        f0 = np.pad(f0, (0, n - len(f0)), constant_values=np.nan)
        vflag = np.pad(vflag, (0, n - len(vflag)))
    top = np.percentile(db, 95)
    active = (db > top - 35) & (vflag | (db > top - 22))
    flux = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)[:n]
    flux = np.pad(flux, (0, n - len(flux)))
    midi = np.where(vflag & np.isfinite(f0), 69 + 12 * np.log2(np.where(np.isfinite(f0) & (f0 > 0), f0, 440) / 440), np.nan)
    jump = np.zeros(n)
    ok = np.isfinite(midi)
    d = np.abs(np.diff(np.where(ok, midi, 0)))
    jump[1:] = np.where(ok[1:] & ok[:-1] & (d > 0.8), np.minimum(d, 4) / 4, 0)
    from scipy.ndimage import minimum_filter1d
    dip = np.zeros(n)
    sm = np.convolve(db, np.ones(3) / 3, mode="same")
    mins = (sm == minimum_filter1d(sm, 9)) & active
    for i in np.where(mins)[0]:
        lo, hi = max(0, i - 6), min(n, i + 7)
        depth = min(sm[lo:i + 1].max(), sm[i:hi].max()) - sm[i]
        if depth > 3 and i + 2 < n:
            dip[i + 2] = min(1.0, depth / 12)
    nov = flux / (flux.max() + 1e-9) + 0.6 * jump + 0.6 * dip
    return dict(db=db, f0=f0, voiced=vflag, active=active, nov=nov, midi=midi)


def split_lines(active, n_lines):
    """-> ([(a, b)] frame spans per line, [gap clarity 0..1]) or None if nothing is sung."""
    act = np.where(active)[0]
    if not len(act):
        return None
    a0, b0 = act[0], act[-1] + 1
    gaps = [(s, e) for s, e in runs(~active[a0:b0]) if e - s >= 3]
    gaps = [(s + a0, e + a0) for s, e in gaps]
    pick = sorted(sorted(gaps, key=lambda g: -(g[1] - g[0]))[:n_lines - 1])
    clar = [min(1.0, (e - s) * HOP / SR / LINE_GAP_S) for s, e in pick]
    spans, cur = [], a0
    for s, e in pick:
        spans.append((cur, s)); cur = e
    spans.append((cur, b0))
    while len(spans) < n_lines:                                 # not enough silences: split the longest
        k = max(range(len(spans)), key=lambda i: spans[i][1] - spans[i][0])
        a, b = spans[k]
        spans[k:k + 1] = [(a, (a + b) // 2), ((a + b) // 2, b)]
        clar.append(0.0)
    line_clar = []
    for k in range(n_lines):
        c = [clar[k - 1] if k > 0 and k - 1 < len(clar) else 1.0, clar[k] if k < len(clar) else 1.0]
        line_clar.append(min(c))
    return spans, line_clar


def pick_onsets(nov, a, b, k):
    """k syllable starts in [a, b): a + the (k-1) strongest novelty peaks >= MIN_GAP apart.
    -> (onsets, real_share, margin)."""
    from scipy.signal import find_peaks
    gap = max(1, int(MIN_GAP_S * SR / HOP))
    seg = nov[a:b]
    pk, _ = find_peaks(seg, distance=gap)
    pk = [p + a for p in pk if p >= gap and b - (p + a) >= gap // 2]
    pk.sort(key=lambda p: -nov[p])
    chosen = [a]
    for p in pk:
        if len(chosen) >= k:
            break
        if all(abs(p - c) >= gap for c in chosen):
            chosen.append(p)
    real = len(chosen)
    rest = [nov[p] for p in pk if p not in chosen]
    chosen.sort()
    while len(chosen) < k:                                       # fill: halve the longest piece
        ends = chosen[1:] + [b]
        i = max(range(len(chosen)), key=lambda j: ends[j] - chosen[j])
        chosen.insert(i + 1, (chosen[i] + ends[i]) // 2)
    sel = [nov[p] for p in chosen[1:real]] if real > 1 else []
    margin = 1.0
    if sel and rest:
        margin = float(np.clip((min(sel) - max(rest)) / (max(sel) + 1e-9) + 0.5, 0, 1))
    return chosen, real / max(1, k), margin


def estimate_bpm(y):
    try:
        import librosa
        t, _ = librosa.beat.beat_track(y=y, sr=SR, hop_length=HOP)
        t = float(np.atleast_1d(t)[0])
        return t if t > 0 else None
    except Exception:                                          # noqa: BLE001
        return None


def extract(audio_path, lyrics_text, name="audio", lang="auto", bpm=None, separate=False):
    """-> pattern dict (source "audio")."""
    from lyricsmith.pattern_sources import norm_bpm
    from lyricsmith.features import lang_of
    notes = []
    if separate:
        from lyricsmith.template_engine import analyze as an
        voc, _, how = an.split_vocals(audio_path, True)
        from scipy import signal
        g = np.gcd(an.SR, SR)
        y = signal.resample_poly(voc, SR // g, an.SR // g).astype(np.float32)
        notes.append(how)
    else:
        y = load_mono(audio_path)
    syl = lyric_syllables(lyrics_text)
    if not syl:
        raise ValueError("no lyrics")
    if lang in (None, "auto"):
        lang = lang_of(lyrics_text)
    A = analyse(y)
    sp = split_lines(A["active"], len(syl))
    if sp is None:
        raise ValueError("no singing found in the audio (all frames quiet / unvoiced)")
    spans, clar = sp
    given = bpm is not None
    est = None if bpm else estimate_bpm(y)
    bpm = float(bpm or norm_bpm(est or 90.0))
    t_s = HOP / SR
    rows = []
    for li, ((a, b), words) in enumerate(zip(spans, syl)):
        k = len(words)
        on, real, margin = pick_onsets(A["nov"], a, b, k)
        ends = on[1:] + [b]
        rows.append((li, a, b, on, ends, real, margin, words))
    all_d = [(e - s) * t_s for r in rows for s, e in zip(r[3], r[4])]
    med = float(np.median(all_d)) if all_d else 0.3
    lines = []
    for li, a, b, on, ends, real, margin, words in rows:
        db_line = float(np.median(A["db"][a:b]))
        slots = []
        for j, (s, e) in enumerate(zip(on, ends)):
            v = A["voiced"][s:e] & A["active"][s:e]
            end_v = e
            tail = runs(~(A["active"][s:e]))
            if tail and tail[-1][1] == e - s and (tail[-1][1] - tail[-1][0]) * t_s >= PAUSE_S and j < len(on) - 1:
                end_v = s + tail[-1][0]
            mid = A["midi"][s:end_v]
            mid = mid[np.isfinite(mid)]
            dur_ms = max(1, int(round((end_v - s) * t_s * 1000)))
            vfrac = float(v.mean()) if len(v) else 0.0
            loud = float(np.mean(A["db"][s:end_v])) - db_line if end_v > s else 0.0
            slots.append(ps.new_slot(j, words[j][0], dur_ms, bpm, lang, word_start=words[j][1],
                                     is_hold=(end_v - s) * t_s > 1.5 * med and vfrac > 0.7 or None,
                                     stress=1 if loud > 3 else 0, loud_db=loud,
                                     pause_after_ms=int(round((e - end_v) * t_s * 1000)),
                                     note_midi=int(round(float(np.median(mid)))) if len(mid) else None,
                                     phrase_id=li, confidence=round(margin * (1.0 if j < real * len(on) else 0.5), 2)))
        conf = round(clar[li] * (0.5 + 0.5 * margin) * real, 2)
        flags = []
        if conf < ps.LOW_CONF:
            flags.append("low_confidence")
        if real < 1:
            flags.append("filled_onsets")
        if clar[li] < 0.5:
            flags.append("weak_line_break")
        start = int(round(a * t_s * 1000))
        nxt = int(round(spans[li + 1][0] * t_s * 1000)) if li + 1 < len(spans) else None
        ln = ps.new_line(li, slots, start, 0, conf, flags)
        ln["gap_after_ms"] = max(0, nxt - (start + ln["dur_ms"])) if nxt is not None else int(round(ps.ms_per_beat(bpm)))
        lines.append(ln)
    p = ps.new_pattern(name, bpm, lang, "audio", lines)
    p["notes"] = notes + (["bpm given"] if given else [f"bpm estimated {est:.1f} -> {bpm:g}"] if est
                          else ["bpm not estimated: 90 used"])
    return p
