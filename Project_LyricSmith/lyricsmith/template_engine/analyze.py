"""Template engine v0 - ANALYZE: reference song WAV -> abstract song skeleton (template.json).

Copies ONLY the skeleton: tempo, meter, bar grid, sections + repeat groups, syllable rhythm
(short / long / rest slots per bar), stress, energy, pitch contour SHAPE + range. It never
stores note values, absolute pitch, lyrics or audio. The reference stays private in refs/.

  .venv311\\Scripts\\python.exe -m lyricsmith.template_engine.analyze refs\\fa_fa_fa.wav ^
        -o templates\\fa_fa_fa.template.json
  flags: --bpm-hint 120 (beat tracker start tempo)  --no-demucs (analyse the full mix)
         --pitch crepe|pyin  --subdiv auto|2|3|4  --report PATH (default: <out>.report.txt)

Steps: 1 vocal split (Demucs htdemucs, stems cached in cache/stems/<sha>/)  2 beats + meter +
bars (librosa)  3 sections (bar self-similarity + vocal on/off -> repeat groups -> labels)
4 vocal onsets -> grid slots + stress  5 pitch (torchcrepe, fallback pyin) -> contour shape
6 energy per section, line ends (rhyme slots)  7 template.json + report.txt.
Needs .venv311 with librosa, torch, demucs, torchcrepe (see requirements.txt).
"""
import argparse, hashlib, json, os, sys, time
import numpy as np
import soundfile as sf
from scipy import signal
from scipy.ndimage import median_filter

from lyricsmith.template_engine.schema import SCHEMA_NAME, SCHEMA_VERSION, validate

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STEMS = os.path.join(ROOT, "cache", "stems")
SR = 22050                     # analysis rate
HOP = 512                      # analysis hop (23 ms)
NOTES = []                     # fallbacks / warnings for the report


def note(msg):
    NOTES.append(msg)
    print("  note:", msg)


