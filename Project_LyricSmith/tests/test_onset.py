"""--onset-fix tests: consonant detector, 1:1 consonant copy, consonant lead, cut crossfade,
voiced-consonant glide, and old-path byte identity (cached render, SKIP if not cached).

   .venv311\\Scripts\\python.exe tests\\test_onset.py
"""
import json, os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import expr_fixture as fx                      # also puts the project root on sys.path
import make_song as ms
import expression as xp
try:
    from lyricsmith import vocal_renderer as vr
    import sing_world as sw
except ImportError:                            # no pyworld (old .venv)
    vr = sw = None


def _F(vs, vow):
    vs, vow = np.asarray(vs, float), np.asarray(vow, bool)
    return dict(vs=vs, vow=vow, en=vs, fx=np.zeros(len(vs)), fl=np.zeros(len(vs)))


def test_unvoiced_onset_found():
    if not vr:
        return print("  SKIP (no pyworld)")
    # 0-9 unvoiced (s/k burst), 10-29 vowel
    F = _F([-60] * 10 + [10] * 20, [False] * 10 + [True] * 20)
    assert vr.onset_consonant((0, 10, 30, 30), F) == 10


def test_nasal_murmur_counted():
    if not vr:
        return print("  SKIP (no pyworld)")
    # voiced m/n murmur 12 dB under the vowel for 8 frames -> consonant, then the minimum 6 does not cut it
    F = _F([-2] * 8 + [10] * 20, [True] * 28)
    assert vr.onset_consonant((0, 8, 28, 28), F) == 8


def test_short_consonant_gets_minimum_but_not_past_core():
    if not vr:
        return print("  SKIP (no pyworld)")
    F = _F([-60] * 2 + [10] * 20, [False] * 2 + [True] * 20)
    assert vr.onset_consonant((0, 10, 22, 22), F) == vr.CONS_MIN      # min 30 ms
    assert vr.onset_consonant((0, 4, 22, 22), F) == 4                 # never past core start


def test_consonant_cap_120ms():
    if not vr:
        return print("  SKIP (no pyworld)")
    F = _F([-60] * 40 + [10] * 20, [False] * 40 + [True] * 20)
    assert vr.onset_consonant((0, 40, 60, 60), F) == vr.CONS_MAX == 24


def test_vowel_start_has_no_consonant():
    if not vr:
        return print("  SKIP (no pyworld)")
    F = _F([10] * 30, [True] * 30)
    assert vr.onset_consonant((0, 5, 30, 30), F) == 0
    F2 = _F([-60] * 4 + [10] * 26, [False] * 4 + [True] * 26)       # quiet attack, text says vowel
    assert vr.onset_consonant((0, 4, 30, 30), F2, "am") == 0
    assert vr.onset_consonant((0, 4, 30, 30), F2, "ma") == 4


def test_consonant_frames_copied_exactly():
    if not vr:
        return print("  SKIP (no pyworld)")
    seg, k = (100, 115, 130, 140), 110
    for T in (8, 40, 200):                                            # squeezed, normal, held
        cons, m, (o_on, o_v, o_co) = vr.map_syllable_fix(seg, k, T, np.random.default_rng(1))
        assert np.array_equal(cons, np.arange(100, 110))              # 1:1, no stretch
        assert len(m) == T and m[0] >= k                              # vowel part starts after it


def test_leads_rules():
    if not vr:
        return print("  SKIP (no pyworld)")
    # notes at 0, 40 (back-to-back), 100 (20-frame rest before it); consonants 30, 30, 10
    offs, Ts = [0, 40, 100], [40, 40, 50]
    leads, Ts2 = vr.consonant_leads([30, 30, 10], offs, Ts, first_room=5)
    assert leads[0] == 5                                              # never before 0 s
    assert leads[1] == min(30, 40 // 2) == 20 and Ts2[0] == 20        # half the previous note, stolen
    assert leads[2] == 10 and Ts2[1] == 40                            # fits in the rest, nothing stolen
    leads, _ = vr.consonant_leads([60, 60], [0, 400], [400, 50], 100)
    assert max(leads) <= vr.CONS_MAX


def test_smooth_cuts_only_at_jumps():
    if not vr:
        return print("  SKIP (no pyworld)")
    src = np.array([10, 11, 12, 13, 50, 51, 52, 53], float)
    lsp = np.repeat(np.array([0, 0, 0, 0, 8, 8, 8, 8], float)[:, None], 3, axis=1)
    ap = lsp.copy() / 10
    cuts = vr.smooth_cuts(lsp, ap, src)
    assert cuts == [4]
    assert lsp[0, 0] == 0 and lsp[-1, 0] == 8 and lsp[1, 0] == 0      # frames away from the cut untouched
    steps = np.abs(np.diff(lsp[:, 0]))
    assert steps.max() <= 8 / 4 + 1e-9                                # one jump of 8 -> 4 steps of 2
    assert np.all(np.diff(lsp[:, 0]) >= 0)                            # monotone fade


def test_cons_glide_arrives_at_vowel():
    if not vr:
        return print("  SKIP (no pyworld)")
    midi = np.array([60.0] * 10 + [60.0] * 6 + [67.0] * 10)           # consonant frames 10..15 hold old note
    vr.cons_glide(midi, [(10, 16)])
    assert midi[9] == 60 and midi[16] == 67
    assert np.all(np.diff(midi[9:17]) > 0)                            # smooth rise, no step at vowel onset
    m2 = np.array([0.0] * 4 + [64.0] * 10)
    vr.cons_glide(m2, [(0, 4)])                                       # line start: the note itself
    assert np.all(m2 == 64.0)


def test_onset_off_render_is_old():
    if not sw:
        return print("  SKIP (no pyworld)")
    sc = fx.tamil_one_score()
    if not fx.tamil_cached(sw, sc):
        return print("  SKIP (tamil_one line not in cache/)")
    with open(fx.GOLDEN, encoding="utf-8") as f:
        g = json.load(f)
    y = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, onset_fix=False)
    assert fx.render_sha(y) == g["render"]


def test_onset_on_render_differs_and_repeats():
    if not sw:
        return print("  SKIP (no pyworld)")
    sc = fx.tamil_one_score()
    if not fx.tamil_cached(sw, sc):
        return print("  SKIP (tamil_one line not in cache/)")
    cfg = xp.load_config(xp.CONFIG)[0]
    y_off = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, xp.Expr(cfg, 1))
    y1 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, xp.Expr(cfg, 1), onset_fix=True)
    y2 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, xp.Expr(cfg, 1), onset_fix=True)
    assert np.isfinite(y1).all() and fx.render_sha(y1) == fx.render_sha(y2)
    assert fx.render_sha(y1) != fx.render_sha(y_off)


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
