"""SVC clarity retry (per-line ASR check) and the sampling seed. Seed-VC AND whisper are MOCKED:
no torch, no model, no GPU. Runs in .venv311, the old .venv (3.14) and .venv_svs.

   .venv311\\Scripts\\python.exe tests\\test_asr_retry.py
"""
import os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
import svc_worker as sw
from lyricsmith import svc_settings as ss

SR = 44100
TMP = tempfile.mkdtemp(prefix="ls_asr_")
LINES = ["la la la", "sing it loud", "one more time"]
SC = [[0.0, 1.5], [2.0, 3.5], [4.0, 5.5]]             # one chunk per lyric line (seconds)


class FakeCuda:
    def __init__(self): self.seeds = []
    def is_available(self): return True
    def reset_peak_memory_stats(self): pass
    def empty_cache(self): pass
    def max_memory_allocated(self): return 1000 * 2 ** 20
    def max_memory_reserved(self): return 1200 * 2 ** 20
    def get_device_name(self, i): return "Fake GPU"
    def manual_seed_all(self, s): self.seeds.append(s)


class FakeTorch:
    def __init__(self): self.cuda, self.seeds = FakeCuda(), []
    def manual_seed(self, s): self.seeds.append(s)


class FakeSeedVC:
    """'conversion' = dry wave * steps / 100, so the take's steps can be read from its level."""
    def __init__(self):
        self.torch, self.calls, self.on_gpu = FakeTorch(), [], True

    def convert(self, src, ref, steps, semitone, auto_f0=False, cfg_rate=0.7, length_adjust=1.0):
        import soundfile as sf
        self.calls.append(steps)
        y, sr = sf.read(src)
        od = tempfile.mkdtemp(dir=TMP)
        p = os.path.join(od, "vc.wav"); sf.write(p, y * steps / 100.0, sr, subtype="FLOAT")
        return p, od


def job(**kw):
    import soundfile as sf
    p = os.path.join(TMP, "dry.wav")
    sf.write(p, np.ones(int(6 * SR), dtype=np.float32) * 0.5, SR, subtype="FLOAT")
    j = {"in_wav": p, "ref_wav": p, "out_wav": os.path.join(TMP, "out.wav"), "steps": 25, "semitone": 0,
         "cfg_rate": 0.9, "chunk_lines": 2, "chunks": ss.group_chunks(SC, 2), "score_chunks": SC,
         "lines": LINES, "asr_retry": True, "seed": 1234}
    j.update(kw)
    return j


def scripted_asr(answers):
    """whisper stand-in: returns the next scripted transcript; records the call order."""
    it, seen = iter(answers), []

    def tr(y16, lang):
        seen.append((len(y16), lang))
        return next(it)
    tr.seen = seen
    return tr


def level(path, a, b):
    import soundfile as sf
    y, sr = sf.read(path)
    return float(np.median(np.abs(y[int(a * sr):int(b * sr)])))


def test_bad_line_is_retried_once_and_replaced():
    eng = FakeSeedVC()
    asr = scripted_asr(["la la la", "sing it cloud now", "sing it loud", "one more time"])
    res = sw.run_seedvc_lib(job(), TMP, engine=eng, asr=asr)
    assert res["ok"] and res["retries"] == 1 and res["asr"]["kept"] == 1
    rows = res["asr"]["lines"]
    assert [r["retried"] for r in rows] == [False, True, False]
    assert rows[1]["err"] > 0.25 and rows[1]["err_retry"] == 0.0 and rows[1]["retry_steps"] == 30
    assert eng.calls == [25, 25, 30]                      # 2 grouped chunks, then one 1-line retry
    out = res["chunks"][-1]
    assert out["retry_line"] == 2 and out["steps"] == 30
    p = job()["out_wav"]
    assert abs(level(p, 2.6, 2.9) - 0.5 * 0.30) < 1e-3   # line 2 middle = the 30-step take
    assert abs(level(p, 0.6, 0.9) - 0.5 * 0.25) < 1e-3   # line 1 untouched
    assert abs(level(p, 4.6, 4.9) - 0.5 * 0.25) < 1e-3   # line 3 untouched
    assert len(asr.seen) == 4 and all(lang == "en" for _, lang in asr.seen)


def test_worse_retry_is_dropped():
    eng = FakeSeedVC()
    asr = scripted_asr(["la la la", "sing it cloud", "nothing at all here", "one more time"])
    res = sw.run_seedvc_lib(job(), TMP, engine=eng, asr=asr)
    row = res["asr"]["lines"][1]
    assert res["retries"] == 1 and res["asr"]["kept"] == 0 and row["retried"] and not row["kept"]
    assert abs(level(job()["out_wav"], 2.6, 2.9) - 0.5 * 0.25) < 1e-3     # first take stays


