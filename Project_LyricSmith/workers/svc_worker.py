"""SVC worker: runs inside the heavy venv (.venv_svs), NOT inside .venv311 / .venv.

    <.venv_svs python> workers/svc_worker.py job.json            one job, then exit
    <.venv_svs python> workers/svc_worker.py --serve [--idle-min 30]   keep models loaded (queue)
    <.venv_svs python> workers/svc_worker.py --stop                     ask the server to exit

job.json (written by lyricsmith/renderers/svc.py):
  engine        "seed-vc" (wired) | "soulx" (not wired yet)
  in_wav        dry WORLD vocal (source: melody + timing + words)
  ref_wav       recording of the target voice (YOUR voice, 1-30 s)
  out_wav       where to write the converted vocal
  f0_condition  true (singing mode: keep the source melody)
  auto_f0_adjust false, semitone 0, steps (diffusion steps; 10-15 on a 4 GB GPU)
  cfg_rate      optional, Seed-VC --inference-cfg-rate (default 0.7)
  length_adjust optional, Seed-VC --length-adjust (default 1.0 = keep our timing; keep it 1.0)
  chunks        optional [[start_s, end_s], ...] (grouped chunk_lines lyric lines each); converted one by one
  score_chunks  optional, one [start_s, end_s] per lyric line; lines = the line texts (same order)
  seed          sampling seed (default 1234); each chunk uses seed + its start sample -> repeatable
  asr_retry     true: whisper-small (asr_device, default cpu) checks every line; WER > 0.25 (en) /
                CER > 0.60 (ta) or > asr_max -> that line once more with the next preset's steps,
                kept only if clearer. result.json: asr{lines, retries, kept}, retries
  fp16          default true (GPU only); false = fp32 autocast
  cache         true: reuse converted chunks from cache_dir (default out/cache/svc) when the chunk's
                samples, ref file, settings, chunk seed, device and fp16 are the same (cache_key)
  mode          "lib" (default: models loaded once, per-chunk, VRAM measured) | "cli" (inference.py)
  result_json   where to write {"ok", "error", "seconds", "model", "chunks", "peak_vram_mb", ...}

Seed-VC flags are copied from its README (github.com/Plachtaa/seed-vc, GPL-3.0). We call
its inference.py as a separate process, so no Seed-VC code is copied into LyricSmith.
The Seed-VC checkout folder comes from job["engine_dir"] or env SEEDVC_DIR.
This file uses only the standard library so tests can import it from any venv.
"""
import glob, json, os, shutil, subprocess, sys, tempfile, time

# default Seed-VC checkout (git-ignored): <project>/external/seed-vc
DEFAULT_SEEDVC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "external", "seed-vc")


def seedvc_cmd(job, python, out_dir):
    """The Seed-VC V1 command for singing voice conversion (f0-conditioned)."""
    return [python, "inference.py",
            "--source", job["in_wav"],
            "--target", job["ref_wav"],
            "--output", out_dir,
            "--diffusion-steps", str(int(job.get("steps", 30))),
            "--length-adjust", str(float(job.get("length_adjust", 1.0))),   # 1.0 keeps our timing exactly
            "--inference-cfg-rate", str(float(job.get("cfg_rate", 0.7))),
            "--f0-condition", "True" if job.get("f0_condition", True) else "False",
            "--auto-f0-adjust", "True" if job.get("auto_f0_adjust", False) else "False",
            "--semi-tone-shift", str(int(round(float(job.get("semitone", 0))))),
            "--fp16", "True"]


def run_seedvc(job):
    repo = job.get("engine_dir") or os.environ.get("SEEDVC_DIR") or DEFAULT_SEEDVC
    if not repo or not os.path.isfile(os.path.join(repo, "inference.py")):
        return {"ok": False, "error": f"Seed-VC not found (engine_dir/SEEDVC_DIR = {repo!r})"}
    if job.get("mode", "lib") == "lib":
        return run_seedvc_lib(job, repo)
    out_dir = tempfile.mkdtemp(prefix="seedvc_")
    cmd = seedvc_cmd(job, sys.executable, out_dir)
    p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    sys.stdout.write(p.stdout); sys.stderr.write(p.stderr)
    wavs = sorted(glob.glob(os.path.join(out_dir, "*.wav")), key=os.path.getmtime)
    if p.returncode != 0 or not wavs:                     # output file name is not documented: take newest
        return {"ok": False, "cmd": cmd,
                "error": f"Seed-VC exit {p.returncode}, {len(wavs)} wav(s); last stderr: {p.stderr[-400:]}"}
    shutil.copyfile(wavs[-1], job["out_wav"])
    shutil.rmtree(out_dir, ignore_errors=True)
    return {"ok": True, "cmd": cmd, "model": "seed-vc seed-uvit-whisper-base (auto)"}


