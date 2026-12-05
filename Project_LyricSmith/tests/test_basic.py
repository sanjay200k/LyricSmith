"""Basic LyricSmith tests. Plain asserts; pytest also works if installed.

   .venv311\\Scripts\\python.exe tests\\test_basic.py
"""
import json, os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import make_song as ms
import delivery as dv
import export as ex

try:
    import sing_world as sw                       # needs pyworld + scipy (.venv311)
except ImportError:
    sw = None


def _tmp(text, bom=False):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                    encoding="utf-8-sig" if bom else "utf-8")
    f.write(text); f.close()
    return f.name


def _score(text, **kw):
    return dv.build_score(ms.parse(text), 80, 1, "minor", True, **kw)[0]


# ---------- parsing ----------
def test_parse_lines_and_stanzas():
    lines = ms.parse("one two\nthree four\n\nfive six\n")
    assert [l[1] for l in lines] == ["one two", "three four", "five six"]
    assert [(l[2], l[3]) for l in lines] == [(0, 0), (0, 1), (1, 0)]


def test_label_regex():
    lines = ms.parse("Male Part\nhello\nFemales : la la\nMale voices sing\nFemale:\nbye")
    assert lines[0][:2] == ("male_solo", "hello")
    assert lines[1][:2] == ("females_group", "la la")
    assert lines[2][:2] == ("females_group", "Male voices sing")     # a lyric, not a label
    assert lines[3][:2] == ("female_solo", "bye")


def test_syllables():
    s = ms.syllables
    assert s("moonlight") == ["moon", "light"]
    assert s("little") == ["lit", "tle"]
    assert s("under") == ["un", "der"]
    assert s("sleeping") == ["slee", "ping"]
    assert s("dance") == ["dance"] and s("bright") == ["bright"]
    assert s("நிலா") == ["நிலா"]                                     # no Latin vowels: one part


def test_bom_file():
    p = _tmp("Soft rain falls\n", bom=True)
    try:
        assert ms.read_lyrics(p)[0][1].startswith("Soft")
    finally:
        os.remove(p)


def test_closed_rule():
    assert ms.is_closed(".", 0) and ms.is_closed("!", 0) and ms.is_closed("", 1)
    assert not ms.is_closed(",", 1) and not ms.is_closed("...", 0) and not ms.is_closed("", 0)
    assert ms.is_closed(",", 0, final=True)


# ---------- empty / odd input ----------
def test_empty_lyrics_clean_exit():
    p = _tmp("")
    try:
        ms.read_lyrics(p)
        assert False, "should exit"
    except SystemExit as e:
        assert "no lyrics" in str(e.code)
    finally:
        os.remove(p)


def test_empty_score_no_crash():
    assert len(ms.voice_audio([])) == ms.SR
    assert ms.pick_chords([], 80, "minor")[0] == [0]
    import sing_voice as sv
    assert len(sv.render_sung([], "sapi", "")) == ms.SR
    if sw:
        try:
            sw.render_world([])
            assert False, "should raise"
        except ValueError:
            pass


def test_tamil_line_no_crash():
    text = "நிலா வெளிச்சம் இரவில்\nMale voices sing tonight."
    sc = _score(text)
    assert [e["word"] for e in sc[0]["syllables"]] == ["நிலா", "வெளிச்சம்", "இரவில்"]
    old = ms.annotate(ms.parse(text), 90)
    assert len(old[0]["syllables"]) == 3                          # make_song keeps Tamil words
    assert ms.voice_audio(old).size > 0


# ---------- score ----------
def test_score_fields():
    with open(os.path.join(ROOT, "sing.txt"), encoding="utf-8-sig") as f:
        sc = _score(f.read())
    syl = [e for l in sc for e in l["syllables"]]
    assert len(sc) == 12 and syl
    for e in syl:
        for k in ("t", "note", "start_s", "dur_s", "vol_db", "word", "wid", "sidx"):
            assert k in e, k
        assert e["dur_s"] > 0 and -30 <= e["vol_db"] <= -3
    starts = [e["start_s"] for e in syl]
    assert starts == sorted(starts)


