"""Consonant protection (lyricsmith/clarity.py): onset finding, onset blend, clarity mix.
Synthetic signals only. Runs in .venv311 and the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_clarity.py
"""
import os, sys, traceback
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import clarity as cl

SR = 44100
RNG = np.random.default_rng(3)


def word(t_cons, cons_s=0.03, vowel_s=0.4, total=1.5):
    """silence, noise burst (consonant) at t_cons, then a 220 Hz vowel."""
    y = np.zeros(int(total * SR))
    a, b = int(t_cons * SR), int((t_cons + cons_s) * SR)
    y[a:b] = 0.2 * RNG.standard_normal(b - a)
    t = np.arange(int(vowel_s * SR)) / SR
    y[b:b + len(t)] = 0.5 * np.sin(2 * np.pi * 220 * t)
    return y


def score_at(*starts):
    return [{"text": "x", "syllables": [{"t": "ka", "start_s": s, "dur_s": 0.3, "sidx": 0} for s in starts]
             + [{"t": "la", "start_s": starts[0] + 0.3, "dur_s": 0.3, "sidx": 1}]}]


def test_word_starts_only_first_syllables():
    sc = score_at(0.5, 2.0)
    sc[0]["syllables"].append({"t": "~", "start_s": 3.0, "dur_s": 0.2, "sidx": 0})
    assert cl.word_starts(sc) == [0.5, 2.0]


def test_onset_found_near_vowel_start():
    y = word(0.48)                                   # burst 0.48-0.51, vowel from 0.51
    spans = cl.consonant_onsets(y, SR, score_at(0.5))
    assert len(spans) == 1
    a, b = spans[0]
    assert abs(b - 0.51) < 0.012, spans                 # vowel onset within ~10 ms
    assert 0.019 <= b - a <= 0.041 and a <= 0.49


def test_no_signal_falls_back_to_30ms():
    spans = cl.consonant_onsets(np.zeros(SR), SR, score_at(0.5))
    assert spans == [(0.485, 0.515)]


def test_amount_zero_is_identity():
    svc, dry = RNG.standard_normal(SR), RNG.standard_normal(SR)
    assert cl.onset_blend(svc, dry, [(0.1, 0.13)], 0.0, SR) is svc
    assert cl.clarity_mix(svc, dry, 0.0, SR) is svc


def test_onset_blend_only_touches_spans_and_keeps_length():
    svc = 0.3 * np.sin(2 * np.pi * 300 * np.arange(SR) / SR)
    dry = word(0.48, total=1.0)
    out = cl.onset_blend(svc, dry, [(0.48, 0.51)], 0.4, SR)
    assert len(out) == len(svc)
    far = np.r_[0:int(0.45 * SR), int(0.55 * SR):SR]
    assert np.array_equal(out[far], svc[far])
    mid = slice(int(0.49 * SR), int(0.50 * SR))
    assert not np.allclose(out[mid], svc[mid])


def test_clarity_mix_adds_only_high_band():
    n = SR
    t = np.arange(n) / SR
    svc = 0.3 * np.sin(2 * np.pi * 200 * t)
    dry = 0.3 * np.sin(2 * np.pi * 200 * t) + 0.1 * np.sin(2 * np.pi * 5000 * t)
    out = cl.clarity_mix(svc, dry, 0.15, SR)
    d = np.abs(np.fft.rfft(out - svc))
    f = np.fft.rfftfreq(n, 1 / SR)
    assert d[f > 2000].sum() > 20 * d[f < 1000].sum()
    assert len(out) == n


def test_clamp():
    assert cl.clamp("--onset-blend", 1.5, 1.0) == (1.0, "--onset-blend 1.5 clipped to 1 (range 0..1)")
    assert cl.clamp("--clarity-mix", 0.15, 0.3) == (0.15, None) and cl.clamp("x", None, 1) == (None, None)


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
