"""Template engine v0 tests: schema validation + fit on a tiny SYNTHETIC template
(no real song, no audio, no network).

   .venv311\\Scripts\\python.exe tests\\test_template.py
"""
import copy, json, os, sys, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import make_song as ms                                           # noqa: E402
from lyricsmith.template_engine import schema, fit as tf        # noqa: E402


def _line(bar, kinds, rhyme=True, contour="arch", rng=4.0):
    """kinds like 'SSLS' -> slots of 1 cell (S) / 2 cells (L) laid out from pos 0 of `bar`."""
    slots, pos, b = [], 0, bar
    for k in kinds:
        ln = 2 if k == "L" else 1
        if pos + ln > 8:
            b, pos = b + 1, 0
        slots.append(dict(bar=b, pos=pos, len=ln, type="long" if k == "L" else "short", stress=pos == 0))
        pos += ln
    last = slots[-1]
    return dict(start=dict(bar=bar, pos=0), end=dict(bar=last["bar"], pos=last["pos"] + last["len"]),
                slots=slots, contour=contour, range_st=rng, rhyme=rhyme)


def tiny_template():
    """4/4, 2 cells per beat, 120 bpm: intro 2 bars, pallavi (group 0) 4 bars, charanam
    (group 1) 4 bars, pallavi again (group 0). Each sung section has 2 lines of 8 slots."""
    def sec(i, label, group, start, bars, vocal, lines):
        return dict(id=i, label=label, group=group, start_bar=start, bars=bars, start_s=start * 2.0,
                    dur_s=bars * 2.0, energy=0.5, vocal=vocal, vocal_frac=1.0 if vocal else 0.0,
                    syl_per_bar=4.0, density=2.0, rhythm=[], lines=lines, rhyme_slots=[])
    p = [_line(0, "SSSLSSSL"), _line(2, "SSLSSLSL", contour="down")]
    c = [_line(0, "SSSSSSSL", contour="up"), _line(2, "SLSLSLSL", contour="flat")]
    return dict(schema=schema.SCHEMA_NAME, version=schema.SCHEMA_VERSION,
                source=dict(name="synthetic", sha1_16="0" * 16, duration_s=28.0, comment="test"),
                tempo_bpm=120.0, beats_per_bar=4, time_signature="4/4",
                grid=dict(subdiv=2, cells_per_bar=8), bars_total=14,
                sections=[sec(0, "intro", 0, 0, 2, False, []), sec(1, "pallavi", 1, 2, 4, True, p),
                          sec(2, "charanam", 2, 6, 4, True, c), sec(3, "pallavi", 1, 10, 4, True, p)],
                analysis=dict(warnings=[]))


