"""Listening pack: hear WHERE the words die. One wav per lyric line for each stage:

  1_tts       raw edge-tts speech (the exact text + voice the WORLD stage got)
  2_world     WORLD vocal (dry_world.wav, what Seed-VC receives)
  3_svc_raw   Seed-VC output as the worker wrote it (svc_out.wav)
  4_svc_final SVC vocal after onset blend / clarity mix / pause gate (svc_final.wav)

Every clip is loudness matched (-23 LUFS, peak <= -1 dBFS) so louder never sounds "clearer".
Writes out/ab/<T>/: LL_<stage>.wav, index.html (players + rating boxes + "Save ratings" -> ab.csv),
ab.csv (blank: line,text,stage,clear,voice,notes) and pack.json (what was rendered how).

  .venv311\\Scripts\\python.exe tools\\ab_pack.py --lyrics tests\\data\\ta_40.txt --lines 8 --voice-name test2 --tag ab_ta
  .venv311\\Scripts\\python.exe tools\\ab_pack.py --tag ab_ta --reuse          (no new render, no GPU)
  extra sing_world flags go after the known ones, e.g. ... --tag ab_ta --svc-quality fast --svc-fp16 off

Needs .venv311 (pyworld, edge-tts) + .venv_svs for the SVC render. The pure helpers run in every venv.
"""
import argparse, csv, html, json, os, subprocess, sys, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

SR = 44100
TARGET_LUFS = -23.0
PEAK_DB = -1.0
STAGES = [("1_tts", "raw TTS"), ("2_world", "WORLD"), ("3_svc_raw", "SVC raw"), ("4_svc_final", "SVC final")]
STAGE_FILES = {"2_world": "dry_world.wav", "3_svc_raw": "svc_out.wav", "4_svc_final": "svc_final.wav"}
RATE = ("clear", "voice")
ABL_RATE = ("natural", "clear")
FOCUS_RATE = ("natural", "clear_important", "clear_all")
FINAL_RATE = ("natural", "clear_important", "clear_all", "robotic", "voice_ok")
PATTERN_RATE = ("natural", "clear_small_words", "clear_important", "rhythm_ok")
TRANSFER_RATE = ("natural", "clear_all", "rhythm_ok", "robotic", "voice_ok")
YESNO = {"voice_ok"}                       # rated yes / no instead of 1-5
RATE_HELP = {
    RATE: "Rate <b>clear</b> (can you hear every word?) and <b>voice</b> (does it sound like the target singer?)",
    ABL_RATE: "Rate <b>natural</b> (human, not robotic? A = plain speech is the natural reference) and "
              "<b>clear</b> (can you hear every word?)",
    FOCUS_RATE: "Rate <b>natural</b> (human, not robotic?), <b>clear_important</b> (can you hear the "
                "<b>bold</b> key words?) and <b>clear_all</b> (every word). Columns are in a different, "
                "hidden order on every line: judge by ear only. One column is the plain TTS speech (the reference): "
                "it is a different voice on purpose",
    FINAL_RATE: "Rate <b>natural</b> (human?), <b>clear_important</b> (the <b>bold</b> key words), "
                "<b>clear_all</b> (every word), <b>robotic</b> (1 = not robotic, 5 = very robotic: higher is "
                "WORSE here) and <b>voice_ok</b> (yes = one singer, the target voice, no voice change inside "
                "the line). Columns are in a different, hidden order on every line: judge by ear only. One "
                "column is the plain TTS speech (the reference): it is a different voice on purpose",
    PATTERN_RATE: "Rate <b>natural</b> (human?), <b>clear_small_words</b> (can you hear the small words: "
                  "the, a, is, to / ஒரு, என், உன்னை ...?), <b>clear_important</b> (the <b>bold</b> key words) and "
                  "<b>rhythm_ok</b> (does the rhythm feel right, not rushed, not flat?). 1 = bad, 5 = good. "
                  "Columns are in a different, hidden order on every line: judge by ear only",
    TRANSFER_RATE: "Rate <b>natural</b> (human, like a real singer?), <b>clear_all</b> (can you hear every word?), "
                   "<b>rhythm_ok</b> (does the timing feel sung, not a flat grid, not rushed?), <b>robotic</b> "
                   "(1 = not robotic, 5 = very robotic: higher is WORSE here) and <b>voice_ok</b> (yes = one singer, "
                   "the target voice). 1 = bad, 5 = good. Columns are in a different, hidden order on every line: "
                   "judge by ear only",
}


