"""Pattern transfer (2026-12-11, guide v3.8): schema, sources C / A (UltraStar, KAR) / B (audio), fit, helper.
Synthetic only (no real song, no model). Source B needs librosa (.venv311); in the old .venv it prints SKIP.

   .venv311\\Scripts\\python.exe tests\\test_pattern_transfer.py
"""
import argparse, copy, os, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_song as ms                                               # noqa: E402
import delivery as dv                                                # noqa: E402
from lyricsmith import pattern_schema as ps                          # noqa: E402
from lyricsmith import pattern_sources as src                        # noqa: E402
from lyricsmith import pattern_fit as pf                             # noqa: E402

HAND_TA = """#name t_ta
#bpm 80
#lang ta
#gap_ms 600
na:1 naa:3! | na:1 -na:1 naa:2 -na:2 ~ naa:2^ -nam:4 .
naa:2 -na:1 na:2 -na:1 | naa:2 -nam:4@64 gap:900 .
"""
HAND_EN = """#bpm 90
#lang en
da:1 -da:1 dum:2^ da:1 daa:2 -da:1 dum:1 da:1 daa:4 .
da:1 da:1 daa:2^ da:1 -daa:2 da:1 | daa:2 -da:1 daa:4 .
"""
TA = "மழை வந்த மாலை நேரம்\nகாற்று மெல்ல பாடல் பாடும்\n"           # 8 + 8 syllables
EN = "Paper boats are sailing down the lane\nI will wait beside the open door\n"   # 9 + 9


def _score(text, bpm=80):
    return dv.build_score(ms.parse(text), bpm, 1, "minor", True)[0]


def _line_ms(ln):
    sy = ln["syllables"]
    return 1000 * (sy[-1]["start_s"] + sy[-1]["dur_s"] - sy[0]["start_s"])


# ---------- schema ----------
def test_validate_ok_and_bad():
    p = src.parse_hand(HAND_TA)
    assert ps.validate(p) == []
    bad = copy.deepcopy(p)
    bad["lines"][0]["slots"][0]["level"] = 7
    bad["lines"][1]["slots"][0].pop("dur_ms")
    bad["source"] = "radio"
    errs = ps.validate(bad)
    assert any("level" in e for e in errs) and any("missing" in e for e in errs) and any("source" in e for e in errs)


def test_json_round_trip(tmp=None):
    import tempfile
    p = src.parse_hand(HAND_TA)
    d = tempfile.mkdtemp()
    path = ps.save(p, os.path.join(d, "x.json"))
    assert ps.load(path) == p
    assert os.path.isfile(os.path.join(d, "x.txt"))


# ---------- source C ----------
def test_hand_parse_values():
    p = src.parse_hand(HAND_TA)
    l0 = p["lines"][0]
    assert [s["level"] for s in l0["slots"]] == [1, 3, 1, 1, 2, 2, 2, 4]
    assert l0["slots"][0]["dur_ms"] == 188 and l0["slots"][7]["dur_ms"] == 938          # 0.25 / 1.25 beat at 80
    assert l0["slots"][1]["is_hold"] and l0["slots"][1]["pause_after_ms"] == 150         # '!' + '|'
    assert l0["slots"][5]["breath"] and l0["slots"][5]["pause_after_ms"] == 300          # '~'
    assert l0["slots"][6]["stress"] == 1 and l0["slots"][7]["is_hold"]                    # '^', level 4
    assert l0["slots"][1]["vowel_type"] == "nedil" and l0["slots"][0]["vowel_type"] == "kuril"
    assert not l0["slots"][3]["word_start"] and l0["slots"][2]["word_start"]
    assert p["lines"][1]["slots"][-1]["note_midi"] == 64 and p["lines"][1]["gap_after_ms"] == 900
    assert l0["gap_after_ms"] == 600 and p["lines"][1]["start_ms"] == l0["dur_ms"] + 600


def test_hand_round_trip_exact():
    for txt in (HAND_TA, HAND_EN):
        p = src.parse_hand(txt)
        assert src.parse_hand(src.to_hand(p)) == p


