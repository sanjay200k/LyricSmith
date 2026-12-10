"""Per-word clarity metrics that do not need speech recognition (numpy + scipy only).

Used by tools/diag_stages.py (which stage loses a word?) and by clarity.focus_mix (auto-repair:
did the consonant burst survive SVC?). Every metric compares a word in some stage with the SAME
word in a reference (raw TTS = S0, or the WORLD vocal):

  dtw          MFCC-DTW distance: 13 MFCC + deltas from a PITCH-NORMALISED spectrum (cepstral
               liftering removes the harmonics, so a pitch change is not counted), CMVN per word,
               mean frame distance along the best DTW path. 0 = same sound; bigger = more changed.
  onset_ratio  high-band (2-8 kHz) energy share in the first 80 ms after the word onset,
               stage / reference. 1 = consonant noise kept; 0.3 = lost 70 %.
  burst_kept   burst_score (peak 2-8 kHz share of a 5 ms frame in the first 80 ms): True if
               >= BURST_KEEP x the reference; None if the reference has no burst (word starts
               with a vowel / nasal). A spectral-flux peak could not tell a burst from a vowel
               starting out of silence, so the burst is measured as high-band noise share.
  vuv_flips    |voiced<->unvoiced changes in stage - changes in reference|.
"""
import numpy as np

SR_DEFAULT = 44100
WIN_S, HOP_S = 0.025, 0.010
N_MELS, N_MFCC = 40, 13
LIFTER_S = 0.0015          # keep quefrencies < 1.5 ms: harmonic ripple of f0 <= 666 Hz removed
ONSET_S = 0.080
HB = (2000.0, 8000.0)
ONSET_DB = 35.0            # word onset = first frame within 35 dB of the word's loudest frame
BURST_REF_MIN = 0.25       # reference burst_score below this = no clear burst (vowel / nasal start)
BURST_KEEP = 0.5           # kept = stage burst_score >= half the reference


def _frames(y, sr, win=WIN_S, hop=HOP_S):
    w, h = max(16, int(win * sr)), max(1, int(hop * sr))
    y = np.asarray(y, dtype=np.float64)
    if len(y) < w:
        y = np.concatenate([y, np.zeros(w - len(y))])
    n = 1 + (len(y) - w) // h
    idx = np.arange(w)[None, :] + h * np.arange(n)[:, None]
    return y[idx] * np.hanning(w)[None, :], w, h


def _power(y, sr):
    fr, w, h = _frames(y, sr)
    nfft = 1 << int(np.ceil(np.log2(w)))
    return np.abs(np.fft.rfft(fr, nfft, axis=1)) ** 2 + 1e-12, nfft


def _mel_fb(sr, nfft, n_mels=N_MELS, fmin=60.0, fmax=None):
    fmax = fmax or sr / 2
    mel = lambda f: 2595 * np.log10(1 + f / 700.0)
    imel = lambda m: 700 * (10 ** (m / 2595) - 1)
    pts = imel(np.linspace(mel(fmin), mel(fmax), n_mels + 2))
    bins = np.fft.rfftfreq(nfft, 1 / sr)
    fb = np.zeros((n_mels, len(bins)))
    for m in range(n_mels):
        l, c, r = pts[m], pts[m + 1], pts[m + 2]
        fb[m] = np.clip(np.minimum((bins - l) / (c - l + 1e-9), (r - bins) / (r - c + 1e-9)), 0, None)
    return fb


def env_mfcc(y, sr=SR_DEFAULT):
    """pitch-normalised MFCC + deltas, CMVN -> (frames, 2 * N_MFCC)."""
    from scipy.fft import dct
    P, nfft = _power(y, sr)
    logp = np.log(P)
    cep = np.fft.irfft(logp, nfft, axis=1)                     # real cepstrum
    q = int(LIFTER_S * sr)
    cep[:, q + 1:nfft - q] = 0.0                               # keep the envelope only
    env = np.exp(np.fft.rfft(cep, nfft, axis=1).real)
    mel = np.log(env @ _mel_fb(sr, nfft).T + 1e-10)
    c = dct(mel, type=2, norm="ortho", axis=1)[:, :N_MFCC]
    d = np.gradient(c, axis=0) if len(c) > 1 else np.zeros_like(c)
    f = np.hstack([c, d])
    return (f - f.mean(axis=0)) / (f.std(axis=0) + 1e-6)


