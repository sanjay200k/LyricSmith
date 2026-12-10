"""2026-12-10 final fix round: onset search v2, voice gate v2 (register check, gated ASR retakes,
chained join gains), per-chunk level match, raw-source register, flags off = old behaviour.
Synthetic only; runs in .venv311 and the old .venv (no pyworld needed).

   .venv311\\Scripts\\python.exe tests\\test_final_fix.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
import svc_worker as sw                                              # noqa: E402
from lyricsmith import clarity as cl                                 # noqa: E402
from lyricsmith.renderers import svc as svc_mod                      # noqa: E402

SR = 16000
quiet = lambda *a, **k: None                                         # noqa: E731


def _vowel(n, f0=200.0, amp=0.3, sr=SR):
    t = np.arange(n) / sr
    return amp * sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 6))


def _legato_word(sr=SR):
    """previous word's vowel (0-0.45 s), a short dip + noise burst, the next vowel from 0.5 s.
    Word start (score) = 0.5 s; the search window (-80 ms) starts inside the previous vowel."""
    rng = np.random.default_rng(3)
    y = np.zeros(int(0.9 * sr))
    y[:int(0.45 * sr)] = _vowel(int(0.45 * sr), sr=sr)
    y[int(0.46 * sr):int(0.49 * sr)] = 0.08 * rng.standard_normal(int(0.03 * sr))   # consonant noise
    y[int(0.49 * sr):] = _vowel(len(y) - int(0.49 * sr), f0=220, sr=sr)
    return y


# ---------- onset search
def test_onset_v1_takes_previous_vowel_v2_finds_the_real_onset():
    y = _legato_word()
    rms, zcr, h = cl._frames(y, SR)
    a1, b1 = cl.find_onset(rms, zcr, h, SR, 0.5)
    a2, b2 = cl.find_onset(rms, zcr, h, SR, 0.5, "v2")
    assert b1 < 0.43                                       # old: stuck near the window start (0.42 s)
    assert 0.48 <= b2 <= 0.52, b2                          # new: the vowel after the burst
    assert 0.44 <= a2 < b2                                 # consonant span covers the noise


def test_onset_v2_same_as_v1_when_window_starts_quiet():
    y = _legato_word()
    y[:int(0.455 * SR)] = 0.0                              # previous word ended before the window
    rms, zcr, h = cl._frames(y, SR)
    assert cl.find_onset(rms, zcr, h, SR, 0.5) == cl.find_onset(rms, zcr, h, SR, 0.5, "v2")


def test_onset_v2_continuous_vowel_falls_back_to_centred_span():
    y = _vowel(int(0.9 * SR))
    rms, zcr, h = cl._frames(y, SR)
    a, b = cl.find_onset(rms, zcr, h, SR, 0.5, "v2")
    assert abs(a - 0.485) < 1e-9 and abs(b - 0.515) < 1e-9


def test_mask_edges_within_one_sample_of_region_bounds():
    for a in (0.1234, 0.5, 0.70001):
        r = {"kind": "blend", "a": a, "b": a + 0.05, "amt": 1.0, "ramp": 0.015}
        m = cl.region_mask([r], SR, SR, "blend")
        nz = np.nonzero(m)[0]
        f = int(0.015 * SR)
        assert abs(nz[0] - (int(round(a * SR)) - f)) <= 1
        assert abs(nz[-1] - (int(round((a + 0.05) * SR)) + f)) <= 1
        full = np.nonzero(m >= 1 - 1e-12)[0]               # flat part = the region itself (+-1 sample)
        assert abs(full[0] - int(round(a * SR))) <= 1 and abs(full[-1] - int(round((a + 0.05) * SR))) <= 1


# ---------- voice gate v2
def test_gate_register_check_only_with_ref_f0():
    st = {"spk": 0.7, "f0": 400.0}
    assert sw.gate_reasons(st, 0.7, 400.0) == []                     # v1: matches expected pitch -> pass
    why = sw.gate_reasons(st, 0.7, 400.0, ref_f0=190.0)              # v2: an octave+ from the singer
    assert why and "reference singer" in why[0]
    assert sw.gate_reasons({"spk": 0.7, "f0": 240.0}, 0.7, 240.0, ref_f0=190.0) == []


def test_gate_v2_wrong_register_retries_then_world_fallback_never_raw():
    n = SR
    pieces = [(0, n, np.full(n, 0.2)), (n, 2 * n, np.full(n, 0.4))]
    src = np.zeros(2 * n)
    f0_of = {0.2: 190.0, 0.4: 400.0}                                 # chunk 1 sings in another register
    measure = lambda c: (0.7, f0_of.get(round(float(np.asarray(c)[0]), 1), 0.0))   # noqa: E731
    tried = []

    def reconvert(step, i, j):
        tried.append(step)
        return np.full(j - i, 0.4)                                    # every retry: still wrong register
    out, stats, fb = sw.gate_pieces(pieces, src, SR, 0.0, measure, reconvert, [], log=quiet,
                                    ref_f0=190.0, seed=1234, steps=25)
    assert tried == list(sw.GATE_LADDER)
    assert fb == [(n, 2 * n)] and stats[1]["path"] == "fallback"
    assert not np.any(out[1][2])                                      # zero-filled for the WORLD fill
    assert stats[0]["seed"] == 1234 and stats[1]["seed"] == 1234 + n and stats[1]["steps"] == 25


def test_gate_v1_unchanged_without_v2_args():
    n = SR
    pieces = [(0, n, np.full(n, 0.2)), (n, 2 * n, np.full(n, 0.4))]
    measure = lambda c: (0.7, {0.0: 0.0, 0.2: 190.0}.get(round(float(np.asarray(c)[0]), 1), 400.0))   # noqa: E731
    out, stats, fb = sw.gate_pieces(pieces, np.zeros(2 * n), SR, 0.0, measure,
                                    lambda *a: 1 / 0, [], log=quiet)
    assert fb == [] and "seed" not in stats[0]                        # v1 has no register check


def test_join_chain_gains_follow_scaled_takes_and_ignore_silence():
    n, ov = SR, SR // 4
    a = np.full(n, 0.4)
    b = np.full(n, 0.1)                                               # 12 dB quieter -> clamp 6 dB
    c = np.full(n, 0.1)
    pieces = [(0, n, a), (n - ov, 2 * n - ov, b), (2 * n - 2 * ov, 3 * n - 2 * ov, c)]
    old = sw.join_points(pieces, SR)
    new = sw.join_points(pieces, SR, chain=True)
    assert abs(old[2][2] - 1.0) < 1e-6                                # old: c matched to UNscaled b
    assert abs(new[2][2] - new[1][2]) < 1e-6                          # new: c keeps b's gain (same level)
    z = [(0, n, a), (n - ov, 2 * n - ov, np.zeros(n)), (2 * n - 2 * ov, 3 * n - 2 * ov, c)]
    assert abs(sw.join_points(z, SR)[2][2] - 10 ** (-6 / 20)) < 1e-6  # old: -6 dB after a silent chunk
    assert sw.join_points(z, SR, chain=True)[2][2] >= 0.999           # new: no cut after silence


# ---------- level match
def test_level_match_restores_source_dynamics_between_chunks():
    sr = SR
    src = np.concatenate([np.full(sr, 0.1), np.zeros(sr // 2), np.full(sr, 0.4)])   # +12 dB later
    y = np.concatenate([np.full(sr, 0.3), np.zeros(sr // 2), np.full(sr, 0.3)])     # SVC flattened it
    chunks = [[0, 1.0], [1.5, 2.5]]
    out, rep = svc_mod.level_match(y, src, chunks, sr)
    d_src = 20 * np.log10(0.4 / 0.1)
    d_out = 20 * np.log10(np.sqrt(np.mean(out[int(1.6 * sr):int(2.4 * sr)] ** 2)) /
                          np.sqrt(np.mean(out[int(0.1 * sr):int(0.9 * sr)] ** 2)))
    assert abs(d_out - d_src) < 0.5, (d_out, d_src)
    assert max(abs(g) for g in rep["gains_db"]) <= svc_mod.LEVEL_MAX_DB


def test_level_match_skips_fallback_and_single_chunk():
    y, src = np.full(SR * 2, 0.3), np.full(SR * 2, 0.1)
    out, rep = svc_mod.level_match(y, src, [[0, 1.0], [1.0, 2.0]], SR, skip=[[1.0, 2.0]])
    assert rep is None and np.array_equal(out, y)                     # one usable chunk: unchanged


# ---------- flags off = old renderer
def test_renderer_defaults_are_the_old_behaviour():
    r = svc_mod.SvcRenderer(ref_wav=__file__, runner=lambda *a: {"ok": False})
    assert (r.onset_search, r.gate_v, r.raw_register, r.level_match) == ("v1", 1, False, False)
    assert r.fix_flags() == {}
    j = r.job("in.wav", "out.wav")
    assert "gate_v" not in j                                          # v1 job = the old job.json
    r2 = svc_mod.SvcRenderer(ref_wav=__file__, runner=lambda *a: {"ok": False}, gate_v=2,
                             onset_search="v2", level_match=True)
    assert r2.job("in.wav", "out.wav")["gate_v"] == 2
    assert r2.fix_flags() == {"onset_search": "v2", "voice_gate": "v2", "svc_level_match": True}


def test_cli_old_values_give_the_old_kwargs():
    with open(os.path.join(ROOT, "lyricsmith", "main.py"), encoding="utf-8") as f:   # no import: old .venv
        src = f.read()
    for frag in ('if a.onset_search != "v1"', 'if a.voice_gate != "v1"',
                 'if a.svc_raw_register == "on" and a.svc_source == "raw"', 'if a.svc_level_match == "on"'):
        assert frag in src, frag


# ---------- final pack
def test_final_pack_pick_winner_and_f_flags():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import ab_final as af
    rows = [{"stage": "D", "dtw": "5.0", "burst_kept": "1"}, {"stage": "E", "dtw": "6.0", "burst_kept": "1"}]
    assert af.pick_winner(rows)[0] == "D"
    rows = [{"stage": "D", "dtw": "6.00", "burst_kept": "0"}, {"stage": "E", "dtw": "6.05", "burst_kept": "1"}]
    w, why = af.pick_winner(rows)                                     # DTW within 2 %: bursts decide
    assert w == "E" and "burst" in why
    for v in ("D", "E"):
        fl = af.f_flags(v)
        assert fl[fl.index("--expression") + 1] == "light"
        assert fl.count("--expression") == 1
    assert ("--svc-source" in af.f_flags("D")) and ("--svc-source" not in af.f_flags("E"))
    ids = [v for v, _, _ in af.FINAL_VARIANTS]
    assert ids == ["B", "C", "D", "E", "G"]                           # F is added after the pick


def test_final_pack_page_has_yes_no_voice_ok_and_dup_check_includes_A():
    import tempfile
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import ab_pack as ab
    rows = [{"line": 1, "text": "x", "stage": "v1", "file": "01_v1.wav"}]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "index.html")
        ab.write_html(p, rows, {}, [("v1", "1")], ab.FINAL_RATE)
        page = open(p, encoding="utf-8").read()
    assert 'data-k="1|v1|voice_ok"><option></option><option>yes</option><option>no</option>' in page
    assert 'data-k="1|v1|robotic"><option></option><option>1</option>' in page
    x = np.random.default_rng(2).standard_normal(800)
    d = {(a, b) for a, b, _ in ab.duplicate_columns({"A": x, "B": x.copy(), "C": -x})}
    assert d == {("A", "B")}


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
