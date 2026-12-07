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
