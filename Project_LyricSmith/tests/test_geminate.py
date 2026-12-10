"""--geminate-fix tests: junction tags (stdlib), stop closure/burst spans, coda/onset planning,
raw burst splice, sonorant coda scale, consonant-lead caps, and a cached tamil_one render
(வாழ்க்கை: க்|கை) where the closure is silence. Synthetic unless noted; SKIP without pyworld.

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


def _stop_F():
    # vowel 0-19, closure 20-35 (-40 dB), burst 36-38 (0 dB, noisy), vowel 39-60
    en = [10] * 20 + [-40] * 16 + [0] * 3 + [10] * 22
    vow = [True] * 20 + [False] * 19 + [True] * 22
    return _F(en, vow)


def test_stop_spans_find_closure_and_burst():
    if not vr:
        return print("  SKIP (no pyworld)")
    c0, b0 = vr.stop_spans((0, 2, 20, 30), (30, 39, 60, 61), _stop_F())
    assert c0 == 20 and 34 <= b0 <= 37, (c0, b0)
    assert vr.stop_spans((0, 2, 20, 30), (30, 39, 60, 61), _F([10] * 61)) is None    # no quiet run
    # closure right after vowel i, then ANOTHER vowel before core j (wrong syllable cut) -> old mapping
    en = [10] * 20 + [-40] * 10 + [10] * 25 + [-40] * 5 + [0] * 2 + [10] * 20
    assert vr.stop_spans((0, 2, 20, 30), (30, 62, 80, 82), _F(en)) is None
    # a second vowel (within 6 dB) before the closure -> old mapping
    en = [10] * 20 + [-5] * 2 + [9] * 8 + [-40] * 10 + [0] * 2 + [10] * 20
    assert vr.stop_spans((0, 2, 20, 30), (30, 42, 60, 61), _F(en)) is None
    # a murmur (ழ், 10 dB below) before the closure is fine (வாழ்க்கை)
    en = [10] * 20 + [0] * 10 + [-40] * 10 + [0] * 2 + [10] * 20
    c0, b0 = vr.stop_spans((0, 2, 20, 30), (30, 42, 60, 61), _F(en))
    assert c0 == 30 and 38 <= b0 <= 40


def test_plan_geminates_stop_drops_coda_and_starts_at_burst():
    if not vr:
        return print("  SKIP (no pyworld)")
    items = [("சத்தம்", {"t": "சத்"}, (0, 2, 20, 30), 2, 0, 0),
             ("சத்தம்", {"t": "தம்"}, (30, 39, 60, 61), 36, 0, 0)]
    st = vr.new_gem_stats()
    give, recv = vr.plan_geminates(items, _stop_F(), st)
    assert give == {0: "stop"} and recv == {1: "burst"} and st["stop"] == 1
    assert items[0][2] == (0, 2, 20, 20)                         # coda = release before the closure (none here)
    b0 = items[1][2][0]
    assert 34 <= b0 <= 37 and items[1][3] == min(39, b0 + vr.GEM_BURST_MAX)


def test_plan_geminates_other_word_untouched():
    if not vr:
        return print("  SKIP (no pyworld)")
    items = [("சத்", {"t": "சத்"}, (0, 2, 20, 30), 2, 0, 0),
             ("தம்", {"t": "தம்"}, (30, 39, 60, 61), 36, 0, 1)]       # different words
    give, recv = vr.plan_geminates(items, _stop_F(), vr.new_gem_stats())
    assert give == {} and recv == {}


def test_raw_splice_is_one_to_one():
    if not vr:
        return print("  SKIP (no pyworld)")
    hop = vr.SR * vr.FP / 1000
    rng = np.random.default_rng(3)
    x = rng.standard_normal(int(60 * hop))
    y = np.full(int(60 * hop), 0.25)
    P = dict(x=x, raw=[(10, 30, 4)], gain=np.full(60, 0.5))
    vr.splice_raw(y, P)
    a, sa, L = int(round(10 * hop)), int(round(30 * hop)), int(round(14 * hop)) - int(round(10 * hop))
    r = int(vr.RAW_RAMP_S * vr.SR)
    assert np.allclose(y[a + r:a + L - r], x[sa + r:sa + L - r] * 0.5)   # 1:1 copy x gain
    assert np.all(y[:a] == 0.25) and np.all(y[a + L:] == 0.25)          # rest untouched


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


def test_tamil_one_closure_is_silence():
    sc = _tamil_one()
    if sc is None:
        return print("  SKIP (no pyworld or tamil_one line not in cache/)")
    st = vr.new_gem_stats()
    P = vr.plan_line_fix(sc[0], fx.VOICE_TA, -1, np.random.default_rng(1), None, None, True, st)
    assert st["stop"] >= 1 and P["raw"] and P["closures"], st
    y, _, _ = vr.synth_line(P, -1, 0.0, np.random.default_rng(1))
    hop = vr.SR * vr.FP / 1000
    for (a, b), (fo, _, n) in zip(P["closures"], P["raw"]):
        assert (b - a) >= vr.GEM_CLOSURE[0] or st["short"], (a, b)
        mid = y[int((a + 3) * hop):int((b - 1) * hop)]                    # skip the 10 ms gain smoothing
        assert np.abs(mid).max() < 1e-3 * np.abs(y).max()
    gi = [k for k, d in enumerate(P["info"]) if d.get("gem", (None, None))[0] == "stop"]
    assert all(P["info"][k]["out"][1] >= vr.VOWEL_MIN or st["short"] for k in gi)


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
