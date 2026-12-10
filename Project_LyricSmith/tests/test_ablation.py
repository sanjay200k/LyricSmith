"""lyricsmith/ablation.py hooks in vocal_renderer (synthetic plan, no TTS). Needs pyworld (.venv311).

   .venv311\\Scripts\\python.exe tests\\test_ablation.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
try:
    import pyworld as pw
except ImportError:                     # old .venv (Python 3.14): no pyworld wheel -> whole file SKIP
    print("SKIP test_ablation: needs pyworld (.venv311)\n0/0 passed")
    sys.exit(0)
from lyricsmith import vocal_renderer as vr
from lyricsmith import ablation as abl

SR = vr.SR


def plan(n=120, f0=200.0, note=50):
    """a fake one-syllable plan: steady vowel, speech f0 = f0 Hz, note = MIDI note (D3 = 50)."""
    nb = 1025
    k = np.arange(nb) * SR / 2 / (nb - 1)
    env = 1e-3 * (np.exp(-((k - 700) / 200) ** 2) + 0.5 * np.exp(-((k - 1200) / 250) ** 2) + 1e-3)
    sp = np.tile(env, (n, 1))
    ap = np.full((n, nb), 0.05)
    syl = {"t": "a", "note": note, "start_s": 0.0, "dur_s": n / vr.FPS}
    return dict(src=np.linspace(0, n - 1, n), gain=np.ones(n), air=np.zeros(n), core=np.ones(n, bool),
                offs=[0], cores=[(0, n)], info=[], syls=[syl], t0=0.0, N=n,
                f0s=np.full(n, f0), sp=sp, ap=ap, expr=None)


def median_f0(y):
    f0, t = pw.harvest(np.ascontiguousarray(y, dtype=np.float64), SR, f0_floor=60, f0_ceil=600,
                       frame_period=vr.FP)
    return float(np.median(f0[f0 > 0]))


def test_fill_f0():
    f = np.array([0, 100, 0, 0, 400, 0.0])
    g = vr.fill_f0(f)
    assert np.allclose(g[[0, 1, 4, 5]], [100, 100, 400, 400])
    assert abs(g[2] - 100 * 4 ** (1 / 3)) < 1e-6                 # log-linear between neighbours
    assert not vr.fill_f0(np.zeros(4)).any()


def test_no_ablate_key_is_the_old_path():
    y0, _, _ = vr.synth_line(plan(), 0, 0.0, np.random.default_rng(1))
    P = plan(); P["ablate"] = None
    y1, _, _ = vr.synth_line(P, 0, 0.0, np.random.default_rng(1))
    assert np.array_equal(y0, y1)


def test_speechpitch_keeps_speech_f0_notes_use_note():
    y_note, _, _ = vr.synth_line(plan(), 0, 0.0, np.random.default_rng(1))
    P = plan(); P["ablate"] = "speechpitch"
    y_sp, _, _ = vr.synth_line(P, 0, 0.0, np.random.default_rng(1))
    note_hz = vr.midi_hz(50)                                      # ~146.8 Hz
    assert abs(1200 * np.log2(median_f0(y_note) / note_hz)) < 30
    assert abs(1200 * np.log2(median_f0(y_sp) / 200.0)) < 30


def test_variant_list_and_light_config():
    ids = [v for v, _ in abl.VARIANTS]
    assert ids == ["A_tts", "B_world", "C_notes", "D_speechf0", "E_resynth", "F_light", "G_svc"]
    X = abl.make_expr("light")
    c = X.cfg
    assert c["scoop"]["on"] and c["drift"]["on"] and c["vibrato"]["on"] and not X.gamaka
    for k in ("jitter", "glide", "release", "breath", "dynamics", "humanize"):
        assert not c[k]["on"], k
    assert abl.make_expr("off") is None
    assert set(abl.line_fns("v", 0, None)) == set(ids) - {"G_svc"}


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
