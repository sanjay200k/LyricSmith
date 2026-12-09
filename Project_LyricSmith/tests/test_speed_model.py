"""Pattern extraction (UltraStar + MIDI/KAR) -> patterns.db, features, learned speed model, --speed-source.
Tiny fixture only (tests/data/patterns: own words, + one KAR made here). No audio. Runs in .venv311 and .venv.

   .venv311\\Scripts\\python.exe tests\\test_speed_model.py
"""
import os, shutil, struct, sys, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import extract_patterns as xp
from lyricsmith import features as ft
from lyricsmith import speed_model as sm

FIX = os.path.join(HERE, "data", "patterns")
TMP = tempfile.mkdtemp(prefix="ls_pat_")


def varlen(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.insert(0, (v & 0x7F) | 0x80); v >>= 7
    return bytes(out)


def make_kar(path, tpb=480):
    """one-track KAR: lyric (FF 05) events + notes. '/' = new line, leading space = new word.
    Pattern: short function words, normal words, long line ends (same as the UltraStar fixtures)."""
    sylls = [("we", 0.5), (" walk", 1), (" a", 0.5), (" long", 1), (" road", 3),
             ("/the", 0.5), (" night", 1), (" is", 0.5), (" warm", 1), (" now", 3.5)]
    ev, t_prev, t = b"", 0, 0
    ev += b"\x00\xff\x51\x03" + (500000).to_bytes(3, "big")             # 120 bpm
    for k, (txt, beats) in enumerate(sylls):
        d = int(t * tpb) - t_prev
        data = txt.encode()
        ev += varlen(d) + b"\xff\x05" + varlen(len(data)) + data
        ev += b"\x00\x90" + bytes([60 + k % 5, 90])
        dur = int(beats * tpb)
        ev += varlen(dur) + b"\x80" + bytes([60 + k % 5, 0])
        t_prev = int(t * tpb) + dur
        t += beats
    ev += b"\x00\xff\x2f\x00"
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpb) + b"MTrk" + struct.pack(">I", len(ev)) + ev)


def fixture_folder():
    d = os.path.join(TMP, "songs")
    if not os.path.isdir(d):
        shutil.copytree(FIX, d)
        make_kar(os.path.join(d, "fixture_c.kar"))
        with open(os.path.join(d, "notes.txt"), "w") as f:
            f.write("not a song file\n")                                 # ignored (no #BPM)
    return d


def fixture_db():
    p = os.path.join(TMP, "patterns.db")
    if not os.path.isfile(p):
        xp.build_db(fixture_folder(), p, quiet=True)
    return p


def test_ultrastar_parse_and_melisma():
    with open(os.path.join(FIX, "fixture_a.txt"), encoding="utf-8") as f:
        head, lines = xp.parse_ultrastar(f.read())
    assert head["BPM"] == "120" and len(lines) == 3 and lines[0][0] == (0, 2, 5, "The")
    syl = xp.ultrastar_syllables(head, lines)
    assert [s["text"] for s in syl[0]] == ["The", "morn", "ing", "sky", "glows,"]
    assert [s["new_word"] for s in syl[0]] == [True, True, False, True, True]
    assert syl[0][0]["dur_beats"] == 0.5 and syl[0][4]["dur_beats"] == 3.0
    assert syl[2][-1]["text"] == "bend" and syl[2][-1]["dur_beats"] == 4.0   # '~' melisma joined (12+4 units)


def test_kar_parse_lines_words_durations():
    p = os.path.join(TMP, "one.kar"); make_kar(p)
    tpb, notes, lyr = xp.parse_smf(open(p, "rb").read())
    assert tpb == 480 and len(notes) == 10 and len(lyr) == 10
    lines = xp.midi_syllables(tpb, notes, lyr)
    assert len(lines) == 2 and [s["text"] for s in lines[1]] == ["the", "night", "is", "warm", "now"]
    assert lines[0][4]["dur_beats"] == 3.0 and lines[0][0]["dur_beats"] == 0.5 and lines[1][0]["new_word"]


def test_build_db_rows_levels_and_dedup():
    import sqlite3
    p = fixture_db()
    con = sqlite3.connect(p)
    songs = con.execute("SELECT kind, n_syllables FROM songs ORDER BY file").fetchall()
    assert [k for k, _ in songs] == ["ultrastar", "ultrastar", "kar"] or sorted(k for k, _ in songs) == \
        ["kar", "ultrastar", "ultrastar"]
    ends = con.execute("SELECT level FROM syllables WHERE line_end = 1").fetchall()
    funcs = con.execute("SELECT level FROM syllables WHERE func = 1 AND dur_beats <= 0.5").fetchall()
    assert ends and all(lvl >= 3 for (lvl,) in ends), ends                # long line ends -> slow/hold
    assert funcs and all(lvl == 1 for (lvl,) in funcs), funcs             # short function words -> fast
    con.close()
    again = xp.build_db(fixture_folder(), p, quiet=True)                  # same files: nothing added
    assert again["songs"] == 0


