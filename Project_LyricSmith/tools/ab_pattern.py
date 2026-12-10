"""Delivery-pattern A/B pack (2026-12-10, guide v3.8): do small words sound right now?

  .venv311\\Scripts\\python.exe tools\\ab_pack.py --pattern-set --force-fresh --strict-dups ^
        --lyrics tests\\data\\ta_40.txt --lines 8 --voice-name test2 --tag pattern_ta --voice ta-IN-PallaviNeural

Columns (same lyrics, seed, voice, bpm; full SVC render each; hidden random order per line):
  A old default (no pattern flags)
  B A + --small-word-floor on --min-word-ms auto
  C B + --group-small on
Ratings: natural, clear_small_words, clear_important, rhythm_ok (1-5).
Hidden: pattern_metrics.json (per column: small-word median ms and % under 180 ms, from the score and
measured as audible ms in svc_final.wav) + ab_metrics.csv (as the final set; only when the columns
keep the same line times, else skipped with a note). Each column is cut with ITS OWN score's line times.
"""
import json, os, statistics, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ab_pack as ab                                                  # noqa: E402
import ab_final as af                                                 # noqa: E402

PATTERN_RATE = ab.PATTERN_RATE
_FLOOR = ["--small-word-floor", "on", "--min-word-ms", "auto"]
PATTERN_VARIANTS = [
    ("A", "old default (no pattern flags)", []),
    ("B", "A + small-word floor (level >= 2) + min word ms auto", _FLOOR),
    ("C", "B + group small word with the next content word", _FLOOR + ["--group-small", "on"]),
]
SEED_OFFSET = 17


def audible_ms(y, sr, score, small):
    """per small word: ms above (90th pct - 25 dB) inside its score span (5 ms frames)."""
    import diag_pattern as dp
    hop = int(sr * 0.005)
    n = len(y) // hop
    db = 20 * np.log10(np.sqrt(np.mean(y[:n * hop].reshape(n, hop) ** 2, 1)) + 1e-9)
    live = db[db > -80]
    thr = (np.percentile(live, 90) - 25) if len(live) else -60
    out = []
    for ln in score:
        for w in dp.words_of(ln):
            if dp.norm(w["word"]) in small or w["word"] in small:
                a = w["sy"][0]["start_s"]
                b = w["sy"][-1]["start_s"] + w["sy"][-1]["dur_s"]
                out.append(int((db[int(a / 0.005):int(b / 0.005)] > thr).sum() * 5))
    return out


def stat(v):
    return {"n": len(v), "median_ms": round(statistics.median(v)) if v else None,
            "under_180_pct": round(100 * sum(x < 180 for x in v) / len(v), 1) if v else None}


def pattern_metrics(tags, lang, scores, audio_sr):
    import diag_pattern as dp
    small = dp.load_small_words(lang)
    out = {}
    for vid, vt in tags.items():
        sp = os.path.join(ROOT, "out", vt, f"score_{vt}.json")
        if not os.path.isfile(sp):
            continue
        sm = dp.run(sp, lang, name=vt, quiet=True)
        col = {"score_small_eff": {"median_ms": sm["small"]["median"], "under_180_pct": sm["small"]["under180"],
                                   "n": sm["small"]["n"]},
               "score_ratio_small_normal": sm["ratio_small_normal"]}
        y, sr = audio_sr.get(vid, (None, None))
        if y is not None:
            col["audible_small"] = stat(audible_ms(y, sr, scores[vid], small))
        out[vid] = col
    return out


def same_line_times(scores, tol=0.05):
    ref = next(iter(scores.values()))
    for sc in scores.values():
        if len(sc) != len(ref):
            return False
        for a, b in zip(sc, ref):
            if abs(a["syllables"][0]["start_s"] - b["syllables"][0]["start_s"]) > tol:
                return False
    return True


