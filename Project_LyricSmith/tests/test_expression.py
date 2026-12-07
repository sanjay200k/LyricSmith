"""Phase A expression tests (limits, determinism, --expression off = old output).

   .venv311\\Scripts\\python.exe tests\\test_expression.py
"""
import json, os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import expr_fixture as fx                      # also puts the project root on sys.path
import make_song as ms
import delivery as dv
import expression as xp

try:
    import sing_world as sw
except ImportError:
    sw = None

FPS = xp.FPS
TOL = 1e-6


def _cfg():
    return xp.load_config(xp.CONFIG)[0]


def _parts(seed=1, gamaka=False, cfg=None):
    syls, offs, cores, N = fx.synth_line()
    X = xp.Expr(cfg or _cfg(), seed, gamaka)
    return xp.pitch_parts(syls, offs, cores, N, X.cfg, X.rng, gamaka, X.stats), (syls, offs, cores, N)


def _core(cores, i):
    return slice(*cores[i])


# ---------- config ----------
def test_config_defaults_when_missing():
    cfg, notes = xp.load_config(os.path.join(tempfile.gettempdir(), "no_such_expr.json"))
    assert cfg["scoop"]["cents_max"] == 80 and notes


def test_config_clamps_out_of_range():
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({"scoop": {"cents_max": 300}, "vibrato": {"depth_cents": 90, "rate_min": 9},
               "dynamics": {"peak_db": 10}, "humanize": {"ms_max": 100}}, f); f.close()
    cfg, notes = xp.load_config(f.name)
    assert cfg["scoop"]["cents_max"] == 80 and cfg["vibrato"]["depth_cents"] == 30
    assert cfg["vibrato"]["rate_min"] == 6.0 and cfg["dynamics"]["peak_db"] == 3
    assert cfg["humanize"]["ms_max"] == 25 and len(notes) >= 4


def test_repo_config_matches_defaults():
    with open(xp.CONFIG, encoding="utf-8") as f:
        user = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    assert user == xp.DEFAULTS


# ---------- pitch limits ----------
def test_scoop_limits():
    z, (syls, offs, cores, N) = _parts()
    s = z["scoop"]
    assert s.min() >= -80 - TOL and s.max() <= TOL
    for i, (c0, c1) in enumerate(cores):
        assert np.all(s[c0 + int(0.120 * FPS):c1] == 0), i         # done within 120 ms
    assert np.all(s[_core(cores, 1)] == 0)                         # repeated note: no scoop
    assert np.all(s[_core(cores, 2)] == 0)                         # inside a word: glide, no scoop
    assert s[cores[0][0]] <= -30 + TOL and s[cores[3][0]] <= -30 + TOL   # word starts: 30-80 below


def test_drift_limits():
    z, (syls, offs, cores, N) = _parts()
    d = z["drift"]
    assert np.abs(d).max() <= 15 + TOL
    for i, e in enumerate(syls):
        seg = d[_core(cores, i)]
        if e["dur_s"] <= 0.3:
            assert np.all(seg == 0), i
        else:
            assert np.abs(seg).max() >= 5 - TOL, i


def test_jitter_limits():
    z, _ = _parts()
    j = np.abs(z["jitter"])
    assert 2 - TOL <= j.max() <= 5 + TOL


def test_vibrato_late_and_limited():
    z, (syls, offs, cores, N) = _parts()
    v = z["vibrato"]
    assert np.abs(v).max() <= 30 + TOL
    for i, e in enumerate(syls):
        c0, c1 = cores[i]
        if e["dur_s"] <= 0.4:
            assert np.all(v[c0:c1] == 0), i
            continue
        start = offs[i] + int(np.ceil(0.4 * e["dur_s"] * FPS))
        assert np.all(v[c0:start] == 0), i                         # nothing before 40 %
        seg = v[start:c1]
        assert np.abs(seg).max() > 10, i
        if len(seg) >= 0.4 * FPS:                                  # long enough to count cycles
            s = np.signbit(seg[1:-4]).astype(int)
            ups = np.where(np.diff(s) == -1)[0]                    # - to + crossings = full cycles
            rate = (len(ups) - 1) / ((ups[-1] - ups[0]) / FPS)
            assert 5.0 - 0.2 <= rate <= 6.0 + 0.2, (i, rate)


def test_release_only_phrase_end():
    z, (syls, offs, cores, N) = _parts()
    r = z["release"]
    assert r.min() >= -40 - TOL and r.max() <= TOL
    ends = xp.phrase_ends(syls, 0.1)
    assert ends == {2, 5}
    for i in range(len(syls)):
        c0, c1 = cores[i]
        if i in ends:
            assert r[c1 - 1] <= -20 + TOL and np.all(r[c0:c1 - int(0.150 * FPS)] == 0)
        else:
            assert np.all(r[c0:c1] == 0)


