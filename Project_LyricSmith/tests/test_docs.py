"""Docs builders and checks (docs/build_guide.py, guide_gen.py, check_guide.py), v3.10. No renders, no GPU.

   .venv311\\Scripts\\python.exe tests\\test_docs.py

Tests that draw a PDF need reportlab (.venv311 only) and print SKIP elsewhere.
"""
import contextlib, io, json, os, shutil, sys, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "docs"))
import build_guide as bg
import check_guide as cg
import guide_gen as gg


@contextlib.contextmanager
def patched(*items):
    """patched((obj, name, value), ...) sets attributes and puts the old ones back."""
    old = [(o, k, getattr(o, k)) for o, k, _ in items]
    try:
        for o, k, v in items:
            setattr(o, k, v)
        yield
    finally:
        for o, k, v in old:
            setattr(o, k, v)


@contextlib.contextmanager
def fake_root(snapshot=None):
    """temp project without out/: -> (root, path of its guide_numbers.json)."""
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "docs"))
    snap = os.path.join(d, "docs", "guide_numbers.json")
    if snapshot is not None:
        with open(snap, "w", encoding="utf-8") as f:
            json.dump(snapshot, f)
    try:
        with patched((bg, "ROOT", d), (bg, "EVAL", os.path.join(d, "out", "eval")), (bg, "NUMBERS", snap),
                     (gg, "ROOT", d), (gg, "HERE", os.path.join(d, "docs"))):
            yield d, snap
    finally:
        shutil.rmtree(d, ignore_errors=True)