def _lyrics(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    f.write(text); f.close()
    return f.name


TAMIL = "[pallavi]\nஅம்மா நீ வா வா\nஎன் உயிர் தமிழ் நீ\n\n[charanam]\nஉன் அன்பு உள்ளம் தான்\nஎன் வாழ்வின் ஒளியே\n"


# ---------- schema ----------
def test_schema_tiny_template_valid():
    assert schema.validate(tiny_template()) == []


def test_schema_rejects_bad_values():
    t = tiny_template()
    t["sections"][1]["label"] = "chorus"
    t["sections"][1]["lines"][0]["contour"] = "zigzag"
    t["sections"][1]["energy"] = 1.5
    t["grid"]["cells_per_bar"] = 7
    errs = " | ".join(schema.validate(t))
    for bit in ("label", "contour", "energy", "cells_per_bar"):
        assert bit in errs, (bit, errs)


def test_schema_forbids_notes_and_lyrics():
    t = tiny_template()
    t["sections"][1]["lines"][0]["notes"] = [62, 64]
    t["sections"][2]["lyrics"] = "la la"
    errs = schema.validate(t)
    assert any(".notes: forbidden" in e for e in errs) and any(".lyrics: forbidden" in e for e in errs), errs


def test_schema_wrong_version():
    t = tiny_template(); t["version"] = 2
    assert any("version" in e for e in schema.validate(t))


# ---------- fit ----------
def test_fit_two_sections_tamil():
    score, rep = tf.fit(tiny_template(), _lyrics(TAMIL), seed=1)
    assert [l["section"] for l in score] == ["pallavi", "pallavi", "charanam", "charanam"]
    assert rep["bpm"] == 120
    evs = [e for l in score for e in l["syllables"]]
    st = [e["start_s"] for e in evs]
    assert st == sorted(st), "syllables must move forward in time"
    for e in evs:                                          # normal score fields for the renderer
        for k in ("t", "note", "start_s", "dur_s", "vol_db", "style", "word", "wid", "sidx", "nsy"):
            assert k in e, k
        assert -30 <= e["vol_db"] <= -3 and e["dur_s"] > 0
    # grid: every start is on a half-cell of the 120 bpm, 8-cell bar grid (0.25 s cells)
    assert all(abs(x / 0.125 - round(x / 0.125)) < 0.02 for x in st)


def test_fit_nedil_gets_long_kuril_short():
    score, _ = tf.fit(tiny_template(), _lyrics(TAMIL), seed=1)
    evs = [e for l in score for e in l["syllables"] if e.get("length")]
    ned = [e["dur_s"] for e in evs if e["length"] == "nedil"]
    kur = [e["dur_s"] for e in evs if e["length"] == "kuril" and e.get("coda_type") != "sonorant"]
    assert ned and kur and sum(ned) / len(ned) > sum(kur) / len(kur)
    assert all(e["slot"] == "long" for e in evs if e["length"] == "nedil")


def test_fit_deterministic_and_seeded():
    a, _ = tf.fit(tiny_template(), _lyrics(TAMIL), seed=1)
    b, _ = tf.fit(tiny_template(), _lyrics(TAMIL), seed=1)
    c, _ = tf.fit(tiny_template(), _lyrics(TAMIL), seed=7)
    notes = lambda s: [e["note"] for l in s for e in l["syllables"]]
    assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)
    assert notes(a) != notes(c)


def test_fit_too_long_line_warns():
    lyr = "[pallavi]\none two three four five six seven eight nine ten eleven twelve thirteen fourteen\nshort line here now\n"
    _, rep = tf.fit(tiny_template(), _lyrics(lyr), seed=1)
    w = [x for x in rep["warnings"] if x.startswith("line 2:")]
    assert w and "syllables, slot fits 7-9" in w[0], rep["warnings"]


def test_fit_full_layout_reuses_pallavi_block():
    score, rep = tf.fit(tiny_template(), _lyrics(TAMIL), seed=1, layout="full")
    secs = [l["section"] for l in score]
    assert secs == ["pallavi"] * 2 + ["charanam"] * 2 + ["pallavi"] * 2
    assert score[0]["text"] == score[4]["text"]
    n0 = [e["note"] for e in score[0]["syllables"]]
    n4 = [e["note"] for e in score[4]["syllables"]]
    assert n0 == n4, "same repeat group + line -> same tune"
    assert score[0]["syllables"][0]["start_s"] == 4.0      # after the 2-bar intro (2 s bars)


def test_fit_has_no_reference_notes_path():
    """The template carries no note values at all: fit() must work from shapes only."""
    t = tiny_template()
    blob = json.dumps(t)
    assert '"note"' not in blob and '"notes"' not in blob


def test_dp_merges_and_splits():
    slots = _line(0, "SSSS")["slots"]
    assert tf.align([False] * 2, slots, 2) is not None       # 2 syllables on 4 slots (merge)
    assert tf.align([False] * 8, slots, 2) is not None       # 8 syllables on 4 slots (split)
    tim = tf.timings([True, False], slots, 2, 8)
    assert tim[0][1] >= 2                                    # the long syllable spans 2+ cells


def fast_template(gap):
    """120 bpm, 4 cells per beat (cell 0.125 s), one pallavi with line 1 = 6 one-cell short slots,
    then `gap` empty cells before line 2."""
    def ln(start, k):
        sl = [dict(bar=0, pos=start + i, len=1, type="short", stress=i == 0) for i in range(k)]
        return dict(start=dict(bar=0, pos=start), end=dict(bar=0, pos=start + k), slots=sl,
                    contour="flat", range_st=2.0, rhyme=True)
    t = tiny_template()
    t["grid"] = dict(subdiv=4, cells_per_bar=16)
    t["sections"] = [dict(id=0, label="pallavi", group=0, start_bar=0, bars=2, start_s=0.0, dur_s=4.0,
                          energy=0.5, vocal=True, vocal_frac=1.0, syl_per_bar=6.0, density=3.0,
                          rhythm=[], lines=[ln(0, 6), ln(6 + gap, 6)], rhyme_slots=[])]
    return t


