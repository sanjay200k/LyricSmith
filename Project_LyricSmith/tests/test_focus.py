"""Focus clarity, importance map, word metrics, --svc-source raw (WSOLA) tests. Synthetic only;
numpy/scipy, so they run in .venv311 and the old .venv (pyworld parts SKIP there).

   .venv311\\Scripts\\python.exe tests\\test_focus.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from lyricsmith import importance as im, clarity as cl, word_metrics as wm, svc_source as ss

SR = 44100


def _line(words, t0=0.0, dur=0.4, rom=None):
    syl, t = [], t0
    for wi, w in enumerate(words):
        syl.append({"t": w, "word": w, "wid": wi, "sidx": 0, "start_s": t, "dur_s": dur})
        t += dur + 0.05
    return {"text": " ".join(words), "syllables": syl}


# ---------- importance
def test_importance_classes_tamil():
    sc = [_line(["என்", "மனசு", "உன்னை", "தேடுது"]), _line(["நம்ம", "ஊரு", "தெரு", "எல்லாம்"], 3.0)]
    t = im.word_table(sc)
    cls = {w["word"]: w["class"] for r in t for w in r["words"]}
    assert cls["என்"] == cls["உன்னை"] == cls["எல்லாம்"] == cls["நம்ம"] == "soft"
    assert cls["தேடுது"] == "key"                                   # content + line end


def test_importance_classes_english_and_share():
    sc = [_line("Morning light is climbing up the hill".split()),
          _line("Coffee steam is curling on the sill".split(), 4.0),
          _line("So sing with me tonight".split(), 8.0)]
    t = im.word_table(sc)
    flat = [w for r in t for w in r["words"]]
    cls = {w["word"]: w["class"] for w in flat}
    assert cls["the"] == cls["is"] == cls["with"] == "soft"
    assert cls["hill"] == cls["sill"] == "key"                      # line end + rhyme
    share = sum(w["class"] == "key" for w in flat) / len(flat)
    assert 0.25 <= share <= 0.35, share
    assert all(0.0 <= w["score"] <= 1.0 for w in flat)


def test_importance_chorus_and_forced():
    sc = [_line(["sing", "the", "night"]), _line(["walk", "alone"], 2.0), _line(["sing", "the", "night"], 4.0)]
    sc[1]["syllables"][0]["emph"] = "loud"
    t = im.word_table(sc)
    assert t[1]["words"][0]["score"] == 1.0 and t[1]["words"][0]["class"] == "key"
    assert t[0]["words"][0]["score"] > im.word_table([_line(["sing", "the", "night"])])[0]["words"][0]["score"]


# ---------- focus mask
def _table(classes, held=False):
    words = []
    for i, c in enumerate(classes):
        s = 0.2 + i * 0.6
        words.append({"word": f"w{i}", "start": s, "end": s + (0.9 if held else 0.4), "score": 0.5,
                      "class": c, "held": held, "first_syllable_end": s + (0.9 if held else 0.4),
                      "syllables": [s], "texts": ["ka"]})
    return [{"line": 0, "text": "", "words": words}]


def _voice(n, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    v = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.02 * rng.standard_normal(n)
    return v


def test_mask_bounds_and_smooth():
    regs = cl.focus_regions(_table(["key", "normal", "soft"]), _voice(int(2.2 * SR)), SR, 0.7, 0.4, 0.15)
    for kind in ("blend", "hp"):
        m = cl.region_mask(regs, int(2.2 * SR), SR, kind)
        assert m.min() >= 0 and m.max() <= 1.0
        step = np.abs(np.diff(m)).max()
        assert step < 1.6 / (0.006 * SR), step                       # no jumps: ramps >= 6 ms
    assert all(r["w"] != 2 for r in regs)                             # soft word: no region


def test_soft_words_untouched_and_off_identical():
    n = int(2.2 * SR)
    svc, dry = _voice(n, 1), _voice(n, 2)
    tab = _table(["soft", "soft", "soft"])
    out, rep = cl.focus_mix(svc, dry, tab, SR, burst_check=lambda r, y: None)
    assert np.array_equal(out, svc) and rep["regions"] == 0
    out2, _ = cl.focus_mix(svc, dry, _table(["key", "soft", "soft"]), SR, burst_check=lambda r, y: None)
    i0 = int(1.0 * SR)                                                # word 1 and 2 start at 0.8 / 1.4 s
    assert np.allclose(out2[i0 + int(0.1 * SR):], svc[i0 + int(0.1 * SR):])


def test_held_sustain_not_touched():
    n = int(2.0 * SR)
    regs = cl.focus_regions(_table(["key"], held=True), _voice(n), SR, 1.0, 0.4, 0.15)
    for kind in ("blend", "hp"):
        m = cl.region_mask(regs, n, SR, kind)
        assert m[int(0.75 * SR):].max() == 0.0                        # sustain (0.2 + 0.9 s word) stays SVC
    assert not any(r["kind"] == "blend" and r["b"] - r["a"] > 0.2 for r in regs)   # body = high band only


def test_auto_repair_terminates():
    n = int(2.2 * SR)
    calls = []

    def never(r, y):
        calls.append(1)
        return False
    out, rep = cl.focus_mix(_voice(n, 1), _voice(n, 2), _table(["key", "normal", "soft"]), SR, burst_check=never)
    assert rep["repair_passes"] == cl.REPAIR_PASSES and rep["repaired"] == ["w0", "w1"]
    assert len(calls) <= 2 * cl.REPAIR_PASSES and np.isfinite(out).all()


def test_focus_deterministic():
    n = int(2.2 * SR)
    a = cl.focus_mix(_voice(n, 1), _voice(n, 2), _table(["key", "normal", "soft"]), SR)[0]
    b = cl.focus_mix(_voice(n, 1), _voice(n, 2), _table(["key", "normal", "soft"]), SR)[0]
    assert np.array_equal(a, b)


# ---------- metrics
def _word(f0, burst=True, seed=1):
    rng = np.random.default_rng(seed)
    env = lambda f: sum(g / (1 + ((f - fc) / bw) ** 2) for fc, bw, g in ((700, 90, 1), (1200, 110, .6), (2600, 160, .2)))
    t = np.arange(int(0.4 * SR)) / SR
    v = sum(env(k * f0) * np.sin(2 * np.pi * f0 * k * t) for k in range(1, int(10000 / f0))) * 0.3
    v *= np.minimum(1, t / 0.01)
    pre = np.zeros(int(0.03 * SR))
    if burst:
        pre[-int(0.015 * SR):] = rng.standard_normal(int(0.015 * SR)) * 0.2
    return np.concatenate([pre, v])


def test_metrics_pitch_normalised_and_burst():
    a, b, c = _word(200), _word(300), _word(200, burst=False)
    m_pitch, m_burst = wm.word_metrics(a, b, SR), wm.word_metrics(a, c, SR)
    assert m_pitch["dtw"] < m_burst["dtw"]                            # pitch change counts less than a lost burst
    assert m_pitch["burst_kept"] is True and m_burst["burst_kept"] is False
    assert wm.word_metrics(c, c, SR)["burst_kept"] is None            # vowel start: no burst to keep
    assert wm.word_metrics(a, a, SR)["dtw"] == 0.0


# ---------- svc source raw
def test_wsola_identity_and_stretch():
    x = _word(220, seed=3)
    nfr = int(len(x) / (SR * 0.005))
    y = ss.wsola(x, np.arange(nfr, dtype=float))                     # 1:1 map
    k = slice(2048, len(y) - 2048)
    assert np.corrcoef(y[k], x[:len(y)][k])[0, 1] > 0.99
    y2 = ss.wsola(x, np.arange(2 * nfr) / 2.0)                        # 2x slower
    assert abs(len(y2) - 2 * len(y)) <= 2 and np.isfinite(y2).all()
    y3 = ss.wsola(x, np.full(50, -1.0))                               # silence map
    assert not y3.any()
    assert np.array_equal(ss.wsola(x, np.arange(2 * nfr) / 2.0), y2)  # deterministic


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