# ---------- in-process Seed-VC (mode "lib", default) ----------
# Imports Seed-VC's own inference.py (GPL-3.0; nothing copied), loads the models ONCE and calls
# its main() per chunk (one chunk per lyric line). Out of memory: fewer steps -> shorter chunks
# -> CPU (with a warning). Peak VRAM from torch.cuda.max_memory_allocated/reserved.
MODEL_NAME = "seed-vc DiT_seed_v2_uvit_whisper_base_f0_44k (v1 SVC, 44.1 kHz, f0-conditioned)"


def plan_chunks(chunks, n_samples, sr):
    """[[start_s, end_s], ...] -> sample ranges inside the file; none = one chunk (whole file)."""
    out = []
    for a, b in (chunks or [[0, n_samples / sr]]):
        i, j = max(0, int(a * sr)), min(n_samples, int(b * sr))
        if j - i > int(0.2 * sr):
            out.append((i, j))
    return out or [(0, n_samples)]


def halves(y, i, j, sr):
    """split [i, j) at the quietest 20 ms frame in its middle third."""
    h = int(0.02 * sr)
    a, b = i + (j - i) // 3, i + 2 * (j - i) // 3
    best, k = None, (i + j) // 2
    for s in range(a, max(a + 1, b - h), h):
        e = sum(float(v) * float(v) for v in y[s:s + h:4])
        if best is None or e < best:
            best, k = e, s + h // 2
    return [(i, k), (k, j)]


class SeedVC:
    """Seed-VC models loaded once (per device). Works only inside .venv_svs."""

    def __init__(self, repo):
        import torch                                    # heavy imports only here
        self.torch = torch
        self.repo = os.path.abspath(repo)
        os.chdir(self.repo)                             # Seed-VC uses ./checkpoints (HF cache)
        if self.repo not in sys.path:
            sys.path.insert(0, self.repo)
        import inference as inf
        self.inf = inf
        self.real_load = inf.load_models
        self.cache = {}
        self.want_fp16 = True                           # job "fp16": false -> fp32 autocast (inference.py:371)
        inf.load_models = self._load

    def _load(self, args):
        k = (str(self.inf.device), bool(args.f0_condition))
        if k not in self.cache:
            self.cache.clear()
            if self.torch.cuda.is_available():
                self.torch.cuda.empty_cache()
            self.cache[k] = self.real_load(args)
        self.inf.fp16 = args.fp16
        return self.cache[k]

    def preload(self):
        """load the singing (f0) models now, so per-line times are conversion only."""
        import argparse
        self._load(argparse.Namespace(f0_condition=True, checkpoint=None, config=None, fp16=self.on_gpu))

    def use_cpu(self):
        self.cache.clear()
        if self.torch.cuda.is_available():
            self.torch.cuda.empty_cache()
        self.inf.device = self.torch.device("cpu")

    @property
    def on_gpu(self):
        return self.inf.device.type == "cuda"

    def convert(self, src_wav, ref_wav, steps, semitone, auto_f0=False, cfg_rate=0.7, length_adjust=1.0):
        """-> path of the converted wav (44.1 kHz)."""
        import argparse
        out_dir = tempfile.mkdtemp(prefix="seedvc_")
        args = argparse.Namespace(source=src_wav, target=ref_wav, output=out_dir, diffusion_steps=int(steps),
                                  length_adjust=float(length_adjust), inference_cfg_rate=float(cfg_rate),
                                  f0_condition=True,
                                  auto_f0_adjust=bool(auto_f0), semi_tone_shift=int(round(semitone)),
                                  checkpoint=None, config=None, fp16=self.on_gpu and self.want_fp16)
        self.inf.main(args)
        wavs = glob.glob(os.path.join(out_dir, "*.wav"))
        if not wavs:
            raise RuntimeError("Seed-VC wrote no wav")
        return wavs[0], out_dir


ENGINE = {}                       # repo -> SeedVC, kept for the life of the process (serve mode)


