"""v3.8 delivery pattern: small-word floor, min word ms, group small, time budget, lists, pattern pack.
Synthetic only (build_score, no audio); runs in .venv311 and the old .venv (no pyworld needed).

   .venv311\\Scripts\\python.exe tests\\test_pattern.py
"""
import argparse, copy, os, sys, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_song as ms                                               # noqa: E402
import delivery as dv                                                # noqa: E402
from lyricsmith import word_pattern as wp                            # noqa: E402

BEAT = 0.75
EN = "Morning light is climbing up the hill\nCoffee steam is curling on the sill~\nI count the birds that cross the sky\n"
TA = "காலை வெயில் மெல்ல வருது\nஎன் மனசு உன்னை தேடுது~\nநம்ம ஊரு தெரு எல்லாம்\n"


def _score(text):
    return dv.build_score(ms.parse(text), 80, 1, "minor", True)[0]


def _words(sc):
    out = []
    for li, ln in enumerate(sc):
        for w in wp._words(ln["syllables"]):
            sy = [ln["syllables"][j] for j in w["idx"]]
            out.append((li, w["word"], w["wid"], sy))
    return out


def _eff_ms(sy):
    return 1000 * sum(e["dur_s"] * e.get("gate", 1.0) for e in sy)


def _ends(sc):
    return [(ln["syllables"][0]["start_s"], ln["syllables"][-1]["start_s"] + ln["syllables"][-1]["dur_s"]) for ln in sc]


def test_lists_load():
    en = wp.load_small_words("en")
    ta = wp.load_small_words("ta")
    assert "the" in en and "a" in en and "is" in en
    assert "ஒரு" in ta and "என்" in ta and "oru" in ta
    assert not any(w.startswith("#") for w in en | ta)


def test_flags_off_is_old_score():
    sc = _score(EN)
    ns = argparse.Namespace(small_word_floor="off", min_word_ms="0", group_small="off", small_words_file=None)
    out, rep = wp.from_args(copy.deepcopy(sc), ns, 80)
    assert rep is None and out == sc


def test_small_word_floor_raises_level_1():
    sc = _score(EN)
    assert any(e.get("speed") == 1 for _, w, _, sy in _words(sc) if w == "the" for e in sy)
    out, rep = wp.apply_pattern(sc, BEAT, "en", small_floor=True)
    for _, w, _, sy in _words(out):
        if w.lower() in ("the", "is", "on"):
            assert all(e["speed"] >= 2 and "gate" not in e for e in sy), (w, sy)
    assert any("raised 1->2" in r for r in rep)


def test_min_word_ms_floor_respected():
    sc = _score(EN)
    out, _ = wp.apply_pattern(sc, BEAT, "en", min_word_ms="auto")
    for _, w, _, sy in _words(out):
        assert _eff_ms(sy) >= 130 - 2, (w, _eff_ms(sy))
    out2, _ = wp.apply_pattern(sc, BEAT, "en", min_word_ms=200)
    for _, w, _, sy in _words(out2):
        assert _eff_ms(sy) >= 200 - 2, (w, _eff_ms(sy))


def test_kuril_floor_lower_than_nedil():
    assert wp.KURIL_FACTOR < 1.0
    sc = _score(TA)
    for ln in sc:
        for e in ln["syllables"]:
            e["dur_s"] = 0.05                              # force everything under the floor
    out, _ = wp.apply_pattern(sc, BEAT, "ta", min_word_ms=200)
    for _, w, _, sy in _words(out):
        kuril = all(e.get("length") == "kuril" for e in sy)
        want = 200 * (wp.KURIL_FACTOR if kuril else 1.0)
        assert abs(_eff_ms(sy) - want) < 3, (w, kuril, _eff_ms(sy), want)


def test_line_length_kept_when_budget_covers():
    """time comes from non-key holds / pauses / the gap after the line: next line starts on time."""
    sc = _score(EN)
    out, rep = wp.apply_pattern(sc, BEAT, "en", min_word_ms=160)
    e0, e1 = _ends(sc), _ends(out)
    assert all(abs(a[0] - b[0]) < 0.002 for a, b in zip(e0, e1)), (e0, e1)
    assert not any("tempo" in r for r in rep)


