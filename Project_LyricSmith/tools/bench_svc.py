"""Speed benchmark of the SVC worker: fp16 vs fp32 x diffusion steps, on one existing song job.
Runs in .venv_svs (GPU). Models load once; scoring (whisper WER + CAMPPlus speaker) runs on the CPU
AFTER each conversion, so the peak VRAM numbers are Seed-VC only.

   .venv_svs\\Scripts\\python.exe tools\\bench_svc.py --song en_svc --score out\\full\\score_en_svc.json
          [--steps 15,20,25] [--precision fp16,fp32] [--cfg 0.9] [--chunk-lines 2] [--seed 1234]

Writes out/bench/<song>/<setting>/svc_out.wav + result.json and out/eval/speed.md (+ speed.json).
No ASR retry and no cache: every row is one plain conversion. VRAM limit for the table: 3 GB.
"""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from lyricsmith.svc_settings import group_chunks  # noqa: E402

VRAM_LIMIT_MB = 3072


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def song_wer(ev, lines, hyps):
    """whole-song error = all edits / all reference words (letters for Tamil)."""
    edits = total = 0
    for ref, hyp in zip(lines, hyps):
        ref = ev.strip_markup(ref)
        if ev.lang_guess(ref) == "en":
            r, h = ev.norm_words(ref), ev.norm_words(hyp)
        else:
            r, h = ev.norm_chars(ref), ev.norm_chars(hyp)
        edits += ev.edit_distance(r, h); total += len(r)
    return edits / total if total else None, edits, total


def table(rows):
    out = ["| setting | precision | steps | convert s | s / line | RTF | peak VRAM MB | under 3 GB | WER | words wrong | speaker |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| `{r['name']}` | {r['precision']} | {r['steps']} | {r['convert_s']} | {r['s_per_line']} | "
                   f"{r['rtf']} | {r['peak_vram_mb']} | {'yes' if r['peak_vram_mb'] <= VRAM_LIMIT_MB else 'NO'} | "
                   f"{r['wer']:.3f} | {r['edits']}/{r['words']} | {r['spk_sim']:.3f} |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--song", default="en_svc", help="folder under out/svc_work with job.json")
    ap.add_argument("--score", required=True, help="score json of that song (line texts)")
    ap.add_argument("--steps", default="15,20,25")
    ap.add_argument("--precision", default="fp16,fp32")
    ap.add_argument("--cfg", type=float, default=0.9)
    ap.add_argument("--chunk-lines", type=int, default=2)
    ap.add_argument("--seed", type=int, default=1234)
    a = ap.parse_args(argv)
    import numpy as np
    import svc_worker as sw
    import eval_svc as ev

    base = load(os.path.join(ROOT, "out", "svc_work", a.song, "job.json"))
    score = load(a.score)
    lines = [ln.get("text", "") for ln in score if ln.get("syllables")]
    sc = base.get("score_chunks") or base["chunks"]
    if len(lines) != len(sc):
        raise SystemExit(f"{len(lines)} score lines but {len(sc)} line chunks in job.json")
    M = ev.Models(device="cpu")
    ref_emb = M.embed(ev.read16(base["ref_wav"])[0])
    rows = []
    root = os.path.join(ROOT, "out", "bench", a.song)
    t_all = time.time()
    plan = [(p, int(s)) for p in a.precision.split(",") for s in a.steps.split(",")]
    for n, (prec, steps) in enumerate(plan, 1):
        name = f"{prec}_s{steps}_c{a.cfg:.1f}_k{a.chunk_lines}"
        d = os.path.join(root, name)
        os.makedirs(d, exist_ok=True)
        job = {k: base[k] for k in ("task", "engine", "in_wav", "ref_wav", "f0_condition", "auto_f0_adjust",
                                    "semitone", "sr_hint") if k in base}
        job.update(steps=steps, cfg_rate=a.cfg, length_adjust=1.0, chunk_lines=a.chunk_lines,
                   chunks=group_chunks(sc, a.chunk_lines), score_chunks=sc, lines=lines, seed=a.seed,
                   fp16=prec == "fp16", asr_retry=False, cache=False,
                   out_wav=os.path.join(d, "svc_out.wav"), result_json=os.path.join(d, "result.json"))
        print(f"[{n}/{len(plan)}] {name} ...", flush=True)
        res = sw.run_job(job)
        with open(job["result_json"], "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, ensure_ascii=False)
        if not res.get("ok"):
            print(f"  FAILED: {res.get('error')}", flush=True); continue
        y16, dur = ev.read16(job["out_wav"])
        hyps = [M.transcribe(c, ev.lang_guess(ev.strip_markup(t)))
                for c, t in zip(ev.chunk_audio(y16, sc), lines)]
        w, e, tot = song_wer(ev, lines, hyps)
        spk = ev.cosine(ref_emb, M.embed(y16))
        conv = float(res["convert_s"])
        rows.append({"name": name, "precision": prec, "steps": steps, "convert_s": round(conv, 1),
                     "s_per_line": round(conv / len(lines), 1), "rtf": round(conv / dur, 2),
                     "peak_vram_mb": int(res.get("peak_vram_mb", 0)), "wer": w, "edits": e, "words": tot,
                     "spk_sim": spk, "load_s": res.get("load_s"), "hyps": hyps, "fp16_used": res.get("fp16")})
        r = rows[-1]
        print(f"  convert {r['convert_s']} s ({r['s_per_line']} s/line, RTF {r['rtf']}), VRAM {r['peak_vram_mb']} MB, "
              f"WER {w:.3f} ({e}/{tot}), speaker {spk:.3f} | elapsed {(time.time() - t_all) / 60:.1f} min",
              flush=True)
    os.makedirs(os.path.join(ROOT, "out", "eval"), exist_ok=True)
    with open(os.path.join(ROOT, "out", "eval", "speed.json"), "w", encoding="utf-8") as f:
        json.dump({"song": a.song, "lines": len(lines), "cfg": a.cfg, "chunk_lines": a.chunk_lines,
                   "seed": a.seed, "rows": rows, "date": time.strftime("%Y-%m-%d %H:%M")}, f, indent=2,
                  ensure_ascii=False)
    gpu = rows and json.load(open(os.path.join(root, rows[0]["name"], "result.json"), encoding="utf-8")).get("device")
    md = [f"# SVC speed: fp16 vs fp32 x steps ({time.strftime('%Y-%m-%d %H:%M')})", "",
          f"Song `{a.song}`: {len(lines)} lines, {rows[0]['words'] if rows else '?'} words. cfg {a.cfg}, "
          f"{a.chunk_lines} lines per chunk, seed {a.seed}, no ASR retry, no cache. GPU: {gpu}. "
          f"Models loaded once (load time not in the table). WER = whole song (whisper-small, CPU), "
          f"speaker = CAMPPlus cosine to the reference (CPU). Limit: peak VRAM <= 3 GB (GTX 1650 4 GB).", "",
          table(rows), "",
          "One run per row (one seed): WER moves in steps of one word; differences of one word are noise."]
    with open(os.path.join(ROOT, "out", "eval", "speed.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md), flush=True)
    print(f"wrote out\\eval\\speed.md, total {(time.time() - t_all) / 60:.1f} min", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
