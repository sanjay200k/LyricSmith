"""Build docs/HOW_IT_WORKS.pdf from docs/HOW_IT_WORKS.md (owner explainer, v3.9, 2026-12-11).

Run:  .venv311\\Scripts\\python.exe docs\\build_how_it_works.py

Reuses docs/build_guide.py: the same Markdown subset, fonts (Tamil shaped with uharfbuzz),
styles, tables, number check ({{key}} from guide_numbers.json, build stops on an unknown key)
and PDF self-check. Extra here: the ```mermaid block is replaced by a drawn picture
(docs/img/how_flow.png, same boxes), because ReportLab cannot draw mermaid.
"""
import datetime, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_guide as bg

bg.MD = os.path.join(bg.HERE, "HOW_IT_WORKS.md")
bg.PDF = os.path.join(bg.HERE, "HOW_IT_WORKS.pdf")
TITLE = "How LyricSmith works"
FLOW = "img/how_flow.png"


def draw_flow_picture():
    os.makedirs(bg.IMG, exist_ok=True)
    bg.draw_flow([
        ("lyrics .txt", "lyrics_parser\nread_lyrics, parse"),
        ("syllables", "syllables, Tamil\nsplit_aksharas + tag"),
        ("pattern / template", "optional: pattern_fit\n/ template_engine.fit"),
        ("timing levels", "build_score\nfast normal slow hold"),
        ("melody notes", "build_score\nsqueeze_notes"),
        ("TTS speech", "edge-tts, one voice\ntts_line"),
        ("WORLD", "pitch + time\nrender_world"),
        ("Seed-VC", "singer voice (.venv_svs)\n--renderer svc"),
        ("clarity fix", "voice gate, level step,\nfocus clarity"),
        ("mix / master", "vocal_chain, master\n-14 LUFS, -1 dBTP"),
        ("wav", "out\\<tag>\\\nwav mp3 mid lrc"),
    ], os.path.join(bg.IMG, "how_flow.png"), 4, "From lyrics to a song: the 11 steps", mono=False)


def mermaid_to_image(md_text):
    """```mermaid ... ``` -> ![flow](img/how_flow.png) (only for the PDF; the .md keeps mermaid)."""
    return re.sub(r"```mermaid\n.*?\n```", f"![The 11 steps]({FLOW})", md_text, flags=re.S)


def build():
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, PageBreak,
                                    NextPageTemplate, HRFlowable)
    from reportlab.platypus.tableofcontents import TableOfContents

    with open(bg.MD, encoding="utf-8") as f:
        md_text = mermaid_to_image(f.read())
    nums, tables = bg.collect_numbers()
    md_text = bg.expand_numbers(md_text, nums, tables)
    bg.check_placeholders(md_text)
    draw_flow_picture()
    bg.setup_fonts()
    S = bg.styles()
    W, H = A4
    margin = 18 * mm
    avail = W - 2 * margin
    bg.check_headings(md_text, avail)
    bg.collect_anchors(md_text)
    h, branch = bg.git_version()
    today = datetime.date.today().isoformat()

    class Doc(BaseDocTemplate):
        def beforeDocument(self):         # once per multiBuild pass
            self.body_page = None

        def afterFlowable(self, fl):
            toc = getattr(fl, "_toc", None)
            if toc:
                self.body_page = self.body_page or self.page
                level, text = toc
                level -= 1            # no "# PART" pages here: chapters are the top outline level
                key = getattr(fl, "_anchor", None) or f"h{id(fl)}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, level=level, closed=level > 1)
                self.notify("TOCEntry", (level, f'<a href="#{key}">{bg.inline(text, link=False)}</a>', self.page, key))

    def footer(canv, doc):
        canv.saveState()
        canv.setStrokeColor(colors.HexColor(bg.BLUE)); canv.setLineWidth(0.6)
        canv.line(margin, 14 * mm, W - margin, 14 * mm)
        canv.setFont("Body", 8); canv.setFillColor(colors.HexColor(bg.BLACK))
        canv.drawString(margin, 10 * mm, f"{TITLE}  (guide v{bg.GUIDE_VERSION}, git {h})")
        canv.drawRightString(W - margin, 10 * mm, f"page {doc.page}")
        canv.restoreState()

    def cover(canv, doc):
        canv.saveState()
        canv.setFillColor(colors.HexColor(bg.BLUE))
        canv.rect(0, H - 70 * mm, W, 70 * mm, stroke=0, fill=1)
        canv.restoreState()

    doc = Doc(bg.PDF, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=16 * mm, bottomMargin=20 * mm,
              title=TITLE, author="LyricSmith project", subject=f"v{bg.GUIDE_VERSION} git {h}")
    frame = Frame(margin, 20 * mm, avail, H - 36 * mm, id="f")
    doc.addPageTemplates([PageTemplate("cover", [frame], onPage=cover), PageTemplate("normal", [frame], onPage=footer)])
    story = [Spacer(1, 75 * mm), Paragraph(TITLE, S["cover"]), Spacer(1, 10),
             HRFlowable(width="100%", thickness=2, color=colors.HexColor(bg.BLUE)), Spacer(1, 14),
             Paragraph("A plain-English explainer for the owner (about 25 minutes)", S["coversub"]),
             Paragraph(f"Date: {today}", S["coversub"]),
             Paragraph(f"Code: git <font face='Mono'>{h}</font> (branch {branch})", S["coversub"]), Spacer(1, 14),
             Paragraph("Every number has a source note. Not rated = \"ratings pending\"; never measured = "
                       "\"not measured\". The full reference is the guide: "
                       "<font face='Mono'>docs\\LyricSmith_Guide.pdf</font>.", S["body"]),
             Paragraph("Rebuild: <font face='Mono'>.venv311\\Scripts\\python.exe docs\\build_how_it_works.py</font>",
                       S["body"]),
             NextPageTemplate("normal"), PageBreak(), Paragraph("Table of contents", S["h1"])]
    toc = TableOfContents()
    toc.levelStyles = [S["toc1"], S["toc2"]]
    toc.dotsMinLevel = 0
    story += [toc, PageBreak()]
    story += bg.md_to_flowables(md_text, S, avail)
    doc.multiBuild(story)
    print("wrote", bg.PDF)
    bg.check_pdf(md_text, doc.body_page)


if __name__ == "__main__":
    build()