def test_tempo_case_reported():
    sc = _score(EN)
    out, rep = wp.apply_pattern(sc, BEAT, "en", small_floor=True)
    if any("tempo" in r for r in rep):
        assert _ends(out)[-1][1] > _ends(sc)[-1][1]
    else:
        assert all(abs(a[0] - b[0]) < 0.002 for a, b in zip(_ends(sc), _ends(out)))


def test_key_words_never_shortened():
    from lyricsmith import importance
    sc = _score(EN)
    keys = {wd["wid"] for ln in importance.word_table(sc) for wd in ln["words"] if wd["class"] == "key"}
    before = {wid: _eff_ms(sy) for _, _, wid, sy in _words(sc)}
    for kw in (dict(small_floor=True, min_word_ms="auto"), dict(small_floor=True, group_small=True)):
        out, _ = wp.apply_pattern(sc, BEAT, "en", **kw)
        for _, w, wid, sy in _words(out):
            if wid in keys:
                assert _eff_ms(sy) >= before[wid] - 1, (w, before[wid], _eff_ms(sy))


def test_overfull_line_keeps_level_1():
    sc = _score("the a the a the a the a love\n")
    S = sc[0]["syllables"]
    for e in S:                                            # squeeze: more syllables than level-2 slots
        e["dur_s"] = 0.15
    t = S[0]["start_s"]
    for e in S:
        e["start_s"] = t; t += e["dur_s"]
    out, rep = wp.apply_pattern(sc, BEAT, "en", small_floor=True)
    assert any("kept at level 1" in r for r in rep)


def test_group_small_tamil_contrast_and_min_vowel():
    sc = _score(TA)
    out, rep = wp.apply_pattern(sc, BEAT, "ta", group_small=True)
    W = {w: sy for _, w, _, sy in _words(out)}
    W0 = {w: sy for _, w, _, sy in _words(sc)}
    assert _eff_ms(W["என்"]) < _eff_ms(W0["என்"])                     # small word shorter
    assert _eff_ms(W["என்"]) >= 160 * wp.KURIL_FACTOR - 1              # never below its floor
    assert _eff_ms(W["மனசு"]) > _eff_ms(W0["மனசு"])                   # time went to the next word
    assert "min_vowel_ms" in W["என்"][-1]
    assert all(abs(a[0] - b[0]) < 0.002 and abs(a[1] - b[1]) < 0.002 for a, b in zip(_ends(sc), _ends(out)))


def test_cli_flags_exist():
    ap = argparse.ArgumentParser()
    dv.add_tamil_flags(ap)
    a = ap.parse_args([])
    assert a.small_word_floor == "off" and a.min_word_ms == "0" and a.group_small == "off"
    assert wp.resolve_min_ms("auto", "ta") == 160 and wp.resolve_min_ms("auto", "en") == 130
    assert wp.resolve_min_ms("0", "en") == 0


def test_vowel_caps_old_path():
    try:
        from lyricsmith import vocal_renderer as vr
    except Exception:
        print("SKIP test_vowel_caps_old_path (no pyworld)"); return
    syls = [{"dur_s": 0.2}, {"dur_s": 0.4}]
    assert vr.vowel_caps(syls, [0, 40], [40, 80], None) is None
    syls[0]["min_vowel_ms"] = 150                           # 30 frames of 40 -> lead cap 10 frames
    caps = vr.vowel_caps(syls, [0, 40], [40, 80], None)
    assert caps[1] == 10 and caps[0] == vr.CONS_MAX


def test_pattern_set_variants():
    import ab_pack as ab
    import ab_pattern as ap_
    assert [v for v, _, _ in ap_.PATTERN_VARIANTS] == ["A", "B", "C"]
    assert ap_.PATTERN_VARIANTS[0][2] == []
    assert "--small-word-floor" in ap_.PATTERN_VARIANTS[1][2] and "--group-small" in ap_.PATTERN_VARIANTS[2][2]
    assert ab.PATTERN_RATE == ("natural", "clear_small_words", "clear_important", "rhythm_ok")
    assert ab.PATTERN_RATE in ab.RATE_HELP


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
