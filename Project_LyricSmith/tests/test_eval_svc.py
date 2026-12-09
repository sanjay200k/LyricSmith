"""tools/eval_svc.py tests: pure helpers only (no torch, no models). Runs in every venv.

   .venv311\\Scripts\\python.exe tests\\test_eval_svc.py
   .venv\\Scripts\\python.exe tests\\test_eval_svc.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import eval_svc as ev


def test_strip_markup_tamil():
    assert ev.strip_markup("[slow] [soft] அம்மா~ நீ வா |") == "அம்மா நீ வா"
    assert ev.strip_markup("என் உயிர் நீயே~ ...") == "என் உயிர் நீயே"


def test_strip_markup_english():
    assert ev.strip_markup("[fast] love~~ fa*4 go^ now_ | end") == "love fa go now end"


def test_lang_guess():
    assert ev.lang_guess("அம்மா நீ வா") == "ta"
    assert ev.lang_guess("Rain falls softly") == "en"


def test_edit_distance():
    assert ev.edit_distance("kitten", "sitting") == 3
    assert ev.edit_distance([], [1, 2]) == 2


def test_wer():
    assert ev.wer("Rain falls softly on the street,", "rain falls softly on the street") == 0.0
    assert abs(ev.wer("a b c d", "a x c") - 0.5) < 1e-9          # 1 sub + 1 del
    assert ev.wer("", "") == 0.0


def test_cer_tamil():
    assert ev.cer("அம்மா நீ வா", "அம்மாநீவா") == 0.0              # spaces ignored
    assert 0 < ev.cer("அம்மா நீ வா", "அம்மா நீ") < 1


def test_cosine():
    assert abs(ev.cosine([1, 0], [1, 0]) - 1) < 1e-9
    assert abs(ev.cosine([1, 0], [0, 2])) < 1e-9
    assert ev.cosine([0, 0], [1, 1]) == 0.0


def test_pitch_stats():
    base = np.array([200.0] * 80 + [0.0] * 20)
    test = base.copy()
    test[:40] *= 2 ** (0.2 / 12)                                   # +0.2 st: inside 0.5 st
    test[40:60] *= 2 ** (1.0 / 12)                                 # +1 st: outside
    s = ev.pitch_stats(base, test)
    assert s["frames"] == 80 and abs(s["median_st"] - 0.2) < 1e-6 and s["within_pct"] == 75.0
    assert ev.pitch_stats([0, 0], [100, 100])["median_st"] is None


def test_loud_frames():
    sr = 16000
    y = np.concatenate([np.zeros(sr), 0.5 * np.sin(np.arange(sr) * 0.1)])
    k = ev.loud_frames(y, sr)
    assert abs(len(k) - sr) <= 160


def test_rows_for_gated_and_sweep_jobs():
    assert [k for k, _ in ev.rows_for({})] == ["world", "svc"]
    assert ev.rows_for({"gated_wav": "g.wav"})[-1] == ("svc_gated", "gated_wav")
    import tempfile, shutil
    d = tempfile.mkdtemp()
    for s in ("s15_c0.7_k1", "s25_c0.5_k2"):
        os.makedirs(os.path.join(d, s)); open(os.path.join(d, s, "job.json"), "w").close()
    os.makedirs(os.path.join(d, "empty"))
    js = ev.sweep_jobs(d)
    assert [os.path.basename(os.path.dirname(p)) for p in js] == ["s15_c0.7_k1", "s25_c0.5_k2"]
    shutil.rmtree(d)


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