def sha16(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def load(path, sr=SR):
    """-> mono float32 at sr."""
    y, s = sf.read(path, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if s != sr:
        g = np.gcd(int(s), int(sr))
        y = signal.resample_poly(y, sr // g, s // g).astype(np.float32)
    return y


# ---------- 1. vocal split ----------
def split_vocals(path, use_demucs=True):
    """-> (vocal mono @SR, accompaniment mono @SR, method). Demucs htdemucs on CPU (cached)."""
    key = sha16(path)
    folder = os.path.join(STEMS, key)
    voc_p, acc_p = os.path.join(folder, "vocals.wav"), os.path.join(folder, "no_vocals.wav")
    if use_demucs and os.path.exists(voc_p) and os.path.exists(acc_p):
        print(f"stems from cache: {folder}")
        return load(voc_p), load(acc_p), "demucs htdemucs (cached)"
    if use_demucs:
        try:
            import torch
            from demucs.pretrained import get_model
            from demucs.apply import apply_model
            model = get_model("htdemucs")
            model.eval()
            wav, s = sf.read(path, dtype="float32", always_2d=True)
            if s != model.samplerate:
                g = np.gcd(int(s), int(model.samplerate))
                wav = signal.resample_poly(wav, model.samplerate // g, s // g, axis=0).astype(np.float32)
            if wav.shape[1] == 1:
                wav = np.repeat(wav, 2, axis=1)
            x = torch.from_numpy(wav[:, :2].T.copy())
            ref = x.mean(0)
            mu, sd = ref.mean(), ref.std() + 1e-8
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"demucs htdemucs on {dev} ({wav.shape[0] / model.samplerate:.0f} s of audio), wait...")
            t0 = time.time()
            with torch.no_grad():
                out = apply_model(model, ((x - mu) / sd)[None], device=dev, split=True,
                                  overlap=0.25, progress=False)[0]
            out = (out * sd + mu).numpy()
            vi = model.sources.index("vocals")
            voc = out[vi].T
            acc = (out.sum(axis=0) - out[vi]).T
            os.makedirs(folder, exist_ok=True)
            sf.write(voc_p, voc, model.samplerate, subtype="PCM_16")
            sf.write(acc_p, acc, model.samplerate, subtype="PCM_16")
            print(f"demucs done in {time.time() - t0:.0f} s -> {folder}")
            return load(voc_p), load(acc_p), "demucs htdemucs"
        except Exception as e:                                   # noqa: BLE001
            note(f"demucs failed ({type(e).__name__}: {e}); using the full mix as 'vocal'")
    else:
        note("--no-demucs: the full mix is analysed as the vocal (onsets/pitch less reliable)")
    mix = load(path)
    return mix, mix, "none (full mix)"


# ---------- 2. beats, meter, bars ----------
def beats_and_bars(mix, bpm_hint=None):
    """-> dict(tempo, beats (s), beats_per_bar, phase, downbeats (s), meter_scores)."""
    import librosa
    oenv = librosa.onset.onset_strength(y=mix, sr=SR, hop_length=HOP)
    kw = dict(start_bpm=bpm_hint) if bpm_hint else {}
    tempo, bf = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, hop_length=HOP, **kw)
    tempo = float(np.atleast_1d(tempo)[0])
    beats = librosa.frames_to_time(bf, sr=SR, hop_length=HOP)
    if len(beats) < 16:
        sys.exit("too few beats found: is this a song with a steady beat?")
    ibi = float(np.median(np.diff(beats)))
    tempo = 60.0 / ibi                                           # median beat spacing = tempo
    # accents per beat: low-band onset (kick/bass) + chord change (chroma difference)
    S = np.abs(librosa.stft(mix, n_fft=2048, hop_length=HOP))
    freqs = librosa.fft_frequencies(sr=SR, n_fft=2048)
    low = np.log1p(S[freqs < 180].sum(axis=0))
    low_on = np.maximum(0, np.diff(low, prepend=low[0]))
    chroma = librosa.feature.chroma_stft(S=S ** 2, sr=SR, hop_length=HOP)
    bfr = librosa.time_to_frames(beats, sr=SR, hop_length=HOP)
    w = 2
    acc_low = np.array([low_on[max(0, f - w):f + w + 1].max() for f in bfr])
    cs = librosa.util.sync(chroma, np.r_[bfr, chroma.shape[1]], aggregate=np.median)
    cs = cs / (np.linalg.norm(cs, axis=0, keepdims=True) + 1e-9)
    ch_change = np.r_[0.0, 1.0 - (cs[:, 1:] * cs[:, :-1]).sum(axis=0)][:len(beats)]
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    accent = z(acc_low) + z(ch_change[:len(acc_low)])
    scores = {}
    for m in (3, 4):
        for p in range(m):
            on = accent[p::m]
            off = np.delete(accent, np.arange(p, len(accent), m))
            scores[(m, p)] = float(on.mean() - off.mean())
    best4 = max((scores[(4, p)], p) for p in range(4))
    best3 = max((scores[(3, p)], p) for p in range(3))
    m, (sc, phase) = (3, best3) if best3[0] > best4[0] * 1.15 else (4, best4)
    downbeats = beats[phase::m]
    return dict(tempo=tempo, beats=beats, beats_per_bar=m, phase=phase, downbeats=downbeats,
                meter_scores={f"{k[0]}/{k[1]}": round(v, 3) for k, v in scores.items()},
                oenv=oenv)


def pick_subdiv(onset_times, beats, forced=None):
    """Grid cells per beat: 2 (8ths), 3 (triplets / 6/8 feel) or 4 (16ths), by quantize error."""
    if forced:
        return int(forced), {}
    ph = []
    for t in onset_times:
        i = np.searchsorted(beats, t) - 1
        if 0 <= i < len(beats) - 1:
            ph.append((t - beats[i]) / (beats[i + 1] - beats[i]))
    ph = np.array(ph)
    if len(ph) < 20:
        return 2, {}
    err = {}
    for d in (2, 3, 4):
        e = np.abs(ph * d - np.round(ph * d)) / d                # error in beats
        err[d] = float(np.mean(e)) / (1.0 / (4 * d))           # 1.0 = no better than chance
    best = min(err, key=err.get)
    if err[2] <= err[best] * 1.1:                            # prefer the plain 8th grid when close
        best = 2
    return best, {str(k): round(v, 3) for k, v in err.items()}


# ---------- 3. sections ----------
def bar_features(mix, voc, bars):
    """-> (feature matrix bars x dims, vocal rms dB per bar, mix rms dB per bar)."""
    import librosa
    chroma = librosa.feature.chroma_cqt(y=mix, sr=SR, hop_length=HOP)
    mfcc = librosa.feature.mfcc(y=mix, sr=SR, hop_length=HOP, n_mfcc=13)[1:]
    rms_m = librosa.feature.rms(y=mix, hop_length=HOP)[0]
    rms_v = librosa.feature.rms(y=voc, hop_length=HOP)[0]
    fr = librosa.time_to_frames(bars, sr=SR, hop_length=HOP)
    fr = np.clip(fr, 0, chroma.shape[1] - 1)
    C = librosa.util.sync(chroma, fr, aggregate=np.mean)[:, :len(bars) - 1]
    M = librosa.util.sync(mfcc, fr, aggregate=np.mean)[:, :len(bars) - 1]
    C = C / (np.linalg.norm(C, axis=0, keepdims=True) + 1e-9)
    M = (M - M.mean(axis=1, keepdims=True)) / (M.std(axis=1, keepdims=True) + 1e-9)
    M = M / (np.linalg.norm(M, axis=0, keepdims=True) + 1e-9)
    F = np.vstack([C, 0.7 * M]).T                                # bars x dims
    db = lambda r: 20 * np.log10(r + 1e-9)
    vdb = np.array([db(np.sqrt(np.mean(rms_v[fr[i]:fr[i + 1] + 1] ** 2))) for i in range(len(bars) - 1)])
    mdb = np.array([db(np.sqrt(np.mean(rms_m[fr[i]:fr[i + 1] + 1] ** 2))) for i in range(len(bars) - 1)])
    return F, vdb, mdb


def ssm(F):
    Fn = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
    return np.clip(Fn @ Fn.T, -1, 1)


def novelty(S, k=4):
    n = len(S)
    kern = np.kron(np.array([[1, -1], [-1, 1]]), np.ones((k, k)))
    g = signal.windows.gaussian(2 * k, k * 0.6)
    kern = kern * np.outer(g, g)
    P = np.pad(S, k, mode="edge")
    return np.array([(P[i:i + 2 * k, i:i + 2 * k] * kern).sum() for i in range(n)])


def segment(S, voiced, min_bars=4, max_bars=16):
    """Boundaries (bar indices) from novelty peaks + vocal on/off changes."""
    n = len(S)
    nov = novelty(S, 4)
    nov = (nov - nov.mean()) / (nov.std() + 1e-9)
    cand = []
    for i in range(2, n - 1):
        if nov[i] >= nov[i - 1] and nov[i] >= nov[i + 1] and nov[i] > 0.5:
            cand.append((nov[i], i))
    # vocal on/off: a run of >= 2 voiced bars after >= 2 unvoiced bars (and back)
    v = voiced.astype(int)
    for i in range(2, n - 1):
        if v[i] != v[i - 1] and v[i:i + 2].sum() in (0, 2) and v[i - 2:i].sum() in (0, 2):
            cand.append((3.0, i))
    bounds = [0]
    for sc, i in sorted(cand, reverse=True):
        if all(abs(i - b) >= min_bars for b in bounds) and n - i >= min_bars:
            bounds.append(i)
    bounds = sorted(bounds) + [n]
    changed = True
    while changed:                                           # split segments longer than max_bars
        changed = False
        for a, b in zip(bounds[:-1], bounds[1:]):
            if b - a > max_bars:
                inner = range(a + min_bars, b - min_bars + 1)
                cut = max(inner, key=lambda i: (nov[i] + (0.5 if (i - a) % 4 == 0 else 0), -i))
                bounds = sorted(bounds + [cut]); changed = True
                break
    return bounds


def seg_similarity(S, a, b, shift=2):
    """Mean diagonal similarity of segment a vs b, best of start shifts -shift..shift bars, 0..1."""
    L = min(a[1] - a[0], b[1] - b[0])
    if L <= 0:
        return 0.0
    best = -1.0
    for sh in range(-shift, shift + 1):
        vals = [S[a[0] + k, b[0] + k + sh] for k in range(L) if 0 <= b[0] + k + sh < len(S)]
        if len(vals) >= max(2, L // 2):
            best = max(best, float(np.mean(vals)))
    return (best + 1) / 2


def sim_matrix(S, segs):
    """-> (raw similarity n x n (0..1), allowed n x n bool: length ratio inside 0.6..1.67)."""
    n = len(segs)
    raw = np.zeros((n, n))
    ok = np.zeros((n, n), dtype=bool)
    for i in range(n):
        for j in range(n):
            la, lb = segs[i][1] - segs[i][0], segs[j][1] - segs[j][0]
            raw[i, j] = max(seg_similarity(S, segs[i], segs[j]),     # symmetric: best alignment
                            seg_similarity(S, segs[j], segs[i]))     # whichever side is shifted
            ok[i, j] = 0.6 <= la / lb <= 1.67
    return raw, ok


def group_segments(S, segs, thr):
    """Average-linkage clustering: merge the two most similar groups while their mean
    pairwise similarity >= thr (no chaining A~B~C when A and C differ). Pairs with very
    different lengths count as 0."""
    n = len(segs)
    raw, ok = sim_matrix(S, segs)
    sim = np.where(ok, raw, 0.0)
    cl = [[i] for i in range(n)]
    while True:
        best = None
        for x in range(len(cl)):
            for y in range(x + 1, len(cl)):
                v = float(np.mean([sim[i, j] for i in cl[x] for j in cl[y]]))
                if v >= thr and (best is None or v > best[0]):
                    best = (v, x, y)
        if best is None:
            break
        _, x, y = best
        cl[x] = sorted(cl[x] + cl[y]); del cl[y]
    cl.sort(key=lambda c: c[0])
    gid = [0] * n
    for g, c in enumerate(cl):
        for i in c:
            gid[i] = g
    return gid


def label_segments(segs, gid, vocal_frac):
    """intro / outro / interlude for instrumental parts; pallavi / charanam / bridge for sung."""
    n = len(segs)
    voc = [f >= 0.4 for f in vocal_frac]
    labels = [None] * n
    for i in range(n):
        if not voc[i]:
            labels[i] = "intro" if not any(voc[:i]) else "outro" if not any(voc[i + 1:]) else "interlude"
    vg = [gid[i] for i in range(n) if voc[i]]
    if not vg:
        return labels
    count = {g: vg.count(g) for g in vg}
    first = vg[0]
    pall = first if count[first] >= 2 else max(count, key=lambda g: (count[g], -vg.index(g)))
    for i in range(n):
        if labels[i]:
            continue
        g = gid[i]
        if i == n - 1 and count[g] == 1 and segs[i][1] - segs[i][0] <= 4:
            labels[i] = "outro"
        elif i == 0 and count[g] == 1 and segs[i][1] - segs[i][0] <= 8:
            labels[i] = "intro"                              # short sung head (hum / hook call)
        elif g == pall:
            labels[i] = "pallavi"
        elif count[g] >= 2 or segs[i][1] - segs[i][0] > 8:
            labels[i] = "charanam"
        else:
            labels[i] = "bridge"
    return labels


# ---------- 4. vocal onsets -> slots ----------
def vocal_events(voc, gate_db):
    """-> (onset times, onset strengths, gate times (frame centres), gate bool, rms dB)."""
    import librosa
    rms = librosa.feature.rms(y=voc, hop_length=HOP)[0]
    rdb = 20 * np.log10(rms + 1e-9)
    gate = median_filter((rdb > gate_db).astype(int), size=5).astype(bool)
    oenv = librosa.onset.onset_strength(y=voc, sr=SR, hop_length=HOP, lag=2, max_size=3)
    on = librosa.onset.onset_detect(onset_envelope=oenv, sr=SR, hop_length=HOP, backtrack=False,
                                    delta=0.06, wait=3, units="frames")
    on = np.array([f for f in on if gate[min(f + 2, len(gate) - 1)]], dtype=int)
    t = librosa.frames_to_time(on, sr=SR, hop_length=HOP)
    tt = librosa.frames_to_time(np.arange(len(rms)), sr=SR, hop_length=HOP)
    return t, oenv[on], tt, gate, rdb


def cell_grid(beats, subdiv, end_s):
    """Cell start times: each beat split in `subdiv`, extended past the last beat."""
    ibi = float(np.median(np.diff(beats)))
    b = list(beats)
    while b[-1] < end_s + ibi:
        b.append(b[-1] + ibi)
    b = np.array(b)
    cells = [b[i] + (b[i + 1] - b[i]) * k / subdiv for i in range(len(b) - 1) for k in range(subdiv)]
    return np.array(cells)


def notes_on_grid(on_t, on_s, tt, gate, cells):
    """Quantize onsets to cells -> notes [(cell, len_cells, strength)]; one note per cell;
    a note lasts until the next onset or until the vocal gate closes."""
    cw = float(np.median(np.diff(cells)))
    idx = {}
    for t, s in zip(on_t, on_s):
        c = int(np.argmin(np.abs(cells - t)))
        if abs(cells[c] - t) <= cw * 0.5 and (c not in idx or s > idx[c]):
            idx[c] = float(s)
    starts = sorted(idx)
    out = []
    for k, c in enumerate(starts):
        nxt = starts[k + 1] if k + 1 < len(starts) else c + 64
        # gate closes: first unvoiced run >= 60 ms after the onset
        i0 = np.searchsorted(tt, cells[c])
        end_t = cells[min(nxt, len(cells) - 1)]
        run = 0
        for i in range(i0 + 2, len(gate)):
            if tt[i] >= end_t:
                break
            run = run + 1 if not gate[i] else 0
            if run >= 3:
                end_t = tt[i - 2]
                break
        L = int(round((end_t - cells[c]) / cw))
        out.append((c, max(1, min(L, nxt - c)), idx[c]))
    return out


def split_lines(items, cpb, sub, max_slots=16, min_slots=4):
    """Notes [(bar, slot, cell, len, gap_after)] -> lines (lists of items).
    A line ends at a rest >= max(2 cells, 1 beat). A line longer than 2 bars or max_slots is
    cut at its last 'soft end' (a long note or a small gap) after min_slots notes."""
    lines, cur = [], []
    for it in items:
        cur.append(it)
        span = cur[-1][2] + cur[-1][3] - cur[0][2]
        if it[4] >= max(2, sub):
            lines.append(cur); cur = []
        elif span >= 2 * cpb or len(cur) >= max_slots:
            soft = [i for i in range(min_slots - 1, len(cur) - 1)
                    if cur[i][1]["type"] == "long" or cur[i][4] >= 1]
            cut = soft[-1] if soft else len(cur) - 1
            lines.append(cur[:cut + 1]); cur = cur[cut + 1:]
    if cur:
        if lines and len(cur) < min_slots // 2 and lines[-1][-1][4] < max(2, sub):
            lines[-1] += cur                                       # tiny tail joins the line before
        else:
            lines.append(cur)
    return lines


def canonical_pattern(members, cpb, sub, max_slots=16, min_slots=3):
    """ONE slot pattern for a repeat group (pure function, no audio).
    members: [dict(bars, notes=[dict(bar, pos, len, stress)] in time order, ends=set of note
    indices that end a line)], bars relative to each section start.
    Repeats are aligned by bar (bar k of every repeat); B = shortest repeat.
    Per bar: slot count = median count; positions = most voted cells (votes on the
    neighbour cells break ties, then the earlier cell); len = median (cut at the next slot); stress = majority of the repeats
    that have the slot. Line breaks: strict majority of repeats (a single repeat: its own breaks).
    Lines longer than max_slots are cut at their best-voted break; lines shorter than
    min_slots join the line before.
    -> dict(bars=B, notes=[dict(bar, pos, len, type, stress)], lines=[[note index, ...]])."""
    n_m = len(members)
    B = min(m["bars"] for m in members)
    notes, src = [], []                                      # src: [(member, note index)] per slot
    for k in range(B):
        per = [[(i, x) for i, x in enumerate(m["notes"]) if x["bar"] == k] for m in members]
        cnt = int(np.floor(np.median([len(q) for q in per]) + 0.5))
        if cnt == 0:
            continue
        votes = {}
        for mi, q in enumerate(per):
            for i, x in q:
                votes.setdefault(x["pos"], []).append((mi, i, x))
        own = lambda q: len(votes.get(q, []))
        near = lambda q: own(q - 1) + own(q + 1)             # neighbour votes only break ties
        for q in sorted(sorted(votes, key=lambda q: (-own(q), -near(q), q))[:cnt]):
            xs = votes[q]
            notes.append(dict(bar=k, pos=q, len=int(np.median([x["len"] for _, _, x in xs])),
                              stress=bool(2 * sum(x["stress"] for _, _, x in xs) >= len(xs))))
            src.append([(mi, i) for mi, i, _ in xs])
    if not notes:
        return dict(bars=B, notes=[], lines=[])
    at = lambda x: x["bar"] * cpb + x["pos"]
    for j, x in enumerate(notes):                            # no overlap with the next slot
        nxt = at(notes[j + 1]) if j + 1 < len(notes) else at(x) + x["len"]
        x["len"] = int(max(1, min(x["len"], nxt - at(x))))
        x["type"] = "long" if x["len"] >= sub else "short"
    # line-break votes: each repeat's line-end notes, mapped to the nearest canonical slot
    brk = [0] * len(notes)
    for mi, m in enumerate(members):
        hit = set()
        for i in m["ends"]:
            x = m["notes"][i]
            if x["bar"] >= B:
                continue
            j = min(range(len(notes)), key=lambda jj: abs(at(notes[jj]) - at(x)))
            if abs(at(notes[j]) - at(x)) <= 2:
                hit.add(j)
        for j in hit:
            brk[j] += 1
    ends = {j for j in range(len(notes)) if 2 * brk[j] > n_m} | {len(notes) - 1}
    lines, cur = [], []
    for j in range(len(notes)):
        cur.append(j)
        if j in ends:
            lines.append(cur); cur = []
    out = []
    while lines:                                             # cut over-long lines
        ln = lines.pop(0)
        if len(ln) <= max_slots:
            out.append(ln); continue
        mid = range(3, len(ln) - 3)
        c = max(mid, key=lambda k: (brk[ln[k]], notes[ln[k]]["type"] == "long", -abs(k - len(ln) // 2)))
        lines[0:0] = [ln[:c + 1], ln[c + 1:]]
    merged = []
    for ln in out:                                           # no 1-2 slot scraps
        if merged and len(ln) < min_slots and len(merged[-1]) + len(ln) <= max_slots:
            merged[-1] = merged[-1] + ln
        else:
            merged.append(ln)
    return dict(bars=B, notes=notes, lines=merged)


def bar_rests(slots, cpb, sub):
    """Add rest slots (>= one beat of silence) between the notes of one bar."""
    if not slots:
        return slots
    ends = [0] + [x["pos"] + x["len"] for x in slots]
    starts = [x["pos"] for x in slots] + [cpb]
    out = list(slots) + [dict(pos=e0, len=s1 - e0, type="rest", stress=False)
                         for e0, s1 in zip(ends, starts) if s1 - e0 >= sub]
    return sorted(out, key=lambda x: x["pos"])


# ---------- 5. pitch -> contour shape ----------
def pitch_track(voc, method="crepe"):
    """-> (times, f0 Hz with nan = unvoiced, confidence 0..1, method). Never stored in the template.
    confidence = crepe periodicity (pyin: voiced probability)."""
    if method == "crepe":
        try:
            import torch, torchcrepe
            y16 = signal.resample_poly(voc, 320, 441).astype(np.float32)      # 22050 -> 16000
            x = torch.from_numpy(y16)[None]
            f0, per = torchcrepe.predict(x, 16000, hop_length=160, fmin=70, fmax=1000,
                                         model="tiny", batch_size=1024, device="cpu",
                                         return_periodicity=True, decoder=torchcrepe.decode.viterbi)
            f0, per = f0[0].numpy(), per[0].numpy()
            per = median_filter(per, size=3)
            f0 = np.where(per > 0.45, f0, np.nan)
            return np.arange(len(f0)) * 0.01, f0, per, "torchcrepe (tiny, viterbi)"
        except Exception as e:                                   # noqa: BLE001
            note(f"torchcrepe failed ({type(e).__name__}: {e}); using librosa pyin")
    import librosa
    f0, vflag, vprob = librosa.pyin(voc, fmin=70, fmax=1000, sr=SR, frame_length=2048, hop_length=HOP)
    f0 = np.where(vflag, f0, np.nan)
    return (librosa.frames_to_time(np.arange(len(f0)), sr=SR, hop_length=HOP), f0,
            np.nan_to_num(vprob), "librosa pyin")


CONF_ON = 0.6                  # frame is "sung" when pitch confidence > this ...
LEVEL_DB = 30                  # ... and the vocal stem is within this many dB of its loud level
BAR_REL = 0.5                  # bar voiced when its sung share >= BAR_REL x the median bar share
BAR_DB = 12                    # ... and the bar's vocal stem level >= loud level - BAR_DB


def bar_voicing(voc, pt, conf, bars, vdb):
    """-> (voiced bool per bar, sung share per bar). Uses the vocal stem energy AND the pitch
    confidence, so Demucs bleed (energy without a confident pitch) is not counted as voice."""
    import librosa
    rms = librosa.feature.rms(y=voc, hop_length=HOP)[0]
    rdb = 20 * np.log10(rms + 1e-9)
    r_at = np.interp(pt, librosa.frames_to_time(np.arange(len(rms)), sr=SR, hop_length=HOP), rdb)
    sung = (conf > CONF_ON) & (r_at > np.percentile(rdb, 95) - LEVEL_DB)
    share = np.array([sung[(pt >= bars[k]) & (pt < bars[k + 1])].mean()
                      if ((pt >= bars[k]) & (pt < bars[k + 1])).any() else 0.0
                      for k in range(len(bars) - 1)])
    v = (share >= BAR_REL * np.median(share)) & (vdb >= np.percentile(vdb, 90) - BAR_DB)
    if len(v) >= 3:                                          # no single-bar flips
        v = np.r_[v[0], median_filter(v.astype(int), size=3)[1:-1].astype(bool), v[-1]]
    return v, share


# ---------- sections override (from the owner's ears) ----------
def parse_time(x):
    """12.5 or "1:09.0" -> seconds."""
    if isinstance(x, (int, float)):
        return float(x)
    mm, _, ss = str(x).strip().rpartition(":")
    return float(mm or 0) * 60 + float(ss)


def load_override(path, bars):
    """Override json -> [(start_bar, label, group or None)] sorted, first start = 0.
      {"sections": [{"start": "0:00", "label": "intro"},
                    {"start_bar": 5, "label": "pallavi", "group": 1}, ...]}
    start_bar wins over start (seconds or "m:ss", snapped to the nearest bar start)."""
    from lyricsmith.template_engine.schema import LABELS
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    items = data.get("sections") if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        sys.exit(f"{path}: needs a non-empty 'sections' list")
    nb = len(bars) - 1
    out = []
    for k, it in enumerate(items):
        lab = str(it.get("label", "")).lower()
        if lab not in LABELS:
            sys.exit(f"{path}: sections[{k}].label {lab!r} not in {LABELS}")
        if "start_bar" in it:
            b = int(it["start_bar"])
        elif "start" in it:
            b = int(np.argmin(np.abs(np.maximum(bars[:-1], 0) - parse_time(it["start"]))))
        else:
            sys.exit(f"{path}: sections[{k}] needs start_bar or start")
        if not 0 <= b < nb:
            sys.exit(f"{path}: sections[{k}] starts at bar {b}, song has bars 0..{nb - 1}")
        g = it.get("group")
        out.append((b, lab, int(g) if g is not None else None))
    out.sort()
    if len({b for b, _, _ in out}) != len(out):
        sys.exit(f"{path}: two sections start on the same bar")
    if out[0][0] != 0:
        note(f"override starts at bar {out[0][0]}: bars 0..{out[0][0] - 1} added as intro")
        out.insert(0, (0, "intro", None))
    return out


def contour(times, f0, t0, t1, n_notes, long_frac):
    """-> (shape, range_st). Semitones RELATIVE to the phrase median; no note values kept."""
    m = (times >= t0) & (times <= t1) & np.isfinite(f0)
    if m.sum() < 8:
        return "flat", 0.0
    st = 12 * np.log2(f0[m])
    st = median_filter(st - np.median(st), size=5)
    rng = float(np.percentile(st, 90) - np.percentile(st, 10))
    k = len(st) // 3
    a, b, c = np.median(st[:k]), np.median(st[k:2 * k]), np.median(st[2 * k:])
    if rng < 1.5:
        shape = "hold" if n_notes <= 2 or long_frac >= 0.5 else "flat"
    elif b - max(a, c) >= 1.0:
        shape = "arch"
    elif min(a, c) - b >= 1.0:
        shape = "dip"
    elif c - a >= 1.0:
        shape = "up"
    elif a - c >= 1.0:
        shape = "down"
    else:
        shape = "flat"
    return shape, float(min(12.0, round(rng * 2) / 2))


# ---------- 6+7. build the template ----------
def analyze(path, out_path, bpm_hint=None, use_demucs=True, pitch="crepe", subdiv="auto", report=None,
            override=None, repeat_threshold=None):
    NOTES.clear()
    T0 = time.time()
    name = os.path.splitext(os.path.basename(path))[0]
    mix = load(path)
    dur = len(mix) / SR
    voc, acc, split_method = split_vocals(path, use_demucs)
    print("beats + meter ...")
    bb = beats_and_bars(mix, bpm_hint)
    beats, m = bb["beats"], bb["beats_per_bar"]
    # bar grid: downbeats, extended backwards to t=0 (pickup bar) and forwards to the end
    db = list(bb["downbeats"])
    bar_len = float(np.median(np.diff(db)))
    while db[0] - bar_len > -bar_len * 0.5 and db[0] > 0.05:
        db.insert(0, db[0] - bar_len)
    while db[-1] < dur:
        db.append(db[-1] + bar_len)
    bars = np.array(db)                                          # bar k = [bars[k], bars[k+1])
    nb = len(bars) - 1
    print(f"tempo {bb['tempo']:.1f} bpm, {m} beats/bar, {nb} bars")
    # vocal activity
    vref = np.percentile(20 * np.log10(np.abs(voc) + 1e-9), 99)
    on_t, on_s, tt, gate, rdb = vocal_events(voc, gate_db=vref - 38)
    sub, sub_err = pick_subdiv(on_t, beats, None if subdiv == "auto" else subdiv)
    ts = "12/8" if (m == 4 and sub == 3) else "6/8" if m == 3 else "4/4"
    print(f"grid: {sub} cells per beat, time signature guess {ts}")
    print("pitch + voicing ...")
    pt, f0, conf, pitch_method = pitch_track(voc, pitch)
    print("sections ...")
    F, vdb, mdb = bar_features(mix, voc, bars)
    voiced, share = bar_voicing(voc, pt, conf, bars, vdb)
    S = ssm(F)
    ov = load_override(override, bars) if override else None
    if ov:
        bounds = [b for b, _, _ in ov] + [nb]
    else:
        bounds = segment(S, voiced)
    segs = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    sim_raw, sim_ok = sim_matrix(S, segs)
    sims = [sim_raw[i, j] for i in range(len(segs)) for j in range(i + 1, len(segs))]
    thr = repeat_threshold or (max(0.85, float(np.percentile(sims, 85))) if sims else 1.0)
    gid = group_segments(S, segs, thr)
    vfrac = [float(voiced[a:b].mean()) for a, b in segs]
    if ov:
        labels = [lab for _, lab, _ in ov]
        raw = [1000 + g if g is not None else gid[i] for i, (_, _, g) in enumerate(ov)]
        order = {}
        gid = [order.setdefault(r, len(order)) for r in raw]       # renumber by first appearance
        note(f"sections from override {os.path.basename(override)} ({len(ov)} sections; "
             f"groups {'given' if all(g is not None for _, _, g in ov) else 'auto where missing'})")
    else:
        labels = label_segments(segs, gid, vfrac)
    # notes on the grid
    cells = cell_grid(beats, sub, dur)
    cpb = m * sub                                                # cells per bar
    notes = notes_on_grid(on_t, on_s, tt, gate, cells)
    cw = float(np.median(np.diff(cells)))
    bar_of_cell = lambda c: int(np.searchsorted(bars, cells[c] + cw * 0.25, side="right") - 1)

    def pos_in_bar(c, b):
        return int(round((cells[c] - bars[b]) / (bar_len / cpb)))

    vb = mdb[voiced] if voiced.sum() >= 4 else mdb             # energy scale from voiced bars only
    e_lo, e_hi = float(np.percentile(vb, 5)), float(np.percentile(vb, 95))
    sections, members = [], {}
    for si, ((a, b), lab) in enumerate(zip(segs, labels)):
        sn = [(c, L, s) for c, L, s in notes if a <= bar_of_cell(c) < b and voiced[bar_of_cell(c)]]
        sung = lab not in ("intro", "outro", "interlude")
        strengths = np.array([s for _, _, s in sn]) if sn else np.array([0.0])
        st_thr = float(np.percentile(strengths, 65))
        slots_per_bar = [[] for _ in range(b - a)]
        items = []
        for k, (c, L, s) in enumerate(sn):
            bi = bar_of_cell(c)
            pos = max(0, min(cpb - 1, pos_in_bar(c, bi)))
            typ = "long" if L >= sub else "short"
            stress = bool(s >= st_thr or (pos == 0 and s >= np.median(strengths)))
            slot = dict(pos=pos, len=int(min(L, 4 * cpb)), type=typ, stress=stress)
            slots_per_bar[bi - a].append(slot)
            gap = (sn[k + 1][0] - (c + L)) if k + 1 < len(sn) else 99
            items.append((bi - a, slot, c, L, gap))
        groups_ = split_lines(items, cpb, sub)
        lines = [([x[:4] for x in grp], grp[-1][4]) for grp in groups_]
        if sung and items:
            ends, k_ = set(), -1
            for grp in groups_:
                k_ += len(grp); ends.add(k_)
            members.setdefault(int(gid[si]), []).append(dict(
                sid=si, start_bar=a, bars=b - a, ends=ends,
                notes=[dict(bar=x[0], pos=x[1]["pos"], len=x[1]["len"], stress=x[1]["stress"])
                       for x in items]))
        # rests inside sung bars: gaps >= one beat between notes of the same bar
        for bi, sl in enumerate(slots_per_bar):
            if sung and not voiced[a + bi]:
                sl.append(dict(pos=0, len=cpb, type="rest", stress=False))   # no voice: whole bar rest
                continue
            if not sung or not sl:
                continue
            sl[:] = bar_rests(sl, cpb, sub)
        L_out = []
        for cur_, gap in lines:
            if not sung:
                break
            n_notes = len(cur_)
            long_frac = sum(x[1]["type"] == "long" for x in cur_) / n_notes
            c0, cl, Ll = cur_[0][2], cur_[-1][2], cur_[-1][3]
            t0, t1 = cells[c0], cells[min(cl + Ll, len(cells) - 1)]
            shape, rng = contour(pt, f0, t0, t1, n_notes, long_frac)
            L_out.append(dict(
                start=dict(bar=cur_[0][0], pos=cur_[0][1]["pos"]),
                end=dict(bar=cur_[-1][0], pos=cur_[-1][1]["pos"] + cur_[-1][1]["len"]),
                slots=[dict(bar=x[0], pos=x[1]["pos"], len=x[1]["len"], type=x[1]["type"],
                            stress=x[1]["stress"]) for x in cur_],
                contour=shape, range_st=rng,
                rhyme=bool(gap >= 1 or cur_[-1][1]["type"] == "long")))
        nsyl = len(sn) if sung else 0
        sec_s = bars[b] - bars[a]
        vmask = voiced[a:b]
        rms_db = float(np.mean(mdb[a:b][vmask])) if vmask.any() else float(np.mean(mdb[a:b]))
        energy = float(np.clip((rms_db - e_lo) / (e_hi - e_lo + 1e-9), 0, 1))
        if sung:
            energy = max(0.1, energy)                        # a sung section is never "silent"
        sections.append(dict(
            id=si, label=lab, group=int(gid[si]), start_bar=int(a), bars=int(b - a),
            start_s=round(max(0.0, float(bars[a])), 2), dur_s=round(float(bars[b] - max(0.0, bars[a])), 2),
            energy=round(energy, 2), rms_db=round(rms_db, 1),
            vocal=sung, vocal_frac=round(vfrac[si], 2),
            syl_per_bar=round(nsyl / max(1, b - a), 2),
            density=round(nsyl / max(1e-6, sec_s), 2),
            rhythm=[dict(bar=i, voiced=bool(voiced[a + i]), slots=sl if sung else [])
                    for i, sl in enumerate(slots_per_bar)],
            lines=L_out,
            rhyme_slots=[dict(bar=l["end"]["bar"], pos=l["end"]["pos"]) for l in L_out if l["rhyme"]]))
    # ONE canonical slot pattern per repeat group: every repeat sings the same rhythm
    from collections import Counter
    groups = []
    for g in sorted(members):
        mem = members[g]
        cp = canonical_pattern(mem, cpb, sub)
        if not cp["notes"]:
            continue
        rhythm = [dict(bar=k, slots=bar_rests([dict(pos=x["pos"], len=x["len"], type=x["type"],
                                                     stress=x["stress"]) for x in cp["notes"] if x["bar"] == k],
                                              cpb, sub)) for k in range(cp["bars"])]
        glines = []
        for li, idx in enumerate(cp["lines"]):
            xs = [cp["notes"][j] for j in idx]
            shapes, rngs = [], []
            long_frac = sum(x["type"] == "long" for x in xs) / len(xs)
            for m_ in mem:                                   # contour of this line in every repeat
                t0 = bars[m_["start_bar"] + xs[0]["bar"]] + xs[0]["pos"] * bar_len / cpb
                t1 = bars[m_["start_bar"] + xs[-1]["bar"]] + (xs[-1]["pos"] + xs[-1]["len"]) * bar_len / cpb
                sh, rg = contour(pt, f0, t0, t1, len(xs), long_frac)
                shapes.append(sh); rngs.append(rg)
            shape = Counter(shapes).most_common(1)[0][0]
            nxt = idx[-1] + 1
            gap = ((cp["notes"][nxt]["bar"] * cpb + cp["notes"][nxt]["pos"]) -
                   (xs[-1]["bar"] * cpb + xs[-1]["pos"] + xs[-1]["len"])) if nxt < len(cp["notes"]) else 99
            glines.append(dict(
                start=dict(bar=xs[0]["bar"], pos=xs[0]["pos"]),
                end=dict(bar=xs[-1]["bar"], pos=xs[-1]["pos"] + xs[-1]["len"]),
                slots=[dict(bar=x["bar"], pos=x["pos"], len=x["len"], type=x["type"], stress=x["stress"])
                       for x in xs],
                contour=shape, range_st=float(np.median(rngs)),
                rhyme=bool(gap >= 1 or xs[-1]["type"] == "long")))
        groups.append(dict(group=g, sections=[m_["sid"] for m_ in mem], bars=cp["bars"],
                           rhythm=rhythm, lines=glines))
        for m_ in mem:
            sections[m_["sid"]]["uses_group"] = g
    tpl = dict(
        schema=SCHEMA_NAME, version=SCHEMA_VERSION,
        source=dict(name=name, sha1_16=sha16(path), duration_s=round(dur, 2),
                    comment="abstract skeleton only: no notes, no lyrics, no audio"),
        tempo_bpm=round(bb["tempo"], 1), beats_per_bar=m, time_signature=ts,
        grid=dict(subdiv=sub, cells_per_bar=cpb), bars_total=nb,
        sections=sections, groups=groups,
        analysis=dict(vocal_split=split_method, beats="librosa beat_track", pitch=pitch_method,
                      downbeat_phase=bb["phase"], meter_scores=bb["meter_scores"],
                      subdiv_error=sub_err, repeat_threshold=round(thr, 3),
                      similarity=[[round(float(v), 3) for v in row] for row in sim_raw],
                      similarity_len_ok=[[bool(v) for v in row] for row in sim_ok],
                      energy_scale_db=[round(e_lo, 1), round(e_hi, 1)],
                      voiced_bars="".join("v" if x else "." for x in voiced),
                      sections_from="override: " + os.path.basename(override) if override else "auto",
                      warnings=list(NOTES)))
    errs = validate(tpl)
    if errs:
        sys.exit("template failed its own schema check:\n  " + "\n  ".join(errs))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(tpl, f, indent=1)
    rep = report or (out_path[:-len(".template.json")] if out_path.endswith(".template.json")
                     else os.path.splitext(out_path)[0]) + ".report.txt"
    text = make_report(tpl, time.time() - T0)
    with open(rep, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    print("wrote", os.path.abspath(out_path), os.path.abspath(rep), sep="\n  ")
    return tpl


def mmss(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def make_report(t, secs=0.0):
    sung = [s for s in t["sections"] if s["vocal"]]
    tot_syl = sum(s["syl_per_bar"] * s["bars"] for s in sung)
    tot_bars = sum(s["bars"] for s in sung)
    a = t["analysis"]
    rows = [f"TEMPLATE REPORT  {t['source']['name']}  (schema {t['schema']} v{t['version']})",
            f"duration {mmss(t['source']['duration_s'])} | tempo {t['tempo_bpm']} bpm | "
            f"{t['beats_per_bar']} beats/bar | time signature guess {t['time_signature']} | "
            f"grid {t['grid']['subdiv']} cells/beat | {t['bars_total']} bars",
            f"tools: vocal {a['vocal_split']} | beats {a['beats']} | pitch {a['pitch']}",
            f"avg syllables per bar (sung sections): {tot_syl / max(1, tot_bars):.2f}", "",
            "SECTION MAP",
            f"  {'#':>2} {'label':<10} {'grp':>3} {'start':>7} {'end':>7} {'bar':>4} {'bars':>4} "
            f"{'energy':>6} {'rms dB':>6} {'syl/bar':>7} {'syl/s':>5}  pattern"]
    for s in t["sections"]:
        pat = f"uses group {s['uses_group']} canonical" if s.get("uses_group") is not None else "-"
        rows.append(f"  {s['id']:>2} {s['label']:<10} {s['group']:>3} {mmss(s['start_s']):>7} "
                    f"{mmss(s['start_s'] + s['dur_s']):>7} {s['start_bar']:>4} {s['bars']:>4} "
                    f"{s['energy']:>6.2f} {s.get('rms_db', 0):>6.1f} {s['syl_per_bar']:>7.2f} "
                    f"{s['density']:>5.2f}  {pat}")
    if a.get("energy_scale_db"):
        rows.append(f"  energy: mean mix dB over voiced bars, scaled {a['energy_scale_db'][0]} dB (5th pct) "
                    f"-> 0 .. {a['energy_scale_db'][1]} dB (95th pct) -> 1; sung sections >= 0.1")
    rows += ["", "GROUP PATTERNS (canonical, used by fit for every repeat; slots per line: "
                 "S = short, L = long, * = stress)"]
    for g in t.get("groups", []):
        rows.append(f"  group {g['group']}: sections {','.join(map(str, g['sections']))} | {g['bars']} bars | "
                    f"{len(g['lines'])} lines | slots per line "
                    + "/".join(str(len(l["slots"])) for l in g["lines"]))
        for k, l in enumerate(g["lines"]):
            pat = "".join(("L" if x["type"] == "long" else "S") + ("*" if x["stress"] else "")
                          for x in l["slots"])
            rows.append(f"    line {k + 1:>2}: {len(l['slots']):>2} slots bars {l['start']['bar']}-"
                        f"{l['end']['bar']}  {l['contour']}({l['range_st']:g})  {pat}")
    if a.get("similarity"):
        n = len(a["similarity"])
        rows += ["", f"SECTION SIMILARITY (0..1, mean bar similarity at the best +-2 bar shift; "
                     f"x = lengths too different to group; groups merge when the MEAN over all "
                     f"members >= {a['repeat_threshold']}"
                     + ("; override groups win over this" if a.get("sections_from", "").startswith("override")
                        else "") + ")",
                 "      " + "".join(f"{j:>6}" for j in range(n))]
        for i in range(n):
            cells_ = []
            for j in range(n):
                if i == j:
                    cells_.append("    - ")
                else:
                    mark = " " if a["similarity_len_ok"][i][j] else "x"
                    cells_.append(f"{a['similarity'][i][j]:.2f}{mark}".rjust(6))
            rows.append(f"  {i:>3} " + "".join(cells_))
    rows += ["", "MEASURED LINE SLOTS per section (before the canonical pattern; info only)"]
    for s in sung:
        for k, l in enumerate(s["lines"]):
            pat = "".join(("L" if x["type"] == "long" else "S") + ("*" if x["stress"] else "")
                          for x in l["slots"])
            rows.append(f"  sec {s['id']:>2} {s['label']:<9} line {k + 1:>2}: {len(l['slots']):>2} slots "
                        f"bars {l['start']['bar']}-{l['end']['bar']}  {pat}")
    rows += ["", "meter scores (beats/bar/phase -> accent contrast): " + json.dumps(a["meter_scores"]),
             "grid error per cells/beat (1.0 = chance): " + json.dumps(a["subdiv_error"]),
             f"repeat-group similarity threshold: {a['repeat_threshold']}",
             f"sections: {a.get('sections_from', 'auto')}",
             "voiced bars (v = voice, . = rest; stem energy + pitch confidence):",
             *["  " + f"{k:>3} " + a.get("voiced_bars", "")[k:k + 40]
               for k in range(0, len(a.get("voiced_bars", "")), 40)],
             "line rule: a line ends at a gap >= 2 cells, or >= 1 cell after 2 bars, or after 4 bars"]
    if a["warnings"]:
        rows += ["", "NOTES / FALLBACKS"] + [f"  - {x}" for x in a["warnings"]]
    rows += ["", "UNSURE (heuristics, check by ear): section labels, downbeat phase, 4/4 vs 12/8 vs 6/8,",
             "  syllable onsets in legato / melisma passages (one long vowel = one slot).",
             f"analysis time {secs:.0f} s"]
    return "\n".join(rows) + "\n"


def main():
    ap = argparse.ArgumentParser(description="reference WAV -> abstract song template (no notes, no lyrics)")
    ap.add_argument("wav")
    ap.add_argument("-o", "--out", required=True, help="templates\\NAME.template.json")
    ap.add_argument("--report", help="report path (default: next to --out, .report.txt)")
    ap.add_argument("--bpm-hint", type=float, help="start tempo for the beat tracker")
    ap.add_argument("--no-demucs", action="store_true", help="skip vocal split (analyse the mix)")
    ap.add_argument("--pitch", default="crepe", choices=["crepe", "pyin"])
    ap.add_argument("--subdiv", default="auto", choices=["auto", "2", "3", "4"])
    ap.add_argument("--repeat-threshold", type=float,
                    help="similarity (0..1) a group needs to merge; default auto = max(0.85, 85th pct of pairs)")
    ap.add_argument("--sections-override", help="json with section labels + start bars/times by ear "
                                                "(see docs/template_schema.md)")
    a = ap.parse_args()
    if a.sections_override and not os.path.isfile(a.sections_override):
        sys.exit(f"sections override not found: {a.sections_override}")
    if not os.path.isfile(a.wav):
        sys.exit(f"reference not found: {a.wav}")
    analyze(a.wav, a.out, a.bpm_hint, not a.no_demucs, a.pitch, a.subdiv, a.report, a.sections_override,
            a.repeat_threshold)


if __name__ == "__main__":
    main()