def pattern_main(a, tag, extra):
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    from lyricsmith.word_pattern import song_lang
    pack = os.path.join(ROOT, "out", "ab", tag)
    os.makedirs(pack, exist_ok=True)
    if not a.lyrics or not a.voice_name:
        print("--pattern-set needs --lyrics and --voice-name"); return 1
    a._lyr = a.lyrics
    if a.lines > 0:
        a._lyr = os.path.join(pack, "lyrics.txt")
        print(f"first {ab.trim_lyrics(a.lyrics, a.lines, a._lyr)} lyric lines -> {a._lyr}")
    tags = {vid: af.render(a, tag, vid, fl, extra) for vid, _, fl in PATTERN_VARIANTS}
    scores, audio, raw, rjs = {}, {}, {}, {}
    for vid, vt in tags.items():
        with open(os.path.join(ROOT, "out", vt, f"score_{vt}.json"), encoding="utf-8") as f:
            scores[vid] = [ln for ln in json.load(f) if ln.get("syllables")]
        p = os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav")
        if os.path.isfile(p):
            y, sr = jb.read_wav_mono(p)
            raw[vid] = (np.asarray(y, float), sr)
            audio[vid] = jb.resample(y, sr, ab.SR)
        else:
            audio[vid] = None
        try:
            with open(os.path.join(ROOT, "out", "svc_work", vt, "render.json"), encoding="utf-8") as f:
                rjs[vid] = json.load(f)
        except (OSError, ValueError):
            rjs[vid] = {}
    lang = song_lang(scores["A"])
    ids = [v for v, _, _ in PATTERN_VARIANTS]
    order = ab.blind_order(len(scores["A"]), ids, a.seed + SEED_OFFSET)
    cols = [(f"v{i + 1}", str(i + 1)) for i in range(len(ids))]
    chunks = {v: line_chunks(scores[v], len(audio[v]) / ab.SR) for v in ids if audio[v] is not None}
    rows, key, dups = [], {}, []
    for k, ln in enumerate(scores["A"], 1):
        clips = {v: (None if audio[v] is None else
                     audio[v][int(chunks[v][k - 1][0] * ab.SR):int(chunks[v][k - 1][1] * ab.SR)]) for v in ids}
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
    meta = {"mode": "pattern-set (blind)", "voice": rjs.get("A", {}).get("voice"), "seed": a.seed,
            "lines": len(scores["A"]), "duplicates": [list(d) for d in dups]}
    ab.write_html(os.path.join(pack, "index.html"), rows, meta, cols, PATTERN_RATE, ab.key_html(scores["A"]))
    ab.write_csv(os.path.join(pack, "ab.csv"), rows, PATTERN_RATE)
    pm = pattern_metrics(tags, lang, scores, raw)
    with open(os.path.join(pack, "pattern_metrics.json"), "w", encoding="utf-8") as f:
        json.dump({"lang": lang, "columns": pm,
                   "note": "hidden: open only after rating. score = dur_s x gate; audible = ms above "
                           "(90th pct - 25 dB) in svc_final.wav inside the word's score span"},
                  f, ensure_ascii=False, indent=2)
    summ = {}
    if a.no_metrics:
        pass
    elif same_line_times(scores):
        summ = af.write_metrics(pack, tag, dict(tags), scores["A"], tags["A"])
    else:
        print("ab_metrics.csv skipped: columns have different line times (a line got slower); "
              "pattern_metrics.json has the per-column numbers")
    with open(os.path.join(pack, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "rate": list(PATTERN_RATE), "stages": [list(c) for c in cols], "rows": rows,
                   "note": "variant names are in key.json - open it only after rating"},
                  f, ensure_ascii=False, indent=2)
    with open(os.path.join(pack, "key.json"), "w", encoding="utf-8") as f:
        json.dump({"key": key,
                   "variants": {v: f"{lab} [{' '.join(fl)}] tag {tags[v]}" for v, lab, fl in PATTERN_VARIANTS},
                   "metric_summary": summ}, f, ensure_ascii=False, indent=2)
    print(f"\n{len(scores['A'])} lines x {len(ids)} blind columns -> {pack}")
    if dups:
        print(f"{len(dups)} duplicate column pair(s) - see the warnings above")
        if a.strict_dups:
            return 2
    else:
        print("no duplicate columns (every pair differs by >= 1 % RMS on every line)")
    print(f"\nopen (PowerShell, in the project folder):  start {os.path.relpath(os.path.join(pack, 'index.html'), ROOT)}")
    return 0