def test_level_edges():
    assert [xp.level_of(r) for r in (0.5, 0.69, 0.7, 1.0, 1.3, 1.99, 2.0, 3.5)] == [1, 1, 2, 2, 3, 3, 4, 4]


def test_features():
    f = ft.word_features("glows,", 4, 5, n_syl=1)
    assert f["line_end"] == 1 and f["punct"] == 1 and f["pos"] == 1.0 and f["lang"] == "en"
    f = ft.word_features("the", 0, 5)
    assert f["func"] == 1 and f["pos"] == 0.0 and f["line_end"] == 0
    assert ft.word_features("அம்மா", 0, 2)["lang"] == "ta"
    assert ft.vowel_long("மா", "ta") == 1 and ft.vowel_long("ம", "ta") == 0
    assert ft.vowel_long("moon") == 1 and ft.vowel_long("sit") == 0
    v = ft.vector(ft.syllable_features("road", 4, 5, "road", 0, 1))
    assert len(v) == len(ft.NAMES)


def test_model_empty_falls_back_to_rules():
    m = sm.SpeedModel([])
    f = ft.syllable_features("love", 2, 3, "love", 0, 1)
    assert m.n == 0 and m.predict(f, rule=3) == 3 and m.summary() == "empty (rules only)"
    msgs = []
    assert sm.choose("rules") is None
    assert sm.choose("learned", os.path.join(TMP, "missing.db"), warn=msgs.append) is None
    assert sm.choose("auto", fixture_db(), warn=msgs.append) is None                    # < 500 rows
    assert any("no patterns" in s for s in msgs) and any("< 500" in s for s in msgs)
    assert sm.choose("learned", fixture_db(), warn=msgs.append).n > 0


def test_model_learns_line_end_hold_and_function_word():
    m = sm.SpeedModel.from_db(fixture_db())
    end = ft.syllable_features("sea", 4, 5, "sea", 0, 1)
    func = ft.syllable_features("the", 0, 5, "the", 0, 1)
    mid = ft.syllable_features("garden", 2, 5, "gar", 0, 2)
    assert m.predict(end, rule=2) >= 3 and m.predict(func, rule=2) == 1 and m.predict(mid, rule=2) == 2


def test_level_for_keeps_repeat_and_tags():
    m = sm.SpeedModel.from_db(fixture_db())
    w = {"clean": "sea", "punct": "", "rep": 1}
    base = sm.level_for(m, w, 4, 5, "sea", 0, 1, 2, [])
    slow = sm.level_for(m, w, 4, 5, "sea", 0, 1, 3, ["slow"])                # rule 2 + [slow]
    assert slow == min(4, base + 1)
    assert sm.level_for(m, dict(w, rep=4), 4, 5, "sea", 0, 1, 1, []) == 1    # repeats stay rules
    assert sm.level_for(None, w, 4, 5, "sea", 0, 1, 2, []) == 2


def test_heldout_accuracy_report():
    rows = sm.load_rows(fixture_db())
    r = sm.evaluate(rows)
    assert r["songs"] == 3 and r["n"] == len(rows) and 0 <= r["accuracy_model"] <= 1
    print(f"   fixture only (NOT a real result): leave-one-song-out accuracy model "
          f"{r['accuracy_model']:.2f} vs rules {r['accuracy_rules']:.2f} on {r['n']} syllables")


def test_build_score_default_unchanged_and_learned_valid():
    import delivery as dv
    import make_song as ms
    lines = ms.read_lyrics(os.path.join(ROOT, "tests", "data", "en_50.txt"))
    a, _ = dv.build_score(lines, 80, 1, "minor", True)
    b, _ = dv.build_score(lines, 80, 1, "minor", True, speed_model=None)
    assert a == b
    c, _ = dv.build_score(lines, 80, 1, "minor", True, speed_model=sm.SpeedModel.from_db(fixture_db()))
    lv = [s["speed"] for ln in c for s in ln["syllables"]]
    assert lv and all(1 <= x <= 4 for x in lv)
    src = open(os.path.join(ROOT, "delivery.py"), encoding="utf-8").read()
    assert 'add_argument("--speed-source", default="rules"' in src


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