def test_hand_bad_token():
    try:
        src.parse_hand("ka:9 la:1 .")
    except ValueError as e:
        assert "level 1-4" in str(e)
    else:
        raise AssertionError("ka:9 must fail")


# ---------- source A ----------
US = """#TITLE:synthetic
#BPM:300
#GAP:1000
: 0 4 2 ka
: 4 2 4 lai
: 8 6 5  ve
: 14 2 4 ~
- 20
: 24 4 0 mel
: 28 8 2  la
E
"""


def test_ultrastar_values_and_round_trip():
    p = src.parse_ultrastar_text(US, lang="ta")
    # BPM 300 -> 1 unit = 50 ms; GAP 1000 ms
    l0, l1 = p["lines"]
    assert l0["start_ms"] == 1000 and [s["dur_ms"] for s in l0["slots"]] == [200, 100, 400]   # melisma ~ extends 've'
    assert l0["slots"][1]["pause_after_ms"] == 100 and l0["slots"][2]["word_start"]
    assert [s["note_midi"] for s in l0["slots"]] == [62, 64, 65]
    assert l1["start_ms"] == 2200 and l0["dur_ms"] == 800 and l0["gap_after_ms"] == 2200 - (1000 + 800)
    assert p["bpm"] == 150 and p["source"] == "ultrastar"
    p2 = src.parse_ultrastar_text(src.to_ultrastar(p, file_bpm=300), lang="ta")
    for a, b in zip(p["lines"], p2["lines"]):
        for k in ("dur_ms", "gap_after_ms"):
            assert a[k] == b[k], k
        assert [(s["dur_ms"], s["pause_after_ms"], s["note_midi"], s["text_ref"], s["word_start"]) for s in a["slots"]] \
            == [(s["dur_ms"], s["pause_after_ms"], s["note_midi"], s["text_ref"], s["word_start"]) for s in b["slots"]]


def test_kar_exact():
    # tpb 480, tempo 750000 us (80 bpm): 1 beat = 750 ms, 1 tick = 1.5625 ms
    lines = [[("ka", 0, 240, 62), (" lai", 240, 480, 64), (" ve", 960, 480, 65)],
             [("mel", 1920, 240, 67), ("la", 2160, 720, 65)]]
    p = src.parse_kar_bytes(src.build_kar(lines), lang="ta")
    l0, l1 = p["lines"]
    assert [s["dur_ms"] for s in l0["slots"]] == [375, 750, 750]
    assert l0["slots"][1]["pause_after_ms"] == 375 and [s["note_midi"] for s in l0["slots"]] == [62, 64, 65]
    assert l1["start_ms"] == 3000 and [s["dur_ms"] for s in l1["slots"]] == [375, 1125]
    assert not l1["slots"][1]["word_start"] and l0["slots"][1]["word_start"]
    assert p["bpm"] == 80 and l0["gap_after_ms"] == 3000 - 2250


# ---------- fit ----------
def test_same_count_one_to_one_and_line_time():
    p = src.parse_hand(HAND_TA)
    sc, rep = pf.apply(_score(TA), p, 80)
    r0 = rep["lines"][0]
    assert r0["status"] == "ok" and r0["n_syl"] == r0["n_slots"] == 8
    for ln, pl in zip(sc, p["lines"]):
        assert abs(_line_ms(ln) - pl["dur_ms"]) <= 0.02 * pl["dur_ms"]


def test_line_starts_follow_pattern_gaps():
    p = src.parse_hand(HAND_TA)
    sc, _ = pf.apply(_score(TA), p, 80)
    end0 = sc[0]["syllables"][-1]["start_s"] + sc[0]["syllables"][-1]["dur_s"]
    assert abs((sc[1]["syllables"][0]["start_s"] - end0) * 1000 - 600) < 2


def test_holds_get_nedil():
    p = src.parse_hand(HAND_TA)
    sc, rep = pf.apply(_score(TA), p, 80)
    sy = sc[0]["syllables"]                          # ம ழை வந் த மா லை நே ரம்
    assert sy[1]["t"] == "ழை" and sy[1]["dur_s"] >= 0.5
    assert rep["lines"][0]["holds_on_nedil"] >= 1


