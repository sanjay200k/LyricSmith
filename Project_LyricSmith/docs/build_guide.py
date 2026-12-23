"""Build docs/LyricSmith_Guide.pdf from docs/LyricSmith_Guide.md.

Run from anywhere:
    .venv311\\Scripts\\python.exe docs\\build_guide.py

Needs (docs only, see docs/requirements-docs.txt): reportlab, uharfbuzz (Tamil shaping),
matplotlib (flowcharts). pymupdf is optional (prints the page count).
Steps: 1) draw 7 flowcharts with matplotlib -> docs/img/*.png
          (pipeline, template, onset, tamil, audio, delivery, svc)
          + 5 plain-word pictures for Part A / the SVC results (v3.0):
          story, before_after, roadmap (fixed text) and scores, sweep (numbers read from
          out/eval/eval_full.json, eval_ceiling.json, eval_sweep_en_svc.json, eval_sweep_ta_svc.json
          when they exist; otherwise the chart says "no data")
       2) read the Markdown subset used by the guide (headings, paragraphs, - and 1. lists,
          pipe tables, ``` code, `code`, **bold**, images). Extra in v3.0:
          "# PART ..." = part title page (the first "# " line is the cover title),
          "> In short: ..." = light-blue box
       3) ReportLab: cover (title, date, git short hash), table of contents with page
          numbers (part / chapter / section), page numbers in the footer. Blue / white / black only.
"""
import datetime, glob, json, os, re, shutil, subprocess, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from eval_svc import asr_means   # the one error cap (ERR_CAP); numpy only
import guide_gen as gg   # generated tables: flags, tools, tests, files, ratings, results (docs/guide_gen.py)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MD = os.path.join(HERE, "LyricSmith_Guide.md")
PDF = os.path.join(HERE, "LyricSmith_Guide.pdf")
PREV_PDF = os.path.join(HERE, "LyricSmith_Guide_prev.pdf")
NUMBERS = os.path.join(HERE, "guide_numbers.json")   # snapshot of every number the guide uses
IMG = os.path.join(HERE, "img")
EVAL = os.path.join(ROOT, "out", "eval")
GUIDE_VERSION = "3.9"   # raise when the guide changes (cover + footer)
H1_SIZE = 18            # chapter title size; check_headings() fails the build if a title would wrap
CODE_SIZES = [8.0 - 0.2 * k for k in range(9)]   # code font 8.0 .. 6.4 pt: largest size where every line fits
CODE_SIZES_LAST = [6.2, 6.0]                     # only when a line has no place to break
JOIN_MARK = "\u00bb"     # » at the end of a code line: a path was broken here, join it with the next line
MAX_IMG_H = 430         # points; keeps a picture + its text on one page
NOT_MEASURED = "not measured"
# Placeholders that must never reach the PDF (check_placeholders fails the build).
# Whole-word TODO (TODO_TAMIL.md is a file name, not a placeholder); "??" only outside `code`.
PLACEHOLDER = re.compile(r"\[\[[^\]]*\]\]|\bTBD\b|\bTODO\b|\bFIXME\b|\bXXX\b|<placeholder>|\{\{|\}\}", re.I)
WRAPPED = []            # (kind space / path / cut, code line) of every forced break (report at the end)


# ---------------------------------------------------------------- 0. numbers from files on disk
def _f(x, nd=3):
    return f"{x:.{nd}f}" if isinstance(x, (int, float)) else str(x)


def parse_md_table(path):
    """sweep_<song>.md -> list of dict rows (header names as keys)."""
    rows, head = [], None
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if not ln.startswith("|"):
                if head and rows:
                    break
                continue
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            if head is None:
                head = cells
            else:
                rows.append(dict(zip(head, cells)))
    return rows