NEDIL_LINE = "[pallavi]\nகதை அது ஒரு\n"        # க தை அ து ஒ ரு: 6 syllables, one nedil


def _nedil_kuril(score):
    evs = score[0]["syllables"]
    return [e for e in evs if e.get("length") == "nedil"], [e for e in evs if e.get("length") == "kuril"]


def test_nedil_merges_slot_and_kuril_moves_into_rest():
    t = fast_template(gap=4)
    assert schema.validate(t) == []
    score, _ = tf.fit(t, _lyrics(NEDIL_LINE), seed=1)
    ned, kur = _nedil_kuril(score)
    assert len(ned) == 1 and len(ned) + len(kur) == 6
    assert ned[0]["dur_s"] >= 0.249, ned[0]["dur_s"]          # 2 cells, not 1 (0.125 s)
    assert all(e["dur_s"] <= 0.126 for e in kur)              # kuril keep the template's short cells
    last_end = max(e["start_s"] + e["dur_s"] for e in score[0]["syllables"])
    assert last_end > 6 * 0.125 + 0.01                         # the last kuril sits in the rest


def test_nedil_merges_even_without_rest():
    score, _ = tf.fit(fast_template(gap=0), _lyrics(NEDIL_LINE), seed=1)
    ned, _ = _nedil_kuril(score)
    assert ned[0]["dur_s"] >= 0.249, ned[0]["dur_s"]


def test_rhythm_kept_when_nothing_to_fix():
    """All open kuril, counts equal (6 = 6): one syllable per template slot, no rest borrowed."""
    score, _ = tf.fit(fast_template(gap=4), _lyrics("[pallavi]\nஅது ஒரு கட\n"), seed=1)
    st = [round(e["start_s"] / 0.125) for e in score[0]["syllables"]]
    assert st == [0, 1, 2, 3, 4, 5], st


def test_schema_12_8():
    t = tiny_template()
    t["time_signature"], t["grid"] = "12/8", dict(subdiv=3, cells_per_bar=12)
    for s_ in t["sections"]:
        s_["lines"] = []
    assert schema.validate(t) == []
    t["grid"] = dict(subdiv=2, cells_per_bar=8)
    assert any("12/8" in e for e in schema.validate(t))
    t2 = tiny_template(); t2["time_signature"] = "6/8"
    assert schema.validate(t2) == []                           # 4/4 and 6/8 still accepted


def test_sections_override_loader():
    import numpy as np
    from lyricsmith.template_engine import analyze as an
    bars = np.arange(0, 21) * 2.0                              # 20 bars of 2 s
    p = os.path.join(tempfile.mkdtemp(), "ov.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"sections": [{"start": "0:10", "label": "charanam", "group": 2},
                                {"start_bar": 2, "label": "pallavi", "group": 1},
                                {"start": 30.4, "label": "outro"}]}, f)
    ov = an.load_override(p, bars)
    assert ov == [(0, "intro", None), (2, "pallavi", 1), (5, "charanam", 2), (15, "outro", None)], ov
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"sections": [{"start_bar": 0, "label": "chorus"}]}, f)
    try:
        an.load_override(p, bars)
        raise AssertionError("bad label accepted")
    except SystemExit as e:
        assert "chorus" in str(e)


def test_bar_voicing_marks_silent_bars_rest():
    try:
        import librosa  # noqa: F401
    except ImportError:
        return print("  SKIP (no librosa)")
    import numpy as np
    from lyricsmith.template_engine import analyze as an
    sr = an.SR
    bars = np.arange(0, 7) * 1.0                               # 6 bars of 1 s
    t = np.arange(6 * sr) / sr
    voc = 0.3 * np.sin(2 * np.pi * 220 * t)
    voc[3 * sr:5 * sr] = 0.02 * np.random.default_rng(0).standard_normal(2 * sr)   # bleed, no pitch
    pt = np.arange(600) * 0.01
    conf = np.where((pt >= 3) & (pt < 5), 0.1, 0.9)
    vdb = np.array([-10, -10, -10, -40, -40, -10.0])
    v, share = an.bar_voicing(voc.astype(np.float32), pt, conf, bars, vdb)
    assert list(v) == [True, True, True, False, False, True], (v, share)


