"""Final flow A/B pack (2026-12-10): which flow sounds natural AND clear, with one voice?

  .venv311\\Scripts\\python.exe tools\\ab_pack.py --final-set --force-fresh --lyrics tests\\data\\ta_40.txt --lines 8 ^
        --voice-name test2 --tag final_ta --voice ta-IN-PallaviNeural

Columns (same lyrics, seed, svc seed, voice, bpm; hidden random order per line):
  A raw TTS (speech reference)            B WORLD -> Seed-VC, onset 0.4 + mix 0.15, focus off, expression off
  C B with --svc-source raw               D C + focus 0.7
  E B + focus 0.7                         F the better of D / E by metrics + light expression
  G SVC only (no clarity, no expression)
Ratings: natural, clear_important, clear_all, robotic (1-5, 5 = very robotic), voice_ok (yes/no), notes.
Hidden metrics -> ab_metrics.csv (word MFCC-DTW vs raw TTS, burst kept, V/UV flips + speaker similarity,
f0 error vs the melody, chunk level jumps, fallback / cache / voice_ok flags). No whisper for Tamil.
"""
import csv, json, math, os, subprocess, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ab_pack as ab                                                  # noqa: E402

FINAL_RATE = ab.FINAL_RATE
_BASE = ["--focus", "off", "--expression", "off", "--onset-blend", "0.4", "--clarity-mix", "0.15"]
_FOCUS = ["--focus", "on", "--focus-strength", "0.7", "--expression", "off", "--onset-blend", "0.4",
          "--clarity-mix", "0.15"]
FINAL_VARIANTS = [
    ("B", "WORLD -> Seed-VC, onset 0.4 + mix 0.15 (preset without focus / expression)", _BASE),
    ("C", "B with --svc-source raw (raw TTS -> Seed-VC -> one WORLD pitch pass)", _BASE + ["--svc-source", "raw"]),
    ("D", "C + focus 0.7", _FOCUS + ["--svc-source", "raw"]),
    ("E", "B + focus 0.7", _FOCUS),
    ("G", "SVC only (no clarity, no expression)",
     ["--focus", "off", "--expression", "off", "--onset-blend", "0", "--clarity-mix", "0"]),
]
F_LABEL = "better of D/E (metrics) + light expression on held vowels"


def f_flags(winner):
    """F = the winner's flags with light expression (held-vowel scoop / drift only)."""
    fl = dict(FINAL_VARIANTS_BY_ID)[winner]
    out, k = [], 0
    while k < len(fl):
        if fl[k] == "--expression":
            out += ["--expression", "light"]; k += 2; continue
        out.append(fl[k]); k += 1
    return out


FINAL_VARIANTS_BY_ID = [(v, fl) for v, _, fl in FINAL_VARIANTS]


def pick_winner(rows):
    """rows of diag_stages report.csv for stages D and E -> ('D' | 'E', why). Lower mean word DTW wins;
    within 2 % the higher burst-kept share decides (clear consonants), then D (one vocoder pass)."""
    s = {}
    for v in ("D", "E"):
        rs = [r for r in rows if r["stage"] == v]
        if not rs:
            continue
        bk = [int(r["burst_kept"]) for r in rs if r.get("burst_kept") not in ("", None)]
        s[v] = (float(np.mean([float(r["dtw"]) for r in rs])), float(np.mean(bk)) if bk else 0.0)
    if len(s) < 2:
        return (next(iter(s)) if s else "E"), "only one of D/E rendered"
    (dd, bd), (de, be) = s["D"], s["E"]
    if abs(dd - de) > 0.02 * min(dd, de):
        w = "D" if dd < de else "E"
        return w, f"word DTW D {dd:.3f} vs E {de:.3f} (lower = closer to the TTS words)"
    w = "D" if bd >= be else "E"
    return w, f"DTW within 2 % (D {dd:.3f}, E {de:.3f}); burst kept D {100 * bd:.0f} % vs E {100 * be:.0f} %"