def get_engine(repo):
    """-> (SeedVC with models loaded, load seconds; 0 when already loaded in this process)."""
    key = os.path.abspath(repo)
    if key in ENGINE:
        return ENGINE[key], 0.0
    t0 = time.time()
    eng = SeedVC(repo)
    eng.preload()
    ENGINE[key] = eng
    return eng, round(time.time() - t0, 1)


def fade_curve(n, rising):
    """equal-power fade (sin/cos): two different takes crossfaded keep the same loudness."""
    import numpy as np
    x = (np.arange(n, dtype=np.float64) + 0.5) / max(n, 1)
    return np.sin(0.5 * np.pi * x) if rising else np.cos(0.5 * np.pi * x)


def assemble(pieces, n_out, sr, edge_s=0.01):
    """pieces [(i, j, wave)] -> one track. Where two line chunks overlap, the earlier one fades out
    and the later one fades in over exactly the overlap (equal-power crossfade). Elsewhere 10 ms
    edges; samples outside every chunk stay 0 (pauses from the plan are kept)."""
    import numpy as np
    out = np.zeros(n_out, dtype=np.float64)
    pieces = sorted(pieces, key=lambda p: p[0])
    edge = max(1, int(edge_s * sr))
    for k, (i, j, c) in enumerate(pieces):
        c = np.asarray(c, dtype=np.float64)[:j - i]
        if len(c) < j - i:
            c = np.concatenate([c, np.zeros(j - i - len(c))])
        ov_in = max(0, pieces[k - 1][1] - i) if k else 0
        ov_out = max(0, j - pieces[k + 1][0]) if k + 1 < len(pieces) else 0
        fi = min(ov_in or edge, len(c) // 2)
        fo = min(ov_out or edge, len(c) - fi)
        if fi:
            c[:fi] *= fade_curve(fi, True)
        if fo:
            c[len(c) - fo:] *= fade_curve(fo, False)
        out[i:j] += c
    return out


DEFAULT_SEED = 1234
RETRY_SEED_OFFSET = 7919          # retry at the same steps -> a different (still fixed) seed
ASR_MAX = {"en": 0.25, "ta": 0.60}  # per-line error that triggers one clarity retry (WER en, CER ta)
LOSS_MAX = {"ta": 0.20}           # Tamil: retry on clarity_loss (svc CER - WORLD CER of the same line), not absolute
BASE_BAD = 0.85                   # WORLD line already this unclear to whisper -> metric useless, no retry
ASR = {}                          # (device, model) -> eval_svc.Models (whisper loaded once per process)


def seed_all(torch, seed):
    """make one chunk's diffusion sampling repeatable: python, numpy and torch (CPU + CUDA) RNGs."""
    import random
    seed = int(seed) % (2 ** 31)
    random.seed(seed)
    try:
        import numpy as np
        np.random.seed(seed)
    except ImportError:
        pass
    ms = getattr(torch, "manual_seed", None)
    if ms:
        ms(seed)
    cuda = getattr(torch, "cuda", None)
    if cuda is not None and getattr(cuda, "manual_seed_all", None) and cuda.is_available():
        cuda.manual_seed_all(seed)
    return seed


def to16(y, sr):
    """mono float -> 16 kHz float32 for whisper (scipy polyphase if there, else linear)."""
    import numpy as np
    y = np.asarray(y, dtype=np.float32)
    if sr == 16000:
        return y
    try:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), 16000)
        return resample_poly(y, 16000 // g, int(sr) // g).astype(np.float32)
    except ImportError:
        n = int(len(y) * 16000 / sr)
        return np.interp(np.arange(n) * sr / 16000, np.arange(len(y)), y).astype(np.float32)


def tools_import():
    """tools/eval_svc (text metrics + whisper wrapper) and lyricsmith/svc_settings, by path."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in (os.path.join(root, "tools"), root):
        if p not in sys.path:
            sys.path.insert(0, p)
    import eval_svc
    from lyricsmith import svc_settings
    return eval_svc, svc_settings


def default_asr(device="cpu", model="small"):
    """-> transcribe(y16, lang) using whisper (small default) from eval_svc.Models (CPU: no VRAM)."""
    ev, _ = tools_import()
    if (device, model) not in ASR:
        ASR[(device, model)] = ev.Models(device=device, asr_name=model)
    return ASR[(device, model)].transcribe


def splice(out, i, j, new, sr, fade_in_s=0.25, fade_out_s=0.35):
    """put a re-rendered line into the track: equal-power crossfade over the line padding
    (renderer line_chunks pre 0.25 s / post 0.35 s), the new take alone in the middle."""
    import numpy as np
    n = j - i
    new = np.asarray(new, dtype=np.float64)[:n]
    if len(new) < n:
        new = np.concatenate([new, np.zeros(n - len(new))])
    wn = np.ones(n)
    fi, fo = min(int(fade_in_s * sr), n // 4), min(int(fade_out_s * sr), n // 4)
    if fi:
        wn[:fi] = fade_curve(fi, True)
    if fo:
        wn[n - fo:] = fade_curve(fo, False)
    wo = np.sqrt(np.clip(1.0 - wn ** 2, 0.0, 1.0))          # old take: cos where new is sin
    res = np.array(out, dtype=np.float64)
    res[i:j] = res[i:j] * wo + new * wn
    return res


CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "cache", "svc")
CACHE_VERSION = 1                 # bump when the conversion itself changes (old entries are ignored)


def file_sha(path):
    """sha256 of the AUDIO (decoded samples + sample rate), not the file bytes: libsndfile writes a
    timestamped PEAK chunk into float WAVs, so the same audio saved twice has different bytes.
    Falls back to the raw bytes if the file cannot be decoded."""
    import hashlib
    h = hashlib.sha256()
    try:
        import numpy as np
        import soundfile as sf
        y, sr = sf.read(path, dtype="float32", always_2d=True)
        h.update(str(int(sr)).encode() + b":" + str(y.shape).encode())
        h.update(np.ascontiguousarray(y).tobytes())
        return h.hexdigest()
    except Exception:                                   # noqa: BLE001
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()


def cache_key(src, sr, ref_sha, job, steps, seed, on_gpu, fp16):
    """sha256 over everything that changes a converted chunk: the chunk's source samples, the
    reference voice file, steps / cfg / length / semitone / f0 flags, the chunk seed, device kind,
    fp16, engine + model name. Same key = same output (seeded), so it can be reused."""
    import hashlib
    import numpy as np
    h = hashlib.sha256()
    h.update(np.ascontiguousarray(src, dtype=np.float32).tobytes())
    meta = {"v": CACHE_VERSION, "sr": int(sr), "ref": ref_sha, "steps": int(steps), "seed": int(seed),
            "cfg": float(job.get("cfg_rate", 0.7)), "len": float(job.get("length_adjust", 1.0)),
            "semi": int(round(float(job.get("semitone", 0)))), "f0": bool(job.get("f0_condition", True)),
            "auto_f0": bool(job.get("auto_f0_adjust", False)), "gpu": bool(on_gpu), "fp16": bool(fp16),
            "engine": job.get("engine", "seed-vc"), "model": MODEL_NAME}
    h.update(json.dumps(meta, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def convert_ranges(eng, y, sr, ranges, job, steps0, seed, warns, tmp, label="chunk", n0=0, cache=None):
    """convert sample ranges one by one (OOM: fewer steps -> shorter chunks -> CPU).
    Each chunk is seeded with seed + its start sample, so a chunk sounds the same whatever
    order or grouping ran before it. cache = {"dir", "ref_sha", "hits", "misses", "stored"} or None:
    a chunk with the same key is read from the cache instead of converted; only full-quality
    results (no OOM step cut / split / CPU fallback) are stored.
    -> (pieces [(i, j, wave)], per-chunk info, peak alloc, peak res)."""
    import numpy as np
    import soundfile as sf
    torch = eng.torch
    gpu = torch.cuda.is_available()
    semi = float(job.get("semitone", 0))
    want16 = bool(job.get("fp16", True))
    if hasattr(eng, "want_fp16"):
        eng.want_fp16 = want16
    todo = list(ranges)
    pieces, per = [], []
    peak_alloc = peak_res = 0.0
    n = n0
    while todo:
        i, j = todo.pop(0)
        steps, t0 = steps0, time.time()
        key = cpath = None
        if cache is not None:
            key = cache_key(y[i:j], sr, cache["ref_sha"], job, steps0, seed + i, eng.on_gpu, want16 and eng.on_gpu)
            cpath = os.path.join(cache["dir"], key[:2], key + ".wav")
            if os.path.isfile(cpath):
                try:
                    c, _ = sf.read(cpath, dtype="float32")
                    pieces.append((i, j, c))
                    cache["hits"] += 1
                    per.append({"chunk": n, "start_s": round(i / sr, 2), "end_s": round(j / sr, 2), "steps": steps0,
                                "seconds": round(time.time() - t0, 2), "rtf": 0.0, "cached": True,
                                "device": "cache", "peak_vram_mb": 0})
                    print(f"{label} {n}: {i / sr:.2f}-{j / sr:.2f} s from cache", flush=True)
                    n += 1
                    continue
                except Exception as e:                  # noqa: BLE001  (broken entry: convert again)
                    warns.append(f"cache entry unreadable, converting again: {e}")
            cache["misses"] += 1
        orig, dev0 = (i, j), eng.on_gpu
        while True:
            src = os.path.join(tmp, f"c{n}.wav")
            sf.write(src, y[i:j], sr, subtype="FLOAT")
            try:
                if gpu and eng.on_gpu:
                    torch.cuda.reset_peak_memory_stats()
                seed_all(torch, seed + i)
                wav, od = eng.convert(src, job["ref_wav"], steps, semi, job.get("auto_f0_adjust", False),
                                      float(job.get("cfg_rate", 0.7)), float(job.get("length_adjust", 1.0)))
                break
            except Exception as e:                      # noqa: BLE001
                oom = "out of memory" in str(e).lower() or type(e).__name__ == "OutOfMemoryError"
                if not oom:
                    raise
                if gpu:
                    torch.cuda.empty_cache()
                if steps > 5:
                    steps = max(5, steps // 2)
                    warns.append(f"{label} {n}: out of memory -> {steps} steps")
                elif (j - i) > 4 * sr:
                    a, b = halves(y, i, j, sr)
                    todo[:0] = [b]
                    i, j = a
                    warns.append(f"{label} {n}: out of memory -> shorter chunks")
                elif eng.on_gpu:
                    eng.use_cpu()
                    warns.append("out of memory on GPU -> CPU (slow)")
                else:
                    raise
        c, csr = sf.read(wav, dtype="float32", always_2d=True)
        c = c.mean(axis=1)
        shutil.rmtree(od, ignore_errors=True)
        if csr != sr:                                   # Seed-VC SVC writes 44.1 kHz
            c = np.interp(np.arange(int(len(c) * sr / csr)) * csr / sr, np.arange(len(c)), c)
        pieces.append((i, j, c))
        if cpath and (i, j) == orig and steps == steps0 and eng.on_gpu == dev0:
            try:
                os.makedirs(os.path.dirname(cpath), exist_ok=True)
                sf.write(cpath + ".tmp.wav", np.asarray(c, dtype=np.float32), sr, subtype="FLOAT")
                os.replace(cpath + ".tmp.wav", cpath)
                cache["stored"] += 1
            except OSError as e:
                warns.append(f"cache write failed: {e}")
        pa = torch.cuda.max_memory_allocated() / 2 ** 20 if gpu and eng.on_gpu else 0.0
        pr = torch.cuda.max_memory_reserved() / 2 ** 20 if gpu and eng.on_gpu else 0.0
        peak_alloc, peak_res = max(peak_alloc, pa), max(peak_res, pr)
        dur = (j - i) / sr
        sec = time.time() - t0
        per.append({"chunk": n, "start_s": round(i / sr, 2), "end_s": round(j / sr, 2), "steps": steps,
                    "seconds": round(sec, 1), "rtf": round(sec / max(dur, 1e-3), 2),
                    "device": "cuda" if eng.on_gpu else "cpu", "peak_vram_mb": round(pa)})
        print(f"{label} {n}: {i / sr:.2f}-{j / sr:.2f} s, {steps} steps, {sec:.1f} s (RTF {sec / max(dur, 1e-3):.1f}), "
              f"{per[-1]['device']}, peak VRAM {pa:.0f} MB", flush=True)
        n += 1
    return pieces, per, peak_alloc, peak_res


def asr_retry(job, eng, y, sr, out, steps0, seed, warns, tmp, asr=None, cache=None):
    """per lyric line: whisper transcript of the converted line vs the line text. Error above the
    limit (WER > 0.25 English, CER > 0.60 Tamil, or job asr_max) -> convert that ONE line again with
    the next higher preset (more steps, one line per chunk); keep the new take only if its error is
    lower. Max one retry per line. -> (track, report dict, retry chunk infos, peak alloc, peak res)."""
    import numpy as np
    lines, sc = job.get("lines"), job.get("score_chunks")
    if not lines or not sc or len(lines) != len(sc):
        return out, {"enabled": True, "skipped": "job has no per-line texts/chunks"}, [], 0.0, 0.0
    t0 = time.time()
    ev, ss = tools_import()
    try:
        transcribe = asr or default_asr(job.get("asr_device", "cpu"), job.get("asr_model", "small"))
    except Exception as e:                              # noqa: BLE001  (no transformers/whisper: skip)
        warns.append(f"ASR check skipped: {type(e).__name__}: {e}")
        return out, {"enabled": True, "skipped": f"{type(e).__name__}: {e}"}, [], 0.0, 0.0
    rq = ss.next_quality(steps0, int(job.get("chunk_lines", 1)))
    state = {"rows": [], "extra": [], "retries": 0, "kept": 0, "pa": 0.0, "pr": 0.0, "out": out}
    try:
        _asr_lines(job, eng, y, sr, lines, sc, transcribe, rq, seed, warns, tmp, ev, state, cache)
    except Exception as e:                              # noqa: BLE001  (ASR trouble never kills the render)
        if "out of memory" in str(e).lower():
            raise
        warns.append(f"ASR check stopped: {type(e).__name__}: {e}")
        state["stopped"] = f"{type(e).__name__}: {e}"
    rows = state["rows"]
    losses = [r["loss"] for r in rows if r.get("loss") is not None]
    rep = {"enabled": True, "engine": "whisper-" + job.get("asr_model", "small"), "device": job.get("asr_device", "cpu"),
           "retry_steps": rq["steps"], "lines": rows, "retries": state["retries"], "kept": state["kept"],
           "mean_err": round(float(np.mean([r["err"] for r in rows])), 3) if rows else None,
           "mean_loss": round(float(np.mean(losses)), 3) if losses else None,
           "budget_s": job.get("retry_budget_s"), "budget_hit": bool(state.get("budget_hit")),
           "seconds": round(time.time() - t0, 1)}
    if state.get("stopped"):
        rep["skipped"] = state["stopped"]
    return state["out"], rep, state["extra"], state["pa"], state["pr"]


def _asr_lines(job, eng, y, sr, lines, sc, transcribe, rq, seed, warns, tmp, ev, st, cache=None,
               clock=None):
    clock = clock or time.time
    budget = job.get("retry_budget_s")              # total seconds all retries may use (None = no cap)
    spent = 0.0
    for k, (text, (a, b)) in enumerate(zip(lines, sc)):
        out = st["out"]
        ref = ev.strip_markup(text or "")
        if not ref:
            continue
        lang = job.get("asr_lang") or ev.lang_guess(ref)
        metric = ev.wer if lang == "en" else ev.cer
        lim = float(job["asr_max"]) if job.get("asr_max") is not None else ASR_MAX.get(lang, 0.25)
        i, j = max(0, int(a * sr)), min(len(y), int(b * sr))
        if j - i < int(0.2 * sr):
            continue
        hyp = transcribe(to16(out[i:j], sr), lang)
        err = metric(ref, hyp)
        row = {"line": k + 1, "text": ref, "lang": lang, "hyp": hyp, "err": round(err, 3), "limit": lim,
               "retried": False, "kept": False}
        base = None
        if lang in LOSS_MAX and job.get("asr_max") is None:   # relative mode: judge vs the WORLD input
            base = metric(ref, transcribe(to16(y[i:j], sr), lang))
            lim = float(job.get("asr_loss_max", LOSS_MAX[lang]))
            loss = min(err, 1.0) - base                 # cap: a hallucination loop can score CER 7+
            row.update(base_err=round(base, 3), loss=round(loss, 3), limit=lim, mode="loss")
            if base > BASE_BAD:
                row["skip_reason"] = "baseline_bad"
            want = base <= BASE_BAD and loss > lim
        else:
            want = err > lim
        if want and budget is not None and spent >= float(budget):
            row["skip_reason"] = "budget"
            st["budget_hit"] = True
            want = False
        if want:
            t_r = clock()
            st["retries"] += 1
            s_r = seed + (RETRY_SEED_OFFSET if rq["same_steps"] else 0)
            pieces, per, pa, pr = convert_ranges(eng, y, sr, [(i, j)], job, rq["steps"], s_r, warns, tmp,
                                                 label=f"retry line {k + 1}", n0=1000 + k, cache=cache)
            st["pa"], st["pr"] = max(st["pa"], pa), max(st["pr"], pr)
            for c in per:
                c["retry_line"] = k + 1
            st["extra"] += per
            take = assemble([(pi - i, pj - i, w) for pi, pj, w in pieces], j - i, sr)
            hyp2 = transcribe(to16(take, sr), lang)
            err2 = metric(ref, hyp2)
            row.update(retried=True, retry_steps=rq["steps"], hyp_retry=hyp2, err_retry=round(err2, 3))
            if base is not None:
                row["loss_retry"] = round(min(err2, 1.0) - base, 3)
            if err2 < err:
                st["out"] = splice(out, i, j, take, sr)
                row["kept"] = True
                st["kept"] += 1
            what = f"loss {min(err, 1.0) - base:+.2f}" if base is not None else f"err {err:.2f}"
            spent += clock() - t_r
            print(f"ASR line {k + 1}: {what} > {lim:.2f} -> retry {rq['steps']} steps: err {err2:.2f} "
                  f"({'kept' if row['kept'] else 'dropped, first take stays'})", flush=True)
        st["rows"].append(row)


def run_seedvc_lib(job, repo, engine=None, asr=None):
    import numpy as np
    import soundfile as sf
    t_all = time.time()
    warns = []
    if engine is not None:
        eng, load_s = engine, 0.0
    else:
        eng, load_s = get_engine(repo)
    torch = eng.torch
    gpu = torch.cuda.is_available()
    if gpu:
        torch.cuda.reset_peak_memory_stats()
    else:
        warns.append("CUDA not available: Seed-VC runs on CPU (slow)")
    y, sr = sf.read(job["in_wav"], dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    steps0 = int(job.get("steps", 15))
    seed = int(job.get("seed", DEFAULT_SEED))
    cache = None
    if job.get("cache"):
        cache = {"dir": job.get("cache_dir") or CACHE_DIR, "ref_sha": file_sha(job["ref_wav"]),
                 "hits": 0, "misses": 0, "stored": 0}
    tmp = tempfile.mkdtemp(prefix="svcchunks_")
    try:
        pieces, per, peak_alloc, peak_res = convert_ranges(
            eng, y, sr, plan_chunks(job.get("chunks"), len(y), sr), job, steps0, seed, warns, tmp, cache=cache)
        out = assemble(pieces, len(y), sr)
        conv_s = sum(c["seconds"] for c in per)
        asr_rep = {"enabled": False}
        if job.get("asr_retry"):
            out, asr_rep, extra, pa, pr = asr_retry(job, eng, y, sr, out, steps0, seed, warns, tmp, asr=asr,
                                                    cache=cache)
            per += extra
            peak_alloc, peak_res = max(peak_alloc, pa), max(peak_res, pr)
            if asr_rep.get("retries") is not None:
                print(f"ASR check: {len(asr_rep['lines'])} lines, {asr_rep['retries']} retried, "
                      f"{asr_rep['kept']} kept, {asr_rep['seconds']} s", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    sf.write(job["out_wav"], out.astype(np.float32), sr, subtype="FLOAT")
    gname = torch.cuda.get_device_name(0) if gpu else "cpu"
    print(f"Seed-VC: load {load_s} s, {len(per)} chunks in {sum(c['seconds'] for c in per):.1f} s, "
          f"total {time.time() - t_all:.1f} s", flush=True)
    return {"ok": True, "model": MODEL_NAME, "device": gname, "chunks": per, "warnings": warns,
            "cfg_rate": float(job.get("cfg_rate", 0.7)), "length_adjust": float(job.get("length_adjust", 1.0)),
            "seed": seed, "asr": asr_rep, "retries": asr_rep.get("retries", 0),
            "cache": ({k: cache[k] for k in ("dir", "hits", "misses", "stored")} if cache else {"enabled": False}),
            "peak_vram_mb": round(peak_alloc), "peak_vram_reserved_mb": round(peak_res),
            "fp16": bool(gpu and eng.on_gpu and job.get("fp16", True)), "load_s": load_s,
            "convert_s": round(conv_s, 1),
            "retry_s": round(sum(c["seconds"] for c in per) - conv_s, 1),
            "audio_s": round(len(y) / sr, 2)}


def run_soulx(job):
    # SoulX-Singer SVC (cli.inference_svc) also needs prompt/target f0 .npy files made by its
    # preprocess pipeline. Wired after the POC shows which engine wins.
    return {"ok": False, "error": "soulx engine not wired yet (POC step: run example/infer_svc.sh by hand)"}


ENGINES = {"seed-vc": run_seedvc, "soulx": run_soulx}


def run_job(job):
    t0 = time.time()
    fn = ENGINES.get(job.get("engine"))
    if fn is None:
        res = {"ok": False, "error": f"unknown engine {job.get('engine')!r}"}
    else:
        for k in ("in_wav", "ref_wav"):
            if not os.path.isfile(job.get(k, "")):
                res = {"ok": False, "error": f"{k} missing: {job.get(k)}"}
                break
        else:
            try:
                res = fn(job)
            except Exception as e:                      # report, never crash silently
                res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    res["seconds"] = round(time.time() - t0, 1)
    return res


# ---------- persistent worker (serve mode) ----------
# One process keeps the models in memory between renders. Same file contract: LyricSmith writes
# job.json as always, then drops a ticket {"job": <path>} in SERVER_DIR/queue/. The server runs the
# job and writes job["result_json"]. alive.json is refreshed every 2 s (heartbeat thread), so a
# client sees at once when the server is gone and falls back to a one-shot worker.
SERVER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "svc_work", "server")
BEAT_S = 2.0
STALE_S = 15.0


def server_state(server_dir=SERVER_DIR):
    """-> alive.json dict if the server's heartbeat is fresh, else None."""
    try:
        with open(os.path.join(server_dir, "alive.json"), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    return st if time.time() - float(st.get("beat", 0)) < STALE_S else None


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def serve(server_dir=SERVER_DIR, idle_min=30.0, preload=True, run=None, poll_s=0.3):
    """run jobs from server_dir/queue until idle for idle_min minutes or a 'stop' file appears."""
    import threading
    qdir = os.path.join(server_dir, "queue")
    os.makedirs(qdir, exist_ok=True)
    state = {"pid": os.getpid(), "started": time.time(), "ready": False, "jobs": 0, "busy": False}
    stop_ev = threading.Event()

    def beat():
        while not stop_ev.is_set():
            write_json_atomic(os.path.join(server_dir, "alive.json"), dict(state, beat=time.time()))
            stop_ev.wait(BEAT_S)
    th = threading.Thread(target=beat, daemon=True)
    th.start()
    try:
        if preload:
            repo = os.environ.get("SEEDVC_DIR") or DEFAULT_SEEDVC
            _, ls = get_engine(repo)
            print(f"server: models loaded in {ls} s", flush=True)
        state["ready"] = True
        last = time.time()
        stop_p = os.path.join(server_dir, "stop")
        while True:
            if os.path.exists(stop_p):
                os.remove(stop_p); print("server: stop file", flush=True); break
            tickets = sorted(glob.glob(os.path.join(qdir, "*.json")))
            if not tickets:
                if time.time() - last > idle_min * 60:
                    print("server: idle, exit", flush=True); break
                time.sleep(poll_s); continue
            tp = tickets[0]
            try:
                with open(tp, encoding="utf-8") as f:
                    jp = json.load(f)["job"]
                with open(jp, encoding="utf-8") as f:
                    job = json.load(f)
            except (OSError, ValueError, KeyError) as e:
                print(f"server: bad ticket {tp}: {e}", flush=True); os.remove(tp); continue
            state["busy"] = True
            res = (run or run_job)(job)
            res["server"] = True
            if job.get("result_json"):
                write_json_atomic(job["result_json"], res)
            os.remove(tp)
            state["busy"], state["jobs"] = False, state["jobs"] + 1
            last = time.time()
    finally:
        stop_ev.set()
        th.join(timeout=5)
        try:
            os.remove(os.path.join(server_dir, "alive.json"))
        except OSError:
            pass
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == "--serve":
        idle = float(argv[argv.index("--idle-min") + 1]) if "--idle-min" in argv else 30.0
        return serve(idle_min=idle)
    if len(argv) >= 2 and argv[1] == "--stop":
        os.makedirs(SERVER_DIR, exist_ok=True)
        open(os.path.join(SERVER_DIR, "stop"), "w").close()
        print("stop requested" if server_state() else "no server running")
        return 0
    if len(argv) != 2:
        print(__doc__); return 2
    with open(argv[1], encoding="utf-8") as f:
        job = json.load(f)
    res = run_job(job)
    if job.get("result_json"):
        with open(job["result_json"], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=True))          # ascii: a cp1252 console cannot print Tamil
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