def test_no_asr_retry_flag_means_no_check():
    eng = FakeSeedVC()
    asr = scripted_asr([])
    res = sw.run_seedvc_lib(job(asr_retry=False), TMP, engine=eng, asr=asr)
    assert res["retries"] == 0 and res["asr"] == {"enabled": False} and not asr.seen
    assert eng.calls == [25, 25]


def test_retry_at_best_uses_new_seed():
    eng = FakeSeedVC()
    asr = scripted_asr(["la la", "x", "sing it loud", "one more time"])  # line 1 bad (WER 1/3)
    res = sw.run_seedvc_lib(job(steps=30, chunk_lines=1, chunks=SC), TMP, engine=eng, asr=asr)
    assert res["asr"]["retry_steps"] == 30 and res["retries"] == 1 and res["asr"]["kept"] == 0
    i0 = int(SC[0][0] * SR)
    assert 1234 + i0 in eng.torch.seeds and 1234 + sw.RETRY_SEED_OFFSET + i0 in eng.torch.seeds


def test_seed_reaches_engine_and_is_per_chunk():
    eng = FakeSeedVC()
    res = sw.run_seedvc_lib(job(asr_retry=False, seed=77), TMP, engine=eng)
    starts = [int(a * SR) for a, _ in ss.group_chunks(SC, 2)]
    assert eng.torch.seeds == [77 + s for s in starts] and eng.torch.cuda.seeds == eng.torch.seeds
    assert res["seed"] == 77
    eng2 = FakeSeedVC()
    sw.run_seedvc_lib(job(asr_retry=False), TMP, engine=eng2)                # default seed 1234
    assert eng2.torch.seeds[0] == 1234 + starts[0]


TA = ["அம்மா வா", "பாடு", "நிலா"]


def test_tamil_uses_cer_and_clarity_loss():
    # per Tamil line: svc transcript, then the WORLD (dry) transcript of the same span
    # line 1: svc 'அம்மா வர' (CER 0.14) vs WORLD perfect -> loss 0.14 < 0.20: no retry
    asr = scripted_asr(["அம்மா வர", "அம்மா வா", "பாடு", "பாடு", "நிலா", "நிலா"])
    res = sw.run_seedvc_lib(job(lines=TA), TMP, engine=FakeSeedVC(), asr=asr)
    rows = res["asr"]["lines"]
    assert res["retries"] == 0 and all(r["lang"] == "ta" and r["mode"] == "loss" and r["limit"] == 0.20 for r in rows)
    assert rows[0]["base_err"] == 0.0 and rows[0]["loss"] == rows[0]["err"] and res["asr"]["mean_loss"] is not None
    res = sw.run_seedvc_lib(job(lines=TA, asr_max=0.1), TMP, engine=FakeSeedVC(),
                            asr=scripted_asr(["அம்மா வர", "அம்மா வா", "பாடு", "நிலா"]))
    assert res["retries"] == 1                       # asr_max = old absolute mode (no WORLD transcript)
    assert "base_err" not in res["asr"]["lines"][0]


def test_tamil_high_absolute_error_but_small_loss_is_not_retried():
    # whisper is bad on BOTH (CER ~0.7): the old absolute rule (0.60) retried, loss rule does not
    asr = scripted_asr(["அம்ம", "அம்ம", "பா", "பா", "நி", "நி"])
    res = sw.run_seedvc_lib(job(lines=TA), TMP, engine=FakeSeedVC(), asr=asr)
    assert res["retries"] == 0 and all(r["err"] > 0.4 and r["loss"] == 0.0 for r in res["asr"]["lines"])


def test_tamil_big_loss_is_retried_and_kept_only_if_better():
    # line 2: WORLD perfect, svc wrong -> loss 1.0 > 0.2 -> retry; retry perfect -> kept
    asr = scripted_asr(["அம்மா வா", "அம்மா வா", "நீலம்", "பாடு", "பாடு", "நிலா", "நிலா"])
    eng = FakeSeedVC()
    res = sw.run_seedvc_lib(job(lines=TA), TMP, engine=eng, asr=asr)
    row = res["asr"]["lines"][1]
    assert res["retries"] == 1 and row["retried"] and row["kept"] and row["loss_retry"] == 0.0
    assert eng.calls == [25, 25, 30]