def test_swap_moves_long_vowel_onto_hold():
    hand = "#bpm 80\n#lang ta\nna:4 naa:1 .\n"       # hold first, short second
    p = src.parse_hand(hand)
    sc, rep = pf.apply(_score("மழை\n"), p, 80)      # ம (kuril) ழை (nedil)
    sy = sc[0]["syllables"]
    assert sy[1]["dur_s"] > sy[0]["dur_s"], "nedil must take the long slot"
    assert any(m.startswith("swap") for m in rep["lines"][0]["moves"])


def test_mismatch_split_merge_refuse_loose():
    p = src.parse_hand(HAND_EN)                      # 9 slots per line
    sc, rep = pf.apply(_score("Paper boats are sailing down the lane today\n", 90), p, 90)   # 11 syllables
    assert rep["lines"][0]["status"] == "adjusted"
    assert sum(1 for m in rep["lines"][0]["moves"] if m.startswith("split")) == 2
    assert abs(_line_ms(sc[0]) - p["lines"][0]["dur_ms"]) <= 0.02 * p["lines"][0]["dur_ms"]
    sc, rep = pf.apply(_score("Paper boats sail down the lane\n", 90), p, 90)                  # 7 syllables
    assert sum(1 for m in rep["lines"][0]["moves"] if m.startswith("merge")) == 2
    long_ = "Paper boats are sailing slowly down the winding lane\n"                          # 13
    sc, rep = pf.apply(_score(long_, 90), p, 90)
    assert rep["lines"][0]["status"] == "refused" and rep["refused"] == 1
    sc, rep = pf.apply(_score(long_, 90), p, 90, loose=True)
    assert rep["lines"][0]["status"] == "loose"
    assert abs(_line_ms(sc[0]) - p["lines"][0]["dur_ms"]) <= 0.02 * p["lines"][0]["dur_ms"]


def test_split_never_under_floor():
    hand = "#bpm 80\n#lang en\nda:150 da:150 .\n"   # 150 ms slots cannot split (2 x 75 < 90)
    p = src.parse_hand(hand)
    sc, rep = pf.apply(_score("go away now\n"), p, 80)
    assert rep["lines"][0]["status"] == "refused"
    for e in sc[0]["syllables"]:
        assert e["dur_s"] * 1000 >= pf.SYL_FLOOR_MS - 1 or rep["lines"][0]["status"] == "refused"


def test_word_floor_kept():
    p = src.parse_hand(HAND_EN)
    for lvl in (1,):
        sc, rep = pf.apply(_score(EN, 90), p, 90, min_word_ms="200")
        for ln in sc:
            words = {}
            for e in ln["syllables"]:
                words.setdefault(e["wid"], 0.0)
                words[e["wid"]] += e["dur_s"]
            assert min(words.values()) * 1000 >= 199, words
        for ln, pl in zip(sc, p["lines"]):
            assert abs(_line_ms(ln) - pl["dur_ms"]) <= 0.02 * pl["dur_ms"]


def test_pitch_off_keeps_own_notes_on_uses_pattern():
    p = src.parse_hand(HAND_TA)
    base = _score(TA)
    off, _ = pf.apply(base, p, 80)
    assert [e["note"] for e in off[0]["syllables"]] == [e["note"] for e in base[0]["syllables"]]
    on, _ = pf.apply(base, p, 80, pitch=True)
    assert on[1]["syllables"][-1]["note"] % 12 == 64 % 12


def test_no_pattern_is_unchanged():
    sc = _score(TA)
    a = argparse.Namespace(pattern=None)
    out, rep = pf.from_args(sc, a, 80)
    assert out is sc and rep is None


def test_main_has_pattern_flags():
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "sing_world.py"), "--help"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=ROOT)
    if "pyworld" in (r.stderr or "") and r.returncode:
        return print("  SKIP (no pyworld)")
    for f in ("--pattern ", "--pattern-pitch", "--pattern-loose"):
        assert f in r.stdout, f


