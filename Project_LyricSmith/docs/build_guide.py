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
import datetime, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MD = os.path.join(HERE, "LyricSmith_Guide.md")
PDF = os.path.join(HERE, "LyricSmith_Guide.pdf")
IMG = os.path.join(HERE, "img")
EVAL = os.path.join(ROOT, "out", "eval")
GUIDE_VERSION = "3.1"   # raise when the guide changes (cover + footer)
H1_SIZE = 18            # chapter title size; check_headings() fails the build if a title would wrap
LONG_CMD = 95           # code lines longer than this get a "copy from the .md" note
MAX_IMG_H = 430         # points; keeps a picture + its text on one page
# Placeholders that must never reach the PDF (check_placeholders fails the build).
PLACEHOLDER = re.compile(r"\[\[[^\]]*\]\]|\bTBD\b|\bTODO:|\bFIXME:|<placeholder>", re.I)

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
        ("lyrics .txt", "Tamil / English\nsongs/, samples/"),
        ("plan + score.json", "build_score\nor template fit"),
        ("WORLD vocal", "render_world\n(= the fallback)"),
        ("job.json", "out/svc_work/<tag>/\ndry_world.wav"),
        ("svc_worker", ".venv_svs (torch)\nserver or one-shot"),
        ("Seed-VC", "f0-conditioned SVC\nreference voice"),
        ("one chunk per line", "15 steps, fp16 on GPU\nOOM -> fallbacks"),
        ("crossfade join", "equal-power\nover the overlap"),
        ("pause gate", "WORLD silent >= 150 ms\n-> silent here too"),
        ("vocal chain + master", "audio_mixer\n-14 LUFS, -1 dBTP"),
        ("sing_world{tag}.wav", "+ mp3, mid, lrc\nscore, delivery"),
    ], os.path.join(IMG, "svc.png"), 4, "SVC renderer (--renderer svc): WORLD vocal -> Seed-VC -> wav")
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
    cols = [("Done", ["Lyrics -> sung song", "Tamil syllables + holds", "Human touches\n(scoop, vibrato, breath)",
                      "Song skeleton templates", "Voice conversion (SVC)", "Measuring tools +\n24-setting sweep"]),
            ("Now", ["Pick the default\nsetting (owner)", "Clearer words\nafter SVC", "Tamil check\nby a listener"]),
            ("Next", ["Your own voice as\nthe singer", "Train SVC on\none voice", "Listener tests\n(ratings)"]),
            ("Later", ["Learn slow / fast / hold\nfrom song patterns", "Better Tamil +\nTanglish",
                       "A real singing model\n(sings from notes)", "One command:\nlyrics in, song out"])]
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
    best = rows[0] if rows else None
    fig, ax = plt.subplots(figsize=(10, 3.9), dpi=170)
    if not (first and best):
        ax.text(0.5, 0.5, "no sweep data yet (out/eval/eval_sweep_en_svc.json)", ha="center"); ax.axis("off")
    else:
        cats = ["voice match", "clear words", "melody kept"]
        series = [(f"first setting ({first['name']})", [first["spk"], 1 - first["err"], first["pitch_in"] / 100],
                   "#9DB8E3"),
                  (f"best setting ({best['name']})", [best["spk"], 1 - best["err"], best["pitch_in"] / 100], BLUE),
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
    print("fonts:", lat, "|", mono, "|", ta)


TAMIL_CHARS = set()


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
                               spaceBefore=6)
    S["toc1"] = ParagraphStyle("toc1", fontName="Body-Bold", fontSize=10, leading=14, leftIndent=10,
                               textColor=blue, spaceBefore=4, spaceAfter=1)          # A4: titles were cramped
    S["toc2"] = ParagraphStyle("toc2", fontName="Body", fontSize=8.6, leading=11.5, leftIndent=26,
                               spaceBefore=1)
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
HEAD_NUM = re.compile(r"^(A\d{1,2}|\d{1,2}(?:\.\d{1,2}[a-z]?)?)\.?\s")
LINK_TOKEN = re.compile(r"(?<![\w.#])(A\d{1,2}|\d{1,2}\.\d{1,2}[a-z]?|\d{1,2})(?![\w.%-]|\.\d)")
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
            ok = tok.startswith("A") or LINK_CUE.search(before) or re.search(r"\d,\s*$", before)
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
    data = []
    func_table = rows[0][0].startswith("Function (line)")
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
            txt = "\n".join(buf)
            ta = has_tamil(txt)
            body = esc(txt).replace("\n", "<br/>").replace("  ", "&nbsp; ")
            out.append(Paragraph(fix_missing(body) if ta else body, S["code_ta" if ta else "code"]))
            if any(len(b) > LONG_CMD for b in buf):
                out.append(Paragraph("Long line(s) above wrap in the PDF: copy them from "
                                     "<font face='Mono'>docs\\LyricSmith_Guide.md</font>.", S["note"]))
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
    bad = [(n, ln.strip()) for n, ln in enumerate(md_text.splitlines(), 1) if PLACEHOLDER.search(ln)]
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
        def afterFlowable(self, f):
            toc = getattr(f, "_toc", None)
            if toc:
                level, text = toc
                key = getattr(f, "_anchor", None) or f"h{id(f)}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, level=level, closed=level > 1)
                self.notify("TOCEntry", (level, inline(text, link=False), self.page, key))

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
              author="LyricSmith project", subject=f"git {h}")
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
             Paragraph("<b>Part A - LyricSmith in plain words</b> (for everyone, no code): what it does, "
                       "how a computer learns to sing your lyrics, what we measured, what is good, "
                       "what is still weak, and where it goes next.", S["body"]),
             Paragraph("<b>Part B - Technical reference</b> (for developers): every file, function, "
                       "data format, command, test, number, milestone and open item.", S["body"]),
             Spacer(1, 8),
             Paragraph("Commands: copy them from <font face='Mono'>docs\\LyricSmith_Guide.md</font>, "
                       "not from this PDF. The PDF wraps long lines; the .md keeps each command on one line.",
                       S["body"]),
             Paragraph("Rebuild: <font face='Mono'>.venv311\\Scripts\\python.exe docs\\build_guide.py</font>",
                       S["body"]),
             NextPageTemplate("normal"), PageBreak(),
             Paragraph("Table of contents", S["h1"])]
    toc = TableOfContents()
    toc.levelStyles = [S["toc0"], S["toc1"], S["toc2"]]
    toc.dotsMinLevel = 0
    story += [toc, PageBreak()]
    story += md_to_flowables(md_text, S, avail)
    doc.multiBuild(story)
    print("wrote", PDF)
    try:
        import pymupdf
        with pymupdf.open(PDF) as d:
            print("pages:", len(d))
    except ImportError:
        pass


if __name__ == "__main__":
    build()