def test_gamaka_only_with_flag_on_held_nedil():
    z, (syls, offs, cores, N) = _parts(gamaka=False)
    assert not z["gamaka"].any()
    z, _ = _parts(gamaka=True)
    g = z["gamaka"]
    c0, c1 = cores[2]
    assert g[c0:c1].max() > 150 and g[c0:c1].max() <= 200 + TOL      # one step (2 st) up and back
    assert g[c0] == 0 and g[c1 - 1] == 0 and g[c0 + (c1 - c0) // 2] > 100
    assert np.all(np.delete(g, np.arange(c0, c1)) == 0)


def test_glide_inside_word_not_at_word_start():
    if not sw:
        return print("  SKIP (no pyworld)")
    syls, offs, cores, N = fx.synth_line()
    cfg = _cfg()
    for k in ("drift", "jitter", "vibrato", "scoop", "release"):
        cfg[k]["on"] = False
    m = sw.pitch_curve(syls, offs, cores, N, 0, None, xp.Expr(cfg, 1))
    # new word (syllable 3): the vowel core sits on the note (only smooth() edge frames move)
    c0, c1 = cores[3]
    assert np.allclose(m[c0 + 2:c1 - 2], syls[3]["note"], atol=1e-6)
    # inside word 0, 62 -> 65 at syllable 2: glide runs into the start of the core
    c0, c1 = cores[2]
    assert m[c0] < syls[2]["note"] - 0.2 and abs(m[c0 + 20] - syls[2]["note"]) < 1e-6
    # glide length 40-80 ms: frames strictly between the two notes
    mid = np.where((m > 62.05) & (m < 64.95))[0]
    mid = mid[(mid > cores[1][0]) & (mid < cores[2][1])]
    assert 4 <= len(mid) <= int(0.080 * FPS) + 2, len(mid)


# ---------- volume / timing ----------
def test_dynamics_and_fade_limits():
    syls, offs, cores, N = fx.synth_line()
    g = xp.gain_db_parts(syls, offs, N, _cfg())
    d, f = g["dynamics"], g["fade"]
    assert d.min() >= -3 - TOL and d.max() <= 3 + TOL
    a = offs[0]; b = offs[2] + int(round(syls[2]["dur_s"] * FPS))      # phrase 1
    assert abs(d[a] + 3) < 0.01 and d[(a + b) // 2] > 1.9 and abs(d[b - 1] + 1.5) < 0.01
    nz = np.where(f < 0)[0]
    fade_n = int(0.100 * FPS)
    assert f.min() >= -12 - TOL
    for end in (b, offs[5] + int(round(syls[5]["dur_s"] * FPS))):       # only the last 100 ms
        assert np.all(f[end - fade_n:end] < 0)
    assert len(nz) == 2 * fade_n


def test_humanize_limits_and_order():
    syls, offs, cores, N = fx.synth_line()
    X = xp.Expr(_cfg(), 3)
    h = xp.humanize(syls, X.cfg, X.rng, X.stats)
    for e0, e1 in zip(syls, h):
        assert abs(e1["_dt"]) <= 0.025 + 1e-9
        assert e1["dur_s"] >= 0.4 * e0["dur_s"]
    for p, q in zip(h, h[1:]):
        assert q["start_s"] >= p["start_s"] + p["dur_s"] - 1e-9        # no overlap, order kept
    assert abs(h[-1]["start_s"] + h[-1]["dur_s"] - 2.75) < 1e-9          # line end kept
    assert any(abs(e["_dt"]) >= 0.010 - 1e-9 for e in h)
    assert syls[0].get("_dt") is None                                    # input not changed


def test_breath_marks_and_fallback():
    syls, *_ = fx.synth_line()
    m = xp.breath_marks(syls, _cfg())
    assert len(m) == 1 and abs(m[0][0] - 1.65) < 1e-9 and abs(m[0][1] - 0.35) < 1e-9
    calls = []
    noise = lambda rng, d: calls.append(d) or np.ones(int(d * 44100))
    cfg = _cfg(); cfg["breath"]["sample"] = os.path.join(tempfile.gettempdir(), "nope.wav")
    y = xp.breath_clip(np.random.default_rng(1), 0.2, cfg, noise, 44100)
    assert calls and len(y) == int(0.2 * 44100)


def test_breath_marks_from_markup_pause():
    sc = dv.build_score(ms.parse("love is here | and so are you"), 80, 1, "minor", True)[0]
    assert len(xp.breath_marks(sc[0]["syllables"], _cfg())) == 1


# ---------- determinism ----------
def test_same_seed_same_curves():
    a, _ = _parts(seed=5, gamaka=True)
    b, _ = _parts(seed=5, gamaka=True)
    c, _ = _parts(seed=6, gamaka=True)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    assert not all(np.array_equal(a[k], c[k]) for k in ("drift", "jitter"))


# ---------- --expression off = old output ----------
def _golden():
    with open(fx.GOLDEN, encoding="utf-8") as f:
        return json.load(f)


def test_expression_off_pitch_is_old():
    if not sw:
        return print("  SKIP (no pyworld)")
    m = fx.pitch_off(sw)
    assert np.array_equal(np.round(m, 9), np.array(_golden()["pitch"]))


def test_expression_off_render_is_old():
    if not sw:
        return print("  SKIP (no pyworld)")
    sc = fx.tamil_one_score()
    if not fx.tamil_cached(sw, sc):
        return print("  SKIP (tamil_one line not in cache/)")
    y = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1)                       # expr=None
    assert fx.render_sha(y) == _golden()["render"]


def test_expression_on_render_differs_and_repeats():
    if not sw:
        return print("  SKIP (no pyworld)")
    sc = fx.tamil_one_score()
    if not fx.tamil_cached(sw, sc):
        return print("  SKIP (tamil_one line not in cache/)")
    y1 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, xp.Expr(_cfg(), 1))
    y2 = sw.render_world(sc, fx.VOICE_TA, -1, 0.0, 1, xp.Expr(_cfg(), 1))
    assert np.isfinite(y1).all() and fx.render_sha(y1) == fx.render_sha(y2)
    assert fx.render_sha(y1) != _golden()["render"]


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