def collect_numbers():
    """Read every result file the guide quotes -> flat dict {key: text}. Missing source = key absent.
    Sources: out/eval/sweep_*.md, out/eval/compare_*.json, out/bench/*/*/result.json,
    out/svc_work/*/result.json, out/diag, out/ab. Snapshot -> docs/guide_numbers.json, written ONLY if at
    least one of these files was read; without any (other PC) the committed snapshot is used unchanged."""
    n, tables, src = {}, {}, []           # src = result files really read
    for song in ("en_svc", "ta_svc"):
        p = os.path.join(EVAL, f"sweep_{song}.md")
        if not os.path.isfile(p):
            continue
        src.append(p)
        rows = parse_md_table(p)
        tables[f"sweep_{song}"] = rows
        lang = song[:2]
        for r in rows:
            name = r["setting"]
            key = ("world" if name.startswith("dry WORLD") else "ceiling" if name.startswith("ceiling")
                   else name)
            err_col = "WER gated" if "WER gated" in r else "CER gated"
            for col, short in ((err_col, "err"), (err_col.replace("gated", "uncapped"), "err_raw"), ("speaker gated", "spk"), ("% of ceiling", "pct"),
                               ("pitch in 0.5 st", "pitch"), ("convert s", "convert_s"), ("#", "rank")):
                v = r.get(col, "-")
                if v not in ("-", ""):
                    n[f"{lang}.{key}.{short}"] = v
        n[f"{lang}.settings"] = str(sum(1 for r in rows if r["#"].isdigit()))
        if lang == "en":
            n["en.close_pass"] = str(sum(1 for r in rows if r.get("close match") == "PASS"))
    for p in sorted(glob.glob(os.path.join(EVAL, "compare_*.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        src.append(p)
        tag = d["tag"]
        for k, v in d["summary"].items():
            n[f"cmp.{tag}.{k}"] = _f(v)
        n[f"cmp.{tag}.lines"] = str(len(d["lines"]))
        n[f"cmp.{tag}.asr"] = d["asr"].split("/")[-1]
    bench = []
    for p in sorted(glob.glob(os.path.join(ROOT, "out", "bench", "*", "*", "result.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        src.append(p)
        name = os.path.basename(os.path.dirname(p))
        rtf = d["convert_s"] / d["audio_s"] if d.get("audio_s") else None
        row = {"setting": name, "convert_s": _f(d["convert_s"], 1), "audio_s": _f(d["audio_s"], 2),
               "rtf": _f(rtf, 2), "vram": str(d["peak_vram_mb"]), "load_s": _f(d.get("load_s", 0), 1)}
        bench.append(row)
        for k, v in row.items():
            if k != "setting":
                n[f"bench.{name}.{k}"] = v
    tables["bench"] = bench
    for p in sorted(glob.glob(os.path.join(ROOT, "out", "svc_work", "*", "result.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        src.append(p)
        tag = os.path.basename(os.path.dirname(p))
        for k in ("seconds", "convert_s", "load_s", "audio_s", "retry_s", "peak_vram_mb", "retries"):
            if d.get(k) is not None:
                n[f"run.{tag}.{k}"] = _f(d[k], 1) if isinstance(d[k], float) else str(d[k])
        a = d.get("asr") or {}
        if a.get("kept") is not None:
            n[f"run.{tag}.asr_kept"] = _f(a["kept"])
        means = asr_means(a.get("lines"))              # from the lines: old renders stored uncapped means
        for k in ("mean_err", "mean_loss"):
            if means and means[k] is not None:
                n[f"run.{tag}.asr_{k}"], n[f"run.{tag}.asr_{k}_raw"] = _f(means[k]), _f(means[k + "_raw"])
            elif not means and a.get(k) is not None:
                n[f"run.{tag}.asr_{k}"] = "not recomputed"
    for p in sorted(glob.glob(os.path.join(ROOT, "out", "diag", "*", "stage_means.json"))):
        with open(p, encoding="utf-8") as f:        # tools/diag_stages.py (stage diagnosis, 2026-12-10)
            d = json.load(f)
        src.append(p)
        lang = os.path.basename(os.path.dirname(p))
        for st, m in d.items():
            for k, v in m.items():
                if v is not None:
                    n[f"diag.{lang}.{st}.{k}"] = _f(v) if isinstance(v, float) else str(v)
    p0 = os.path.join(ROOT, "out", "diag", "phase0_numbers.json")   # tools/diag_voice.py (2026-12-10)
    if os.path.isfile(p0):
        src.append(p0)
        with open(p0, encoding="utf-8") as f:
            for k, v in json.load(f).items():
                n[f"p0.{k}"] = str(v)
    for p in sorted(glob.glob(os.path.join(ROOT, "out", "ab", "final_*", "key.json"))):
        with open(p, encoding="utf-8") as f:          # tools/ab_final.py metric summary per column
            d = json.load(f)
        src.append(p)
        tag = os.path.basename(os.path.dirname(p))
        rows = []
        for v, m in sorted((d.get("metric_summary") or {}).items()):
            for k, x in m.items():
                if x is not None:
                    n[f"final.{tag}.{v}.{k}"] = _f(x) if isinstance(x, float) else str(x)
            rows.append(dict({k: ("-" if x is None else str(x)) for k, x in m.items()}, column=v))
        tables[tag] = rows
        if d.get("f_pick"):
            n[f"final.{tag}.f_pick"] = d["f_pick"]["winner"]
    for p in sorted(glob.glob(os.path.join(ROOT, "out", "*", "fit_report_*.json"))):
        with open(p, encoding="utf-8") as f:          # pattern transfer fit (lyricsmith/pattern_fit.py, v3.8)
            d = json.load(f)
        src.append(p)
        tag = os.path.basename(os.path.dirname(p))
        n[f"px.{tag}.mean_score"] = _f(d["mean_score"], 1)
        n[f"px.{tag}.refused"] = str(d["refused"])
        n[f"px.{tag}.lines"] = str(len(d["lines"]))
        n[f"px.{tag}.max_time_err_pct"] = _f(max(abs(x["fitted_ms"] - x["pattern_ms"]) / x["pattern_ms"] * 100
                                                 for x in d["lines"] if x["status"] != "refused"), 2)
    kp = os.path.join(ROOT, "out", "ab", "pattern_xfer", "key.json")
    if os.path.isfile(kp):                            # tools/ab_transfer.py hidden metrics per column
        src.append(kp)
        with open(kp, encoding="utf-8") as f:
            for m in json.load(f).get("metrics", []):
                for k, x in m.items():
                    if k not in ("variant", "lang") and x not in (None, ""):
                        n[f"xfer.{m['variant']}.{k}"] = _f(x, 1) if isinstance(x, float) else str(x)
    gen = {}
    src += gg.ratings(n, gen)
    src += gg.results(n, gen)
    gg.test_counts(n)
    tables["_gen"] = gen
    if src:
        with open(NUMBERS, "w", encoding="utf-8") as f:
            json.dump({"made": datetime.date.today().isoformat(), "numbers": n, "tables": tables}, f,
                      ensure_ascii=False, indent=1, sort_keys=True)
        print(f"numbers: read from {len(src)} result file(s) on disk, snapshot written to {NUMBERS}")
        return n, tables
    if os.path.isfile(NUMBERS):                    # no result file (other PC): use the committed snapshot
        with open(NUMBERS, encoding="utf-8") as f:
            d = json.load(f)
        print(f"numbers: no result files under {os.path.join(ROOT, 'out')}, using the saved snapshot of "
              f"{d.get('made', '?')} (not changed)")
        saved = d["tables"]
        return {**n, **d["numbers"]}, {**tables, **saved, "_gen": {**gen, **(saved.get("_gen") or {})}}
    print("numbers: no result files and no snapshot; only counts from the code are known")
    return n, tables


def md_table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(r) + " |" for r in rows])


def make_tables(tables):
    """{{table:NAME}} -> markdown generated from the same files (a table cannot disagree with its source)."""
    out = {}
    for song in ("en_svc", "ta_svc"):
        rows = tables.get(f"sweep_{song}")
        if rows:
            err = "WER gated" if "WER gated" in rows[0] else "CER gated"
            label = err.split()[0]
            body = [[r["#"], f"`{r['setting']}`", r[err], r.get(label + " uncapped", "-"), r["speaker gated"], r["% of ceiling"],
                     r["pitch in 0.5 st"], r["convert s"]] + ([r["close match"]] if song == "en_svc" else [])
                    for r in rows]
            out[f"sweep_{song}"] = md_table(["#", "setting", f"{label} (lower = clearer)", f"{label} uncapped", "voice match",
                                             "% of real singer", "melody kept %", "convert s"]
                                            + (["close match"] if song == "en_svc" else []), body)
    for tag in ("final_ta", "final_en"):
        rows = tables.get(tag)
        if rows:
            out[tag] = md_table(["column", "word DTW (lower = clearer)", "bursts kept %", "V/UV flips",
                                 "speaker (higher = more like the target)", "pitch error st", "level jump dB",
                                 "fallback chunks"],
                                [[r["column"], r.get("dtw", "-"), r.get("burst_kept_pct", "-"), r.get("vuv_flips", "-"),
                                  r.get("spk_sim", "-"), r.get("f0_err_st_abs", "-"), r.get("level_jump_db", "-"),
                                  r.get("fallback_chunks", "-")] for r in rows])
    if tables.get("bench"):
        names = {r["setting"]: r for r in tables["bench"]}
        body = []
        for prec in ("fp16", "fp32"):
            for st in (15, 20, 25):
                r = names.get(f"{prec}_s{st}_c0.9_k2")
                body.append([prec, str(st)] + ([r["convert_s"], r["rtf"], r["vram"]] if r
                                               else [NOT_MEASURED] * 3))
        out["bench"] = md_table(["precision", "steps", "convert s (19.11 s song)", "RTF (convert / song length)",
                                 "peak VRAM MB"], body)
    out.update(tables.get("_gen") or {})
    out["flags"], nflags = gg.flags_table()
    out["tools"] = gg.tools_table()
    out["tests"], _ = gg.tests_table()
    out["decisions"] = gg.decisions_table()
    return out


NUM_TOKEN = re.compile(r"\{\{([^{}|]+?)(\|nm)?\}\}")


def expand_numbers(md_text, nums, tables):
    """{{key}} -> value; {{key|nm}} -> value or 'not measured yet'; {{table:X}} -> generated table.
    Any unknown key stops the build: the guide never prints a number that no file backs."""
    tabs = make_tables(tables)
    missing, nm_used = [], []
    for name, t in tabs.items():                   # table cells without a source file
        if NOT_MEASURED in t and f"{{{{table:{name}}}}}" in md_text:
            nm_used += [f"table:{name}: " + r.split("|")[1].strip() + " " + r.split("|")[2].strip()
                        for r in t.splitlines() if NOT_MEASURED in r]

    def rep(m):
        key, nm = m.group(1).strip(), m.group(2)
        if key.startswith("section:files:"):
            return gg.files_section(key.split(":", 2)[2])[0]
        if key.startswith("table:"):
            t = tabs.get(key[6:])
            if t is None:
                missing.append(key)
                return m.group(0)
            return t
        if key in nums:
            return nums[key]
        if nm:
            nm_used.append(key)
            return NOT_MEASURED
        missing.append(key)
        return m.group(0)
    text = NUM_TOKEN.sub(rep, md_text)
    if missing:
        for k in missing:
            print("UNKNOWN NUMBER:", k)
        sys.exit(f"build stopped: {len(missing)} unknown number(s); add the source file or use {{{{key|nm}}}}")
    print(f"numbers: {len(nums)} known, {len(NUM_TOKEN.findall(md_text))} used, "
          f"'{NOT_MEASURED}': {sorted(set(nm_used)) or 'none'}")
    return text

BLUE = "#1F4E9A"        # headings, boxes, table headers
LIGHT = "#E9EFF9"       # light blue fill (code blocks, table stripes)
BLACK = "#000000"

TAMIL = re.compile(r"[\u0B80-\u0BFF]+(?:[\s\u0B80-\u0BFF]*[\u0B80-\u0BFF])?")


# ---------------------------------------------------------------- 1. flowcharts
def draw_flow(boxes, path, cols, title, mono=True):
    """boxes = [(main text, small text)]; snake-free grid, row by row, arrows between."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    rows = (len(boxes) + cols - 1) // cols
    W, H, gx, gy = 3.2, 1.25, 0.75, 0.85
    fig_w, fig_h = cols * (W + gx) + 0.3, rows * (H + gy) + 0.9
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=170)
    ax.set_xlim(0, fig_w); ax.set_ylim(0, fig_h); ax.axis("off")
    fig.patch.set_facecolor("white")
    ax.text(0.2, fig_h - 0.35, title, fontsize=15, color=BLUE, weight="bold", va="center")
    pos = []
    for i, (main, small) in enumerate(boxes):
        r, c = divmod(i, cols)
        x = 0.2 + c * (W + gx)
        y = fig_h - 0.8 - (r + 1) * H - r * gy
        pos.append((x, y))
        ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=BLUE, ec=BLUE))
        ax.text(x + 0.12, y + H - 0.12, str(i + 1), fontsize=8, color="white", va="top")
        ax.text(x + W / 2, y + H * 0.62, main, fontsize=10.5, color="white", weight="bold",
                ha="center", va="center", wrap=True)
        ax.text(x + W / 2, y + H * 0.27, small, fontsize=8 if mono else 8.6, color="white", ha="center",
                va="center", family="monospace" if mono else "sans-serif")
    for i in range(len(boxes) - 1):
        (x0, y0), (x1, y1) = pos[i], pos[i + 1]
        kw = dict(arrowstyle="-|>", color=BLACK, lw=1.4, mutation_scale=14)
        if abs(y0 - y1) < 1e-6:
            ax.annotate("", xy=(x1, y1 + H / 2), xytext=(x0 + W, y0 + H / 2), arrowprops=kw)
        else:            # next row: down from this box, left, down into the next box
            ym = y0 - gy / 2
            ax.plot([x0 + W / 2, x0 + W / 2, x1 + W / 2], [y0, ym, ym], color=BLACK, lw=1.4)
            ax.annotate("", xy=(x1 + W / 2, y1 + H), xytext=(x1 + W / 2, ym), arrowprops=kw)
    fig.savefig(path, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def draw_all():
    os.makedirs(IMG, exist_ok=True)
    draw_flow([
        ("lyrics .txt", "input + markup\n[pallavi]/[charanam]"),
        ("parser", "lyrics_parser\nparse, parse_line"),
        ("Tamil prosody", "tamil_prosody\naksharas, tags, holds"),
        ("melody: template fit\nOR rule melody", "template_engine.fit\n| delivery.build_score"),
        ("score.json", "schema 2\nmain.py"),
        ("edge-tts line", "vocal_renderer\ntts_line + word times"),
        ("WORLD analysis", "analyse\n(f0, sp, ap)"),
        ("onset protect", "onset_consonant\nconsonant_leads (<=120 ms)"),
        ("vowel stretch", "map_syllable(_fix)\nvowel core only"),
        ("expression", "pitch_curve_expr\nexpression.py"),
        ("WORLD synth", "synth_line\nsmooth_cuts 10 ms"),
        ("vocal chain", "audio_mixer\nvocal_chain"),
        ("+ backing (opt.)", "audio_mixer\nbacking_audio"),
        ("master", "master, limit\n-14 LUFS, -1 dBTP"),
        ("exports", "wav24, mp3\nexport: .mid .lrc"),
    ], os.path.join(IMG, "pipeline.png"), 4, "LyricSmith pipeline (sing_world / lyricsmith.main)")
    draw_flow([
        ("reference WAV", "refs/ (private,\ngit-ignored)"),
        ("vocal split", "Demucs htdemucs (CPU)\ncache/stems/"),
        ("beat grid", "librosa beats\n4 vs 3, downbeat"),
        ("cell grid", "pick_subdiv 2/3/4\n4 x 3 = 12/8"),
        ("pitch + voice gate", "torchcrepe tiny\nbar_voicing"),
        ("sections", "self-similarity, novelty\nor --sections-override"),
        ("repeat groups", "sim_matrix, avg-linkage\n--repeat-threshold"),
        ("syllable slots", "onsets -> cells\nS / L / rest, stress"),
        ("canonical pattern", "one pattern per group\nmedian + majority"),
        ("contour shapes", "up down flat hold\narch dip + range"),
        ("template.json", "schema v1, validate\nno notes, no lyrics"),
        ("fit", "blocks -> sections\nDP syllables -> slots"),
        ("new melody", "line_degrees + seed\nsqueeze_notes"),
        ("score.json", "-> sing_world\n--template"),
    ], os.path.join(IMG, "template.png"), 4, "Template engine v0 (analyze -> template.json -> fit)")
    draw_flow([
        ("syllable from TTS", "split_syllables\nonset | core | coda"),
        ("find consonant", "onset_consonant\n30-120 ms, murmur 7 dB"),
        ("copy 1:1", "map_syllable_fix\nno time scaling"),
        ("lead before beat", "consonant_leads\nrest first, <= 1/2 prev"),
        ("vowel on the beat", "map_syllable\nonly vowel stretches"),
        ("glide into note", "cons_glide\nvoiced consonants"),
        ("scoop at vowel", "expression cores\nstart at vowel onset"),
        ("crossfade cuts", "smooth_cuts\n2 x 5 ms = 10 ms"),
    ], os.path.join(IMG, "onset.png"), 4, "Onset fix (--onset-fix on, default)")
    draw_flow([
        ("Tamil line", "lyrics_parser.parse"),
        ("normalize", "NFC, no ZWJ/ZWNJ"),
        ("letter units", "_units: V / C / X"),
        ("split aksharas", "split_aksharas\nmei -> coda"),
        ("tag", "kuril/nedil, coda_type\nweight, romanized"),
        ("holdable?", "nedil, or kuril+sonorant\n(heavy_coda_hold)"),
        ("hold_index", "where the drag goes\n(same word)"),
        ("build_score", "speed level, hold,\nschema 2 keys"),
        ("vocal_renderer", "held coda <= 15 %\n(TAMIL_HOLD_CODA)"),
        ("export", "MIDI lyric = rom\nLRC = Tamil script"),
    ], os.path.join(IMG, "tamil.png"), 4, "Tamil front-end (lyricsmith/tamil_prosody.py)")
    draw_flow([
        ("dry voice", "vocal_renderer\nrender_world, peak 0.9"),
        ("high-pass", "80 Hz"),
        ("peaking EQ", "+2 dB @ 3 kHz"),
        ("de-esser", "6-8 kHz, -30 dB\nmax cut 6 dB"),
        ("compressor", "-18 dB, 3:1\n5 / 80 ms"),
        ("normalize", "peak 0.9"),
        ("plate reverb", "15 % wet\n~1.2 s decay"),
        ("+ backing", "voice LUFS - 3 dB\n(only --backing)"),
        ("loudness", "-14.0 LUFS\n(BS.1770-4)"),
        ("true-peak limiter", "-1.0 dBTP\n4x oversampled"),
        ("re-check", "loudness top-up\nwithin 0.1 LU"),
        ("files", "24-bit wav 44.1 kHz\nmp3 320k, mid, lrc"),
    ], os.path.join(IMG, "audio.png"), 4, "Vocal chain, mix and master (lyricsmith/audio_mixer.py)")
    draw_flow([
        ("lyrics .txt", "sing.txt, cat.txt ...\nblank line = stanza"),
        ("song features", "fit_template\nsong_features"),
        ("pick template", "choose + reason\ntemplates.json"),
        ("fit lines", "fit_song, fit_line\ndrag / repeat / pause"),
        ("marked_X.txt", "markup text\n(+ plan_X.json, fit_X.txt)"),
        ("delivery", "parse_line, auto_decide\n(--auto off for marked)"),
        ("score_X.json", "build_score\n4 speed levels"),
        ("one edge voice", "sing_voice.edge_line\nwhole line, cached"),
        ("cut into words", "word_spans\n(WordBoundary times)"),
        ("equal loudness", "rms_norm -20 dBFS\n15 ms crossfades"),
        ("stretch + pitch", "world_shift_stretch\n| shift_stretch (3x, +-4 st)"),
        ("sing_X.wav", "render_sung\n(+ backing_audio)"),
    ], os.path.join(IMG, "delivery.png"), 4, "Delivery path (fit_template -> delivery -> sing_voice)")
    draw_flow([
        ("lyrics .txt", "Tamil / English /\nTanglish"),
        ("language + preset", "tamil_preset.detect\nresolve (typed flags win)"),
        ("one TTS voice", "edge-tts, one voice\nper song (ta-IN for Tamil)"),
        ("delivery plan", "delivery.build_score\nfast/normal/slow/hold"),
        ("WORLD vocal", "render_world: pitch + time\nexpression light, geminate"),
        ("pitch match", "pitch_gap.plan_match\n-12 st for test2"),
        ("job.json", "out/svc_work/<tag>/\n(raw: WSOLA TTS input)"),
        ("Seed-VC", "svc_worker (.venv_svs)\nbalanced 25 / 0.9 / 2, fp32"),
        ("voice gate", "speaker + pitch per chunk\nretry ladder, never raw TTS"),
        ("join + level step", "40 ms crossfade, chained\nper-chunk level match"),
        ("focus clarity", "importance map, per-word\nmask (shifted WORLD)"),
        ("pause gate + peak", "silent where WORLD is\nsilent; peak 0.9"),
        ("vocal chain + master", "audio_mixer\n-14 LUFS, -1 dBTP"),
        ("out/<tag>/", "sing_world<tag>.wav\nmp3 mid lrc render.json"),
    ], os.path.join(IMG, "svc.png"), 4, "How a song is made now (--renderer svc; WORLD stops after box 5)")
    draw_flow([
        ("lyrics", "a .txt file\nTamil / English / Tanglish"),
        ("plan", "speed level per syllable\nfast normal slow hold"),
        ("tune", "notes in a scale\n(or a template skeleton)"),
        ("talking voice", "edge-tts says\neach line"),
        ("WORLD", "pitch onto the notes,\nvowels stretched"),
        ("SVC (optional)", "Seed-VC: singer's\nvoice colour"),
        ("mix", "EQ, compressor, reverb,\n-14 LUFS"),
        ("files", "out/<tag>/: wav mp3\nmid lrc score"),
    ], os.path.join(IMG, "flow.png"), 4, "Lyrics -> plan -> voice -> SVC -> mix -> files", mono=False)
    draw_flow([
        ("--renderer svc", "setup check: .venv_svs,\nSeed-VC, reference"),
        ("SVC server", "auto/start: models loaded;\nrestarts if code changed"),
        ("one-shot worker", "no server: a new process\nloads the models first"),
        ("out of memory?", "fewer steps, then\nshorter chunks, then CPU"),
        ("voice gate fails?", "1) new seed 2) fewer steps\n3) other precision 4) split"),
        ("still fails?", "that chunk = pitch-moved\nWORLD vocal + warning"),
        ("worker failed?", "warning printed:\n'using the WORLD vocal'"),
        ("WORLD vocal", "you always get a song"),
    ], os.path.join(IMG, "fallback.png"), 4, "Fallback chain: what happens when something fails", mono=False)
    draw_flow([
        ("Project_LyricSmith", "run every command here"),
        ("songs/  tests/data/", "your lyrics /\ntest lyric sets"),
        ("input_voice_data/", "your raw recordings\n(private, git-ignored)"),
        ("voices/", "NAME_ref.wav + report\n(prepare_voice)"),
        ("out/<tag>/", "finished songs\n(git-ignored)"),
        ("out/eval/  out/sweep/", "measurements,\nsweep settings"),
        ("out/cache/svc/  cache/", "SVC chunks /\nTTS + WORLD cache"),
        ("out/svc_work/<tag>/", "job.json, result.json,\ndry_world.wav"),
        ("lyricsmith/", "the pipeline\n(Python package)"),
        ("tools/  workers/", "helper scripts /\nSVC worker"),
        ("docs/", "this guide, DECISIONS.md\nbuild_guide.py"),
        (".venv311 .venv .venv_svs", "3 Python setups\n(main / old / SVC)"),
    ], os.path.join(IMG, "folders.png"), 4, "Folder map", mono=False)
    draw_plain()


# ---------------------------------------------------------------- 1b. plain-word pictures (Part A)
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def load_eval(tag):
    p = os.path.join(EVAL, f"eval_{tag}.json")
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def sweep_summary(tag):
    """eval_<tag>.json of a sweep -> (rows per setting, world row, ceiling). Gated numbers when there."""
    ev = load_eval(tag)
    if not ev:
        return [], None, None
    by, world, ceiling = {}, None, None
    for r in ev["rows"]:
        if r["kind"] == "extra":
            ceiling = max(ceiling or 0, r["spk_sim"]); continue
        if r["kind"] == "world":
            world = r; continue
        st = r.get("setting") or {}
        if not st:
            continue
        e = by.setdefault(st["name"], dict(st))
        p = r.get("pitch")
        vals = {"err": r["err"], "spk": r["spk_sim"], "err_name": r["err_name"],
                "pitch_in": p.get("within_pct") if isinstance(p, dict) else None}
        if r["kind"] == "svc_gated":
            e.update(vals)
        else:
            e.update({k + "_raw": v for k, v in vals.items()})
    rows = []
    for e in by.values():
        for k in ("err", "spk", "err_name", "pitch_in"):
            e.setdefault(k, e.get(k + "_raw"))
        rows.append(e)
    rows.sort(key=lambda e: (e["err"], -e["spk"]))
    return rows, world, ceiling


def draw_plain():
    plt = _plt()
    from matplotlib.patches import FancyBboxPatch
    # story: everyday words, no file names
    draw_flow([
        ("Your words", "a lyrics text file\nEnglish or Tamil"),
        ("Plan how to sing", "which words are slow, fast,\nheld; where to pause"),
        ("A tune", "a new melody that\nfits the words"),
        ("Computer voice", "a talking voice\nsays each line"),
        ("Bend into the tune", "pitch moved to the notes,\nvowels made longer"),
        ("Singer's voice", "voice conversion: sounds\nlike a real singer"),
        ("Polish", "even loudness,\na little room sound"),
        ("Your song", "a sound file you can\nplay, plus lyrics + notes"),
    ], os.path.join(IMG, "story.png"), 4, "From words to a song", mono=False)

    # before / after: two lanes
    lanes = [("Before (the first voice)", [
                 "talking\ncomputer voice", "bend the pitch,\nstretch vowels", "voice colour\nstays 'talking'",
                 "sounds robotic"]),
             ("Now (with voice conversion)", [
                 "talking\ncomputer voice", "bend the pitch,\nstretch vowels", "voice conversion:\nsinger's colour",
                 "sounds like\na singer"])]
    fig, ax = plt.subplots(figsize=(11, 4.6), dpi=170)
    ax.set_xlim(0, 11); ax.set_ylim(0, 4.6); ax.axis("off")
    W, H = 2.3, 1.05
    for li, (title, steps) in enumerate(lanes):
        y = 3.0 - li * 2.15
        ax.text(0.15, y + H + 0.22, title, fontsize=13, color=BLUE, weight="bold")
        for i, s in enumerate(steps):
            x = 0.15 + i * 2.72
            last = i == len(steps) - 1
            new = li == 1 and i == 2
            fc = "white" if last else BLUE
            ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.02,rounding_size=0.12",
                                        fc=fc, ec=BLUE, lw=3 if new else 1.5))
            ax.text(x + W / 2, y + H / 2, s, ha="center", va="center", fontsize=10.5,
                    color=BLUE if last else "white", weight="bold")
            if new:
                ax.text(x + W / 2, y - 0.2, "NEW STEP", ha="center", va="center", fontsize=8.5,
                        color=BLUE, weight="bold")
            if i:
                ax.annotate("", xy=(x, y + H / 2), xytext=(x - 0.42, y + H / 2),
                            arrowprops=dict(arrowstyle="-|>", color=BLACK, lw=1.4))
    fig.savefig(os.path.join(IMG, "before_after.png"), facecolor="white", bbox_inches="tight")
    plt.close(fig)

    # roadmap: done / now / next / later
    cols = [("Done", ["Lyrics -> sung song", "Tamil syllables + holds", "Voice conversion (SVC)\n+ presets",
                      "Sweep, retry, cache,\nseed, doctor", "Tamil preset, pitch\nmatch, onset blend",
                      "Speed model code\n(fixture data only)"]),
            ("Next (#1)", ["Own clean Tamil\nsinging reference", "Listen: are Tamil\nwords clear now?"]),
            ("Then (#2-3)", ["Fine-tune SVC on\n10-30 min of one voice", "Research other models\n(RVC, DiffSinger)"]),
            ("Later (#4-5)", ["Real pattern data for\nthe speed model", "Faster on GTX 1650\n(fp32 vs fp16)"])]
    fig, ax = plt.subplots(figsize=(11, 5.6), dpi=170)
    ax.set_xlim(0, 11); ax.set_ylim(0, 5.6); ax.axis("off")
    cw = 2.55
    for ci, (head, items) in enumerate(cols):
        x = 0.1 + ci * 2.73
        done = ci == 0
        ax.add_patch(FancyBboxPatch((x, 4.85), cw, 0.55, boxstyle="round,pad=0.02,rounding_size=0.1",
                                    fc=BLUE, ec=BLUE))
        ax.text(x + cw / 2, 5.12, head, ha="center", va="center", fontsize=13, color="white", weight="bold")
        for i, it in enumerate(items):
            y = 4.05 - i * 0.74
            ax.add_patch(FancyBboxPatch((x, y), cw, 0.62, boxstyle="round,pad=0.02,rounding_size=0.08",
                                        fc="#E9EFF9" if done else "white", ec=BLUE, lw=1.2,
                                        ls="-" if ci < 2 else "--"))
            ax.text(x + cw / 2, y + 0.31, it, ha="center", va="center", fontsize=9, color=BLACK)
        if ci < 3:
            ax.annotate("", xy=(x + cw + 0.17, 5.12), xytext=(x + cw + 0.01, 5.12),
                        arrowprops=dict(arrowstyle="-|>", color=BLACK, lw=1.4))
    fig.savefig(os.path.join(IMG, "roadmap.png"), facecolor="white", bbox_inches="tight")
    plt.close(fig)

    draw_scores(plt)
    draw_sweep(plt)


def draw_scores(plt):
    """A5 bar chart, English song: SVC first setting vs best sweep setting vs the real singer (ceiling).
    Numbers from out/eval/eval_sweep_en_svc.json (gated = after the pause gate)."""
    import numpy as np
    rows, world, ceiling = sweep_summary("sweep_en_svc")
    first = next((r for r in rows if r["name"] == "s15_c0.7_k1"), None)
    best = next((r for r in rows if r["name"] == "s25_c0.9_k2"), None)   # the default since v3.2
    fig, ax = plt.subplots(figsize=(10, 3.9), dpi=170)
    if not (first and best):
        ax.text(0.5, 0.5, "no sweep data yet (out/eval/eval_sweep_en_svc.json)", ha="center"); ax.axis("off")
    else:
        cats = ["voice match", "clear words", "melody kept"]
        series = [(f"old default ({first['name']})", [first["spk"], 1 - first["err"], first["pitch_in"] / 100],
                   "#9DB8E3"),
                  (f"default = balanced ({best['name']})", [best["spk"], 1 - best["err"], best["pitch_in"] / 100], BLUE),
                  ("real singer (only voice match measured)", [ceiling or 0, None, None], "white")]
        x = np.arange(len(cats)); w = 0.26
        for i, (lab, vals, col) in enumerate(series):
            xs = [x[k] + (i - 1) * w for k, v in enumerate(vals) if v is not None]
            vs = [max(0.0, v) for v in vals if v is not None]
            bars = ax.bar(xs, vs, w, label=lab, color=col, edgecolor=BLUE if i < 2 else BLACK,
                          hatch="//" if i == 2 else None)
            for bb, v in zip(bars, vs):
                ax.text(bb.get_x() + bb.get_width() / 2, v + 0.015, f"{v:.2f}", ha="center", fontsize=8.5)
        ax.set_xticks(x); ax.set_xticklabels(cats, fontsize=11)
        ax.set_ylim(0, 1.12)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False)
        ax.set_title("English test song: higher is better (1.0 = perfect)", color=BLUE, weight="bold")
    fig.savefig(os.path.join(IMG, "scores.png"), facecolor="white", bbox_inches="tight")
    plt.close(fig)


def draw_sweep(plt):
    """Scatter of every sweep setting: speaker match vs word error (gated), close-match zone shaded."""
    rows, world, ceiling = sweep_summary("sweep_en_svc")
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=170)
    if not rows:
        ax.text(0.5, 0.5, "no sweep data yet (out/eval/eval_sweep_en_svc.json)", ha="center")
        ax.axis("off")
    else:
        from matplotlib.patches import Rectangle
        xs = [r["spk"] for r in rows] + ([world["spk_sim"]] if world else [])
        lo = min(xs + [0.6]) - 0.03
        ax.add_patch(Rectangle((0.65, 0), 1, 0.18, fc="#E9EFF9", ec=BLUE, ls="--"))
        ax.text(0.655, 0.005, "close match zone (WER <= 0.18, speaker >= 0.65)", fontsize=8, color=BLUE)
        shade = {15: "#9DB8E3", 25: "#4F78C0", 30: BLUE}
        for r in rows:
            ax.scatter(r["spk"], r["err"], s=60, marker="o" if r["chunk_lines"] == 1 else "s",
                       color=shade.get(r["steps"], BLUE), edgecolor=BLACK, lw=0.5, zorder=3)
        for i, r in enumerate(rows[:3]):
            ax.annotate(f"#{i + 1} {r['name']}", (r["spk"], r["err"]), xytext=(6, 6 + 8 * i),
                        textcoords="offset points", fontsize=8, color=BLACK)
        if world:
            ax.scatter(world["spk_sim"], world["err"], marker="x", s=80, color=BLACK, zorder=3)
            ax.annotate("talking voice (WORLD)", (world["spk_sim"], world["err"]), xytext=(6, -12),
                        textcoords="offset points", fontsize=8)
        if ceiling:
            ax.axvline(ceiling, color=BLUE, ls=":", lw=1)
            ax.text(ceiling - 0.005, ax.get_ylim()[1] * 0.02 + 0.02, f"real singer {ceiling:.2f}",
                    fontsize=8, color=BLUE, ha="right", rotation=90, va="bottom")
        ax.set_xlim(lo, max(xs + [ceiling or 0]) + 0.03)
        ax.set_ylim(0, max([r["err"] for r in rows] + [0.2]) * 1.15)
        ax.set_xlabel("speaker match (CAMPPlus cosine, higher = closer to the reference voice)")
        ax.set_ylabel("WER after pause gate (lower = clearer)")
        for st, c in shade.items():
            ax.scatter([], [], color=c, edgecolor=BLACK, label=f"{st} steps")
        ax.scatter([], [], marker="o", color="white", edgecolor=BLACK, label="1 line per chunk")
        ax.scatter([], [], marker="s", color="white", edgecolor=BLACK, label="2 lines per chunk")
        ax.legend(fontsize=8, loc="upper left")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title("Seed-VC sweep, English song (en_svc): every setting", color=BLUE, weight="bold")
    fig.savefig(os.path.join(IMG, "sweep.png"), facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------- 2. fonts + styles
def find_font(names):
    dirs = [r"C:\Windows\Fonts", os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\Fonts")]
    for n in names:
        for d in dirs:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    return None


def setup_fonts():
    """Latin text: Segoe UI + Consolas (have ā ṭ ṇ ḻ ...), no shaping.
    Tamil text: Nirmala UI (or Noto Sans Tamil / Latha) WITH shaping (needs uharfbuzz).
    ReportLab garbles a word whose letters use two fonts while shaping is on, so a
    paragraph that contains Tamil is set fully in the Tamil font (see para())."""
    global TAMIL_CHARS
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.fonts import addMapping
    ta = find_font(["Nirmala.ttf", "NotoSansTamil-Regular.ttf", "latha.ttf"])
    ta_b = find_font(["NirmalaB.ttf", "NotoSansTamil-Bold.ttf", "lathab.ttf"]) or ta
    if not ta:
        sys.exit("No Tamil font found (Nirmala UI / Latha / Noto Sans Tamil).\n"
                 "Install Noto Sans Tamil (fonts.google.com/noto/specimen/Noto+Sans+Tamil), then re-run.")
    try:
        import uharfbuzz  # noqa: F401  (ReportLab needs it to shape Tamil)
    except ImportError:
        print("WARN: uharfbuzz missing -> Tamil vowel signs will be in the wrong order. "
              "pip install uharfbuzz")
    lat = find_font(["segoeui.ttf", "arial.ttf"])
    lat_b = find_font(["segoeuib.ttf", "arialbd.ttf"]) or lat
    mono = find_font(["consola.ttf", "cour.ttf"])
    if not (lat and mono):
        sys.exit("Need Segoe UI or Arial, and Consolas or Courier New (TrueType).")
    for name, path in (("Body", lat), ("Body-Bold", lat_b), ("Mono", mono),
                       ("Tamil", ta), ("Tamil-Bold", ta_b)):
        pdfmetrics.registerFont(TTFont(name, path))
    for fam in ("Body", "Tamil"):
        for it in (0, 1):
            addMapping(fam, 0, it, fam); addMapping(fam, 1, it, fam + "-Bold")
    addMapping("Mono", 0, 0, "Mono"); addMapping("Mono", 1, 0, "Mono")
    TAMIL_CHARS = set(TTFont("probe", ta).face.charToGlyph)
    install_actual_text()
    print("fonts:", lat, "|", mono, "|", ta)


TAMIL_CHARS = set()


# ---------------------------------------------------------------- 2b. searchable Tamil
def install_actual_text():
    """Make shaped Tamil searchable. Shaping reorders and replaces letters (ல + ை is DRAWN as ை ல), and
    ReportLab writes the drawn order into the PDF text layer, so search and copy got broken words. Here every
    shaped glyph remembers the letters it was made from, and each changed letter is written with
    /ActualText (PDF standard: "this is the real text"). The drawing itself does not change. Safe to call twice."""
    from reportlab.pdfbase import ttfonts
    from reportlab.pdfgen import textobject
    from reportlab.platypus import paragraph
    if hasattr(textobject.PDFTextObject, "_plain_format"):
        return

    class SourceGlyph(ttfonts.ShapeData):         # same tuple + .src = the letters of this glyph
        src = None

    shape = ttfonts.shapeFragWord

    def shape_with_source(w, *a, **k):
        new = shape(w, *a, **k)
        if new is w:
            return w
        text = "".join(s for f, s in w[1:] if not hasattr(f, "cbDefn"))
        strs = [x[1] for x in new[1:] if isinstance(x, tuple) and isinstance(x[1], ttfonts.ShapedStr)]
        glyphs = [g for s in strs for g in s.__shapeData__]
        starts = sorted({g.cluster for g in glyphs})
        end = dict(zip(starts, starts[1:] + [len(text)]))
        seen = set()
        for s in strs:
            data = []
            for g in s.__shapeData__:
                x = SourceGlyph(*g)
                x.src = "" if g.cluster in seen else text[g.cluster:end[g.cluster]]    # first glyph has it all
                seen.add(g.cluster)
                data.append(x)
            s.__shapeData__ = data
        return new

    def format_text(self, text):
        if not isinstance(text, ttfonts.ShapedStr):
            return self._plain_format(text)
        out, data, raw = [], text.__shapeData__, str(text)
        real = [ch if getattr(g, "src", None) is None else g.src for ch, g in zip(raw, data)]
        changed = [r != ch for r, ch in zip(real, raw)]
        i = 0
        while i < len(raw):
            j = i + 1
            if changed[i]:                        # one letter with all its signs: கொ is drawn as three glyphs
                while j < len(raw) and changed[j] and (real[j] == "" or unicodedata.category(real[j][0])[0] == "M"):
                    j += 1
            else:
                while j < len(raw) and not changed[j]:
                    j += 1
            code = self._plain_format(text[i:j])
            if changed[i]:
                real_ = "".join(real[i:j])
                code = f"/Span <</ActualText <FEFF{real_.encode('utf-16-be').hex().upper()}>>> BDC {code} EMC"
            out.append(code)
            i = j
        return " ".join(out)

    add_private = ttfonts.TTFont._TTFont__addPrivate

    def add_private_scaled(self, name, gid, width):
        """ReportLab stores a ligature's width in font units (2048 per em); PDF wants 1000 per em. The wrong
        width is corrected by a backwards move, which readers take for a space inside the word."""
        return add_private(self, name, gid, self.pdfScale(width))

    ttfonts.TTFont._TTFont__addPrivate = add_private_scaled
    textobject.PDFTextObject._plain_format = textobject.PDFTextObject._formatText
    textobject.PDFTextObject._formatText = format_text
    paragraph.shapeFragWord = shape_with_source


def styles():
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib import colors
    blue, black = colors.HexColor(BLUE), colors.HexColor(BLACK)
    S = {}
    S["body"] = ParagraphStyle("body", fontName="Body", fontSize=10, leading=14, spaceAfter=5,
                               textColor=black)
    S["bullet"] = ParagraphStyle("bullet", parent=S["body"], leftIndent=14, bulletIndent=3, spaceAfter=2)
    S["h1"] = ParagraphStyle("h1", fontName="Body-Bold", fontSize=H1_SIZE, leading=H1_SIZE + 6,
                             textColor=blue, spaceBefore=4, spaceAfter=10, keepWithNext=1)
    S["h2"] = ParagraphStyle("h2", fontName="Body-Bold", fontSize=13, leading=18, textColor=blue,
                             spaceBefore=10, spaceAfter=6, keepWithNext=1)
    S["h3"] = ParagraphStyle("h3", fontName="Body-Bold", fontSize=11, leading=15, textColor=blue,
                             spaceBefore=8, spaceAfter=4, keepWithNext=1)
    S["note"] = ParagraphStyle("note", fontName="Body", fontSize=8, leading=10, textColor=blue,
                               spaceBefore=-6, spaceAfter=8)
    S["cell"] = ParagraphStyle("cell", fontName="Body", fontSize=8.5, leading=11, textColor=black)
    S["cellsmall"] = ParagraphStyle("cellsmall", parent=S["cell"], fontSize=7.2, leading=9.2)
    S["head"] = ParagraphStyle("head", fontName="Body-Bold", fontSize=8.5, leading=11,
                               textColor=colors.white)
    S["headsmall"] = ParagraphStyle("headsmall", parent=S["head"], fontSize=7.4, leading=9.4)
    S["code"] = ParagraphStyle("code", fontName="Mono", fontSize=8, leading=10.5, textColor=black,
                               backColor=colors.HexColor(LIGHT), borderPadding=5, leftIndent=5,
                               rightIndent=5, spaceBefore=4, spaceAfter=10)
    S["toc0"] = ParagraphStyle("toc0", fontName="Body-Bold", fontSize=12.5, leading=20, textColor=blue,
                               spaceBefore=12, spaceAfter=3)
    S["toc1"] = ParagraphStyle("toc1", fontName="Body-Bold", fontSize=10, leading=14, leftIndent=10,
                               textColor=blue, spaceBefore=4, spaceAfter=1)          # A4: titles were cramped
    S["toc2"] = ParagraphStyle("toc2", fontName="Body", fontSize=8.6, leading=12, leftIndent=26,
                               spaceBefore=1.5)
    S["part"] = ParagraphStyle("part", fontName="Body-Bold", fontSize=28, leading=36, textColor=blue,
                               spaceBefore=60, spaceAfter=16)
    S["box"] = ParagraphStyle("box", fontName="Body", fontSize=10, leading=14, textColor=black)
    S["cover"] = ParagraphStyle("cover", fontName="Body-Bold", fontSize=30, leading=38, textColor=blue)
    S["coversub"] = ParagraphStyle("coversub", fontName="Body", fontSize=13, leading=20)
    # Tamil twin of every style: Tamil font + shaping on
    for k in list(S):
        f = S[k].fontName
        S[k + "_ta"] = ParagraphStyle(k + "_ta", parent=S[k], shaping=1,
                                      fontName="Tamil-Bold" if f.endswith("Bold") else "Tamil")
    return S


# ---------------------------------------------------------------- 3. markdown -> flowables
def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def has_tamil(t):
    return bool(TAMIL.search(t))


def inline(t, tamil=False, link=True):
    """Markdown inline -> ReportLab markup. tamil=True: no font switches inside a word
    (code is shown in the Tamil font); words with letters the Tamil font lacks (ā ṭ ṇ ...)
    are set whole in the mono font."""
    t = t.replace("\\|", "|")
    t = re.sub(r"\*\*(.+?)\*\*", "\x01\\1\x02", t)       # bold may contain `code`: mark it first
    out = []
    for p in re.split(r"(`[^`]+`)", t):
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(esc(p[1:-1]) if tamil else f'<font face="Mono">{esc(p[1:-1])}</font>')
        else:
            out.append(linkify(esc(p)) if link else esc(p))
    s = "".join(out).replace("\x01", "<b>").replace("\x02", "</b>")
    return fix_missing(s) if tamil else s


# ---------------------------------------------------------------- cross-links
ANCHORS = set()          # heading numbers: "A5", "11", "11.9", "5.3b" (filled by collect_anchors)
HEAD_NUM = re.compile(r"^([ABC]\d{1,2}(?:\.\d{1,2}[a-z]?)?|\d{1,2}(?:\.\d{1,2}[a-z]?)?)\.?\s")
LINK_TOKEN = re.compile(r"(?<![\w.#])([ABC]\d{1,2}(?:\.\d{1,2}[a-z]?)?|\d{1,2}\.\d{1,2}[a-z]?|\d{1,2})"
                        r"(?![\w%-]|\.\d|\s?(?:ms|s|dBTP|dB|LUFS|st|kHz|Hz|MB|GB|x|beats?)\b|\s?%)")   # "3.5 s" = a value
LINK_CUE = re.compile(r"(chapters?|sections?|see|Part [AB]|\(|, | and | or | - )\s*$", re.I)


def collect_anchors(md_text):
    for ln in md_text.splitlines():
        m = re.match(r"#{2,3} (.*)", ln.strip())
        if m:
            h = HEAD_NUM.match(m.group(1))
            if h:
                ANCHORS.add(h.group(1))


def anchor_of(title):
    h = HEAD_NUM.match(title)
    return "s_" + h.group(1) if h else None


def linkify(s):
    """'chapter 11', 'see 4.28', '(11.9)', '(4.28, 4.29)', 'A9' -> internal links to the heading.
    Plain integers only after the word chapter / chapters."""
    def rep(m):
        tok = m.group(1)
        if tok not in ANCHORS:
            return tok
        before = s[max(0, m.start() - 14):m.start()]
        if tok.isdigit():
            ok = re.search(r"chapters?\s*$|chapters? [\d, and-]+$", before, re.I)
        else:
            ok = tok[0] in "AB" or LINK_CUE.search(before) or re.search(r"\d,\s*$", before)
        if not ok or "<font" in before:
            return tok
        return f'<a href="#s_{tok}" color="{BLUE}">{tok}</a>'
    return LINK_TOKEN.sub(rep, s)


def fix_missing(s):
    """Tamil paragraphs: wrap whole words that have glyphs missing from the Tamil font."""
    def one(tok):
        plain = re.sub(r"<[^>]+>|&\w+;", "", tok)
        if plain and any(ord(c) not in TAMIL_CHARS for c in plain if not c.isspace()) \
                and not has_tamil(plain):
            return f'<font face="Mono">{tok}</font>'
        return tok
    return "".join(one(x) for x in re.split(r"(\s+|<br/>)", s))


def para(md_text, S, key, link=True, **kw):
    from reportlab.platypus import Paragraph
    ta = has_tamil(md_text)
    return Paragraph(inline(md_text, ta, link), S[key + "_ta" if ta else key], **kw)


def split_row(line):
    line = line.strip().strip("|")
    cells, cur, i = [], "", 0
    while i < len(line):
        if line[i] == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            cur += "\\|"; i += 2; continue
        if line[i] == "|":
            cells.append(cur.strip()); cur = ""
        else:
            cur += line[i]
        i += 1
    cells.append(cur.strip())
    return cells


def make_table(rows, S, avail):
    from reportlab.platypus import Table, TableStyle, Paragraph
    from reportlab.lib import colors
    ncol = len(rows[0])
    small = ncol >= 5 or sum(len(c) for r in rows for c in r) / max(1, len(rows)) > 160
    ck, hk = ("cellsmall", "headsmall") if small else ("cell", "head")
    # column widths from text length (sqrt-ish so long columns do not take everything)
    lens = [max(min(len(r[i]) if i < len(r) else 0, 70) for r in rows) for i in range(ncol)]
    w = [max(6, l) ** 0.85 for l in lens]
    tot = sum(w)
    widths = [avail * x / tot for x in w]
    if rows[0][0].startswith("Function (line)"):        # section 4 function tables
        widths = [avail * f for f in (0.19, 0.16, 0.12, 0.26, 0.27)]
    if rows[0][0].startswith("Function :line"):         # generated file tables (guide_gen.files_section)
        widths = [avail * f for f in (0.2, 0.22, 0.33, 0.25)]
    data = []
    func_table = rows[0][0].startswith(("Function (line)", "Function :line"))
    for k, r in enumerate(rows):
        r = (r + [""] * ncol)[:ncol]
        if func_table and k:          # long call-site paths: allow a line break after "/"
            r[-1] = r[-1].replace("/", "/ ")
        data.append([para(c, S, hk if k == 0 else ck) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(BLUE)),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(BLUE)),
          ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
          ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    for k in range(2, len(data), 2):
        st.append(("BACKGROUND", (0, k), (-1, k), colors.HexColor(LIGHT)))
    t.setStyle(TableStyle(st))
    return t


def wrap_line(line, width, measure, cmd):
    """one code line -> (lines that fit `width`, kinds of the breaks). measure(text) = its width.
    1) at a space: a command gets PowerShell's backtick, so the wrapped text still pastes and runs
       (never inside quotes, where a backtick does not continue the line);
    2) after a \\ or / of a path: the line ends with JOIN_MARK, the reader joins the two parts;
    3) no such place: anywhere (not before a Tamil vowel sign), also with JOIN_MARK.
    Every cut must take some text along, so it cannot loop on the indent of a continuation line."""
    out, kinds = [], []
    while measure(line) > width:
        lead = len(line) - len(line.lstrip())
        spots = {"space": [], "path": [], "cut": []}
        for k in range(lead + 1, len(line)):
            if line[k] == " ":
                if not (cmd and (line[:k].count('"') % 2 or line[:k].count("'") % 2)):
                    spots["space"].append(k)
            elif line[k - 1] in "\\/":
                spots["path"].append(k)
            if not unicodedata.category(line[k]).startswith("M") and line[k] != " " and line[k - 1] != " ":
                spots["cut"].append(k)
        kind = cut = None
        for kd in ("space", "path", "cut"):
            tail = (" `" if cmd else "") if kd == "space" else JOIN_MARK
            cut = next((k for k in reversed(spots[kd]) if measure(line[:k] + tail) <= width), None)
            if cut:
                kind = kd; break
        if not cut:                              # not even one letter fits: leave the rest as it is
            break
        kinds.append(kind)
        out.append(line[:cut] + tail)
        line = "    " + line[cut + (kind == "space"):]
    return out + [line], kinds


def code_width(size, tamil=False):
    """-> function: width of a code line at this size, in the fonts code_block() really uses."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    if not tamil:
        return lambda s: stringWidth(s, "Mono", size)
    from reportlab.pdfbase.ttfonts import shapeStr

    def width(s):
        w = 0
        for tok in re.split(r"(\s+)", s):
            if tok and tok != fix_missing(tok):          # Latin word with marks (ṇ ā): set in the mono font
                w += stringWidth(tok, "Mono", size)
            elif tok:
                sh = shapeStr(tok, "Tamil", size, force=True)
                w += sum(g.x_advance for g in sh.__shapeData__) * size / 1000
        return w
    return width


def code_block(buf, lang, S, avail):
    """``` block -> one Paragraph that never wraps by itself and never leaves the box.
    1) the largest size 8.0 .. 6.4 pt where every line fits; 2) else wrap_line() at 6.4 pt;
    3) a line with neither a space nor a path to break at: down to 6.0 pt before it is cut anywhere.
    Tamil blocks use the same steps with the widths of the shaped Tamil font."""
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import ParagraphStyle
    ta = has_tamil("\n".join(buf))
    width = avail - (24 if ta else 22)       # indents + border padding of the code style
    cmd = lang in ("", "powershell", "ps", "ps1")
    for size in CODE_SIZES + CODE_SIZES_LAST:
        w = code_width(size, ta)
        fits = max((w(b) for b in buf), default=0) <= width
        done = [([b], []) for b in buf] if fits else [wrap_line(b, width, w, cmd) for b in buf]
        cut = any("cut" in kinds for _, kinds in done)
        if fits or (size <= CODE_SIZES[-1] and not cut) or size == CODE_SIZES_LAST[-1]:
            break
    for b, (_, kinds) in zip(buf, done):
        WRAPPED.extend((k, b) for k in kinds)
    lines = [x for ls, _ in done for x in ls]
    if ta:                                   # real spaces between words: one shaped word = one font
        def ta_line(x):
            lead = len(x) - len(x.lstrip(" "))
            return "&nbsp;" * lead + fix_missing(esc(x[lead:])).replace("  ", "&nbsp; ")
        body = "<br/>".join(map(ta_line, lines))
    else:
        body = "<br/>".join(esc(x).replace(" ", "&nbsp;") for x in lines)
    st = ParagraphStyle("code%.1f%s" % (size, ta), parent=S["code_ta" if ta else "code"], fontSize=size,
                        leading=size * 1.32)
    return [Paragraph(body, st)]


def short_box(text, S, avail):
    """'> In short: ...' -> light-blue box with a blue border; 'In short:' in bold."""
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors
    text = re.sub(r"^(In short:)", r"**\1**", text)
    t = Table([[para(text, S, "box")]], colWidths=[avail], hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(LIGHT)),
                           ("BOX", (0, 0), (-1, -1), 1.2, colors.HexColor(BLUE)),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def md_to_flowables(text, S, avail):
    from reportlab.platypus import Paragraph, Spacer, Image, PageBreak, HRFlowable
    from reportlab.lib import colors
    lines = text.splitlines()
    out, i, first_h2, title_seen = [], 0, True, False
    buf_p = []

    def flush():
        if buf_p:
            out.append(para(" ".join(buf_p), S, "body"))
            buf_p.clear()
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```"):
            flush(); j = i + 1; buf = []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                buf.append(lines[j]); j += 1
            out += code_block(buf, s[3:].strip().lower(), S, avail)
            i = j + 1; continue
        if s.startswith("# "):
            flush()
            if title_seen:                # "# PART ...": part title page
                if out:
                    out.append(PageBreak())
                out.append(para(s[2:], S, "part", link=False)); out[-1]._toc = (0, s[2:])
                out[-1]._anchor = "part_" + s[2:].split()[1] if len(s.split()) > 2 else None
                out.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor(BLUE),
                                      spaceAfter=14))
                first_h2 = False          # part page + its intro text stay alone: next ## breaks
            title_seen = True             # the first "# " line = document title (on the cover)
            i += 1; continue
        if s.startswith("## "):
            flush()
            if not first_h2:
                out.append(PageBreak())
            first_h2 = False
            out.append(para(s[3:], S, "h1", link=False)); out[-1]._toc = (1, s[3:])
            out[-1]._anchor = anchor_of(s[3:])
            i += 1; continue
        if s.startswith("### "):
            flush()
            out.append(para(s[4:], S, "h2", link=False)); out[-1]._toc = (2, s[4:])
            out[-1]._anchor = anchor_of(s[4:])
            i += 1; continue
        if s.startswith("#### "):
            flush()
            out.append(para(s[5:], S, "h3", link=False))
            i += 1; continue
        if s.startswith(">"):
            flush(); buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip()); i += 1
            out.append(short_box(" ".join(buf), S, avail)); out.append(Spacer(1, 8))
            continue
        m = re.match(r"!\[(.*?)\]\((.*?)\)", s)
        if m:
            flush()
            p = os.path.join(HERE, m.group(2))
            from reportlab.lib.utils import ImageReader
            iw, ih = ImageReader(p).getSize()
            w = avail; h = w * ih / iw
            if h > MAX_IMG_H:
                h = MAX_IMG_H; w = h * iw / ih
            out.append(Image(p, width=w, height=h)); out.append(Spacer(1, 8))
            i += 1; continue
        if s.startswith("|"):
            flush(); rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = split_row(lines[i])
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in r):
                    rows.append(r)
                i += 1
            out.append(make_table(rows, S, avail)); out.append(Spacer(1, 8))
            continue
        if s.startswith("- "):
            flush()
            out.append(para(s[2:], S, "bullet", bulletText="\u2022"))
            i += 1; continue
        m = re.match(r"(\d+)\. (.*)", s)
        if m:
            flush()
            out.append(para(m.group(2), S, "bullet", bulletText=m.group(1) + "."))
            i += 1; continue
        if not s:
            flush(); i += 1; continue
        buf_p.append(s); i += 1
    flush()
    return out


# ---------------------------------------------------------------- 4. checks
def check_placeholders(md_text):
    """Fail the build if a placeholder ([[...]], TBD, TODO:, FIXME:, <placeholder>) is left in the .md."""
    bad, fence = [], False
    for n, ln in enumerate(md_text.splitlines(), 1):
        if ln.strip().startswith("```"):
            fence = not fence
        plain = re.sub(r"`[^`]*`", "", ln)
        if PLACEHOLDER.search(ln) or (not fence and "??" in plain):
            bad.append((n, ln.strip()))
    if bad:
        for n, ln in bad:
            print(f"PLACEHOLDER line {n}: {ln[:100]}")
        sys.exit(f"build stopped: {len(bad)} placeholder(s) left in {MD}")
    print("placeholder check: OK (none left)")


def check_headings(md_text, avail):
    """Fail the build if a chapter title (## ...) would wrap onto two lines."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    long = [ln[3:] for ln in md_text.splitlines() if ln.startswith("## ")
            and stringWidth(ln[3:], "Body-Bold", H1_SIZE) > avail]
    if long:
        for t in long:
            print(f"TITLE TOO LONG: {t}")
        sys.exit("build stopped: shorten the chapter titles above")
    print("heading check: OK (every chapter title fits on one line)")


def pdf_version(path):
    """guide version stored in the PDF subject ("v3.4 git abc1234"); None for older builds."""
    try:
        import pymupdf
        with pymupdf.open(path) as d:
            m = re.match(r"v([\d.]+) ", d.metadata.get("subject") or "")
            return m.group(1) if m else None
    except Exception:
        return None


def print_breaks():
    """report every forced break in a code block: at a space, inside a path, or anywhere."""
    what = {"space": "at a space", "path": "inside a path (join by hand)", "cut": "no space or path (join by hand)"}
    print(f"forced breaks in code blocks: {len(WRAPPED)}")
    for kind, line in WRAPPED:
        print(f"   {what[kind]}: {line[:110]}")


def keep_previous(pdf, prev):
    """copy the built PDF to _prev.pdf, only when its version is known and is not the current one."""
    if not os.path.isfile(pdf):
        return
    old = pdf_version(pdf)
    if old is None:
        print("previous PDF: version unknown (pymupdf missing or a very old build), kept", os.path.basename(prev))
    elif old != GUIDE_VERSION:                # rebuilds of the same version keep _prev
        shutil.copyfile(pdf, prev)
        print(f"kept the previous PDF (v{old}) as", prev)


def headings(md_text):
    """[(level 1-4, title)] of the Markdown headings, without # lines inside code blocks."""
    out, fence = [], False
    for ln in md_text.splitlines():
        if ln.strip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#{1,4}) (.*)", ln)
        if m:
            out.append((len(m.group(1)), m.group(2).strip()))
    return out


def cover_parts(md_text):
    """one cover line per "# Part N - ..." heading: its chapter range and chapter titles ("## N. ...")."""
    parts = []
    for level, title in headings(md_text):
        if level == 1 and re.match(r"part \d", title, re.I):
            parts.append((title, []))
        elif level == 2 and parts:
            parts[-1][1].append(title)
    out = []
    for title, chapters in parts:
        num = [m.groups() for m in (re.match(r"(\d+)\.\s+(.*)", c) for c in chapters) if m]
        rng = "" if not num else (f" (chapter {num[0][0]})" if len(num) == 1 else f" (chapters {num[0][0]}-{num[-1][0]})")
        out.append(f"<b>{esc(title)}</b>{rng}: " + esc(", ".join(t for _, t in num)) + ".")
    return out


def count_headings(md_text):
    """headings that get a TOC entry (levels 1-3, minus the document title on the cover)."""
    return sum(1 for level, _ in headings(md_text) if level <= 3) - 1


def count_toc_links(doc, body_page):
    """internal links on the TOC pages only: page 2 up to the page before `body_page` (1-based page of
    the first body heading). Body text has cross-links of its own, those must not count. ReportLab draws
    three links per entry (title twice, page number once), so only the page numbers at the right are counted."""
    import pymupdf
    right = [l["from"].x1 for p in range(1, (body_page or 1) - 1) for l in doc[p].get_links()
             if l.get("kind") in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED)]
    return sum(1 for x in right if x > max(right) - 1)


def check_tamil(md_text, pdf_text):
    """every Tamil word of the Markdown must be found in the text of the PDF (search + copy work)."""
    words = sorted({w for w in re.findall(r"[\u0B80-\u0BFF]+", md_text) if unicodedata.category(w[0])[0] == "L"})
    flat = re.sub(r"\s+", "", pdf_text)
    lost = [w for w in words if w not in flat]
    print(f"Tamil search check: {len(words) - len(lost)} of {len(words)} Tamil words found in the PDF text"
          + (f"; NOT found: {', '.join(lost[:20])}" if lost else ""))
    if len(lost) > 0.02 * len(words):
        sys.exit("build stopped: Tamil text in the PDF is not searchable")


def check_pdf(md_text, body_page):
    """Open the built PDF: page count, no placeholder text, TOC entries are links, wrapped code report.
    body_page = page of the first body heading, recorded while building."""
    try:
        import pymupdf
    except ImportError:
        print("WARN: pymupdf missing -> PDF self-check skipped"); return
    n_head = count_headings(md_text)
    with pymupdf.open(PDF) as d:
        text = "".join(p.get_text() for p in d)
        toc_links = count_toc_links(d, body_page)
        print(f"pages: {len(d)}; TOC pages: 2-{body_page - 1}; TOC links: {toc_links} (headings: {n_head})")
        bad = [m.group(0) for m in re.finditer(r"\[\[[^\]]*\]\]|\{\{|\bTODO\b|\bTBD\b|\bFIXME\b", text)]
        if bad:
            sys.exit(f"build stopped: placeholder text in the PDF: {sorted(set(bad))}")
        if toc_links < n_head:
            sys.exit(f"build stopped: only {toc_links} TOC links for {n_head} headings")
    check_tamil(md_text, text)
    print("PDF check: OK (no placeholders; every TOC entry is a link)")
    print_breaks()


# ---------------------------------------------------------------- 5. document
def git_version():
    try:
        h = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                           text=True, timeout=20).stdout.strip()
        b = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT, capture_output=True,
                           text=True, timeout=20).stdout.strip()
        return h or "unknown", b or "unknown"
    except Exception:
        return "unknown", "unknown"


def build():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer,
                                    PageBreak, NextPageTemplate, HRFlowable)
    from reportlab.platypus.tableofcontents import TableOfContents

    with open(MD, encoding="utf-8") as f:
        md_text = f.read()
    nums, tables = collect_numbers()
    md_text = expand_numbers(md_text, nums, tables)
    check_placeholders(md_text)
    draw_all()
    setup_fonts()
    S = styles()
    W, H = A4
    margin = 18 * mm
    avail = W - 2 * margin
    check_headings(md_text, avail)
    collect_anchors(md_text)
    h, branch = git_version()
    today = datetime.date.today().isoformat()

    class Doc(BaseDocTemplate):
        def beforeDocument(self):         # once per multiBuild pass
            self.body_page = None

        def afterFlowable(self, f):
            toc = getattr(f, "_toc", None)
            if toc:
                self.body_page = self.body_page or self.page
                level, text = toc
                key = getattr(f, "_anchor", None) or f"h{id(f)}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, level=level, closed=level > 1)
                self.notify("TOCEntry", (level, f'<a href="#{key}">{inline(text, link=False)}</a>',
                                         self.page, key))

    def footer(canv, doc):
        canv.saveState()
        canv.setStrokeColor(colors.HexColor(BLUE)); canv.setLineWidth(0.6)
        canv.line(margin, 14 * mm, W - margin, 14 * mm)
        canv.setFont("Body", 8); canv.setFillColor(colors.HexColor(BLACK))
        canv.drawString(margin, 10 * mm, f"LyricSmith - Guide  v{GUIDE_VERSION}  ({h})")
        canv.drawRightString(W - margin, 10 * mm, f"page {doc.page}")
        canv.restoreState()

    def cover(canv, doc):
        canv.saveState()
        canv.setFillColor(colors.HexColor(BLUE))
        canv.rect(0, H - 70 * mm, W, 70 * mm, stroke=0, fill=1)
        canv.restoreState()

    doc = Doc(PDF, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=16 * mm,
              bottomMargin=20 * mm, title="LyricSmith - Guide",
              author="LyricSmith project", subject=f"v{GUIDE_VERSION} git {h}")
    frame = Frame(margin, 20 * mm, avail, H - 36 * mm, id="f")
    doc.addPageTemplates([PageTemplate("cover", [frame], onPage=cover),
                          PageTemplate("normal", [frame], onPage=footer)])

    story = [Spacer(1, 75 * mm),
             Paragraph("LyricSmith - Guide", S["cover"]), Spacer(1, 10),
             HRFlowable(width="100%", thickness=2, color=colors.HexColor(BLUE)), Spacer(1, 14),
             Paragraph(f"Guide version {GUIDE_VERSION}", S["coversub"]),
             Paragraph(f"Date: {today}", S["coversub"]),
             Paragraph(f"Code: git <font face='Mono'>{h}</font> (branch {branch})", S["coversub"]),
             Spacer(1, 14),
             *[Paragraph(t, S["body"]) for t in cover_parts(md_text)],
             Spacer(1, 8),
             Paragraph("Commands: a long command is broken at a space and the line ends with a backtick "
                       "(<font face='Mono'>`</font>); PowerShell reads it as one command, so you can copy it "
                       f"as it is. A line that ends with <font face='Mono'>{JOIN_MARK}</font> was broken inside a long "
                       "path: remove the mark and join it with the next line. The .md file has every command on one line.", S["body"]),
             Paragraph("Every number comes from a result file on disk (<font face='Mono'>docs\\guide_numbers.json"
                       "</font> lists them). Missing = \"not measured\"; no listener ratings yet = \"ratings pending\".", S["body"]),
             Paragraph("Rebuild: <font face='Mono'>.venv311\\Scripts\\python.exe docs\\build_guide.py</font>",
                       S["body"]),
             NextPageTemplate("normal"), PageBreak(),
             Paragraph("Table of contents", S["h1"])]
    toc = TableOfContents()
    toc.levelStyles = [S["toc0"], S["toc1"], S["toc2"]]
    toc.dotsMinLevel = 0
    story += [toc, PageBreak()]
    story += md_to_flowables(md_text, S, avail)
    keep_previous(PDF, PREV_PDF)
    doc.multiBuild(story)
    print("wrote", PDF)
    check_pdf(md_text, doc.body_page)


if __name__ == "__main__":
    build()