def quiet(fn, *a, **k):
    """-> (result, printed text)"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# ---------- 1: numbers snapshot ----------
def test_numbers_come_from_snapshot_without_out():
    snap = {"made": "x", "numbers": {"en.world.err": "0.130", "ratings.final_ta.status": "32 of 56 rows rated"},
            "tables": {"bench": [], "_gen": {"ratings_final_ta": "SAVED"}}}
    with fake_root(snap) as (d, p):
        before = open(p, encoding="utf-8").read()
        (n, tables), out = quiet(bg.collect_numbers)
        assert open(p, encoding="utf-8").read() == before, "snapshot was overwritten"
    assert n["en.world.err"] == "0.130"
    assert n["ratings.final_ta.status"] == "32 of 56 rows rated"      # saved number wins
    assert n["ratings.final_en.status"].startswith(gg.NOT_MEASURED)   # new key is added on top
    assert tables["_gen"]["ratings_final_ta"] == "SAVED"
    assert "snapshot" in out


def test_numbers_written_when_a_result_exists():
    with fake_root({"made": "x", "numbers": {"old": "1"}, "tables": {}}) as (d, p):
        write(os.path.join(d, "out", "svc_work", "t1", "result.json"), json.dumps({"seconds": 2.0}))
        (n, _), out = quiet(bg.collect_numbers)
        saved = json.load(open(p, encoding="utf-8"))
    assert n["run.t1.seconds"] == "2.0" and saved["numbers"]["run.t1.seconds"] == "2.0"
    assert "result file" in out


# ---------- 2 + 3: rating files typed by hand ----------
def pack_csv(d, tag, head, rows):
    write(os.path.join(d, "out", "ab", tag, "ab.csv"), "\n".join([head] + rows) + "\n")


def test_ratings_accept_messy_cells():
    with fake_root() as (d, _):
        pack_csv(d, "abl_ta", "line,text,stage,natural,clear,notes",
                 ["1,x,A,3-4,3.5/5,", "1,x,B,n/a,skip,", "2,x,A,2,,", "2,x,B,9,great,", "3,x,A,nan, 4 ,"])
        n, t = {}, {}
        _, out = quiet(gg.ratings, n, t)
    assert n["ratings.abl_ta.A.natural"] == "2.75" and n["ratings.abl_ta.A.natural_n"] == "2"     # 3.5 and 2
    assert n["ratings.abl_ta.A.clear"] == "3.75"                                                  # 3.5 and 4
    assert "ratings.abl_ta.B.natural" not in n
    assert n["ratings.abl_ta.status"] == "3 of 5 rows rated"
    warns = [x for x in out.splitlines() if "WARN" in x]
    assert len(warns) == 1 and "abl_ta" in warns[0]                     # one warning per pack
    for bad in ("line 5 natural '9'", "line 5 clear 'great'", "line 6 natural 'nan'"):
        assert bad in warns[0], (bad, warns[0])
    assert "'n/a'" not in warns[0] and "'skip'" not in warns[0]


def test_parse_rating():
    for s, v in (("4", 4.0), ("3.5/5", 3.5), ("3-4", 3.5), ("4 / 5", 4.0), ("2.5 - 3", 2.75)):
        assert gg.parse_rating(s) == (v, True), s
    for s in ("", "n/a", "NA", "skip", "-"):
        assert gg.parse_rating(s) == (None, True), s
    for s in ("0", "6", "3-9", "7/10", "good", "inf", "3-", "/5"):
        assert gg.parse_rating(s) == (None, False), s


def test_voice_ok_yes_no():
    with fake_root() as (d, _):
        pack_csv(d, "abl_ta", "line,stage,voice_ok", ["1,A,yes", "2,A,no", "3,A,n/a", "4,A,maybe"])
        n = {}
        _, out = quiet(gg.ratings, n, {})
    assert n["ratings.abl_ta.A.voice_ok"] == "50" and "line 5 voice_ok 'maybe'" in out


def test_ratings_old_pack_format():
    with fake_root() as (d, _):
        pack_csv(d, "abl_ta", "clip,natural", ["a.wav,3"])
        pack_csv(d, "final_ta", "line,stage,natural", ["1,v1,3"])
        n, t = {}, {}
        _, out = quiet(gg.ratings, n, t)
    assert n["ratings.abl_ta.status"] == "not measured (old format)" and "ratings_abl_ta" not in t
    assert "WARN" in out and "abl_ta" in out and "old pack format, skipped" in out
    assert n["ratings.final_ta.v1.natural"] == "3.00"                   # the next pack is still read


# ---------- 14: pack status comes from files ----------
def test_every_pack_in_the_table_has_a_generated_status():
    md = open(os.path.join(ROOT, "docs", "HOW_IT_WORKS.md"), encoding="utf-8").read()
    sec = md.split("Every pack built so far", 1)[1].split("\n## ", 1)[0]
    rows = [ln for ln in sec.splitlines() if ln.startswith("| `")]
    assert len(rows) >= 8
    with fake_root():
        n = {}
        quiet(gg.ratings, n, {})
    for ln in rows:
        name, _, status = [c.strip() for c in ln.strip("|").split("|")][:3]
        tags = [t.strip(" `") for t in name.split(",")]
        for t in tags:
            assert f"{{{{ratings.{t}.status}}}}" in status, f"{t}: hand-typed status {status!r}"
            assert f"ratings.{t}.status" in n, f"{t} is not in guide_gen.ratings()"


def test_first_packs_voice_column_counts():
    with fake_root() as (d, _):
        pack_csv(d, "ab_ta", "line,text,stage,clear,voice,notes", ["1,x,1_tts,,4,", "1,x,2_world,,,"])
        pack_csv(d, "abl_en", "line,text,stage,natural,clear,notes", ["1,x,A_tts,,,"])
        n = {}
        quiet(gg.ratings, n, {})
    assert n["ratings.ab_ta.status"] == "1 of 2 rows rated" and n["ratings.ab_ta.1_tts.voice"] == "4.00"
    assert n["ratings.abl_en.status"] == gg.PENDING
    assert n["ratings.ab_en.status"].startswith(gg.NOT_MEASURED)


# ---------- 4: the flag table is found by its heading ----------
def test_flag_table_found_by_title():
    table = "| Flag | x |\n|---|---|\n| `--aa` | 1 |\n| `--bb` / `--no-bb` | 2 |\n"
    want = {"--aa", "--bb", "--no-bb"}
    for head in ("### 15.1 Every flag of sing_world.py", "### 17.4 Every flag of `sing_world.py`"):
        with patched((gg, "help_flags", lambda *a: want), (cg, "FAIL", [])):
            quiet(cg.check_flags, f"# x\n\n{head}\n\n{table}\n### 15.2 Every tool\n\n| `--zz` | 3 |\n")
            assert cg.FAIL == [], cg.FAIL
    with patched((gg, "help_flags", lambda *a: want), (cg, "FAIL", [])):
        quiet(cg.check_flags, "# x\n\n### 15.1 Something else\n")
        assert len(cg.FAIL) == 1 and "Every flag of sing_world.py" in cg.FAIL[0]


# ---------- 7 + 8: long code lines ----------
def has_reportlab():
    try:
        import reportlab, uharfbuzz  # noqa: F401
        return True
    except ImportError:
        print("  SKIP (no reportlab: .venv311 only)")
        return False


def join_wrapped(lines, cmd):
    """what a reader gets after following the rule in the guide: backtick / » = the next line belongs here"""
    s = lines[0]
    for x in lines[1:]:
        x = x[4:]
        if s.endswith(bg.JOIN_MARK):
            s = s[:-1] + x
        else:
            s = (s[:-2] if cmd else s) + " " + x
    return s


def test_wrap_line_never_stops():
    m = len                                                   # 1 point per letter
    long_path = "F:\\" + "\\".join(["verylongfoldername"] * 6) + "\\a.txt"
    for text, cmd, kinds in (("py run.py --in " + long_path, True, {"space", "path"}),
                             (long_path, False, {"path"}), ("    " + "b" * 95, False, {"cut"}),
                             ("aa bb " * 20 + "z", True, {"space"}), ("x " + "c" * 90, True, {"space", "cut"}),
                             ("/".join(["dir"] * 30), True, {"path"})):
        lines, got = bg.wrap_line(text, 40, m, cmd)
        assert all(len(x) <= 40 for x in lines), lines
        assert set(got) == kinds, (text, got)
        assert join_wrapped(lines, cmd) == text, lines
        for x, k in zip(lines, got):                          # a backtick only where the break is at a space
            assert x.endswith(" `") == (cmd and k == "space") and x.endswith(bg.JOIN_MARK) == (k != "space")


def test_command_is_not_broken_inside_quotes():
    lines, kinds = bg.wrap_line('py a.py --text "one two three four" --tag _x', 24, len, True)
    assert not any(x.count('"') % 2 and x.endswith("`") for x in lines), lines


def test_wrap_keeps_tamil_letters_whole():
    import unicodedata
    lines, kinds = bg.wrap_line("பாடுதுகரையில்" * 6, 20, len, False)
    assert set(kinds) == {"cut"} and len(lines) > 2
    assert not any(unicodedata.category(x.strip()[0]).startswith("M") for x in lines[1:])


def test_code_block_fits_the_page():
    if not has_reportlab():
        return
    import pymupdf
    from reportlab.platypus import SimpleDocTemplate
    quiet(bg.setup_fonts)
    S, avail = bg.styles(), 490
    long_path = "F:\\" + "\\".join(["verylongfoldername"] * 12)
    blocks = [(["py x.py --in " + long_path], ""), (["q" * 400], "text"),
              (["பாடுதுகரையில்" * 20], "text"), (["py s.py --words " + "கடல் அலை கரையில் " * 14 + "--tag _a"], ""),
              (['  "rom": "ṇam", "t": "ணம்"'], "text")]
    d = tempfile.mkdtemp()
    try:
        with patched((bg, "WRAPPED", [])):
            fl = [f for b, lang in blocks for f in bg.code_block(b, lang, S, avail)]
            assert {k for k, _ in bg.WRAPPED} == {"space", "path", "cut"}
        p = os.path.join(d, "a.pdf")
        SimpleDocTemplate(p, leftMargin=52, rightMargin=53).build(fl)          # A4 is 595 wide
        with pymupdf.open(p) as doc:
            right = max(w[2] for pg in doc for w in pg.get_text("words"))
            text = "".join(pg.get_text() for pg in doc)
        assert right <= 595 - 53, right
        assert "--tag" in text and "`" in text                                 # Tamil command keeps its backtick
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------- 5: TOC links ----------
def test_toc_links_stop_before_the_body():
    try:
        import pymupdf
    except ImportError:
        print("  SKIP (no pymupdf)"); return
    d = pymupdf.open()
    for _ in range(5):                                        # cover, 2 TOC pages, 2 body pages
        d.new_page()
    def link(p, k, x0=10, x1=90):
        for i in range(k):
            d[p].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(x0, 10 + 12 * i, x1, 20 + 12 * i),
                              "page": 0, "to": pymupdf.Point(0, 0)})
    link(1, 3); link(1, 3); link(1, 3, 300, 310)              # an entry = title linked twice + page number once
    link(2, 2); link(2, 2); link(2, 2, 300, 310)
    link(3, 6, 300, 310); link(4, 6)
    d = pymupdf.open("pdf", d.tobytes())
    assert bg.count_toc_links(d, 4) == 5                      # body starts on page 4: its 12 links do not count


def test_heading_count_ignores_code():
    md = "# Title\n\n## 1. A\n\n```\n# a comment\n## b\n```\n\n### 1.1 B\n#### small\n"
    assert bg.count_headings(md) == 2


# ---------- 6: _prev.pdf ----------
def test_prev_pdf_only_replaced_when_version_is_known():
    d = tempfile.mkdtemp()
    try:
        a, b = os.path.join(d, "g.pdf"), os.path.join(d, "g_prev.pdf")
        for old, want in ((None, "older"), (bg.GUIDE_VERSION, "older"), ("1.0", "current")):
            write(a, "current"); write(b, "older")
            with patched((bg, "pdf_version", lambda p: old)):
                quiet(bg.keep_previous, a, b)
            assert open(b).read() == want, (old, open(b).read())
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------- 10: numbers with a unit are not links ----------
def test_linkify_skips_units():
    with patched((bg, "ANCHORS", {"3.5", "2.10", "4.2", "11", "11.9"})):
        for s in ("(3.5 s)", "(2.10 dB)", "(3.5 ms)", "(2.10 dBTP)", "(3.5 LUFS)", "(3.5 %)", "(3.5 st)",
                  "(3.5 Hz)", "(4.2 kHz)", "(3.5 MB)", "(4.2 GB)", "(3.5 x)", "(3.5 beat)", "(3.5 beats)",
                  "(3.5s)", "(4.2x)", "chapter 11 %"):
            assert bg.linkify(s) == s, bg.linkify(s)
        for s in ("(3.5)", "see 4.2 for more", "(11.9, 2.10)", "chapter 11", "see 3.5 so", "(4.2 stage)"):
            assert "<a href" in bg.linkify(s), s


# ---------- 11: cover text ----------
def test_cover_parts_from_headings():
    md = ("# Doc\n\n# Part 1 - For all\n\n## 1. Summary\n\n### 1.1 X\n\n```\n## 9. not a heading\n```\n\n## 2. Results\n\n"
          "# Part 2 - Reference & more\n\n## 3. Appendix\n")
    assert bg.cover_parts(md) == ["<b>Part 1 - For all</b> (chapters 1-2): Summary, Results.",
                                  "<b>Part 2 - Reference &amp; more</b> (chapter 3): Appendix."]
    src = open(os.path.join(ROOT, "docs", "build_guide.py"), encoding="utf-8").read()
    assert "chapters 1-10" not in src and "chapters 11-15" not in src


# ---------- 9: Tamil can be searched and copied ----------
def test_tamil_text_layer():
    if not has_reportlab():
        return
    import pymupdf
    from reportlab.platypus import SimpleDocTemplate
    quiet(bg.setup_fonts)
    S = bg.styles()
    text = "கடல் அலை கரையில் **பாடுது** மெல்ல (ல்) கொண்டு போகும் kaṭal alai"
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "a.pdf")
        fl = [bg.para(text, S, "body"), bg.para("wrap: " + "காலை வெயில் " * 30, S, "body"),
              bg.make_table([["word", "x"], ["பாடுது", "பா \\| டு \\| து"]], S, 480)] \
            + bg.code_block(["py a.py --words சிரிப்பு --tag _a"], "", S, 480)
        SimpleDocTemplate(p).build(fl)
        with pymupdf.open(p) as doc:
            got = " ".join("".join(pg.get_text() for pg in doc).split())
            hits = doc[0].search_for("கரையில்")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for w in ("கடல் அலை கரையில்", "பாடுது", "மெல்ல", "கொண்டு போகும்", "பா | டு | து", "--words சிரிப்பு --tag", "kaṭal alai"):
        assert w in got, (w, got[:300])
    assert got.count("காலை வெயில்") >= 27 and got.count("காலை") == 30     # a line end may split a pair
    assert hits and hits[0].width > 5


# ---------- 12: worker numbers of old renders are capped too ----------
def test_run_numbers_use_the_error_cap():
    with fake_root() as (d, _):
        def res(tag, asr):
            write(os.path.join(d, "out", "svc_work", tag, "result.json"), json.dumps({"seconds": 1.0, "asr": asr}))
        res("t1", {"mean_err": 0.5, "mean_loss": -4.1, "kept": 0, "lines": [{"err": 0.4, "base_err": 4.5}]})
        res("t2", {"mean_err": 0.5, "mean_loss": -4.1, "kept": 0})
        (n, _), _ = quiet(bg.collect_numbers)
    assert n["run.t1.asr_mean_loss"] == "-0.600" and n["run.t1.asr_mean_loss_raw"] == "-4.100"
    assert n["run.t2.asr_mean_loss"] == "not recomputed"


# ---------- 13: decision log ----------
def test_decision_table_is_one_table_sorted_by_date():
    lines = open(os.path.join(ROOT, "docs", "DECISIONS.md"), encoding="utf-8").read().splitlines()
    first = lines.index("| Date | Phase | Decision | Why | Undo |")
    rows = [k for k, ln in enumerate(lines) if ln.startswith("| 20")]
    assert rows == list(range(first + 2, first + 2 + len(rows))), "a blank line breaks the table"
    dates = [lines[k][2:12] for k in rows]
    assert dates == sorted(dates)
    assert len(gg.decisions_table().splitlines()) == len(rows) + 2


# ---------- 15: commands of HOW_IT_WORKS are checked too ----------
def test_how_it_works_commands_have_no_placeholder():
    d = tempfile.mkdtemp()
    try:                                                  # never write the real snapshot from a test
        snap = shutil.copy(bg.NUMBERS, d)
        with patched((bg, "NUMBERS", snap)):
            md, _ = quiet(cg.expanded, cg.HOW)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    assert "{{" not in md and "check_recording.py" in md
    with patched((cg, "FAIL", []), (cg, "help_of", lambda t: ({"--x"}, "", 0))):
        quiet(cg.check_commands, md, False, "HOW_IT_WORKS.md")
        bad = [f for f in cg.FAIL if "placeholder" in f or "script not found" in f]
    assert bad == [], bad


def test_placeholder_command_fails_unless_not_run():
    cmd = "```\n.venv311\\Scripts\\python.exe tools\\check_recording.py input_voice_data\\%s.wav\n```\n"
    for before, name, n in (("Try this:\n\n", "FILE", 1), ("Try (not run):\n\n", "FILE", 0),
                            ("Try (not run):\n\n", "me_x", 0), ("Try this:\n\n", "me_x", 1)):
        with patched((cg, "FAIL", []), (cg, "help_of", lambda t: (set(), "", 0))):
            quiet(cg.check_commands, before + cmd % name, False, "x.md")
            assert (len(cg.FAIL) > 0) == bool(n), (before, name, cg.FAIL)


# ---------- 17: a missing package in the optional .venv is not a failure ----------
def test_missing_package_in_314_venv_is_skipped():
    tb = "Traceback (most recent call last):\n  File \"t.py\"\n"
    missing = tb + "ModuleNotFoundError: No module named 'scipy.signal'\n"
    ours = tb + "ModuleNotFoundError: No module named 'delivery'\n"
    fail = tb + "AssertionError\n"
    c = lambda code, out, venv=".venv": cg.test_outcome(venv, code, out)
    assert c(1, missing) == ("skipped (env: no scipy)", None)
    assert c(1, "PASS test_a\nFAIL test_b\n1/2 passed\n" + missing)[0] == "1/2 (1 skipped, env: no scipy)"
    assert c(1, "PASS test_a\nFAIL test_b\n1/2 passed\n" + missing)[1] is None
    assert c(1, ours)[1] and c(1, "PASS test_a\nFAIL test_b\n1/2 passed\n" + ours)[1]                 # our own bug
    assert c(1, "FAIL test_a\nFAIL test_b\n0/2 passed\n" + missing + fail)[1]                          # one real failure
    assert c(1, missing, ".venv311")[1]                                                                # main venv: never skipped
    assert c(0, "SKIP x\n5/5 passed\n") == ("5/5 (1 skip)", None)
    assert c(None, "")[0] == "skipped (env: no Python)" and c(None, "", ".venv311")[1]


if __name__ == "__main__":
    fails = 0
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            fails += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - fails}/{len(tests)} passed")
    sys.exit(1 if fails else 0)