def test_lyric_shape_and_check():
    import lyric_shape as ls
    p = src.parse_hand(HAND_TA)
    txt = ls.shape_text(p)
    assert "line 1: 8 syllables" in txt and "holds  : 2, 8" in txt and "na" not in txt.split("rhythm")[0][-40:]
    import tempfile
    d = tempfile.mkdtemp()
    f = os.path.join(d, "l.txt")
    with open(f, "w", encoding="utf-8") as fh:
        fh.write(TA + "இரவு வானில் நிலா சிரிக்கும் இனிய இரவு\n")       # line 3 is far too long
    out, n_ok, n = ls.check(p, f)
    assert n == 3 and "FAIL line 3" in out and "PASS line 1" in out


def test_demo_patterns_valid():
    for n in ("demo_ta", "demo_en", "demo"):
        p = src.read_hand(os.path.join(ROOT, "patterns", n + ".pat"))
        assert ps.validate(p) == [] and p["source"] == "hand"
        assert all(s["note_midi"] is not None for ln in p["lines"] for s in ln["slots"])


def test_transfer_set_variants_and_metrics():
    import ab_pack as ab
    import ab_transfer as at
    assert ab.TRANSFER_RATE == ("natural", "clear_all", "rhythm_ok", "robotic", "voice_ok")
    assert ab.TRANSFER_RATE in ab.RATE_HELP
    v = at.variants("patterns/demo_ta.json")
    assert v[0][2] == [] and v[1][2] == ["--pattern", "patterns/demo_ta.json"]
    assert v[2][2][-2:] == ["--pattern-pitch", "on"]
    assert [p[1] for p in at.PARTS] == ["ABC", "DEF"]                     # diag_voice: 1-letter columns
    base = _score(TA)
    fit, _ = pf.apply(base, src.parse_hand(HAND_TA), 80)
    m0, m1 = at.score_metrics(base, "ta"), at.score_metrics(fit, "ta")
    assert m0["syllables"] == m1["syllables"] == 16
    assert m1["syl_dur_std_ms"] > m0["syl_dur_std_ms"], (m0, m1)           # pattern = less flat than the rules


# ---------- source B ----------
def test_audio_source_synthetic():
    try:
        import librosa  # noqa: F401
        import soundfile as sf
    except ImportError:
        return print("  SKIP (no librosa: .venv311 only)")
    import numpy as np, tempfile
    from lyricsmith import pattern_audio as pa
    sr = 16000

    def tone(f, d):
        t = np.arange(int(sr * d)) / sr
        env = np.minimum(1, np.minimum(t / 0.01, (d - t) / 0.03))
        return 0.4 * env * np.sin(2 * np.pi * f * t)
    sil = lambda d: np.zeros(int(sr * d))                                     # noqa: E731
    y = np.concatenate([sil(0.2), tone(220, 0.3), sil(0.03), tone(262, 0.3), sil(0.03), tone(330, 0.5),
                        sil(0.6), tone(294, 0.4), sil(0.03), tone(247, 0.6), sil(0.3)])
    d = tempfile.mkdtemp()
    w = os.path.join(d, "x.wav")
    sf.write(w, y, sr)
    p = pa.extract(w, "la la laa\nna naa\n", "syn", "en", bpm=90)
    assert ps.validate(p) == []
    assert [len(ln["slots"]) for ln in p["lines"]] == [3, 2]
    exp = [[0.20, 0.53, 0.86], [1.96, 2.39]]
    for ln, ex in zip(p["lines"], exp):
        t = ln["start_ms"]
        for s, e in zip(ln["slots"], ex):
            assert abs(t / 1000 - e) < 0.05, (t, e)
            t += s["dur_ms"] + s["pause_after_ms"]
    assert p["lines"][0]["slots"][2]["note_midi"] in (63, 64, 65)                  # 330 Hz = E4 (64)
    assert p["lines"][0]["confidence"] > 0.5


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
