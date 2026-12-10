"""Voice check: find the lines where the song changes voice, without listening to everything.

  .venv311\\Scripts\\python.exe tools\\voice_check.py --pack focus_ta2 [--spk]      every column of a focus pack
  .venv311\\Scripts\\python.exe tools\\voice_check.py --tag my_song [--spk]         one SVC render

Per line (and the SVC chunk that made it): path (svc / cache / asr retry / gate retry / fallback),
reference voice, seed, steps, TTS voice, median f0 of the final vocal (Hz, pyworld) and, with --spk,
speaker similarity to the reference (CAMPPlus on the CPU, run in .venv_svs). A line is SUSPECT when
its f0 is > 5 semitones from the song's median, or its speaker similarity is > 0.15 under the
song's median (a "girl voice" line in a "boy voice" song, or the other way round).
Writes out\\diag\\voice_consistency_<name>.csv and prints a summary.
"""
import argparse, csv, json, math, os, subprocess, sys, tempfile
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith.renderers import job as jb                       # noqa: E402
from lyricsmith.renderers.svc import line_chunks                 # noqa: E402

SR = 44100
SPK_DROP = 0.15
F0_JUMP_ST = 5.0
OCT_MAX_PCT = 10.0                # suspect: > 10 % of a line's voiced frames an octave (+/-) off its median
VARIANTS = "BGHIJK"

SPK_SCRIPT = r"""
import json, sys, numpy as np, soundfile as sf
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + "/tools")
import eval_svc as ev
from scipy.signal import resample_poly
M = ev.Models("cpu")
job = json.load(open(sys.argv[2], encoding="utf-8"))
def emb(y, sr):
    return M.embed(resample_poly(np.asarray(y, np.float32), 16000, sr).astype(np.float32))
y, sr = sf.read(job["ref"], dtype="float32", always_2d=True)
ref = emb(y.mean(1), sr)
out = []
for p, a, b in job["items"]:
    y, sr = sf.read(p, dtype="float32", always_2d=True)
    y = y.mean(1)[int(a * sr):int(b * sr)]
    e = emb(y, sr) if len(y) > 1600 else None
    out.append(None if e is None else float(e @ ref / (np.linalg.norm(e) * np.linalg.norm(ref) + 1e-9)))
json.dump(out, open(job["out"], "w"))
"""


def median_f0(y, sr, octave_pct=False):
    """median f0 (Hz) of voiced frames; octave_pct=True -> (median, % of voiced frames more than
    9 semitones from the median = a second voice an octave away inside the line)."""
    import pyworld as pw
    y16 = jb.resample(np.asarray(y, np.float64), sr, 16000)
    if len(y16) < 1600:
        return (0.0, 0.0) if octave_pct else 0.0
    f0, _ = pw.dio(np.ascontiguousarray(y16), 16000, f0_floor=60, f0_ceil=800, frame_period=10)
    v = f0[f0 > 0]
    med = float(np.median(v)) if len(v) else 0.0
    if not octave_pct:
        return med
    pct = float(100 * np.mean(np.abs(12 * np.log2(v / med)) > 9)) if len(v) else 0.0
    return med, pct


def chunk_path(c, fallback):
    if c is None:
        return "?"
    for a, b in fallback:
        if a <= (c["start_s"] + c["end_s"]) / 2 <= b:
            return "fallback (shifted WORLD)"
    if c.get("gate_retry"):
        return f"gate retry ({c['gate_retry']})"
    if c.get("retry_line"):
        return "asr retry"
    return "cache" if c.get("cached") else "svc"


def suspects(rows):
    """mark rows (dicts with f0, spk) against the song medians -> rows with 'suspect' text."""
    f0s = [r["f0"] for r in rows if r["f0"] > 0]
    sims = [r["spk"] for r in rows if r.get("spk") is not None]
    mf, ms = (float(np.median(f0s)) if f0s else 0.0), (float(np.median(sims)) if sims else None)
    for r in rows:
        why = []
        if mf and r["f0"] > 0 and abs(12 * math.log2(r["f0"] / mf)) > F0_JUMP_ST:
            why.append(f"f0 {12 * math.log2(r['f0'] / mf):+.1f} st from song median {mf:.0f} Hz")
        if r.get("oct_pct", 0) > OCT_MAX_PCT:
            why.append(f"{r['oct_pct']:.0f} % of voiced frames an octave off (two voices in the line?)")
        if ms is not None and r.get("spk") is not None and r["spk"] < ms - SPK_DROP:
            why.append(f"speaker {r['spk']:.2f} < song median {ms:.2f} - {SPK_DROP}")
        r["suspect"] = "; ".join(why)
    return rows, mf, ms


