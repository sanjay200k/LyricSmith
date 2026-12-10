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
RATE_HELP = {
    RATE: "Rate <b>clear</b> (can you hear every word?) and <b>voice</b> (does it sound like the target singer?)",
    ABL_RATE: "Rate <b>natural</b> (human, not robotic? A = plain speech is the natural reference) and "
              "<b>clear</b> (can you hear every word?)",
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
        w.writerow(["line", "text", "stage", rate[0], rate[1], "notes"])
        for r in rows:
            w.writerow([r["line"], r["text"], r["stage"], "", "", ""])


def write_html(path, rows, meta, stages=None, rate=None):
    stages, rate = stages or STAGES, tuple(rate or RATE)
    r0, r1 = rate
    lines = {}
    for r in rows:
        lines.setdefault(r["line"], {"text": r["text"], "cells": {}})["cells"][r["stage"]] = r
    opts = "".join(f"<option>{v}</option>" for v in ["", 1, 2, 3, 4, 5])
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
            cells.append(f'<td>{audio}<div class="r">{r0} <select data-k="{k}|{st}|{r0}">{opts}</select>'
                         f' {r1} <select data-k="{k}|{st}|{r1}">{opts}</select></div></td>')
        body.append(f'<tr><td>{k}</td><td class="t">{html.escape(lines[k]["text"])}</td>{"".join(cells)}'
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
const R0 = {json.dumps(r0)}, R1 = {json.dumps(r1)};
const texts = {json.dumps({k: lines[k]["text"] for k in lines}, ensure_ascii=False)};
const saved = JSON.parse(localStorage.getItem(KEY) || "{{}}");
document.querySelectorAll("[data-k]").forEach(el => {{
  if (saved[el.dataset.k] !== undefined) el.value = saved[el.dataset.k];
  el.addEventListener("input", () => {{ saved[el.dataset.k] = el.value; localStorage.setItem(KEY, JSON.stringify(saved)); }});
}});
const q = s => '"' + String(s).replace(/"/g, '""') + '"';
document.getElementById("save").onclick = () => {{
  const out = ["line,text,stage," + R0 + "," + R1 + ",notes"];
  Object.keys(texts).forEach(k => stages.forEach(st => out.push([k, q(texts[k]), st,
    saved[k + "|" + st + "|" + R0] || "", saved[k + "|" + st + "|" + R1] || "", q(saved[k + "|notes"] || "")].join(","))));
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
    ap.add_argument("--seed", type=int, default=1, help="--ablation: render seed")
    a, extra = ap.parse_known_args(argv)
    from make_song import utf8_console
    utf8_console()
    tag = a.tag.strip("_")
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