def test_tamil_bad_baseline_skips_retry():
    # WORLD transcript itself is garbage (CER > 0.85): the metric means nothing -> no retry
    asr = scripted_asr(["க", "zzzz", "பாடு", "பாடு", "நிலா", "நிலா"])
    res = sw.run_seedvc_lib(job(lines=TA), TMP, engine=FakeSeedVC(), asr=asr)
    row = res["asr"]["lines"][0]
    assert res["retries"] == 0 and row["skip_reason"] == "baseline_bad" and row["base_err"] > 0.85


def test_english_stays_absolute():
    asr = scripted_asr(["la la la", "sing it cloud now", "sing it loud", "one more time"])
    res = sw.run_seedvc_lib(job(), TMP, engine=FakeSeedVC(), asr=asr)
    assert all("loss" not in r and r["limit"] == 0.25 for r in res["asr"]["lines"]) and res["asr"]["mean_loss"] is None


def test_retry_budget_stops_retries():
    # budget 0: no retry at all, every bad line marked "budget"
    res = sw.run_seedvc_lib(job(retry_budget_s=0), TMP, engine=FakeSeedVC(), asr=scripted_asr(["x", "y", "z"]))
    assert res["retries"] == 0 and all(r["skip_reason"] == "budget" for r in res["asr"]["lines"])
    assert res["asr"]["budget_hit"] is True and res["asr"]["budget_s"] == 0
    # big budget: retries happen as before
    res = sw.run_seedvc_lib(job(retry_budget_s=1e6), TMP, engine=FakeSeedVC(),
                            asr=scripted_asr(["la la la", "sing it cloud now", "sing it loud", "one more time"]))
    assert res["retries"] == 1 and res["asr"]["budget_hit"] is False


def test_asr_missing_is_skipped_not_fatal():
    def broken(y16, lang):
        raise ImportError("no transformers")
    res = sw.run_seedvc_lib(job(), TMP, engine=FakeSeedVC(), asr=broken)    # whisper fails mid-check
    assert res["ok"] and "skipped" in res["asr"] and any("ASR check stopped" in w for w in res["warnings"])
    old = sw.default_asr
    sw.default_asr = lambda *a, **k: (_ for _ in ()).throw(ImportError("no transformers"))
    try:
        res = sw.run_seedvc_lib(job(), TMP, engine=FakeSeedVC())
    finally:
        sw.default_asr = old
    assert res["ok"] and "skipped" in res["asr"] and any("ASR check skipped" in w for w in res["warnings"])


def test_splice_equal_power_and_next_quality():
    out = np.ones(1000)
    new = 2 * np.ones(400)
    r = sw.splice(out, 300, 700, new, sr=1000, fade_in_s=0.05, fade_out_s=0.05)
    assert np.allclose(r[:300], 1) and np.allclose(r[700:], 1) and np.allclose(r[400:600], 2)
    assert ss.next_quality(15, 2) == {"steps": 25, "chunk_lines": 1, "quality": "balanced", "same_steps": False}
    assert ss.next_quality(25, 2)["steps"] == 30 and ss.next_quality(30, 1)["same_steps"] is True


def test_renderer_job_has_seed_and_asr_keys():
    from lyricsmith.renderers import svc
    from lyricsmith.renderers.world import WorldRenderer
    ref = os.path.join(TMP, "ref.wav")
    import soundfile as sf
    sf.write(ref, np.zeros(SR, dtype=np.float32), SR)
    w = WorldRenderer(render_fn=lambda *a, **k: np.zeros(SR))
    r = svc.SvcRenderer(ref_wav=ref, world=w, runner=lambda *a: {})
    j = r.job("a.wav", "b.wav")
    assert j["seed"] == 1234 and j["asr_retry"] is True and j["asr_max"] is None and j["asr_device"] == "cpu"
    r = svc.SvcRenderer(ref_wav=ref, world=w, runner=lambda *a: {}, seed=5, asr_retry=False, asr_max=0.4)
    j = r.job("a.wav", "b.wav")
    assert (j["seed"], j["asr_retry"], j["asr_max"]) == (5, False, 0.4) and j["retry_budget_s"] == 180.0


def test_looping_baseline_does_not_swamp_the_mean():
    """v3.10: whisper loops on the WORLD line (CER > 1): the loss is capped on both sides, no retry as before."""
    asr = scripted_asr(["அம்மா வர", "அம்மா வா" * 6, "பாடு", "பாடு", "நிலா", "நிலா"])
    res = sw.run_seedvc_lib(job(lines=TA), TMP, engine=FakeSeedVC(), asr=asr)
    a = res["asr"]
    assert a["lines"][0]["base_err"] > 4 and -1.0 <= a["lines"][0]["loss"] < 0 and res["retries"] == 0
    assert a["mean_loss"] >= -0.34 and a["mean_loss_raw"] < -1 and a["mean_err_raw"] == a["mean_err"]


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
