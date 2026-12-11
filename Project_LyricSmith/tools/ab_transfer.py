"""Pattern-transfer A/B pack (2026-12-11, guide v3.8): does human timing from a pattern sound better?

  .venv311\\Scripts\\python.exe tools\\ab_pack.py --transfer-set --force-fresh --strict-dups --voice-name test2 ^
        --tag pattern_xfer

Two parts, each 4 lines (--lines N), full SVC render per column (same seed, voice, svc seed):
  Tamil   tests\\data\\test_ta8.txt + patterns\\demo_ta.json (ta-IN-PallaviNeural)  columns A B C
  English tests\\data\\test_en8.txt + patterns\\demo_en.json (default English voice) columns D E F
  A / D  current default (rule timing)
  B / E  --pattern (timing from the pattern, pitch from our own melody rules)
  C / F  B + --pattern-pitch on (the pattern's notes: demo pattern only, test only)
--ta-lyrics/--ta-pattern/--en-lyrics/--en-pattern change the parts (keep patterns synthetic or private).
Blind: every line shows 3 columns in a hidden random order. Ratings: natural, clear_all, rhythm_ok,
robotic (1-5, 5 = very robotic), voice_ok (yes/no). Hidden ab_metrics.csv (from the scores): syllable
duration spread (std ms), % small words under 180 ms, holds on nedil, mean fit score, voice_ok.
Do not open ab_metrics.csv / key.json before rating.
"""
import csv, json, os, statistics, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ab_pack as ab                                                  # noqa: E402
import ab_final as af                                                 # noqa: E402

TRANSFER_RATE = ab.TRANSFER_RATE
SEED_OFFSET = 29
COLS = (("default (rule timing)", []), ("--pattern (own melody)", ["PAT"]),
        ("--pattern + --pattern-pitch on (pattern notes, test only)", ["PAT", "--pattern-pitch", "on"]))
PARTS = [  # lang, letters, lyrics, pattern, tts voice
    ("ta", "ABC", os.path.join("tests", "data", "test_ta8.txt"), os.path.join("patterns", "demo_ta.json"),
     "ta-IN-PallaviNeural"),
    ("en", "DEF", os.path.join("tests", "data", "test_en8.txt"), os.path.join("patterns", "demo_en.json"), None),
]


def variants(pattern):
    """[(letter offset, label, flags)] with the pattern path filled in."""
    out = []
    for k, (lab, fl) in enumerate(COLS):
        out.append((k, lab, [x for f in fl for x in (["--pattern", pattern] if f == "PAT" else [f])]))
    return out


def score_metrics(score, lang):
    """per column: syllable dur spread, small words under 180 ms, holds on nedil (from the score)."""
    from lyricsmith import word_pattern as wp
    try:
        small = wp.load_small_words(lang)
    except OSError:
        small = set()
    durs, small_ms, nedil_hold, n_hold = [], [], 0, 0
    for ln in score:
        sy = [e for e in ln["syllables"] if not str(e.get("t", "")).startswith("~")]
        durs += [1000 * e["dur_s"] for e in sy]
        for e in sy:
            held = e.get("style") == "hold" or e.get("speed", 2) >= 4
            n_hold += held
            nedil_hold += held and e.get("length") == "nedil"
        words = {}
        for e in ln["syllables"]:
            w = words.setdefault(e.get("wid"), [e.get("word", ""), 0.0])
            w[1] += 1000 * e["dur_s"] * e.get("gate", 1.0)
        small_ms += [ms_ for w, ms_ in words.values() if wp.norm(w) in small]
    return {"syllables": len(durs), "syl_dur_mean_ms": round(statistics.mean(durs)) if durs else None,
            "syl_dur_std_ms": round(statistics.pstdev(durs)) if durs else None,
            "small_words": len(small_ms),
            "small_under_180_pct": round(100 * sum(x < 180 for x in small_ms) / len(small_ms), 1) if small_ms else None,
            "holds": n_hold, "holds_on_nedil": nedil_hold}