def test_wiggle_flag():
    text = "a little cat with eyes so bright\nwanders softly through the night"
    assert not any(e.get("wiggled") for l in _score(text, wiggle=0) for e in l["syllables"])
    assert any(e.get("wiggled") for l in _score(text, wiggle=1) for e in l["syllables"])


def test_stanza_gap():
    sc = _score("one two.\nthree four.\n\nfive six.\nseven eight.")
    gap = lambda i: sc[i + 1]["syllables"][0]["start_s"] - (sc[i]["syllables"][-1]["start_s"]
                                                             + sc[i]["syllables"][-1]["dur_s"])
    assert abs(gap(1) - gap(0) - ms.STANZA_GAP * 60 / 80) < 0.01


def test_markup_underscore_and_soft():
    tags, ws = dv.parse_line("[soft] rock_n_roll quiet_ loud^")
    w = [x for x in ws if x["kind"] == "word"]
    assert tags == ["soft"] and w[0]["raw"] == "rock_n_roll" and w[0]["emph"] == ""
    assert w[1]["emph"] == "soft" and w[2]["emph"] == "loud"


# ---------- export ----------
def test_midi_and_lrc():
    sc = _score("a little cat\nwith eyes so bright.")
    d = tempfile.mkdtemp()
    tpb, notes = ex.read_midi_notes(ex.write_midi(os.path.join(d, "t.mid"), sc, 80, -1))
    syl = [e for l in sc for e in l["syllables"]]
    assert tpb == ex.TPB and len(notes) == len(syl)
    assert [n[1] for n in notes] == [e["note"] - 12 for e in syl]
    with open(ex.write_lrc(os.path.join(d, "t.lrc"), sc), encoding="utf-8") as f:
        rows = f.read().splitlines()
    assert rows[1] == "[00:00.00]a little cat"


# ---------- audio ----------
def test_render_short_line_sine():
    y = ms.voice_audio(_score("hello bright night"))
    assert np.isfinite(y).all() and np.abs(y).max() > 0.5


def test_lufs_ebu_sine():
    if not sw:
        return print("  SKIP (no pyworld)")
    t = np.arange(10 * sw.SR) / sw.SR
    x = 10 ** (-23 / 20) * np.sin(2 * np.pi * 1000 * t)
    assert abs(sw.lufs(np.stack([x, x])) + 23.0) < 0.1


def test_true_peak_limiter():
    if not sw:
        return print("  SKIP (no pyworld)")
    n = sw.SR
    x = np.sin(2 * np.pi * sw.SR / 4 * np.arange(n) / sw.SR + np.pi / 4) * 1.5
    y = sw.limit(np.stack([x, x]))
    assert sw.true_peak_db(y) <= -0.99


def test_render_short_line_world():
    """One real line through WORLD. Uses the TTS cache; skipped if offline and not cached."""
    if not sw:
        return print("  SKIP (no pyworld)")
    sc = _score("A little cat with eyes so bright,")
    key = sw._key("A little cat with eyes so bright", sw.VOICE)
    if not os.path.exists(os.path.join(sw.CACHE, key + ".mp3")):
        return print("  SKIP (line not in cache/; run sing_world.py on sing.txt once)")
    y, t0, _ = sw.render_line(sc[0], sw.VOICE, -1, 0.0, np.random.default_rng(1))
    dur = sc[0]["syllables"][-1]["start_s"] + sc[0]["syllables"][-1]["dur_s"]
    assert np.isfinite(y).all() and np.abs(y).max() > 0 and len(y) / sw.SR >= dur


if __name__ == "__main__":
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - bad}/{len(tests)} passed")
    sys.exit(1 if bad else 0)