# ---------- pure helpers ----------
def trim_lyrics(src, n, dst):
    """first n lyric lines of src -> dst (labels, blank lines and comments before them are kept)."""
    with open(src, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()
    out, k = [], 0
    for ln in lines:
        t = ln.strip()
        lyric = t and not t.startswith("#") and not (t.startswith("[") and t.endswith("]") and " " not in t)
        if lyric:
            if k >= n:
                break
            k += 1
        out.append(ln)
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out).rstrip() + "\n")
    return k


def loudness(y, sr=SR):
    """integrated LUFS (BS.1770); clips too short for 400 ms blocks -> RMS dBFS (close enough)."""
    y = np.asarray(y, dtype=np.float64)
    if len(y) >= int(0.45 * sr):
        from lyricsmith.audio_mixer import lufs
        v = float(lufs(y[None, :], sr))
        if np.isfinite(v) and v > -70:
            return v
    rms = np.sqrt(np.mean(y ** 2)) if len(y) else 0.0
    return 20 * np.log10(rms + 1e-12) - 0.691 if rms > 0 else -np.inf


def loud_match(y, sr=SR, target=TARGET_LUFS, peak_db=PEAK_DB):
    """-> (y scaled to target loudness, peak capped at peak_db, info dict)."""
    y = np.asarray(y, dtype=np.float64)
    before = loudness(y, sr)
    if not np.isfinite(before):
        return y, {"lufs_in": None, "lufs_out": None, "peak_capped": False}
    y = y * 10 ** ((target - before) / 20)
    peak, cap = np.abs(y).max(), 10 ** (peak_db / 20)
    capped = bool(peak > cap)
    if capped:
        y = y * cap / peak
    return y, {"lufs_in": round(before, 1), "lufs_out": round(loudness(y, sr), 1), "peak_capped": capped}


def write_wav16(path, y, sr=SR):
    q = (np.clip(np.asarray(y, dtype=np.float64), -1, 1) * 32767).round().astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes(q.tobytes())


def line_text(ln):
    from eval_svc import strip_markup
    return strip_markup(ln.get("text") or " ".join(s.get("t", "") for s in ln.get("syllables", [])
                                                     if s.get("t") != "~"))


def build_pack(score, stage_audio, tts_fn, out_dir, meta=None, stages=None, line_fns=None, rate=None):
    """score = list of lines; stage_audio = {stage: (y, sr) or None} for stages 2-4 (song timeline);
    tts_fn(line) -> (y, sr) or None (stage 1). Writes the wavs + index.html + ab.csv + pack.json.
    stages = [(id, label)] columns (default STAGES); line_fns = {id: fn(line) -> (y, sr) or None}
    for columns rendered per line (ablation); rate = the two 1-5 rating names (default clear, voice).
    -> list of rows {line, text, stage, file, lufs_in, lufs_out, peak_capped}."""
    cols = stages or STAGES
    line_fns = line_fns or {}
    rate = tuple(rate or RATE)
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    os.makedirs(out_dir, exist_ok=True)
    stages = {}
    for st, a in stage_audio.items():
        stages[st] = None if a is None else jb.resample(np.asarray(a[0], dtype=np.float64), a[1], SR)
    total = max([len(v) for v in stages.values() if v is not None] or [0]) / SR or 1e9
    sung = [ln for ln in score if any("start_s" in s for s in ln.get("syllables", []))]
    chunks = line_chunks(sung, total)
    rows, missing = [], sorted(s for s, v in stages.items() if v is None)
    for k, (ln, (a, b)) in enumerate(zip(sung, chunks), 1):
        text = line_text(ln)
        for st, _ in cols:
            if st in line_fns or st == "1_tts":
                fn = line_fns.get(st, tts_fn)
                try:
                    got = fn(ln) if fn else None
                except Exception as ex:                  # one failed variant must not kill the pack
                    print(f"  line {k} {st} failed: {type(ex).__name__}: {ex}")
                    got = None
                    missing.append(f"{st}@{k}")
                clip = None if got is None else jb.resample(np.asarray(got[0], dtype=np.float64), got[1], SR)
            else:
                y = stages.get(st)
                clip = None if y is None else y[int(a * SR):int(b * SR)]
            name = f"{k:02d}_{st}.wav"
            row = {"line": k, "text": text, "stage": st, "file": None}
            if clip is not None and len(clip) and np.abs(clip).max() > 1e-6:
                clip, info = loud_match(clip)
                write_wav16(os.path.join(out_dir, name), clip)
                row.update(info, file=name)
            rows.append(row)
    write_html(os.path.join(out_dir, "index.html"), rows, meta or {}, cols, rate)
    write_csv(os.path.join(out_dir, "ab.csv"), rows, rate)
    with open(os.path.join(out_dir, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta or {}, "missing_stages": missing, "target_lufs": TARGET_LUFS,
                   "stages": [list(c) for c in cols], "rate": list(rate), "rows": rows},
                  f, ensure_ascii=False, indent=2)
    return rows