def transfer_main(a, tag, extra):
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    pack = os.path.join(ROOT, "out", "ab", tag)
    os.makedirs(pack, exist_ok=True)
    if not a.voice_name:
        print("--transfer-set needs --voice-name"); return 1
    n_lines = a.lines if a.lines > 0 else 4
    parts = []
    for lang, letters, lyr, pat, voice in PARTS:
        lyr = getattr(a, f"{lang}_lyrics", None) or lyr
        pat = getattr(a, f"{lang}_pattern", None) or pat
        lyr, pat = os.path.join(ROOT, lyr), os.path.join(ROOT, pat)
        if not os.path.isfile(pat):
            print(f"{pat} missing: make it with tools\\extract_pattern.py --hand ... -o {pat}"); return 1
        parts.append((lang, letters, lyr, pat, voice))
    tags, scores, audio, rjs, labels, frep = {}, {}, {}, {}, {}, {}
    order_lines = []                                       # (part lang, line index in part, letters)
    for lang, letters, lyr, pat, voice in parts:
        a._lyr = os.path.join(pack, f"lyrics_{lang}.txt")
        print(f"{lang}: first {ab.trim_lyrics(lyr, n_lines, a._lyr)} lyric lines of {lyr} -> {a._lyr}")
        ex = (["--voice", voice] if voice else []) + extra
        for k, lab, fl in variants(os.path.relpath(pat, ROOT)):
            vid = letters[k]
            labels[vid] = (f"{lang}: {lab}", fl)
            vt = af.render(a, tag, vid, fl, ex)
            tags[vid] = vt
            sp = os.path.join(ROOT, "out", vt, f"score_{vt}.json")
            with open(sp, encoding="utf-8") as f:
                scores[vid] = [ln for ln in json.load(f) if ln.get("syllables")]
            fr = os.path.join(ROOT, "out", vt, f"fit_report_{vt}.json")
            if os.path.isfile(fr):
                with open(fr, encoding="utf-8") as f:
                    frep[vid] = json.load(f)
            p = os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav")
            audio[vid] = jb.resample(*jb.read_wav_mono(p), ab.SR) if os.path.isfile(p) else None
            try:
                with open(os.path.join(ROOT, "out", "svc_work", vt, "render.json"), encoding="utf-8") as f:
                    rjs[vid] = json.load(f)
            except (OSError, ValueError):
                rjs[vid] = {}
        order_lines += [(lang, i, letters) for i in range(len(scores[letters[0]]))]
    blind = ab.blind_order(len(order_lines), ["x", "y", "z"], a.seed + SEED_OFFSET)
    chunks = {v: line_chunks(scores[v], len(audio[v]) / ab.SR) for v in scores if audio[v] is not None}
    cols = [(f"v{i + 1}", str(i + 1)) for i in range(3)]
    rows, key, dups, text_lines = [], {}, [], []
    for k, (lang, i, letters) in enumerate(order_lines, 1):
        ids = list(letters)
        perm = {"x": ids[0], "y": ids[1], "z": ids[2]}
        clips = {v: (None if audio[v] is None else
                     audio[v][int(chunks[v][i][0] * ab.SR):int(chunks[v][i][1] * ab.SR)]) for v in ids}
        for x, y_, d in ab.duplicate_columns(clips):
            dups.append((k, x, y_, d))
            print(f"WARNING: line {k}: columns {x} and {y_} are the same (diff {100 * d:.2f} %): "
                  f"{ab.duplicate_reason(rjs.get(x, {}), rjs.get(y_, {}))}")
        ln = scores[letters[0]][i]
        text_lines.append(ln)
        for j, slot in enumerate(blind[k]):
            vid = perm[slot]
            st = f"v{j + 1}"
            name = f"{k:02d}_{st}.wav"
            row = {"line": k, "text": ab.line_text(ln), "stage": st, "file": None}
            clip = clips.get(vid)
            if clip is not None and len(clip) and np.abs(clip).max() > 1e-6:
                clip, info = ab.loud_match(clip)
                ab.write_wav16(os.path.join(pack, name), clip)
                row.update(info, file=name)
            rows.append(row)
            key[f"{k}|{st}"] = vid
    meta = {"mode": "transfer-set (blind)", "seed": a.seed, "lines": len(order_lines),
            "parts": [f"{lang} {letters}" for lang, letters, *_ in parts], "duplicates": [list(d) for d in dups]}
    ab.write_html(os.path.join(pack, "index.html"), rows, meta, cols, TRANSFER_RATE, ab.key_html(text_lines))
    ab.write_csv(os.path.join(pack, "ab.csv"), rows, TRANSFER_RATE)
    mrows = []
    for lang, letters, *_ in parts:
        for vid in letters:
            m = score_metrics(scores[vid], lang)
            fr = frep.get(vid)
            mrows.append({"variant": vid, "lang": lang, **m,
                          "fit_mean": fr["mean_score"] if fr else "", "refused_lines": fr["refused"] if fr else "",
                          "voice_ok": rjs.get(vid, {}).get("voice_ok")})
    with open(os.path.join(pack, "ab_metrics.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(mrows[0]))
        w.writeheader(); w.writerows(mrows)
    with open(os.path.join(pack, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "rate": list(TRANSFER_RATE), "stages": [list(c) for c in cols], "rows": rows,
                   "note": "variant names are in key.json - open it only after rating"}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(pack, "key.json"), "w", encoding="utf-8") as f:
        json.dump({"key": key, "variants": {v: f"{lab} [{' '.join(fl)}] tag {tags[v]}" for v, (lab, fl) in labels.items()},
                   "metrics": mrows}, f, ensure_ascii=False, indent=2)
    print(f"\n{len(order_lines)} lines x 3 blind columns -> {pack}  (hidden: ab_metrics.csv, key.json)")
    if dups:
        print(f"{len(dups)} duplicate column pair(s) - see the warnings above")
        if a.strict_dups:
            return 2
    else:
        print("no duplicate columns (every pair differs by >= 1 % RMS on every line)")
    print(f"check: .venv311\\Scripts\\python.exe tools\\diag_voice.py --packs {tag}")
    print(f"open (PowerShell, in the project folder):  start {os.path.relpath(os.path.join(pack, 'index.html'), ROOT)}")
    return 0