def speaker_sims(items, ref):
    """[(wav, a_s, b_s)] -> [cos sim or None] via .venv_svs (CAMPPlus, CPU)."""
    py = jb.svs_python()
    if not py:
        print("--spk: no .venv_svs (SVS_PYTHON); speaker similarity skipped")
        return [None] * len(items)
    with tempfile.TemporaryDirectory() as d:
        sp, jp, op = os.path.join(d, "spk.py"), os.path.join(d, "job.json"), os.path.join(d, "out.json")
        with open(sp, "w", encoding="utf-8") as f:
            f.write(SPK_SCRIPT)
        with open(jp, "w", encoding="utf-8") as f:
            json.dump({"ref": ref, "items": items, "out": op}, f)
        r = subprocess.run([py, sp, ROOT, jp], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode or not os.path.isfile(op):
            print("--spk failed:", r.stderr[-500:])
            return [None] * len(items)
        with open(op, encoding="utf-8") as f:
            return json.load(f)


def check_render(tag, spk=False, column=""):
    wd = os.path.join(ROOT, "out", "svc_work", tag)
    with open(os.path.join(ROOT, "out", tag, f"score_{tag}.json"), encoding="utf-8") as f:
        score = [ln for ln in json.load(f) if ln.get("syllables")]
    rj = json.load(open(os.path.join(wd, "render.json"), encoding="utf-8"))
    res = json.load(open(os.path.join(wd, "result.json"), encoding="utf-8"))
    fin = os.path.join(wd, "svc_final.wav")
    y, sr = jb.read_wav_mono(fin)
    spans = line_chunks(score, len(y) / sr)
    fb = [tuple(x) for x in (rj.get("fallback_chunks") or res.get("fallback_chunks") or [])]
    first = [c for c in res.get("chunks", []) if not c.get("retry_line") and not c.get("gate_retry")]
    rows = []
    for k, (ln, (a, b)) in enumerate(zip(score, spans), 1):
        mid = (a + b) / 2
        c = next((c for c in reversed(res.get("chunks", [])) if c.get("retry_line") == k), None) or \
            next((c for c in first if c["start_s"] <= mid <= c["end_s"]), None)
        asr = next((r for r in (res.get("asr") or {}).get("lines", []) if r.get("line") == k), {})
        path = chunk_path(c, fb)
        if c is not None and c.get("retry_line") and not asr.get("kept"):
            path = "svc (asr retry dropped)"
        rows.append({"column": column, "line": k, "chunk": None if c is None else c.get("chunk"),
                     "path": path, "ref": os.path.basename(rj.get("ref_wav") or ""), "seed": res.get("seed"),
                     "steps": None if c is None else c.get("steps"), "tts_voice": rj.get("tts_voice") or rj.get("voice"),
                     "semitone": rj.get("semitone"),
                     "spk": None, "_wav": fin, "_a": a, "_b": b, "_ref": rj.get("ref_wav")})
        f0m, octp = median_f0(y[int(a * sr):int(b * sr)], sr, octave_pct=True)
        rows[-1].update(f0=round(f0m, 1), oct_pct=round(octp, 1))
    if spk and rows and rows[0]["_ref"]:
        for r, v in zip(rows, speaker_sims([(r["_wav"], r["_a"], r["_b"]) for r in rows], rows[0]["_ref"])):
            r["spk"] = None if v is None else round(v, 3)
    return suspects(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pack", help="focus pack tag (columns <tag>_B .. <tag>_K)")
    g.add_argument("--tag", help="one SVC render tag (out/svc_work/<tag>)")
    ap.add_argument("--spk", action="store_true", help="speaker similarity with CAMPPlus (.venv_svs, CPU)")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    jobs = [(f"{a.pack}_{v}", v) for v in VARIANTS] if a.pack else [(a.tag, "")]
    all_rows, summ = [], []
    for tag, col in jobs:
        if not os.path.isfile(os.path.join(ROOT, "out", "svc_work", tag, "render.json")):
            print(f"{tag}: no render.json, skipped"); continue
        rows, mf, ms = check_render(tag, a.spk, col)
        all_rows += rows
        bad = [r for r in rows if r["suspect"]]
        fbn = sum(r["path"].startswith("fallback") for r in rows)
        summ.append((col or tag, mf, ms, len(bad), fbn))
        print(f"\n{col or tag}: song median f0 {mf:.0f} Hz" + (f", speaker {ms:.2f}" if ms is not None else ""))
        for r in rows:
            mark = "  <-- SUSPECT: " + r["suspect"] if r["suspect"] else ""
            print(f"  line {r['line']:>2} {r['path']:<24} steps {r['steps']} f0 {r['f0']:6.1f} Hz"
                  + f" oct {r['oct_pct']:4.1f}%" + (f" spk {r['spk']:.2f}" if r["spk"] is not None else "") + mark)
    name = a.pack or a.tag
    od = os.path.join(ROOT, "out", "diag")
    os.makedirs(od, exist_ok=True)
    p = os.path.join(od, f"voice_consistency_{name}.csv")
    cols = ["column", "line", "chunk", "path", "ref", "seed", "steps", "tts_voice", "semitone", "f0", "oct_pct",
            "spk", "suspect"]
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader(); w.writerows(all_rows)
    print("\nSUMMARY (" + name + ")")
    for col, mf, ms, nb, fbn in summ:
        print(f"  {col:<14} median f0 {mf:6.1f} Hz" + (f"  speaker {ms:.2f}" if ms is not None else "")
              + f"  suspect lines {nb}  fallback lines {fbn}")
    if len(summ) > 1:                              # columns of one song: do they agree with each other?
        mfs = [s[1] for s in summ if s[1] > 0]
        mid = float(np.median(mfs)) if mfs else 0
        off = [s[0] for s in summ if s[1] > 0 and abs(12 * math.log2(s[1] / mid)) > F0_JUMP_ST]
        print(f"  columns whose whole voice is > {F0_JUMP_ST:g} st from the others: {', '.join(off) or 'none'}")
    print("wrote", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
