"""Measure SVC quality: voice match, clarity, melody kept. Runs in .venv_svs (torch + Seed-VC models).

   .venv_svs\\Scripts\\python.exe tools\\eval_svc.py --tag full
        --job out\\svc_work\\ta_svc\\job.json --score out\\full\\score_ta_svc.json
        --job out\\svc_work\\en_svc\\job.json --score out\\full\\score_en_svc.json
        [--extra voices\\test2_candidates\\2.wav] [--ref PATH] [--lang auto|en|ta] [--device auto|cuda|cpu]

Per --job (job.json written by renderers/svc.py) two rows are scored:
  world = job in_wav  (dry WORLD vocal, before the vocal chain)  -> baseline
  svc   = job out_wav (Seed-VC output, before pause gate / chain)
--extra FILE: speaker similarity only (e.g. another piece of the same singer = the ceiling).

Metrics
  spk_sim  CAMPPlus embedding cosine, reference vs file (loud frames only; same fbank recipe as
           Seed-VC inference.py). NOTE: Seed-VC steers the voice with this same encoder, so the
           number is biased in SVC's favour. Use it to compare, not as "what ears hear".
  WER/CER  whisper-small transcript per lyric line (chunks from job.json) vs the score text
           (markup removed). English -> WER (words), Tamil -> CER (letters, no spaces).
  pitch    RMVPE f0 of svc vs world, frames voiced in both: median difference (st) and
           % of frames within 0.5 st. The world row is the base.
Writes out/eval/eval_<tag>.json.

Models (all already in external/seed-vc/checkpoints; whisper tokenizer files ~3 MB download once):
  CAMPPlus (Apache-2.0), RMVPE (MIT), whisper-small (Apache-2.0). Seed-VC code (GPL-3.0) is
  imported at run time from SEEDVC_DIR, nothing copied. Results with voice test2: TEST ONLY.
The pure helpers at the top need only the standard library + numpy (tests run in every venv).
"""
import argparse, glob, json, os, re, sys, time, unicodedata
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDVC = os.environ.get("SEEDVC_DIR") or os.path.join(ROOT, "external", "seed-vc")
CKPT = os.path.join(SEEDVC, "checkpoints")
HF_CACHE = os.path.join(CKPT, "hf_cache")
WHISPER = "openai/whisper-small"
SR16 = 16000
GATE_DB = -45.0                 # same silence threshold as svc.pause_gate


