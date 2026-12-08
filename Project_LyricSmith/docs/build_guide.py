"""Build docs/LyricSmith_Guide.pdf from docs/LyricSmith_Guide.md.

Run from anywhere:
    .venv311\\Scripts\\python.exe docs\\build_guide.py

Needs (docs only, see docs/requirements-docs.txt): reportlab, uharfbuzz (Tamil shaping),
matplotlib (flowcharts). pymupdf is optional (prints the page count).
Steps: 1) draw 6 flowcharts with matplotlib -> docs/img/*.png
          (pipeline, template, onset, tamil, audio, delivery)
       2) read the Markdown subset used by the guide (headings, paragraphs, - and 1. lists,
          pipe tables, ``` code, `code`, **bold**, images)
       3) ReportLab: cover (title, date, git short hash), table of contents with page
          numbers, page numbers in the footer. Blue / white / black only.
"""
import datetime, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MD = os.path.join(HERE, "LyricSmith_Guide.md")
PDF = os.path.join(HERE, "LyricSmith_Guide.pdf")
IMG = os.path.join(HERE, "img")
GUIDE_VERSION = "2.0"   # raise when the guide changes (cover + footer)

BLUE = "#1F4E9A"        # headings, boxes, table headers
LIGHT = "#E9EFF9"       # light blue fill (code blocks, table stripes)
BLACK = "#000000"

TAMIL = re.compile(r"[\u0B80-\u0BFF]+(?:[\s\u0B80-\u0BFF]*[\u0B80-\u0BFF])?")


# ---------------------------------------------------------------- 1. flowcharts
def draw_flow(boxes, path, cols, title):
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
        ax.text(x + W / 2, y + H * 0.27, small, fontsize=8, color="white", ha="center",
                va="center", family="monospace")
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
    S["h1"] = ParagraphStyle("h1", fontName="Body-Bold", fontSize=20, leading=26, textColor=blue,
                             spaceBefore=4, spaceAfter=10)
    S["h2"] = ParagraphStyle("h2", fontName="Body-Bold", fontSize=13, leading=18, textColor=blue,
                             spaceBefore=10, spaceAfter=6)
    S["cell"] = ParagraphStyle("cell", fontName="Body", fontSize=8.5, leading=11, textColor=black)
    S["cellsmall"] = ParagraphStyle("cellsmall", parent=S["cell"], fontSize=7.2, leading=9.2)
    S["head"] = ParagraphStyle("head", fontName="Body-Bold", fontSize=8.5, leading=11,
                               textColor=colors.white)
    S["headsmall"] = ParagraphStyle("headsmall", parent=S["head"], fontSize=7.4, leading=9.4)
    S["code"] = ParagraphStyle("code", fontName="Mono", fontSize=8, leading=10.5, textColor=black,
                               backColor=colors.HexColor(LIGHT), borderPadding=5, leftIndent=5,
                               rightIndent=5, spaceBefore=4, spaceAfter=10)
    S["toc0"] = ParagraphStyle("toc0", fontName="Body-Bold", fontSize=10.5, leading=15, textColor=blue)
    S["toc1"] = ParagraphStyle("toc1", fontName="Body", fontSize=9, leading=12, leftIndent=16)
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


def inline(t, tamil=False):
    """Markdown inline -> ReportLab markup. tamil=True: no font switches inside a word
    (code is shown in the Tamil font); words with letters the Tamil font lacks (ā ṭ ṇ ...)
    are set whole in the mono font."""
    t = t.replace("\\|", "|")
    out = []
    for p in re.split(r"(`[^`]+`)", t):
        if p.startswith("`") and p.endswith("`") and len(p) > 1:
            out.append(esc(p[1:-1]) if tamil else f'<font face="Mono">{esc(p[1:-1])}</font>')
        else:
            out.append(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(p)))
    s = "".join(out)
    return fix_missing(s) if tamil else s


def fix_missing(s):
    """Tamil paragraphs: wrap whole words that have glyphs missing from the Tamil font."""
    def one(tok):
        plain = re.sub(r"<[^>]+>|&\w+;", "", tok)
        if plain and any(ord(c) not in TAMIL_CHARS for c in plain if not c.isspace()) \
                and not has_tamil(plain):
            return f'<font face="Mono">{tok}</font>'
        return tok
    return "".join(one(x) for x in re.split(r"(\s+|<br/>)", s))


def para(md_text, S, key, **kw):
    from reportlab.platypus import Paragraph
    ta = has_tamil(md_text)
    return Paragraph(inline(md_text, ta), S[key + "_ta" if ta else key], **kw)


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
        widths = [avail * f for f in (0.20, 0.17, 0.13, 0.27, 0.23)]
    data = []
    for k, r in enumerate(rows):
        r = (r + [""] * ncol)[:ncol]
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