def render(a, tag, vid, flags, extra):
    vt = f"{tag}_{vid}"
    fresh = ["--no-cache"] if a.force_fresh else []
    cmd = [sys.executable, "-m", "lyricsmith.main", "--lyrics", os.path.abspath(a._lyr), "--renderer", "svc",
           "--voice-name", a.voice_name, "--tag", "_" + vt, "--seed", str(a.seed)] + flags + fresh + extra
    done = os.path.isfile(os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav"))
    if a.reuse and done and not a.force_fresh:
        print(f"{vid}: reuse out/svc_work/{vt}")
        return vt
    print(f"\n=== {vid}\nrender:", " ".join(cmd), flush=True)
    if subprocess.run(cmd, cwd=ROOT).returncode:
        print(f"{vid}: render failed, column missing")
    return vt


def voice_metrics(tags, score, base_tag):
    """per column per line: speaker similarity (CAMPPlus, CPU), median f0, error vs the melody
    (column B's WORLD vocal x pitch-match semitones), octave-off frames; per column: level jump between
    chunks of the final vocal vs its source, fallback chunks, cache hits, voice_ok."""
    import voice_check as vc
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    W = os.path.join(ROOT, "out", "svc_work")
    dry_b, sr_b = jb.read_wav_mono(os.path.join(W, base_tag, "dry_world.wav"))
    spans = line_chunks(score, len(dry_b) / sr_b)
    out = {}
    for vid, vt in tags.items():
        p = os.path.join(W, vt, "svc_final.wav")
        if not os.path.isfile(p):
            continue
        rj = json.load(open(os.path.join(W, vt, "render.json"), encoding="utf-8"))
        res = json.load(open(os.path.join(W, vt, "result.json"), encoding="utf-8"))
        y, sr = jb.read_wav_mono(p)
        semi = float(rj.get("semitone") or 0)
        sims = vc.speaker_sims([(p, s0, s1) for s0, s1 in spans], rj["ref_wav"]) if rj.get("ref_wav") else \
            [None] * len(spans)
        src, ssr = jb.read_wav_mono(os.path.join(W, vt, "dry_world.wav"))
        first = sorted((c for c in res.get("chunks", []) if not c.get("retry_line") and not c.get("gate_retry")),
                       key=lambda c: c["start_s"])

        def db(x):
            return 10 * math.log10(float(np.mean(np.asarray(x, float) ** 2)) + 1e-12)
        offs = [db(y[int(c["start_s"] * sr):int(c["end_s"] * sr)]) - db(src[int(c["start_s"] * ssr):int(c["end_s"] * ssr)])
                for c in first]
        jump = max((abs(offs[k] - offs[k - 1]) for k in range(1, len(offs))), default=0.0)
        col = {"level_jump_db": round(jump, 1), "fallback_chunks": len(rj.get("fallback_chunks") or []),
               "cache_hits": (rj.get("cache") or {}).get("hits"), "voice_ok": rj.get("voice_ok"), "lines": {}}
        for k, ((s0, s1), sim) in enumerate(zip(spans, sims), 1):
            f0, octp = vc.median_f0(y[int(s0 * sr):int(s1 * sr)], sr, octave_pct=True)
            e = vc.median_f0(dry_b[int(s0 * sr_b):int(s1 * sr_b)], sr_b)
            exp = e * 2 ** (semi / 12) if e else 0
            col["lines"][k] = {"spk_sim": None if sim is None else round(sim, 3), "f0": round(f0, 1),
                               "f0_err_st": round(12 * math.log2(f0 / exp), 2) if f0 and exp else "",
                               "oct_pct": round(octp, 1)}
        out[vid] = col
    return out


def write_metrics(pack, tag, tags, score, base_tag):
    """ab_metrics.csv = word metrics (diag_stages) + voice metrics, one row per column x line."""
    import diag_stages as dg
    extra = [f"{v}={t}" for v, t in tags.items()]
    dg.main(["--lang", tag, "--base", base_tag, "--extra", *extra])
    with open(os.path.join(ROOT, "out", "diag", tag, "report.csv"), encoding="utf-8-sig") as f:
        rep = list(csv.DictReader(f))
    vm = voice_metrics(tags, score, base_tag)
    groups = {}
    for r in rep:
        if r["stage"] in tags:
            groups.setdefault((r["stage"], int(r["line"])), []).append(r)
    cols = ["variant", "line", "words", "dtw_mean", "burst_kept_pct", "vuv_flips_mean", "spk_sim", "f0",
            "f0_err_st", "oct_pct", "level_jump_db", "fallback_chunks", "cache_hits", "voice_ok"]
    rows = []
    for (v, ln), rs in sorted(groups.items()):
        bk = [int(r["burst_kept"]) for r in rs if r["burst_kept"] != ""]
        m = vm.get(v, {})
        lm = m.get("lines", {}).get(ln, {})
        rows.append({"variant": v, "line": ln, "words": len(rs),
                     "dtw_mean": round(float(np.mean([float(r["dtw"]) for r in rs])), 3),
                     "burst_kept_pct": round(100 * float(np.mean(bk)), 1) if bk else "",
                     "vuv_flips_mean": round(float(np.mean([int(r["vuv_flips"]) for r in rs])), 2),
                     **lm, **{k: m.get(k) for k in ("level_jump_db", "fallback_chunks", "cache_hits", "voice_ok")}})
    with open(os.path.join(pack, "ab_metrics.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)
    summ = {}
    for v in sorted({r["variant"] for r in rows}):
        R = [r for r in rows if r["variant"] == v]
        num = lambda k: [float(r[k]) for r in R if r.get(k) not in ("", None)]   # noqa: E731
        summ[v] = {"dtw": round(float(np.mean(num("dtw_mean"))), 3),
                   "burst_kept_pct": round(float(np.mean(num("burst_kept_pct"))), 1) if num("burst_kept_pct") else None,
                   "vuv_flips": round(float(np.mean(num("vuv_flips_mean"))), 2),
                   "spk_sim": round(float(np.median(num("spk_sim"))), 3) if num("spk_sim") else None,
                   "f0_err_st_abs": round(float(np.median(np.abs(num("f0_err_st")))), 2) if num("f0_err_st") else None,
                   "oct_pct_max": max(num("oct_pct"), default=None),
                   "level_jump_db": R[0].get("level_jump_db"), "fallback_chunks": R[0].get("fallback_chunks"),
                   "voice_ok": R[0].get("voice_ok")}
    print("metrics ->", os.path.join(pack, "ab_metrics.csv"))
    return summ


def final_main(a, tag, extra):
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    pack = os.path.join(ROOT, "out", "ab", tag)
    os.makedirs(pack, exist_ok=True)
    if not a.lyrics or not a.voice_name:
        print("--final-set needs --lyrics and --voice-name"); return 1
    a._lyr = a.lyrics
    if a.lines > 0:
        a._lyr = os.path.join(pack, "lyrics.txt")
        print(f"first {ab.trim_lyrics(a.lyrics, a.lines, a._lyr)} lyric lines -> {a._lyr}")
    tags = {vid: render(a, tag, vid, fl, extra) for vid, _, fl in FINAL_VARIANTS}
    base = tags["B"]
    with open(os.path.join(ROOT, "out", base, f"score_{base}.json"), encoding="utf-8") as f:
        score = [ln for ln in json.load(f) if ln.get("syllables")]
    # F: pick D or E by the word metric, then render it with light expression
    import diag_stages as dg
    dg.main(["--lang", tag + "_pick", "--base", base, "--extra", f"D={tags['D']}", f"E={tags['E']}"])
    with open(os.path.join(ROOT, "out", "diag", tag + "_pick", "report.csv"), encoding="utf-8-sig") as f:
        winner, why = pick_winner(list(csv.DictReader(f)))
    print(f"\nF = {winner} + light expression ({why})")
    tags["F"] = render(a, tag, "F", f_flags(winner), extra)
    labels = {v: lab for v, lab, _ in FINAL_VARIANTS}
    labels["F"] = f"{F_LABEL}: {winner} ({why})"
    flags = {v: fl for v, _, fl in FINAL_VARIANTS}
    flags["F"] = f_flags(winner)
    with open(os.path.join(ROOT, "out", "svc_work", base, "render.json"), encoding="utf-8") as f:
        render0 = json.load(f)
    tts = ab.default_tts_fn(render0)
    audio, rjs = {}, {}
    for vid, vt in tags.items():
        p = os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav")
        audio[vid] = jb.resample(*jb.read_wav_mono(p), ab.SR) if os.path.isfile(p) else None
        try:
            with open(os.path.join(ROOT, "out", "svc_work", vt, "render.json"), encoding="utf-8") as f:
                rjs[vid] = json.load(f)
        except (OSError, ValueError):
            rjs[vid] = {}
    print("\nflags each column really used (render.json):")
    for vid in sorted(rjs):
        r = rjs[vid]
        c = r.get("cache") or {}
        print(f"  {vid}: voice {r.get('tts_voice') or r.get('voice')}, semitone {r.get('semitone')}, source "
              f"{(r.get('source') or {}).get('kind')} sha {(r.get('source') or {}).get('sha_full')}, onset "
              f"{r.get('onset_blend')}, mix {r.get('clarity_mix')}, focus {(r.get('focus') or {}).get('strength')}, "
              f"onset search {r.get('onset_search', 'v1')}, gate {r.get('voice_gate', 'v1')}, level match "
              f"{bool(r.get('svc_level_match'))}, raw register {bool(r.get('svc_raw_register'))}, cache hits "
              f"{c.get('hits')}, fallback chunks {len(r.get('fallback_chunks') or [])}, voice_ok {r.get('voice_ok')}")
    total = max(len(v) for v in audio.values() if v is not None) / ab.SR
    chunks = line_chunks(score, total)
    ids = ["A", "B", "C", "D", "E", "F", "G"]
    order = ab.blind_order(len(score), ids, a.seed + 11)
    cols = [(f"v{i + 1}", str(i + 1)) for i in range(len(ids))]
    rows, key, dups = [], {}, []
    for k, (ln, (t0, t1)) in enumerate(zip(score, chunks), 1):
        clips = {v: (None if audio.get(v) is None else audio[v][int(t0 * ab.SR):int(t1 * ab.SR)]) for v in tags}
        got = tts(ln) if tts else None
        clips["A"] = None if got is None else jb.resample(np.asarray(got[0], float), got[1], ab.SR)
        for x, y_, d in ab.duplicate_columns(clips):
            dups.append((k, x, y_, d))
            print(f"WARNING: line {k}: columns {x} and {y_} are the same (diff {100 * d:.2f} %): "
                  f"{ab.duplicate_reason(rjs.get(x, {}), rjs.get(y_, {}))}")
        for i, vid in enumerate(order[k]):
            clip = clips.get(vid)
            st = f"v{i + 1}"
            name = f"{k:02d}_{st}.wav"
            row = {"line": k, "text": ab.line_text(ln), "stage": st, "file": None}
            if clip is not None and len(clip) and np.abs(clip).max() > 1e-6:
                clip, info = ab.loud_match(clip)
                ab.write_wav16(os.path.join(pack, name), clip)
                row.update(info, file=name)
            rows.append(row)
            key[f"{k}|{st}"] = vid
    meta = {"mode": "final-set (blind)", "voice": render0.get("voice"), "seed": a.seed, "lines": len(score),
            "note": "one column is the plain TTS speech: a different voice on purpose (the reference)",
            "duplicates": [list(d) for d in dups]}
    ab.write_html(os.path.join(pack, "index.html"), rows, meta, cols, FINAL_RATE, ab.key_html(score))
    ab.write_csv(os.path.join(pack, "ab.csv"), rows, FINAL_RATE)
    summ = {} if a.no_metrics else write_metrics(pack, tag, {v: t for v, t in tags.items()}, score, base)
    with open(os.path.join(pack, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "rate": list(FINAL_RATE), "stages": [list(c) for c in cols], "rows": rows,
                   "note": "variant names are in key.json - open it only after rating"},
                  f, ensure_ascii=False, indent=2)
    with open(os.path.join(pack, "key.json"), "w", encoding="utf-8") as f:
        json.dump({"key": key, "f_pick": {"winner": winner, "why": why},
                   "variants": {"A": "raw TTS", **{v: f"{labels[v]} [{' '.join(flags[v])}] tag {tags[v]}"
                                                   for v in tags}},
                   "metric_summary": summ}, f, ensure_ascii=False, indent=2)
    print(f"\n{len(score)} lines x {len(ids)} blind columns -> {pack}")
    if dups:
        print(f"{len(dups)} duplicate column pair(s) - see the warnings above")
        if a.strict_dups:
            return 2
    else:
        print("no duplicate columns (every pair differs by >= 1 % RMS on every line)")
    print(f"\nopen (PowerShell, in the project folder):  start {os.path.relpath(os.path.join(pack, 'index.html'), ROOT)}")
    print(f"rate in the page, press 'Save ratings', put ab.csv in {pack}")
    return 0
