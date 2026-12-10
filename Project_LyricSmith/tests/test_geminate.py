"""--geminate-fix tests: junction tags (stdlib), stop / sonorant planning, stop closure never
squeezed (hold <= 20 ms, no inserted silence), sonorant coda scale, consonant-lead caps, a cached
tamil_one plan (வாழ்க்கை: க்|கை), flag off = identical. Synthetic unless noted; SKIP without pyworld.

   .venv311\\Scripts\\python.exe tests\\test_geminate.py      (junction tests also run in the old .venv)
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from lyricsmith import tamil_prosody as tamil
try:
    import expr_fixture as fx
    from lyricsmith import vocal_renderer as vr
    import sing_world as sw
except ImportError:                            # no pyworld (old .venv)
    vr = sw = fx = None


def _F(en, vow=None):
    en = np.asarray(en, float)
    vow = en > 0 if vow is None else np.asarray(vow, bool)
    return dict(en=en, vs=np.where(vow, en, -60.0), vow=vow, fx=np.zeros(len(en)), fl=np.zeros(len(en)))


def test_junction_tags():
    assert tamil.junctions("சிரிப்பு") == [None, "gem_stop"]
    assert tamil.junctions("சத்தம்") == ["gem_stop"]
    assert tamil.junctions("நம்ம") == ["gem_son"]
    assert tamil.junctions("எல்லாம்") == ["gem_son"]
    assert tamil.junctions("கேட்குது") == ["stop_cluster", None]
    assert tamil.junctions("மனசு") == [None, None]
    assert tamil.junctions("காலை") == [None]
    assert tamil.junctions("அன்பு") == [None]          # nasal + stop: not a geminate
    assert tamil.junction("~", "தம்") is None and tamil.junction("சத்", "~") is None


def test_plan_geminates_stop_keeps_closure_no_silence():
    if not vr:
        return print("  SKIP (no pyworld)")
    items = [("சத்தம்", {"t": "சத்"}, (0, 2, 20, 30), 2, 0, 0),
             ("சத்தம்", {"t": "தம்"}, (30, 39, 60, 61), 36, 0, 0)]
    before = list(items)
    st = vr.new_gem_stats()
    give, recv = vr.plan_geminates(items, _F([10] * 61), st)
    assert give == {0: "stop"} and recv == {} and st["stop"] == 1
    assert items == before                                       # spans untouched: burst stays original


def test_plan_geminates_other_word_untouched():
    if not vr:
        return print("  SKIP (no pyworld)")
    items = [("சத்", {"t": "சத்"}, (0, 2, 20, 30), 2, 0, 0),
             ("தம்", {"t": "தம்"}, (30, 39, 60, 61), 36, 0, 1)]       # different words
    give, recv = vr.plan_geminates(items, _F([10] * 61), vr.new_gem_stats())
    assert give == {} and recv == {}


def test_stop_closure_not_squeezed_hold_max_20ms():
    if not vr:
        return print("  SKIP (no pyworld)")
    seg = (0, 5, 20, 30)                         # coda (closure) 10 frames
    _, (_, _, co_short) = vr.map_syllable(seg, 18)                         # short note: squeezed
    scale = (10 + vr.GEM_STOP_HOLD) / 10
    _, (_, _, co_fix) = vr.map_syllable(seg, 18, coda_scale=scale)
    _, (_, _, co_long) = vr.map_syllable(seg, 60, coda_scale=scale)
    assert co_short < 10 and co_fix >= 10 and co_long == 10 + vr.GEM_STOP_HOLD   # hold <= 20 ms


def test_sonorant_coda_longer_vowel_shorter():
    if not vr:
        return print("  SKIP (no pyworld)")
    seg = (0, 5, 20, 30)                         # coda 10 frames
    _, (on0, v0, co0) = vr.map_syllable(seg, 40)
    _, (on1, v1, co1) = vr.map_syllable(seg, 40, coda_scale=vr.GEM_SON_SCALE)
    assert co1 >= 1.5 * 10 and co1 > co0 and v1 < v0 and on1 == on0
    m, parts = vr.map_syllable(seg, 40)
    m2, parts2 = vr.map_syllable(seg, 40, None, None, None)              # None = the old call
    assert np.array_equal(m, m2) and parts == parts2


def test_lead_caps():
    if not vr:
        return print("  SKIP (no pyworld)")
    l0, T0 = vr.consonant_leads([40, 40], [0, 100], [100, 50], 100)
    l1, T1 = vr.consonant_leads([40, 40], [0, 100], [100, 50], 100, [vr.CONS_MAX, 2 * vr.CONS_MAX])
    assert l0[1] == vr.CONS_MAX and l1[1] == 40 and l0[0] == l1[0]


def _tamil_one():
    if not sw:
        return None
    sc = fx.tamil_one_score()
    return sc if fx.tamil_cached(sw, sc) else None


def test_tamil_one_stop_closure_kept():
    sc = _tamil_one()
    if sc is None:
        return print("  SKIP (no pyworld or tamil_one line not in cache/)")
    st = vr.new_gem_stats()
    P = vr.plan_line_fix(sc[0], fx.VOICE_TA, -1, np.random.default_rng(1), None, None, True, st)
    gi = [d for d in P["info"] if d.get("gem", (None, None))[0] == "stop"]
    assert st["stop"] >= 1 and gi, st
    for d in gi:                                  # closure frames: never fewer, at most +20 ms
        assert d["src"][2] <= d["out"][2] <= d["src"][2] + vr.GEM_STOP_HOLD, d
    assert "raw" not in P and "closures" not in P


def test_off_is_identical_and_on_differs():
    sc = _tamil_one()
    if sc is None:
        return print("  SKIP (no pyworld or tamil_one line not in cache/)")
    y0 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=True)
    y1 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=True, geminate_fix=False)
    y2 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=True, geminate_fix=True)
    y3 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=False, geminate_fix=True)   # needs onset fix
    y4 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=False)
    assert fx.render_sha(y0) == fx.render_sha(y1) != fx.render_sha(y2)
    assert fx.render_sha(y3) == fx.render_sha(y4)


if __name__ == "__main__":
    try:
        import make_song as ms
        ms.utf8_console()
    except Exception:
        pass
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - bad}/{len(tests)} passed")
    sys.exit(1 if bad else 0)