def md_to_flowables(text, S, avail):
    from reportlab.platypus import Paragraph, Spacer, Image, PageBreak
    lines = text.splitlines()
    out, i, first_h2 = [], 0, True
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
            i = j + 1; continue
        if s.startswith("# "):            # document title: shown on the cover instead
            flush(); i += 1; continue
        if s.startswith("## "):
            flush()
            if not first_h2:
                out.append(PageBreak())
            first_h2 = False
            out.append(para(s[3:], S, "h1")); out[-1]._toc = (0, s[3:])
            i += 1; continue
        if s.startswith("### "):
            flush()
            out.append(para(s[4:], S, "h2")); out[-1]._toc = (1, s[4:])
            i += 1; continue
        m = re.match(r"!\[(.*?)\]\((.*?)\)", s)
        if m:
            flush()
            p = os.path.join(HERE, m.group(2))
            from reportlab.lib.utils import ImageReader
            iw, ih = ImageReader(p).getSize()
            w = avail; h = w * ih / iw
            if h > 600:
                h = 600; w = h * iw / ih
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


# ---------------------------------------------------------------- 4. document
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

    draw_all()
    setup_fonts()
    S = styles()
    W, H = A4
    margin = 18 * mm
    avail = W - 2 * margin
    h, branch = git_version()
    today = datetime.date.today().isoformat()

    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            toc = getattr(f, "_toc", None)
            if toc:
                level, text = toc
                key = f"h{id(f)}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
                self.notify("TOCEntry", (level, inline(text), self.page, key))

    def footer(canv, doc):
        canv.saveState()
        canv.setStrokeColor(colors.HexColor(BLUE)); canv.setLineWidth(0.6)
        canv.line(margin, 14 * mm, W - margin, 14 * mm)
        canv.setFont("Body", 8); canv.setFillColor(colors.HexColor(BLACK))
        canv.drawString(margin, 10 * mm, f"LyricSmith - Complete Project Guide  v{GUIDE_VERSION}  ({h})")
        canv.drawRightString(W - margin, 10 * mm, f"page {doc.page}")
        canv.restoreState()

    def cover(canv, doc):
        canv.saveState()
        canv.setFillColor(colors.HexColor(BLUE))
        canv.rect(0, H - 70 * mm, W, 70 * mm, stroke=0, fill=1)
        canv.restoreState()

    doc = Doc(PDF, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=16 * mm,
              bottomMargin=20 * mm, title="LyricSmith - Complete Project Guide",
              author="LyricSmith project", subject=f"git {h}")
    frame = Frame(margin, 20 * mm, avail, H - 36 * mm, id="f")
    doc.addPageTemplates([PageTemplate("cover", [frame], onPage=cover),
                          PageTemplate("normal", [frame], onPage=footer)])

    story = [Spacer(1, 75 * mm),
             Paragraph("LyricSmith - Complete Project Guide", S["cover"]), Spacer(1, 10),
             HRFlowable(width="100%", thickness=2, color=colors.HexColor(BLUE)), Spacer(1, 14),
             Paragraph(f"Guide version {GUIDE_VERSION}", S["coversub"]),
             Paragraph(f"Date: {today}", S["coversub"]),
             Paragraph(f"Code: git <font face='Mono'>{h}</font> (branch {branch})", S["coversub"]),
             Spacer(1, 14),
             Paragraph("Lyrics in, delivery plan, sung vocal out: Tamil + English singing from text. "
                       "Code decides which syllables are fast, normal, slow or hold (today by rules, "
                       "later learned from song patterns: PLAN v4). Voice: edge-tts + the WORLD vocoder, "
                       "expression rules, the onset fix and the template engine (song skeleton only, "
                       "never notes or lyrics). Every file, function, data format, command, test, "
                       "milestone and open item.", S["body"]),
             Spacer(1, 8),
             Paragraph("Rebuild: <font face='Mono'>.venv311\\Scripts\\python.exe docs\\build_guide.py</font>",
                       S["body"]),
             NextPageTemplate("normal"), PageBreak(),
             Paragraph("Table of contents", S["h1"])]
    toc = TableOfContents()
    toc.levelStyles = [S["toc0"], S["toc1"]]
    toc.dotsMinLevel = 0
    story += [toc, PageBreak()]
    with open(MD, encoding="utf-8") as f:
        story += md_to_flowables(f.read(), S, avail)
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