def write_csv(path, rows, rate=None):
    rate = tuple(rate or RATE)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line", "text", "stage", *rate, "notes"])
        for r in rows:
            w.writerow([r["line"], r["text"], r["stage"], *([""] * len(rate)), ""])


def write_html(path, rows, meta, stages=None, rate=None, text_html=None):
    """text_html: {line: html of the lyric (e.g. key words in <b>)}; None = plain escaped text."""
    stages, rate = stages or STAGES, tuple(rate or RATE)
    r0, r1 = rate[0], rate[1]
    text_html = text_html or {}
    lines = {}
    for r in rows:
        lines.setdefault(r["line"], {"text": r["text"], "cells": {}})["cells"][r["stage"]] = r
    opts = "".join(f"<option>{v}</option>" for v in ["", 1, 2, 3, 4, 5])
    yn = "".join(f"<option>{v}</option>" for v in ["", "yes", "no"])
    head = "".join(f"<th>{html.escape(lab)}<br><small>{st}</small></th>" for st, lab in stages)
    body = []
    for k in sorted(lines):
        cells = []
        for st, _ in stages:
            r = lines[k]["cells"].get(st, {})
            if r.get("file"):
                audio = f'<audio controls preload="none" src="{html.escape(r["file"])}"></audio>'
            else:
                audio = '<span class="miss">missing</span>'
            sel = " ".join(f'{rn} <select data-k="{k}|{st}|{rn}">{yn if rn in YESNO else opts}</select>'
                           for rn in rate)
            cells.append(f'<td>{audio}<div class="r">{sel}</div></td>')
        txt = text_html.get(k) or html.escape(lines[k]["text"])
        body.append(f'<tr><td>{k}</td><td class="t">{txt}</td>{"".join(cells)}'
                    f'<td><textarea data-k="{k}|notes" rows="3"></textarea></td></tr>')
    info = html.escape(json.dumps(meta, ensure_ascii=False))
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>LyricSmith listening pack</title>
<style>
body{{font-family:system-ui,sans-serif;margin:1.5em;color:#222}}
table{{border-collapse:collapse}} td,th{{border:1px solid #ccc;padding:.4em;vertical-align:top}}
th{{background:#f3f3f3}} td.t{{max-width:18em}} audio{{width:13em}} .r{{font-size:.85em;margin-top:.3em}}
.miss{{color:#a00}} textarea{{width:14em}} small{{color:#666;font-weight:normal}} code{{font-size:.85em}}
</style></head><body>
<h1>Listening pack</h1>
<p>Same line, {len(stages)} versions, same loudness ({TARGET_LUFS:g} LUFS). {RATE_HELP.get(rate, "Rate")}
from 1 (bad) to 5 (good).
Ratings stay in this browser; press <b>Save ratings</b> to download <code>ab.csv</code> and put it in this folder.</p>
<p><button id="save">Save ratings (ab.csv)</button> <button id="clear">Clear ratings</button></p>
<table><tr><th>#</th><th>line</th>{head}<th>notes</th></tr>
{chr(10).join(body)}
</table>
<p><small>render: <code>{info}</code></small></p>
<script>
const KEY = "lyricsmith_ab_" + location.pathname;
const stages = {json.dumps([s for s, _ in stages])};
const RATES = {json.dumps(list(rate))};
const texts = {json.dumps({k: lines[k]["text"] for k in lines}, ensure_ascii=False)};
const saved = JSON.parse(localStorage.getItem(KEY) || "{{}}");
document.querySelectorAll("[data-k]").forEach(el => {{
  if (saved[el.dataset.k] !== undefined) el.value = saved[el.dataset.k];
  el.addEventListener("input", () => {{ saved[el.dataset.k] = el.value; localStorage.setItem(KEY, JSON.stringify(saved)); }});
}});
const q = s => '"' + String(s).replace(/"/g, '""') + '"';
document.getElementById("save").onclick = () => {{
  const out = ["line,text,stage," + RATES.join(",") + ",notes"];
  Object.keys(texts).forEach(k => stages.forEach(st => out.push([k, q(texts[k]), st,
    ...RATES.map(r => saved[k + "|" + st + "|" + r] || ""), q(saved[k + "|notes"] || "")].join(","))));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\\ufeff" + out.join("\\n") + "\\n"], {{type: "text/csv"}}));
  a.download = "ab.csv"; a.click();
}};
document.getElementById("clear").onclick = () => {{ if (confirm("Clear all ratings?")) {{ localStorage.removeItem(KEY); location.reload(); }} }};
</script></body></html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


# ---------- real run ----------
def ablation_main(a, tag):
    """--ablation: per line A-F rendered here (WORLD, .venv311), G sliced from out/svc_work/<from>/."""
    from lyricsmith import ablation as abl, tamil_preset as tp
    from lyricsmith.renderers import job as jb
    src = a.src.strip("_")
    sp = os.path.join(ROOT, "out", src, f"score_{src}.json")
    rj = os.path.join(ROOT, "out", "svc_work", src, "render.json")
    if not (os.path.isfile(sp) and os.path.isfile(rj)):
        print(f"need {sp} and {rj} (run ab_pack.py without --ablation first)"); return 1
    with open(sp, encoding="utf-8") as f:
        score = json.load(f)
    with open(rj, encoding="utf-8") as f:
        render = json.load(f)
    if a.lines > 0:
        score = [ln for ln in score if ln.get("syllables")][:a.lines]
    lang = tp.detect([line_text(ln) for ln in score])
    bx = a.b_expression if a.b_expression != "auto" else ("off" if lang else "on")
    voice, octave, cap = render["voice"], render.get("octave", -1), render.get("stretch_cap")
    print(f"ablation from {src}: {len(score)} lines, voice {voice}, octave {octave}, stretch cap {cap}, "
          f"B expression {bx} (lyrics: {lang or 'english'})")
    p = os.path.join(ROOT, "out", "svc_work", src, "svc_final.wav")
    audio = {"G_svc": jb.read_wav_mono(p) if os.path.isfile(p) else None}
    if audio["G_svc"] is None:
        print(f"WARNING: no SVC final ({p}): column G missing")
    pack = os.path.join(ROOT, "out", "ab", tag)
    meta = dict(mode="ablation", source=src, voice=voice, octave=octave, stretch_cap=cap,
                b_expression=bx, light_config="tools/expr_light.json", seed=a.seed, lang=lang)
    rows = build_pack(score, audio, None, pack, meta=meta, stages=abl.VARIANTS,
                      line_fns=abl.line_fns(voice, octave, cap, bx, a.seed), rate=ABL_RATE)
    n = len({r["line"] for r in rows})
    print(f"\n{n} lines x {len(abl.VARIANTS)} variants -> {pack}")
    print(f'\nopen:  start "" "{os.path.join(pack, "index.html")}"')
    print(f"rate natural + clear, press 'Save ratings', put ab.csv in {pack}")
    return 0


# ---------- focus set (blind A/B of the focus-clarity variants) ----------
# every variant = one SVC render of the same lines, same seed / voice / ref; flags given explicitly
FOCUS_VARIANTS = [
    ("B", "current best: preset, global onset blend 0.4 + clarity mix 0.15",
     ["--focus", "off", "--expression", "off", "--onset-blend", "0.4", "--clarity-mix", "0.15"]),
    ("G", "SVC only (no blend, no mix)",
     ["--focus", "off", "--expression", "off", "--onset-blend", "0", "--clarity-mix", "0"]),
    ("H", "single pass + focus 0.7",
     ["--focus", "on", "--focus-strength", "0.7", "--expression", "off", "--onset-blend", "0.4",
      "--clarity-mix", "0.15"]),
    ("I", "H + --svc-source raw",
     ["--focus", "on", "--focus-strength", "0.7", "--expression", "off", "--onset-blend", "0.4",
      "--clarity-mix", "0.15", "--svc-source", "raw"]),
    ("J", "H with focus 1.0",
     ["--focus", "on", "--focus-strength", "1.0", "--expression", "off", "--onset-blend", "0.4",
      "--clarity-mix", "0.15"]),
    ("K", "H + light expression (held vowels only)",
     ["--focus", "on", "--focus-strength", "0.7", "--expression", "light", "--onset-blend", "0.4",
      "--clarity-mix", "0.15"]),
]


def duplicate_columns(clips, rms_min=0.01):
    """{column: samples} of ONE line -> [(a, b, rel_rms_diff)] for pairs that are byte-identical or differ
    by less than rms_min (1 %) of a's RMS."""
    import hashlib
    ids = sorted(k for k, v in clips.items() if v is not None and len(v))
    out = []
    for n, a in enumerate(ids):
        for b in ids[n + 1:]:
            x, y = np.asarray(clips[a], np.float64), np.asarray(clips[b], np.float64)
            same = hashlib.sha256(x.tobytes()).digest() == hashlib.sha256(y.tobytes()).digest()
            m = min(len(x), len(y))
            d = float(np.sqrt(np.mean((x[:m] - y[:m]) ** 2)) / (np.sqrt(np.mean(x[:m] ** 2)) + 1e-12)) if m else 0.0
            if same or d < rms_min:
                out.append((a, b, 0.0 if same else round(d, 4)))
    return out


def duplicate_reason(ra, rb):
    """why two columns can sound the same: from their render.json dicts."""
    why = []
    ca, cb = (ra.get("cache") or {}), (rb.get("cache") or {})
    if ca.get("hits") and cb.get("hits"):
        why.append("both reused cached Seed-VC chunks")
    if (ra.get("source") or {}).get("sha") == (rb.get("source") or {}).get("sha"):
        why.append("same Seed-VC input")
    post = ("onset_blend", "clarity_mix", "focus", "svc_source")
    if all(ra.get(k) == rb.get(k) for k in post):
        why.append("same post-processing flags")
    else:
        why.append("flags differ but changed nothing on this line (e.g. no key word)")
    return "; ".join(why)


def blind_order(n_lines, ids, seed=7):
    """-> {line: [variant ids in the shown order]} (seeded, different per line)."""
    rng = np.random.default_rng(seed)
    return {k: [ids[i] for i in rng.permutation(len(ids))] for k in range(1, n_lines + 1)}


def key_html(score_lines):
    """{line: lyric html with the importance-map key words in <b>}."""
    from lyricsmith import importance as im
    tab = im.word_table(score_lines)
    return {r["line"] + 1: " ".join(f"<b>{html.escape(w['word'])}</b>" if w["class"] == "key"
                                    else html.escape(w["word"]) for w in r["words"]) for r in tab}


def focus_main(a, tag, extra):
    from lyricsmith.renderers import job as jb
    from lyricsmith.renderers.svc import line_chunks
    pack = os.path.join(ROOT, "out", "ab", tag)
    os.makedirs(pack, exist_ok=True)
    if not a.lyrics or not a.voice_name:
        print("--focus-set needs --lyrics and --voice-name"); return 1
    lyr = a.lyrics
    if a.lines > 0:
        lyr = os.path.join(pack, "lyrics.txt")
        print(f"first {trim_lyrics(a.lyrics, a.lines, lyr)} lyric lines -> {lyr}")
    tags = {}
    for vid, label, flags in FOCUS_VARIANTS:
        vt = f"{tag}_{vid}"
        tags[vid] = vt
        done = os.path.isfile(os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav"))
        if a.reuse and done and not a.force_fresh:
            print(f"{vid}: reuse out/svc_work/{vt}"); continue
        fresh = ["--no-cache"] if a.force_fresh else []
        cmd = [sys.executable, "-m", "lyricsmith.main", "--lyrics", os.path.abspath(lyr), "--renderer", "svc",
               "--voice-name", a.voice_name, "--tag", "_" + vt, "--seed", str(a.seed)] + flags + fresh + extra
        print(f"\n=== {vid}: {label}\nrender:", " ".join(cmd), flush=True)
        if subprocess.run(cmd, cwd=ROOT).returncode:
            print(f"{vid}: render failed, column missing")
    base = tags["B"]
    with open(os.path.join(ROOT, "out", base, f"score_{base}.json"), encoding="utf-8") as f:
        score = [ln for ln in json.load(f) if ln.get("syllables")]
    with open(os.path.join(ROOT, "out", "svc_work", base, "render.json"), encoding="utf-8") as f:
        render = json.load(f)
    tts = default_tts_fn(render)
    audio, rjs = {}, {}
    for vid, vt in tags.items():
        p = os.path.join(ROOT, "out", "svc_work", vt, "svc_final.wav")
        audio[vid] = jb.resample(*jb.read_wav_mono(p), SR) if os.path.isfile(p) else None
        try:
            with open(os.path.join(ROOT, "out", "svc_work", vt, "render.json"), encoding="utf-8") as f:
                rjs[vid] = json.load(f)
        except (OSError, ValueError):
            rjs[vid] = {}
    print("\nflags each column really used (render.json):")
    for vid, r in rjs.items():
        c = r.get("cache") or {}
        print(f"  {vid}: voice {r.get('tts_voice') or r.get('voice')}, semitone {r.get('semitone')}, "
              f"source {(r.get('source') or {}).get('kind')} sha {(r.get('source') or {}).get('sha')}, "
              f"onset {r.get('onset_blend')}, mix {r.get('clarity_mix')}, "
              f"focus {(r.get('focus') or {}).get('strength')}, fp16 {r.get('fp16')}, "
              f"cache hits {c.get('hits')}, fallback chunks {len(r.get('fallback_chunks') or [])}")
    for vid in ("G", "H", "I"):
        if vid in rjs:
            print(f"  Seed-VC input of {vid}: {(rjs[vid].get('source') or {}).get('kind')} "
                  f"(first 3 s sha {(rjs[vid].get('source') or {}).get('sha')})")
    total = max(len(v) for v in audio.values() if v is not None) / SR
    chunks = line_chunks(score, total)
    ids = ["A"] + [v for v, _, _ in FOCUS_VARIANTS]
    order = blind_order(len(score), ids, a.seed + 6)
    cols = [(f"v{i + 1}", str(i + 1)) for i in range(len(ids))]
    rows, key, dups = [], {}, []
    for k, (ln, (t0, t1)) in enumerate(zip(score, chunks), 1):
        line_clips = {v: (None if audio.get(v) is None else audio[v][int(t0 * SR):int(t1 * SR)])
                      for v in tags}
        for x, y_, d in duplicate_columns(line_clips):
            dups.append((k, x, y_, d))
            print(f"WARNING: line {k}: columns {x} and {y_} are the same (diff {100 * d:.2f} %): "
                  f"{duplicate_reason(rjs.get(x, {}), rjs.get(y_, {}))}")
        for i, vid in enumerate(order[k]):
            if vid == "A":
                got = tts(ln) if tts else None
                clip = None if got is None else jb.resample(np.asarray(got[0], float), got[1], SR)
            else:
                y = audio.get(vid)
                clip = None if y is None else y[int(t0 * SR):int(t1 * SR)]
            st = f"v{i + 1}"
            name = f"{k:02d}_{st}.wav"
            row = {"line": k, "text": line_text(ln), "stage": st, "file": None}
            if clip is not None and len(clip) and np.abs(clip).max() > 1e-6:
                clip, info = loud_match(clip)
                write_wav16(os.path.join(pack, name), clip)
                row.update(info, file=name)
            rows.append(row)
            key[f"{k}|{st}"] = vid
    meta = {"mode": "focus-set (blind)", "voice": render.get("voice"), "seed": a.seed, "lines": len(score),
            "note": "one column is the plain TTS speech: a different voice on purpose (the reference)",
            "duplicates": [list(d) for d in dups]}
    write_html(os.path.join(pack, "index.html"), rows, meta, cols, FOCUS_RATE, key_html(score))
    write_csv(os.path.join(pack, "ab.csv"), rows, FOCUS_RATE)
    with open(os.path.join(pack, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "rate": list(FOCUS_RATE), "stages": [list(c) for c in cols], "rows": rows,
                   "note": "variant names are in key.json - open it only after rating"},
                  f, ensure_ascii=False, indent=2)
    with open(os.path.join(pack, "key.json"), "w", encoding="utf-8") as f:
        json.dump({"key": key, "variants": {"A": "raw TTS", **{v: f"{lab} [{' '.join(fl)}] tag {tags[v]}"
                                                               for v, lab, fl in FOCUS_VARIANTS}}},
                  f, ensure_ascii=False, indent=2)
    if not a.no_metrics:
        focus_metrics(a, tag, tags, pack)
    print(f"\n{len(score)} lines x {len(ids)} blind columns -> {pack}")
    return 0


def focus_metrics(a, tag, tags, pack):
    """Step-0 word metric for every variant -> pack/ab_metrics.csv (not shown in the page)."""
    import diag_stages as dg
    extra = [f"{v}={t}" for v, t in tags.items() if v != "B"] + [f"B={tags['B']}"]
    dg.main(["--lang", tag, "--base", tags["B"], "--extra", *extra])
    with open(os.path.join(ROOT, "out", "diag", tag, "report.csv"), encoding="utf-8-sig") as f:
        rep = list(csv.DictReader(f))
    names = {"S1": "S1_world", "S2": "S2_expression", "S3": "S3_seedvc"}
    with open(os.path.join(pack, "ab_metrics.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["variant", "line", "words", "dtw_mean", "burst_kept_pct", "onset_ratio_median", "vuv_flips_mean"])
        groups = {}
        for r in rep:
            groups.setdefault((names.get(r["stage"], r["stage"]), int(r["line"])), []).append(r)
        for (v, ln), rs in sorted(groups.items()):
            bk = [int(r["burst_kept"]) for r in rs if r["burst_kept"] != ""]
            orr = [float(r["onset_ratio"]) for r in rs if r["onset_ratio"] != ""]
            w.writerow([v, ln, len(rs), round(np.mean([float(r["dtw"]) for r in rs]), 3),
                        round(100 * np.mean(bk), 1) if bk else "", round(float(np.median(orr)), 3) if orr else "",
                        round(np.mean([int(r["vuv_flips"]) for r in rs]), 2)])
    print("metrics ->", os.path.join(pack, "ab_metrics.csv"))


def default_tts_fn(render):
    """stage 1 = the exact TTS the WORLD stage used (same text, voice and stretch cap; cached)."""
    from lyricsmith.vocal_renderer import line_words, tts_for_line
    voice, cap = render.get("voice"), render.get("stretch_cap")
    if not voice:
        return None

    def fn(ln):
        words = line_words(ln)
        if not words:
            return None
        x, _, _ = tts_for_line(" ".join(w for w, _ in words), voice, [e for _, sy in words for e in sy], cap)
        return x, SR
    return fn


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 allow_abbrev=False)     # --voice must pass through, not become --voice-name
    ap.add_argument("--lyrics", help="lyrics file (not needed with --reuse)")
    ap.add_argument("--voice-name", help="voices/NAME_ref.wav for the SVC render")
    ap.add_argument("--tag", required=True, help="pack name -> out/ab/<tag>/ (render tag _<tag>)")
    ap.add_argument("--lines", type=int, default=0, help="only the first N lyric lines (0 = all)")
    ap.add_argument("--reuse", action="store_true", help="use the render already in out/svc_work/<tag>/")
    ap.add_argument("--ablation", action="store_true",
                    help="robot-voice ablation pack A-G (lyricsmith/ablation.py) from the render --from TAG")
    ap.add_argument("--from", dest="src", help="--ablation: existing ab_pack render tag (score, voice, SVC)")
    ap.add_argument("--b-expression", default="auto", choices=["auto", "on", "off"],
                    help="--ablation: expression of B/C/D (auto = off for Tamil/Tanglish like the preset)")
    ap.add_argument("--seed", type=int, default=1, help="--ablation / --focus-set: render seed")
    ap.add_argument("--focus-set", action="store_true",
                    help="blind pack A (raw TTS) + SVC variants B G H I J K (FOCUS_VARIANTS), ratings natural / "
                         "clear_important / clear_all, ab_metrics.csv from tools/diag_stages.py; --reuse skips "
                         "variants already rendered")
    ap.add_argument("--final-set", action="store_true",
                    help="final flow pack (tools/ab_final.py): A raw TTS, B WORLD->SVC, C --svc-source raw, D C+focus, "
                         "E B+focus, F better of D/E + light expression, G SVC only; ratings natural / "
                         "clear_important / clear_all / robotic / voice_ok; hidden ab_metrics.csv")
    ap.add_argument("--pattern-set", action="store_true",
                    help="delivery-pattern pack (tools/ab_pattern.py): A old default, B + --small-word-floor on "
                         "--min-word-ms auto, C B + --group-small on; ratings natural / clear_small_words / "
                         "clear_important / rhythm_ok; hidden pattern_metrics.json")
    ap.add_argument("--transfer-set", action="store_true",
                    help="pattern-transfer pack (tools/ab_transfer.py): Tamil A/B/C + English D/E/F = default, "
                         "--pattern, --pattern + --pattern-pitch on (demo patterns); ratings natural / clear_all / "
                         "rhythm_ok / robotic / voice_ok; hidden ab_metrics.csv")
    for lg in ("ta", "en"):
        ap.add_argument(f"--{lg}-lyrics", help=f"--transfer-set: {lg} lyrics (default tests/data/test_{lg}8.txt)")
        ap.add_argument(f"--{lg}-pattern", help=f"--transfer-set: {lg} pattern json (default patterns/demo_{lg}.json)")
    ap.add_argument("--strict-dups", action="store_true",
                    help="--final-set / --pattern-set: exit 2 when two columns of a line are the same (< 1 %% RMS difference)")
    ap.add_argument("--no-metrics", action="store_true", help="--focus-set / --final-set / --pattern-set: skip ab_metrics.csv")
    ap.add_argument("--force-fresh", action="store_true",
                    help="--focus-set: render every column again with --no-cache (no reused Seed-VC chunks)")
    a, extra = ap.parse_known_args(argv)
    from make_song import utf8_console
    utf8_console()
    tag = a.tag.strip("_")
    if a.transfer_set:
        import ab_transfer
        return ab_transfer.transfer_main(a, tag, extra)
    if a.pattern_set:
        import ab_pattern
        return ab_pattern.pattern_main(a, tag, extra)
    if a.final_set:
        import ab_final
        return ab_final.final_main(a, tag, extra)
    if a.focus_set:
        return focus_main(a, tag, extra)
    if a.ablation:
        if not a.src:
            ap.error("--ablation needs --from TAG (an existing pack render, e.g. ab_ta)")
        return ablation_main(a, tag)
    pack = os.path.join(ROOT, "out", "ab", tag)
    work = os.path.join(ROOT, "out", "svc_work", tag)
    os.makedirs(pack, exist_ok=True)
    if not a.reuse:
        if not a.lyrics or not a.voice_name:
            ap.error("--lyrics and --voice-name are needed (or --reuse)")
        lyr = a.lyrics
        if a.lines > 0:
            lyr = os.path.join(pack, "lyrics.txt")
            n = trim_lyrics(a.lyrics, a.lines, lyr)
            print(f"first {n} lyric lines -> {lyr}")
        cmd = [sys.executable, "-m", "lyricsmith.main", "--lyrics", os.path.abspath(lyr), "--renderer", "svc",
               "--voice-name", a.voice_name, "--tag", "_" + tag] + extra
        print("render:", " ".join(cmd), flush=True)
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode:
            print(f"render failed (exit {r.returncode})"); return 1
    elif extra:
        print("note: --reuse ignores extra flags:", " ".join(extra))
    sp = os.path.join(ROOT, "out", tag, f"score_{tag}.json")
    if not os.path.isfile(sp):
        print(f"no score: {sp}"); return 1
    with open(sp, encoding="utf-8") as f:
        score = json.load(f)
    rj = os.path.join(work, "render.json")
    render = {}
    if os.path.isfile(rj):
        with open(rj, encoding="utf-8") as f:
            render = json.load(f)
    else:
        print(f"WARNING: {rj} missing (SVC fell back to WORLD, or an old render): no stage 1/4")
    from lyricsmith.renderers import job as jb
    audio = {}
    for st, fn in STAGE_FILES.items():
        p = os.path.join(work, fn)
        audio[st] = jb.read_wav_mono(p) if os.path.isfile(p) else None
        if audio[st] is None:
            print(f"WARNING: stage {st} missing ({p})")
    rows = build_pack(score, audio, default_tts_fn(render), pack,
                      meta=dict(render, tag=tag, lyrics=a.lyrics, extra_flags=extra))
    n = len({r["line"] for r in rows})
    print(f"\n{n} lines x {len(STAGES)} stages -> {pack}")
    for r in rows:
        if r["file"] and r["peak_capped"]:
            print(f"  note: line {r['line']} {r['stage']} peak-capped (a bit quieter than {TARGET_LUFS:g} LUFS)")
    print(f'\nopen:  start "" "{os.path.join(pack, "index.html")}"')
    print(f"rate in the page, press 'Save ratings', put ab.csv in {pack}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