def grouped_template():
    """tiny_template, but the 2nd pallavi has DIFFERENT measured lines; both point to the same
    canonical group pattern (groups[0])."""
    t = tiny_template()
    canon = copy.deepcopy(t["sections"][1]["lines"])
    t["sections"][3]["lines"] = [_line(0, "SSSSSSSSSS", contour="up"), _line(2, "LLLL")]
    for i in (1, 3):
        t["sections"][i]["uses_group"] = 1
    t["sections"][2]["uses_group"] = 2
    t["groups"] = [dict(group=1, sections=[1, 3], bars=4, lines=canon),
                   dict(group=2, sections=[2], bars=4, lines=copy.deepcopy(t["sections"][2]["lines"]))]
    return t


def test_two_repeats_of_a_group_sing_identical_slots():
    t = grouped_template()
    assert schema.validate(t) == []
    score, rep = tf.fit(t, _lyrics(TAMIL), seed=1, layout="full")
    secs = [l["section"] for l in score]
    assert secs == ["pallavi"] * 2 + ["charanam"] * 2 + ["pallavi"] * 2
    first, again = score[0:2], score[4:6]
    t0a, t0b = first[0]["syllables"][0]["start_s"], again[0]["syllables"][0]["start_s"]
    rel = lambda ls, t0: [(round(e["start_s"] - t0, 3), e["dur_s"], e["note"], e["slot"])
                          for l in ls for e in l["syllables"]]
    assert rel(first, t0a) == rel(again, t0b), "repeat must sing the same slots + notes"
    assert any("uses group 1 canonical" in r for r in rep["map"])


def test_schema_uses_group_must_exist():
    t = grouped_template()
    t["sections"][1]["uses_group"] = 9
    assert any("uses_group" in e for e in schema.validate(t))


def test_canonical_pattern_median_and_majority():
    from lyricsmith.template_engine import analyze as an
    n = lambda bar, pos, ln=1, st=False: dict(bar=bar, pos=pos, len=ln, stress=st)
    # 3 repeats of a 2-bar phrase (8 cells per bar). Repeat B is one cell late on one note and
    # has an extra note; repeat C misses a note. Line break after the bar-0 notes in A and B.
    A = dict(bars=2, notes=[n(0, 0, 1, True), n(0, 2), n(0, 4, 2), n(1, 0, 1, True), n(1, 4, 3)], ends={2, 4})
    B = dict(bars=2, notes=[n(0, 0, 1, True), n(0, 3), n(0, 4, 2), n(0, 6), n(1, 0, 1, True), n(1, 4, 3)],
             ends={3, 5})
    C = dict(bars=3, notes=[n(0, 0, 1, False), n(0, 2), n(1, 0, 1, True), n(1, 4, 3)], ends={3})
    cp = an.canonical_pattern([A, B, C], cpb=8, sub=2, min_slots=1)
    got = [(x["bar"], x["pos"], x["len"], x["type"], x["stress"]) for x in cp["notes"]]
    assert cp["bars"] == 2
    assert got == [(0, 0, 1, "short", True), (0, 2, 1, "short", False), (0, 4, 2, "long", False),
                   (1, 0, 1, "short", True), (1, 4, 3, "long", False)], got
    assert cp["lines"] == [[0, 1, 2], [3, 4]], cp["lines"]
    assert an.canonical_pattern([A, B, C], 8, 2, min_slots=1) == cp      # deterministic


def test_main_cli_template_flag_dump():
    """sing_world.py --template ... --dump-syllables: fit path through main(), no TTS/network."""
    import subprocess
    tp = os.path.join(tempfile.mkdtemp(), "tiny.template.json")
    with open(tp, "w", encoding="utf-8") as f:
        json.dump(tiny_template(), f)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "sing_world.py"), "--lyrics", _lyrics(TAMIL),
                        "--template", tp, "--dump-syllables"], cwd=tempfile.mkdtemp(), env=env,
                       capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0 and "pyworld" in p.stderr:
        return print("  SKIP (no pyworld)")
    assert p.returncode == 0, p.stderr[-1500:]
    assert "SECTION MAP (output)" in p.stdout and "L1: அம்மா நீ வா வா" in p.stdout


if __name__ == "__main__":
    ms.utf8_console()
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - bad}/{len(tests)} passed")
    sys.exit(1 if bad else 0)
