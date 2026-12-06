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
    assert s("நிலா") == ["நி", "லா"]                                 # Tamil: akshara split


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
    words = list(dict.fromkeys((e["wid"], e["word"]) for e in sc[0]["syllables"]))
    assert [w for _, w in words] == ["நிலா", "வெளிச்சம்", "இரவில்"]
    assert [e["t"] for e in sc[0]["syllables"]] == ["நி", "லா", "வெ", "ளிச்", "சம்", "இ", "ர", "வில்"]
    old = ms.annotate(ms.parse(text), 90)
    assert len([e for e in old[0]["syllables"] if e["t"] != "~"]) >= 8   # make_song: aksharas too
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


# ---------- one voice (sing_voice) ----------
def test_rms_norm_equal_loudness():
    import sing_voice as sv
    t = np.arange(sv.SR // 2) / sv.SR
    a, b = 0.9 * np.sin(2 * np.pi * 200 * t), 0.05 * np.sin(2 * np.pi * 200 * t)
    ra, rb = (np.sqrt((sv.rms_norm(x) ** 2).mean()) for x in (a, b))
    assert abs(20 * np.log10(ra / rb)) < 0.1


def test_split_by_silence_three_words():
    import sing_voice as sv
    burst = np.sin(2 * np.pi * 200 * np.arange(int(0.3 * sv.SR)) / sv.SR)
    gap = np.zeros(int(0.1 * sv.SR))
    x = np.concatenate([gap, burst, gap, burst, gap, burst, gap])
    sp = sv.split_by_silence(x, 3)
    assert len(sp) == 3
    for k, (s, e) in enumerate(sp):                   # each span holds one burst centre
        mid = 0.1 + 0.15 + k * 0.4
        assert s < mid < e, (k, s, e)


def test_word_spans_from_marks():
    import sing_voice as sv
    marks = [["hi", 0.1, 0.3], ["there", 0.5, 0.9]]
    assert sv.word_spans(marks, 3, 1.0) is None       # wrong count -> caller splits by silence
    sp = sv.word_spans(marks, 2, 1.0)
    assert np.allclose(sp[0], (0.1, 0.33)) and sp[1][0] == 0.5   # end runs 30 ms into gap


def test_pick_voice_single():
    import sing_voice as sv
    assert sv.pick_voice("edge", "x-Voice") == "x-Voice"
    old = os.environ.pop("EDGE_VOICE", None)
    try:
        os.environ["EDGE_VOICE"] = "en-GB-SoniaNeural"
        assert sv.pick_voice("edge", "") == "en-GB-SoniaNeural"
    finally:
        os.environ.pop("EDGE_VOICE", None)
        if old:
            os.environ["EDGE_VOICE"] = old
    assert sv.pick_voice("sapi", "") == "default"


# ---------- template pick (fit_template) ----------
def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8-sig") as f:
        return f.read()


def test_templates_json_same_as_builtin():
    import fit_template as ft
    tp, moods, src = ft.load_templates()
    assert src == "templates.json" and moods == ft.BUILTIN_MOODS
    assert [t for t in tp] == ft.BUILTIN


def test_templates_json_fallback():
    import fit_template as ft
    assert ft.load_templates(os.path.join(ROOT, "no_such.json"))[0] is ft.BUILTIN
    p = _tmp("{ broken json")
    try:
        tp, _, src = ft.load_templates(p)
        assert tp is ft.BUILTIN and "broken" in src
    finally:
        os.remove(p)
        ft.load_templates()                          # restore MOODS from the real file


def test_song_features_hook():
    import fit_template as ft
    F = ft.song_features(_read("hook.txt"))
    assert F["lines"] == 4 and F["syl_mean"] < 5
    assert F["repeat"] > 0.5 and F["energy"] > 0.5
    C = ft.song_features(_read("cat.txt"))
    assert C["repeat"] < 0.3 and C["energy"] < 0.35 and C["moods"]["calm"] > 5


def test_auto_pick_and_override():
    import fit_template as ft
    assert ft.choose(_read("cat.txt"), "auto")[0]["id"] == "lullaby"
    assert ft.choose(_read("hook.txt"), "auto")[0]["id"] in ("hook_chant", "kuthu")
    tpl, rows, F = ft.choose(_read("cat.txt"), "ballad")
    assert tpl["id"] == "ballad" and len(rows) == len(ft.TEMPLATES)
    assert ft.reason(rows[0], F).startswith(rows[0]["t"]["id"] + ":")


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


# ---------- speed levels + caps (Part A) ----------
def test_speed_levels():
    sc = _score("love~~~~ is all we need\nfa*4 la la la")
    beat = 60 / 80
    ok = {v * dv.BEAT_UNIT for _, v in dv.LEVELS.values()}
    for e in (e for l in sc for e in l["syllables"]):
        assert 1 <= e["speed"] <= 4
        assert min(abs(e["dur_s"] / beat - v) for v in ok) < 0.01, e
    love = sc[0]["syllables"][0]
    assert love["speed"] == 4 and abs(love["dur_s"] - 2.5 * dv.BEAT_UNIT * beat) < 0.01


def test_pitch_window():
    with open(os.path.join(ROOT, "sing.txt"), encoding="utf-8-sig") as f:
        sc = _score(f.read())
    notes = [e["note"] for l in sc for e in l["syllables"]]
    c = int(np.median(notes))
    assert max(abs(n - c) for n in notes) <= dv.PITCH_WINDOW + 1      # +1: median vs snapped centre
    assert all((n - ms.TONIC) % 12 in ms.SCALES["minor"] for n in notes)


def test_hold_vowel_len():
    import sing_voice as sv
    x = np.sin(2 * np.pi * 220 * np.arange(int(0.2 * ms.SR)) / ms.SR)
    y = sv.hold_vowel(x, ms.SR)
    assert len(y) >= ms.SR and np.isfinite(y).all()
    assert np.abs(np.diff(y)).max() < 0.2                           # no clicks at the loop joins


def test_stretch_cap():
    import sing_voice as sv
    x = np.sin(2 * np.pi * 220 * np.arange(int(0.1 * ms.SR)) / ms.SR)
    y = sv.shift_stretch(x, 2 * ms.SR, 0.0)
    assert len(y) == 2 * ms.SR and np.abs(y[: int(1.8 * ms.SR)]).max() > 0.3   # filled, not silence


def test_world_shift():
    import sing_voice as sv
    if not sv.HAVE_WORLD:
        return print("  SKIP (no pyworld)")
    t = np.arange(int(0.4 * ms.SR)) / ms.SR
    x = sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 8)) * 0.3   # buzzy 150 Hz voice
    y = sv.world_shift_stretch(x, int(0.8 * ms.SR), 3.0)
    assert len(y) == int(0.8 * ms.SR)
    f = sv.est_f0(y, default=None)
    assert f and abs(12 * np.log2(f / 150) - 3.0) < 0.5, f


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
