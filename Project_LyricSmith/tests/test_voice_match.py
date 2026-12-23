"""Voice match helpers: reference quality report, leave-one-out speaker pick, pitch gap.
Synthetic tones only, no model (the CAMPPlus pick is replaced by a fake). Runs in .venv311 and .venv.

   .venv311\\Scripts\\python.exe tests\\test_voice_match.py
"""
import json, os, shutil, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import prepare_voice as pv
from lyricsmith import pitch_gap as pg
from test_prepare_voice import fake_voice, write

TMP = tempfile.mkdtemp(prefix="ls_vm_")
SR = 44100


def prep(name, y, sr=SR, **kw):
    src = os.path.join(TMP, name + ".wav")
    write(src, y, sr)
    kw.setdefault("spk_pick", None)
    return pv.prepare(src, name, os.path.join(TMP, "voices"), quiet=True, **kw)


def tone(hz, seconds, sr=SR, amp=0.3):
    t = np.arange(int(seconds * sr)) / sr
    return amp * sum((0.5 ** k) * np.sin(2 * np.pi * hz * (k + 1) * t) for k in range(4))


def test_quality_clean_voice_ok():
    q = prep("clean", fake_voice(40, SR, seed=3, stereo=False))["quality"]
    assert q["clip_pct"] == 0 and 20 <= q["length_s"] <= 60 and q["snr_db"] > 25, q
    assert q["ok"] and not q["warnings"] and not q["advice"]


def test_quality_clipping_warns_with_advice():
    y = fake_voice(40, SR, seed=4, stereo=False)
    y = np.clip(y * 8, -0.999, 0.999)                       # driven hard into the ceiling
    q = prep("clip", y)["quality"]
    assert q["clip_pct"] > 1 and not q["ok"]
    assert any("clipping" in w for w in q["warnings"]) and any("gain" in a for a in q["advice"])


def test_quality_short_and_long_warn():
    q = prep("short", fake_voice(15, SR, seed=5, stereo=False), min_s=5)["quality"]
    assert q["length_s"] < 20 and any("Too short" in a for a in q["advice"]), q
    q = prep("long", fake_voice(75, SR, seed=6, stereo=False))["quality"]
    assert q["length_s"] > 60 and any("> 60" in w for w in q["warnings"]), q


def test_quality_noise_lowers_snr():
    y = fake_voice(40, SR, seed=7, stereo=False)
    clean = prep("n0", y)["quality"]
    noisy = prep("n1", y + 0.02 * np.random.default_rng(1).standard_normal(len(y)))["quality"]
    assert noisy["snr_db"] < clean["snr_db"] - 10 and noisy["noise_floor_dbfs"] > clean["noise_floor_dbfs"]
    assert any("noise" in a.lower() for a in noisy["advice"]), noisy


def test_loo_scores_odd_one_out():
    a = np.array([1.0, 0.1, 0.0]); b = np.array([0.95, 0.15, 0.05]); odd = np.array([0.0, 0.2, 1.0])
    s = pv.loo_scores([a, odd, b])
    assert s[1] < s[0] and s[1] < s[2]
    assert pv.loo_scores([a]) == [1.0]


def test_spk_pick_changes_reference():
    seen = []

    def fake(paths):
        seen.extend(paths)
        return [0.50, 0.90, 0.70][:len(paths)]
    j = prep("pick", fake_voice(45, SR, seed=8, stereo=False), spk_pick=fake)
    assert len(seen) >= 2 and j["spk_pick"]["picked"] == 2 and j["spk_pick"]["changed"] is True
    assert j["chosen"]["candidate"] == 2 and j["chosen"]["start_s"] == j["candidates"][1]["start_s"]
    from lyricsmith.renderers import job as jb
    ref, _ = jb.read_wav_mono(j["_paths"]["ref"])
    c2, _ = jb.read_wav_mono(os.path.join(j["_paths"]["candidates"], "2.wav"))
    assert len(ref) == len(c2) and np.allclose(ref, c2, atol=1e-4)      # ref = candidate 2
    with open(j["_paths"]["info"], encoding="utf-8") as f:
        info = json.load(f)
    assert info["spk_pick"]["scores"]["2"] == 0.9 and "quality" in info


def test_spk_pick_failure_keeps_candidate_1():
    def broken(paths):
        raise RuntimeError("no .venv_svs (SVS_PYTHON): speaker pick skipped")
    j = prep("nopick", fake_voice(45, SR, seed=9, stereo=False), spk_pick=broken)
    assert j["chosen"]["candidate"] == 1 and "no .venv_svs" in j["spk_pick"]["reason"]
    j = prep("off", fake_voice(45, SR, seed=9, stereo=False), spk_pick=None)
    assert "turned off" in j["spk_pick"]["reason"]