def dtw_dist(A, B):
    """mean Euclidean frame distance along the best DTW path (steps (1,0) (0,1) (1,1))."""
    if not len(A) or not len(B):
        return float("nan")
    C = np.sqrt(((A[:, None, :] - B[None, :, :]) ** 2).sum(axis=2))
    n, m = C.shape
    D = np.full((n + 1, m + 1), np.inf)
    L = np.zeros((n + 1, m + 1))
    D[0, 0] = 0.0
    for i in range(1, n + 1):
        Ci, Dp, Dc, Lp, Lc = C[i - 1], D[i - 1], D[i], L[i - 1], L[i]
        for j in range(1, m + 1):
            a, b, c = Dp[j - 1], Dp[j], Dc[j - 1]
            if a <= b and a <= c:
                Dc[j], Lc[j] = a + Ci[j - 1], Lp[j - 1] + 1
            elif b <= c:
                Dc[j], Lc[j] = b + Ci[j - 1], Lp[j] + 1
            else:
                Dc[j], Lc[j] = c + Ci[j - 1], Lc[j - 1] + 1
    return float(D[n, m] / max(1, L[n, m]))


def onset_index(y, sr=SR_DEFAULT):
    """sample index of the word onset (first 10 ms frame within ONSET_DB of the loudest)."""
    fr, w, h = _frames(y, sr, 0.010, 0.005)
    e = 10 * np.log10((fr ** 2).mean(axis=1) + 1e-12)
    k = np.where(e >= e.max() - ONSET_DB)[0]
    return int(k[0] * h) if len(k) else 0


def onset_hb_share(y, sr=SR_DEFAULT):
    """2-8 kHz energy share in the first 80 ms after the onset."""
    i = onset_index(y, sr)
    seg = np.asarray(y[i:i + int(ONSET_S * sr)], dtype=np.float64)
    if len(seg) < 64:
        return 0.0
    S = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
    f = np.fft.rfftfreq(len(seg), 1 / sr)
    tot = S[f >= 60].sum() + 1e-12
    return float(S[(f >= HB[0]) & (f < HB[1])].sum() / tot)


def burst_score(y, sr=SR_DEFAULT):
    """consonant burst strength: the highest 2-8 kHz energy SHARE of any 5 ms frame in the first
    80 ms after the onset (frames within 30 dB of the word's loudest frame). A stop burst or
    frication is noise, mostly high band (share ~0.3-0.9); a plain vowel onset stays low (< 0.1).
    (A spectral-flux peak was tried first: a vowel starting from silence gives the same peak.)"""
    fr, w, h = _frames(y, sr, 0.005, 0.0025)
    nfft = 1 << int(np.ceil(np.log2(w)))
    P = np.abs(np.fft.rfft(fr, nfft, axis=1)) ** 2 + 1e-12
    f = np.fft.rfftfreq(nfft, 1 / sr)
    tot = P[:, f >= 60].sum(axis=1)
    share = P[:, (f >= HB[0]) & (f < HB[1])].sum(axis=1) / tot
    loud = 10 * np.log10(tot) >= 10 * np.log10(tot.max()) - 30
    i0 = onset_index(y, sr) // h
    k = np.arange(len(share))
    win = (k >= i0) & (k < i0 + int(ONSET_S / 0.0025)) & loud
    return float(share[win].max()) if win.any() else 0.0


def voicing(y, sr=SR_DEFAULT):
    """voiced flag per 10 ms frame: normalised autocorrelation peak (70-500 Hz) > 0.45, not silent."""
    fr, w, h = _frames(y, sr, 0.030, 0.010)
    e = (fr ** 2).mean(axis=1)
    loud = 10 * np.log10(e + 1e-12) > 10 * np.log10(e.max() + 1e-12) - 40
    nfft = 1 << int(np.ceil(np.log2(2 * fr.shape[1])))
    F = np.fft.rfft(fr, nfft, axis=1)
    ac = np.fft.irfft(np.abs(F) ** 2, nfft, axis=1)[:, :fr.shape[1]]
    ac = ac / (ac[:, :1] + 1e-12)
    lo, hi = int(sr / 500), int(sr / 70)
    return loud & (ac[:, lo:hi].max(axis=1) > 0.45)


def flips(v):
    v = np.asarray(v, bool)
    return int(np.count_nonzero(v[1:] != v[:-1])) if len(v) > 1 else 0


def burst_kept(ref, y, sr=SR_DEFAULT):
    """True / False, or None when the reference word has no clear burst."""
    r = burst_score(ref, sr)
    if r < BURST_REF_MIN:
        return None
    return bool(burst_score(y, sr) >= BURST_KEEP * r)


def word_metrics(ref, y, sr=SR_DEFAULT):
    """reference word audio vs stage word audio -> dict(dtw, onset_ratio, burst_kept, vuv_flips)."""
    ref, y = np.asarray(ref, np.float64), np.asarray(y, np.float64)
    hr = onset_hb_share(ref, sr)
    return {"dtw": dtw_dist(env_mfcc(ref, sr), env_mfcc(y, sr)),
            "onset_ratio": float(onset_hb_share(y, sr) / hr) if hr > 1e-6 else float("nan"),
            "burst_kept": burst_kept(ref, y, sr),
            "vuv_flips": abs(flips(voicing(y, sr)) - flips(voicing(ref, sr)))}
