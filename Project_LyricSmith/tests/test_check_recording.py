"""tools/check_recording.py on synthetic takes: clean PASS, clipped / turned-down clipped / noisy /
short FAIL. Synthetic only; .venv311 and the old .venv.

   .venv311\\Scripts\\python.exe tests\\test_check_recording.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_recording as cr                                         # noqa: E402

SR = 44100


def take(seconds=40.0, peak_db=-10.0, noise_db=-85.0, seed=0):
    """'singing': 3.4 s phrases (harmonic tone, slow pitch moves) with 0.6 s pauses + room noise."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    f0 = 200 * 2 ** (np.sin(2 * np.pi * 0.25 * t) * 3 / 12)
    ph = 2 * np.pi * np.cumsum(f0) / SR
    y = sum(np.sin(k * ph) / k for k in range(1, 8))
    on = ((t % 4.0) < 3.4).astype(float)
    on = np.convolve(on, np.ones(441) / 441, mode="same")              # 10 ms fades
    y = y * on
    y = y / np.max(np.abs(y)) * 10 ** (peak_db / 20)
    return y + 10 ** (noise_db / 20) * rng.standard_normal(n)


def test_clean_take_passes():
    r = cr.analyse(take(), SR)
    assert r["ok"], r
    assert r["peak_dbfs"] < -6 and r["clip_pct"] == 0.0 and r["noise_floor_dbfs"] <= -60
    assert 30 <= r["voice_length_s"] <= 60


def test_clipped_take_fails_with_gain_advice():
    y = np.clip(take(peak_db=3.0), -1.0, 1.0)                         # driven into full scale
    r = cr.analyse(y, SR)
    assert not r["ok"] and not r["checks"]["no clipped frames"] and not r["checks"]["peak below -6 dBFS"]
    assert any("Too loud" in f for f in r["fixes"])


def test_clipped_then_turned_down_still_fails():
    y = np.clip(take(peak_db=3.0), -1.0, 1.0) * 10 ** (-12 / 20)      # flat tops at -12 dBFS
    r = cr.analyse(y, SR)
    assert r["peak_dbfs"] < -6 and not r["checks"]["no clipped frames"]


def test_noisy_room_fails():
    r = cr.analyse(take(noise_db=-40.0), SR)
    assert not r["checks"]["quiet room"] and any("noisy" in f for f in r["fixes"])


def test_short_take_fails_and_low_rate_warns():
    r = cr.analyse(take(seconds=12.0), 22050)
    assert not r["checks"]["30-60 s of singing"] and any("Too short" in f for f in r["fixes"])
    assert any("sample rate" in w for w in r["warnings"])


def test_echo_hint_long_tail():
    y = take()
    ir = np.exp(-np.arange(int(0.8 * SR)) / (0.1 * SR))                # a bare room: ~0.26 s to -20 dB
    wet = np.convolve(y, ir)[:len(y)]
    wet = wet / np.max(np.abs(wet)) * 10 ** (-10 / 20)
    dry, rev = cr.analyse(y, SR), cr.analyse(wet, SR)
    assert rev["echo_ms"] is not None and rev["echo_ms"] > cr.LIMITS["echo_ms"]
    assert dry["echo_ms"] is None or dry["echo_ms"] < rev["echo_ms"]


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