# ---------- pure helpers (no torch) ----------
def strip_markup(text):
    """score/lyrics line -> plain words: drops [slow] tags, ~ drags, *N repeats, ^ _ | and '...'."""
    t = re.sub(r"\[[^\]]*\]", " ", text)
    t = re.sub(r"\*\d+", "", t)
    t = t.replace("...", " ").replace("…", " ")
    t = re.sub(r"[~^_|]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def lang_guess(text):
    """'ta' if the text has Tamil letters (U+0B80-0BFF), else 'en'."""
    return "ta" if any("஀" <= ch <= "௿" for ch in text) else "en"


def norm_words(text):
    """English: lower case, letters/digits/apostrophes only -> list of words."""
    t = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return [w.strip("'") for w in t.split() if w.strip("'")]


def norm_chars(text):
    """Tamil (any script): NFC, no spaces, no punctuation -> list of code points."""
    t = unicodedata.normalize("NFC", text)
    return [ch for ch in t if unicodedata.category(ch)[0] in "LM" or ch.isdigit()]


def edit_distance(a, b):
    """Levenshtein distance between two sequences (plain Python, O(len a * len b))."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, y in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y))
        prev = cur
    return prev[-1]


def error_rate(ref, hyp):
    """edits / len(ref); 0 if both empty, 1.0+ possible (inserted words)."""
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


def wer(ref_text, hyp_text):
    return error_rate(norm_words(ref_text), norm_words(hyp_text))


def cer(ref_text, hyp_text):
    return error_rate(norm_chars(ref_text), norm_chars(hyp_text))


def cosine(a, b):
    a, b = np.asarray(a, float).ravel(), np.asarray(b, float).ravel()
    d = np.linalg.norm(a) * np.linalg.norm(b)
    return float(a @ b / d) if d > 0 else 0.0


def loo_scores(embs):
    """leave-one-out speaker check: each embedding's mean cosine similarity to the OTHER ones.
    The highest = the most typical sound of the singer (an odd slice scores low)."""
    E = np.asarray(embs, dtype=np.float64)
    if len(E) < 2:
        return [1.0] * len(E)
    E = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-12)
    S = E @ E.T
    return [round(float((S[i].sum() - S[i, i]) / (len(E) - 1)), 4) for i in range(len(E))]


def pitch_stats(f0_base, f0_test, tol_st=0.5):
    """two f0 tracks (Hz, 0 = unvoiced, same hop) -> {median_st, within_pct, frames}.
    median_st = median of 12*log2(test/base) over frames voiced in both."""
    n = min(len(f0_base), len(f0_test))
    a, b = np.asarray(f0_base[:n], float), np.asarray(f0_test[:n], float)
    both = (a > 0) & (b > 0)
    if not both.any():
        return {"median_st": None, "within_pct": None, "frames": 0}
    d = 12 * np.log2(b[both] / a[both])
    return {"median_st": round(float(np.median(d)), 3),
            "within_pct": round(100 * float((np.abs(d) <= tol_st).mean()), 1), "frames": int(both.sum())}


def loud_frames(y, sr, gate_db=GATE_DB, hop_s=0.01):
    """keep only 10 ms frames within gate_db of the loudest frame (drops pauses)."""
    hop = max(1, int(hop_s * sr))
    n = len(y) // hop
    if n == 0:
        return y
    fr = y[:n * hop].reshape(n, hop)
    rms = np.sqrt((fr ** 2).mean(axis=1)) + 1e-12
    keep = 20 * np.log10(rms / rms.max()) >= gate_db
    return fr[keep].ravel() if keep.any() else y


def fmt(v, nd=3, pct=False):
    if v is None:
        return "-"
    return f"{v:.1f}%" if pct else f"{v:.{nd}f}"


# ---------- audio io ----------
def read16(path):
    """-> mono float32 at 16 kHz, plus duration in s."""
    import soundfile as sf
    from scipy.signal import resample_poly
    from math import gcd
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if sr != SR16:
        g = gcd(sr, SR16)
        y = resample_poly(y, SR16 // g, sr // g).astype(np.float32)
    return y, len(y) / SR16


# ---------- models (lazy, .venv_svs only) ----------
class Models:
    def __init__(self, device="auto"):
        import torch
        self.torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        if SEEDVC not in sys.path:
            sys.path.insert(0, SEEDVC)
        self._spk = self._f0 = self._asr = None

    @staticmethod
    def _find(pattern):
        hits = glob.glob(os.path.join(CKPT, pattern))
        if not hits:
            raise FileNotFoundError(f"model file not found: {pattern} under {CKPT}")
        return hits[0]

    def spk(self):
        if self._spk is None:
            from modules.campplus.DTDNN import CAMPPlus
            m = CAMPPlus(feat_dim=80, embedding_size=192)
            m.load_state_dict(self.torch.load(self._find("models--funasr--campplus/snapshots/*/campplus_cn_common.bin"),
                                              map_location="cpu"))
            self._spk = m.eval().to(self.device)
        return self._spk

    def f0(self):
        if self._f0 is None:
            from modules.rmvpe import RMVPE
            self._f0 = RMVPE(self._find("models--lj1995--VoiceConversionWebUI/snapshots/*/rmvpe.pt"),
                             is_half=False, device=self.device)
        return self._f0

    def asr(self):
        if self._asr is None:
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
            proc = WhisperProcessor.from_pretrained(WHISPER, cache_dir=HF_CACHE)   # tokenizer: small download once
            dt = self.torch.float16 if self.device.type == "cuda" else self.torch.float32
            m = WhisperForConditionalGeneration.from_pretrained(WHISPER, cache_dir=HF_CACHE, torch_dtype=dt)
            self._asr = (proc, m.eval().to(self.device), dt)
        return self._asr

    def embed(self, y16):
        import torchaudio
        torch = self.torch
        x = torch.from_numpy(loud_frames(y16, SR16)).float().unsqueeze(0)
        feat = torchaudio.compliance.kaldi.fbank(x, num_mel_bins=80, dither=0, sample_frequency=SR16)
        feat = feat - feat.mean(dim=0, keepdim=True)
        with torch.no_grad():
            e = self.spk()(feat.unsqueeze(0).to(self.device))
        return e.squeeze(0).float().cpu().numpy()

    def pitch(self, y16):
        with self.torch.no_grad():
            return np.asarray(self.f0().infer_from_audio(y16, thred=0.03), float)

    def transcribe(self, y16, lang):
        proc, m, dt = self.asr()
        feats = proc(y16, sampling_rate=SR16, return_tensors="pt").input_features.to(self.device, dt)
        with self.torch.no_grad():
            ids = m.generate(feats, language=lang, task="transcribe", max_new_tokens=120)
        return proc.batch_decode(ids, skip_special_tokens=True)[0].strip()


# ---------- scoring ----------
def rows_for(job):
    """(kind, job key) pairs to score: world (dry), svc (raw out), svc_gated (after pause gate, if any)."""
    out = [("world", "in_wav"), ("svc", "out_wav")]
    if job.get("gated_wav"):
        out.append(("svc_gated", "gated_wav"))
    return out


def sweep_jobs(sweep_dir):
    """every <sweep_dir>/*/job.json, sorted."""
    return sorted(glob.glob(os.path.join(sweep_dir, "*", "job.json")))


def score_lines(score_path):
    with open(score_path, encoding="utf-8") as f:
        sc = json.load(f)
    return [strip_markup(ln.get("text", "")) for ln in sc if ln.get("syllables")]


def chunk_audio(y16, chunks):
    if not chunks:
        return [y16]
    return [y16[int(a * SR16):int(b * SR16)] for a, b in chunks]


def eval_job(M, job_path, score_path, ref_emb, lang_opt):
    with open(job_path, encoding="utf-8") as f:
        job = json.load(f)
    lines = score_lines(score_path)
    ref_text = " ".join(lines)
    lang = lang_guess(ref_text) if lang_opt == "auto" else lang_opt
    metric = cer if lang == "ta" else wer
    name = os.path.basename(os.path.dirname(os.path.abspath(job_path)))
    rows, f0_world = [], None
    memo = getattr(M, "memo", None)
    if memo is None:
        memo = M.memo = {}
    # transcribe with the LINE chunks (score_chunks, if a sweep merged them) so err_per_line stays per line
    tchunks = job.get("score_chunks") or job.get("chunks")
    for kind, key in rows_for(job):
        path = job[key]
        if not os.path.isfile(path):
            print(f"  skip {kind}: {path} missing"); continue
        mk = (os.path.abspath(path), os.path.getmtime(path), lang, json.dumps(tchunks))
        if mk not in memo:                      # the dry WORLD file is shared by every sweep job
            y, dur = read16(path)
            memo[mk] = (dur, [M.transcribe(c, lang) if len(c) > 0.3 * SR16 else ""
                              for c in chunk_audio(y, tchunks)], M.pitch(y), M.embed(y))
        dur, hyps, f0, emb = memo[mk]
        hyp = " ".join(h for h in hyps if h)
        row = {"file": f"{name}/{os.path.basename(path)}", "path": path, "kind": kind, "lang": lang,
               "setting": job.get("setting"),
               "spk_sim": round(cosine(ref_emb, emb), 4),
               "err_name": "CER" if lang == "ta" else "WER", "err": round(metric(ref_text, hyp), 3),
               "err_per_line": [round(metric(r, h), 3) for r, h in zip(lines, hyps)],
               "ref_text": ref_text, "hyp_text": hyp, "hyp_lines": hyps, "dur_s": round(dur, 2)}
        if kind == "world":
            f0_world = f0
            row["pitch"] = "base"
        else:
            row["pitch"] = pitch_stats(f0_world, f0) if f0_world is not None else None
        rows.append(row)
    return rows, job


def print_table(rows):
    hdr = f"{'file':32} {'kind':6} {'lang':4} {'spk_sim':>7} {'WER/CER':>9} {'pitch med st':>12} {'in 0.5 st':>9} {'dur s':>6}"
    print("\n" + hdr + "\n" + "-" * len(hdr))
    for r in rows:
        p = r.get("pitch")
        med = "base" if p == "base" else fmt(p.get("median_st"), 2) if isinstance(p, dict) else "-"
        wit = "base" if p == "base" else fmt(p.get("within_pct"), pct=True) if isinstance(p, dict) else "-"
        err = f"{r['err_name']} {r['err']:.2f}" if r.get("err") is not None else "-"
        print(f"{r['file'][:32]:32} {r['kind']:6} {r.get('lang', '-'):4} {fmt(r.get('spk_sim')):>7} {err:>9} "
              f"{med:>12} {wit:>9} {r['dur_s']:>6}")


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", action="append", default=[], help="out/svc_work/<tag>/job.json (repeat)")
    ap.add_argument("--score", action="append", default=[], help="score json for each --job (same order)")
    ap.add_argument("--extra", action="append", default=[], help="any wav: speaker similarity only")
    ap.add_argument("--ref", help="reference voice wav (default: ref_wav of the first job)")
    ap.add_argument("--lang", default="auto", choices=["auto", "en", "ta"])
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--tag", default="run")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "out", "eval"))
    ap.add_argument("--sweep", help="folder of sweep settings (tools/sweep_svc.py): adds every */job.json "
                                    "with the single --score given")
    a = ap.parse_args(argv)
    if a.sweep:
        if len(a.score) != 1 or a.job:
            ap.error("--sweep needs exactly one --score and no --job")
        a.job = sweep_jobs(a.sweep)
        a.score = a.score * len(a.job)
        if not a.job:
            ap.error(f"no */job.json under {a.sweep}")
    if len(a.job) != len(a.score):
        ap.error("give one --score per --job")
    if not a.job and not a.extra:
        ap.error("nothing to score: give --job/--score or --extra")
    ref = a.ref
    if not ref and a.job:
        with open(a.job[0], encoding="utf-8") as f:
            ref = json.load(f)["ref_wav"]
    if not ref or not os.path.isfile(ref):
        ap.error(f"reference wav not found: {ref}")
    t0 = time.time()
    M = Models(a.device)
    print(f"device {M.device}; reference {ref}")
    ref_emb = M.embed(read16(ref)[0])
    rows = []
    for jp, sp in zip(a.job, a.score):
        print(f"scoring {jp} ...", flush=True)
        r, _ = eval_job(M, jp, sp, ref_emb, a.lang)
        rows += r
    for x in a.extra:
        y, dur = read16(x)
        rows.append({"file": os.path.basename(os.path.dirname(x)) + "/" + os.path.basename(x), "path": x,
                     "kind": "extra", "lang": "-", "spk_sim": round(cosine(ref_emb, M.embed(y)), 4),
                     "err": None, "pitch": None, "dur_s": round(dur, 2)})
    print_table(rows)
    print("\ntranscripts:")
    for r in rows:
        if r.get("hyp_text") is not None:
            print(f"  {r['file']} [{r['kind']}]\n    ref: {r['ref_text']}\n    hyp: {r['hyp_text']}")
    gpu = M.torch.cuda.is_available() and M.device.type == "cuda"
    out = {"tag": a.tag, "date": time.strftime("%Y-%m-%d %H:%M"), "reference": ref, "device": str(M.device),
           "peak_vram_mb": round(M.torch.cuda.max_memory_allocated() / 2 ** 20) if gpu else None,
           "models": {"speaker": "CAMPPlus campplus_cn_common.bin (funasr, Apache-2.0)",
                      "asr": f"{WHISPER} (Apache-2.0)", "f0": "RMVPE rmvpe.pt (MIT)"},
           "notes": ["spk_sim uses the same encoder Seed-VC conditions on: biased toward SVC, compare only",
                     "whisper-small is weak on Tamil and singing: compare rows, not absolute values",
                     "TEST ONLY: reference voice licence unknown"],
           "rows": rows, "seconds": round(time.time() - t0, 1)}
    os.makedirs(a.out_dir, exist_ok=True)
    p = os.path.join(a.out_dir, f"eval_{a.tag}.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\nwrote {p}  ({out['seconds']} s, peak VRAM {out['peak_vram_mb']} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
