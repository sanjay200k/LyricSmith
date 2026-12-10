"""Stage diagnosis: WHERE does a word lose its clarity? (no speech recognition: works for Tamil)

  .venv311\\Scripts\\python.exe tools\\diag_stages.py --lang ta --base focus_ta_B [--extra H=focus_ta_H ...]
  .venv311\\Scripts\\python.exe tools\\diag_stages.py --lang en --base focus_en_B

For every line of the song rendered under out\\svc_work\\<base>\\ (score from out\\<base>\\):
  S0 raw edge-tts (the reference)                vocal_renderer.tts_for_line
  S1 WORLD stretch + pitch only (no expression)  render_line, onset fix (+ geminate fix if --geminate)
  S2 S1 + expression (expression.json)           same, with xp.Expr
  S3 after SVC (Seed-VC output, before repairs)  out\\svc_work\\<base>\\svc_out.wav
  S4 after onset blend + clarity mix + gate      out\\svc_work\\<base>\\svc_final.wav
  extra NAME=TAG                                 out\\svc_work\\<TAG>\\svc_final.wav (A/B variants)
Per word (S0 words from the edge-tts word times; later stages from the score times) vs S0:
  dtw (pitch-normalised MFCC-DTW), onset_ratio, burst_kept, vuv_flips  (lyricsmith/word_metrics.py)
Writes out\\diag\\<lang>\\report.csv, summary.txt, audio per stage (out\\diag\\<lang>\\<stage>\\LL.wav)
and, with extras, ab_metrics.csv rows (variant means).
"""
import argparse, csv, json, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_song as ms                                             # noqa: E402
import expression as xp                                            # noqa: E402
from lyricsmith import vocal_renderer as vr, word_metrics as wm    # noqa: E402
from lyricsmith.renderers import job as jb                         # noqa: E402

SR = vr.SR
PRE, POST = 0.10, 0.03          # word window in the sung stages: first syllable - 100 ms .. end + 30 ms
STAGES = ["S0w", "S1", "S2", "S3", "S4"]
NAMES = {"S0w": "WORLD vocoder only", "S1": "WORLD stretch+pitch", "S2": "expression", "S3": "Seed-VC", "S4": "onset blend + clarity mix"}


def words_of(line):
    out, seen = [], {}
    for e in line["syllables"]:
        if e["wid"] not in seen:
            seen[e["wid"]] = len(out)
            out.append([e["word"], e["start_s"], e["start_s"] + e["dur_s"]])
        else:
            w = out[seen[e["wid"]]]
            w[2] = max(w[2], e["start_s"] + e["dur_s"])
    return out


def song_audio(path, n):
    y, sr = jb.read_wav_mono(path)
    return jb.fit_length(jb.resample(y, sr, SR), n)