def test_median_f0_on_tones():
    for hz in (110.0, 220.0, 330.0):
        f = pg.median_f0(tone(hz, 1.0), SR)
        assert abs(12 * np.log2(f / hz)) < 0.2, (hz, f)
    assert pg.median_f0(np.zeros(SR), SR) is None
    p = os.path.join(TMP, "ref110.wav")
    write(p, tone(110.0, 2.0), SR)
    assert abs(pg.wav_median_midi(p) - 45.0) < 0.2                     # A2 = MIDI 45


def test_suggest_semitone_and_in_key():
    song, ref = pg.hz_midi(220.0), pg.hz_midi(110.0)                   # song A3, voice A2: one octave
    assert pg.suggest_semitone(song, ref) == -12 and pg.in_key(-12) == -12
    assert pg.suggest_semitone(57.0, 52.0) == -5 and pg.in_key(-5) == 0 and pg.in_key(-7) == -12
    assert pg.suggest_semitone(40.0, 70.0) == 12                       # clipped to +-12
    assert pg.suggest_semitone(None, 50.0) is None
    r = pg.gap_report(57.0, 52.0, backing=False)
    assert r["apply"] == -5 and "suggest --svc-semitone -5" in pg.describe(r)
    r = pg.gap_report(57.0, 52.0, backing=True)
    assert r["apply"] == 0 and "in key: +0" in pg.describe(r)


def test_main_has_auto_pitch_flag():
    src = open(os.path.join(ROOT, "lyricsmith", "main.py"), encoding="utf-8").read()
    assert 'add_argument("--auto-pitch"' in src and "pg.gap_report(" in src
    src = open(os.path.join(ROOT, "tools", "prepare_voice.py"), encoding="utf-8").read()
    assert 'add_argument("--no-spk-pick"' in src


def test_diag_pitch_error_uses_the_columns_own_plan():
    """v3.10: a column of another song / octave must not be judged by column B (pattern_xfer D-F: 12 st off)."""
    import diag_voice as dv
    line = lambda *n: {"syllables": [{"note": x, "dur_s": d, "gate": g} for x, d, g in n]}
    ln = line((62, 1.0, 1.0), (64, 0.2, 0.5), (57, 0.4, 1.0))
    assert abs(dv.line_plan_hz(ln, 0, 0.0) - 293.66) < 0.1                       # D4 = longest sung note
    assert abs(dv.line_plan_hz(ln, -1, 0.0) - 146.83) < 0.1 and abs(dv.line_plan_hz(ln, 0, -12.0) - 146.83) < 0.1
    assert dv.line_plan_hz(ln, None, 0.0) is None and dv.f0_error(146.0, None) is None
    tmp = tempfile.mkdtemp()
    try:
        for tag, note, octave in (("p_B", 74, 0), ("p_D", 62, -1), ("p_E", 62, None)):
            os.makedirs(os.path.join(tmp, "out", "svc_work", tag)); os.makedirs(os.path.join(tmp, "out", tag))
            for rel, obj in ((f"out/svc_work/{tag}/render.json", {"octave": octave, "semitone": 0.0}),
                             (f"out/svc_work/{tag}/result.json", {"chunks": []}),
                             (f"out/{tag}/score_{tag}.json", [line((note, 1.0, 1.0))])):
                with open(os.path.join(tmp, rel), "w") as f:
                    json.dump(obj, f)
        old = (dv.ROOT, dv.WORK, dv.vc.check_render, dv.jb.read_wav_mono, dv.median_f0)
        sung = {"p_B": 587.3, "p_D": 146.8, "p_E": 146.8}
        dv.ROOT, dv.WORK = tmp, os.path.join(tmp, "out", "svc_work")
        dv.vc.check_render = lambda tag, spk, col: ([{"column": col, "f0": sung[tag], "_a": 0, "_b": 1}], 0, None)
        dv.jb.read_wav_mono = lambda p: ([0.0] * 100, 100)
        dv.median_f0 = lambda y, sr: 587.3                # what the WORLD vocal of column B measures
        try:
            rep = []
            rows, _ = dv.consistency("p", [("B", "p_B"), ("D", "p_D"), ("E", "p_E")], False, rep)
        finally:
            dv.ROOT, dv.WORK, dv.vc.check_render, dv.jb.read_wav_mono, dv.median_f0 = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    err = {r["column"]: r["f0_err_st"] for r in rows}
    assert abs(err["B"]) < 0.1 and abs(err["D"]) < 0.1 and err["E"] is None and "octave not stored" in rep[0]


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