def cut(y, a, b, sr=SR):
    return np.asarray(y[max(0, int(a * sr)):max(0, int(b * sr))], dtype=np.float64)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", required=True, help="label: ta / en (folder out\\diag\\<lang>)")
    ap.add_argument("--base", required=True, help="SVC render tag of today's pipeline (S3/S4 + score)")
    ap.add_argument("--extra", nargs="*", default=[], help="NAME=TAG: svc_final.wav of other renders")
    ap.add_argument("--geminate", action="store_true", help="S1/S2 with the geminate fix")
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "diag"))
    a = ap.parse_args(argv)
    ms.utf8_console()
    od = os.path.join(a.out, a.lang)
    sc_path = os.path.join(ROOT, "out", a.base, f"score_{a.base}.json")
    wd = os.path.join(ROOT, "out", "svc_work", a.base)
    with open(sc_path, encoding="utf-8") as f:
        score = [ln for ln in json.load(f) if ln.get("syllables")]
    with open(os.path.join(wd, "render.json"), encoding="utf-8") as f:
        rj = json.load(f)
    voice, octave, cap = rj["voice"], rj.get("octave") or 0, rj.get("stretch_cap")
    n_song = int((max(e["start_s"] + e["dur_s"] for ln in score for e in ln["syllables"]) + 2.5) * SR)
    stage_song = {"S3": song_audio(os.path.join(wd, "svc_out.wav"), n_song),
                  "S4": song_audio(os.path.join(wd, "svc_final.wav"), n_song)}
    extras = []
    for x in a.extra:
        name, tag = x.split("=", 1)
        p = os.path.join(ROOT, "out", "svc_work", tag, "svc_final.wav")
        if not os.path.isfile(p):
            print(f"extra {name}: {p} missing, skipped"); continue
        stage_song[name] = song_audio(p, n_song)
        extras.append(name)
    stages = STAGES + extras
    from lyricsmith import tamil_preset as tp
    if not a.geminate and tp.detect([ln.get("text", "") for ln in score]):
        a.geminate = True                                          # same as the Tamil preset
    cfg = xp.load_config(xp.CONFIG)[0]
    rows = []
    for li, line in enumerate(score):
        words = [w for w, _ in vr.line_words(line)]
        syls = [e for _, sy in vr.line_words(line) for e in sy]
        x, marks, akey = vr.tts_for_line(" ".join(words), voice, syls, cap)
        spans0 = vr.align_words(marks, words, len(x) / SR)
        audio = {"S0": (x, 0.0)}
        f0, sp, ap = vr.analyse(x, akey)                            # calibration: vocoder only, no edit
        audio["S0w"] = (vr.pw.synthesize(f0, sp, ap, SR, vr.FP)[:len(x)], 0.0)
        for st, ex in (("S1", None), ("S2", xp.Expr(cfg, 1))):
            y, t0, _ = vr.render_line(line, voice, octave, 0.0, np.random.default_rng(1), ex, True, cap,
                                      a.geminate, vr.new_gem_stats() if a.geminate else None)
            audio[st] = (y, t0)
        ws = words_of(line)
        l0 = min(w[1] for w in ws) - 0.25
        l1 = max(w[2] for w in ws) + 0.35
        for st in stages[3:]:
            audio[st] = (cut(stage_song[st], l0, l1), l0)
        for st, (y, t0) in audio.items():
            os.makedirs(os.path.join(od, st), exist_ok=True)
            jb.write_wav_mono(os.path.join(od, st, f"{li + 1:02d}.wav"), y / (np.abs(y).max() + 1e-9) * 0.9, SR)
        for wi, ((w, s, e), (a0, b0)) in enumerate(zip(ws, spans0)):
            ref = cut(x, a0, b0)
            for st in stages:
                y, t0 = audio[st]
                seg = cut(y, a0, b0) if st == "S0w" else cut(y, s - PRE - t0, e + POST - t0)
                if len(ref) < 512 or len(seg) < 512:
                    continue
                m = wm.word_metrics(ref, seg, SR)
                rows.append({"line": li + 1, "word": w, "stage": st, "dtw": round(m["dtw"], 3),
                             "onset_ratio": round(m["onset_ratio"], 3) if np.isfinite(m["onset_ratio"]) else "",
                             "burst_kept": "" if m["burst_kept"] is None else int(m["burst_kept"]),
                             "vuv_flips": m["vuv_flips"]})
        print(f"  line {li + 1}/{len(score)} measured")
    os.makedirs(od, exist_ok=True)
    with open(os.path.join(od, "report.csv"), "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.DictWriter(f, ["line", "word", "stage", "dtw", "onset_ratio", "burst_kept", "vuv_flips"])
        wr.writeheader(); wr.writerows(rows)
    text = summarize(rows, stages, a)
    with open(os.path.join(od, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    means = stage_means(rows, stages)
    with open(os.path.join(od, "stage_means.json"), "w", encoding="utf-8") as f:
        json.dump(means, f, ensure_ascii=False, indent=2)
    print("wrote", os.path.join(od, "report.csv"), "+ summary.txt + stage_means.json")


def stage_means(rows, stages):
    out = {}
    for st in stages:
        r = [x for x in rows if x["stage"] == st]
        bk = [x["burst_kept"] for x in r if x["burst_kept"] != ""]
        orr = [x["onset_ratio"] for x in r if x["onset_ratio"] != ""]
        out[st] = {"words": len(r), "dtw": round(float(np.mean([x["dtw"] for x in r])), 3) if r else None,
                   "onset_ratio": round(float(np.median(orr)), 3) if orr else None,
                   "burst_kept_pct": round(100 * float(np.mean(bk)), 1) if bk else None,
                   "burst_words": len(bk),
                   "vuv_flips": round(float(np.mean([x["vuv_flips"] for x in r])), 2) if r else None}
    return out


def summarize(rows, stages, a):
    means = stage_means(rows, stages)
    chain = ["S1", "S2", "S3", "S4"]
    L = [f"STAGE DIAGNOSIS  lang {a.lang}  base {a.base}  (vs S0 = raw edge-tts; lower dtw = closer)",
         "", f"{'stage':<8}{'what':<28}{'dtw':>7}{'onset ratio (median)':>22}{'burst kept':>12}{'vuv flips':>11}"]
    for st in stages:
        m = means[st]
        bk = f"{m['burst_kept_pct']}% of {m['burst_words']}" if m["burst_kept_pct"] is not None else "-"
        L.append(f"{st:<8}{NAMES.get(st, 'variant ' + st):<28}{m['dtw']:>7}{str(m['onset_ratio']):>22}{bk:>12}"
                 f"{m['vuv_flips']:>11}")
    L.append("")
    L.append("Mean loss added by each step of today's chain (S0 -> S1 -> S3 -> S4; S2 = expression, measured "
             "as S2 - S1 because today's Tamil chain feeds S1 to SVC):")
    steps = [("S0->S0w vocoder only", None, "S0w"), ("S0->S1 WORLD pass", None, "S1"), ("S1->S2 expression", "S1", "S2"),
             ("S1->S3 Seed-VC", "S1", "S3"), ("S3->S4 blend+mix", "S3", "S4")]
    worst = None
    for name, p, q in steps:
        d = means[q]["dtw"] - (means[p]["dtw"] if p else 0.0)
        bk = (means[q]["burst_kept_pct"] or 0) - ((means[p]["burst_kept_pct"] or 100) if p else 100)
        L.append(f"  {name:<22} dtw {d:+.3f}   burst kept {bk:+.1f} points")
        if name not in ("S1->S2 expression", "S0->S0w vocoder only") and (worst is None or d > worst[1]):
            worst = (name, d)
    L.append(f"\nMOST CLARITY LOST AT: {worst[0]} (dtw {worst[1]:+.3f})")
    L.append("Note: S0->S1 includes the change from speech to singing itself (longer vowels, new pitch),\n"
             "which no renderer can avoid; S0w (same TTS through WORLD, nothing changed) is the vocoder's own\n"
             "share. S1->S3 also includes the new voice colour (timbre) that Seed-VC is meant to add.")
    # which stage first loses each word: the chain step with the biggest dtw rise
    by = {}
    for r in rows:
        by.setdefault((r["line"], r["word"]), {})[r["stage"]] = r
    counts = {}
    first = []
    for (ln, w), d in by.items():
        if not all(s in d for s in ("S1", "S3", "S4")):
            continue
        rise = {"WORLD": d["S1"]["dtw"], "Seed-VC": d["S3"]["dtw"] - d["S1"]["dtw"],
                "blend+mix": d["S4"]["dtw"] - d["S3"]["dtw"]}
        lost_burst = next((s for s in ("S1", "S3", "S4") if d[s]["burst_kept"] == 0), None)
        st = max(rise, key=rise.get)
        counts[st] = counts.get(st, 0) + 1
        first.append((d["S4"]["dtw"], ln, w, st, lost_burst))
    L.append("Words hurt most by: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda t: -t[1])))
    L.append("\nTOP 10 WORST WORDS at S4 (dtw, line, word, step with the biggest rise, first stage without burst):")
    for dt, ln, w, st, lb in sorted(first, reverse=True)[:10]:
        L.append(f"  {dt:6.3f}  line {ln}  {w:<14} {st:<10} {lb or '-'}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
