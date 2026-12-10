"""SVC chunk cache + fp16 switch. Seed-VC MOCKED (no torch, no model). All venvs.

   .venv311\\Scripts\\python.exe tests\\test_svc_cache.py
"""
import os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "workers"))
import svc_worker as sw
from test_asr_retry import FakeSeedVC, job as base_job, SR

TMP = tempfile.mkdtemp(prefix="ls_cache_")


class Fake16(FakeSeedVC):
    def __init__(self, oom=0):
        super().__init__()
        self.want_fp16, self.oom, self.fp16_seen = True, oom, []

    def convert(self, *a, **k):
        self.fp16_seen.append(self.want_fp16)
        if self.oom > 0:
            self.oom -= 1
            raise RuntimeError("CUDA out of memory")
        return super().convert(*a, **k)


def job(**kw):
    j = base_job(asr_retry=False, cache=True, cache_dir=os.path.join(TMP, "c"))
    j.update(kw)
    return j


def test_cache_key_stable_and_sensitive():
    src = np.ones(1000, dtype=np.float32) * 0.1
    j = {"cfg_rate": 0.9, "length_adjust": 1.0, "semitone": 0, "engine": "seed-vc"}
    k = sw.cache_key(src, SR, "abc", j, 25, 1234, True, True)
    assert k == sw.cache_key(src.copy(), SR, "abc", dict(j), 25, 1234, True, True)          # stable
    changed = [sw.cache_key(src * 1.01, SR, "abc", j, 25, 1234, True, True),
               sw.cache_key(src, SR, "abd", j, 25, 1234, True, True),                      # other ref
               sw.cache_key(src, SR, "abc", j, 30, 1234, True, True),                      # steps
               sw.cache_key(src, SR, "abc", j, 25, 1235, True, True),                      # seed
               sw.cache_key(src, SR, "abc", dict(j, cfg_rate=0.7), 25, 1234, True, True),
               sw.cache_key(src, SR, "abc", dict(j, semitone=2), 25, 1234, True, True),
               sw.cache_key(src, SR, "abc", j, 25, 1234, False, False),                    # cpu
               sw.cache_key(src, SR, "abc", j, 25, 1234, True, False)]                     # fp32
    assert len(set(changed + [k])) == len(changed) + 1


def test_ref_hash_is_audio_not_bytes():
    import soundfile as sf, time
    p = os.path.join(TMP, "same.wav")
    sf.write(p, np.ones(SR, dtype=np.float32) * 0.25, SR, subtype="FLOAT")
    h1 = sw.file_sha(p)
    time.sleep(1.1)                                         # PEAK chunk timestamp changes
    sf.write(p, np.ones(SR, dtype=np.float32) * 0.25, SR, subtype="FLOAT")
    assert sw.file_sha(p) == h1
    sf.write(p, np.ones(SR, dtype=np.float32) * 0.26, SR, subtype="FLOAT")
    assert sw.file_sha(p) != h1


def test_second_run_uses_cache_no_engine_calls():
    e1 = Fake16()
    r1 = sw.run_seedvc_lib(job(out_wav=os.path.join(TMP, "a.wav"), cache_dir=os.path.join(TMP, "c2")), TMP,
                           engine=e1)
    assert r1["cache"]["misses"] == 2 and r1["cache"]["stored"] == 2 and r1["cache"]["hits"] == 0
    e2 = Fake16()
    r2 = sw.run_seedvc_lib(job(out_wav=os.path.join(TMP, "b.wav"), cache_dir=os.path.join(TMP, "c2")), TMP,
                           engine=e2)
    assert e2.calls == [] and r2["cache"]["hits"] == 2 and all(c.get("cached") for c in r2["chunks"])
    import soundfile as sf
    a, _ = sf.read(os.path.join(TMP, "a.wav")); b, _ = sf.read(os.path.join(TMP, "b.wav"))
    assert np.array_equal(a, b)


def test_no_cache_always_converts():
    sw.run_seedvc_lib(job(), TMP, engine=Fake16())                                   # fill the cache
    e = Fake16()
    r = sw.run_seedvc_lib(job(cache=False), TMP, engine=e)
    assert len(e.calls) == 2 and r["cache"] == {"enabled": False}


def test_changed_setting_misses_cache():
    sw.run_seedvc_lib(job(), TMP, engine=Fake16())
    e = Fake16()
    r = sw.run_seedvc_lib(job(seed=99), TMP, engine=e)                               # other seed
    assert len(e.calls) == 2 and r["cache"]["hits"] == 0


def test_oom_degraded_result_not_stored():
    d = os.path.join(TMP, "c_oom")
    e = Fake16(oom=1)                                                                # 1st chunk: 25 -> 12 steps
    r = sw.run_seedvc_lib(job(cache_dir=d), TMP, engine=e)
    assert r["cache"]["misses"] == 2 and r["cache"]["stored"] == 1


def test_fp16_switch_reaches_engine():
    e = Fake16()
    r = sw.run_seedvc_lib(job(cache=False, fp16=False), TMP, engine=e)
    assert e.fp16_seen and not any(e.fp16_seen) and r["fp16"] is False
    e = Fake16()
    r = sw.run_seedvc_lib(job(cache=False), TMP, engine=e)
    assert all(e.fp16_seen) and r["fp16"] is True


def test_renderer_job_fp16_cache_keys():
    from lyricsmith.renderers import svc
    from lyricsmith.renderers.world import WorldRenderer
    import soundfile as sf
    ref = os.path.join(TMP, "ref.wav"); sf.write(ref, np.zeros(SR, dtype=np.float32), SR)
    w = WorldRenderer(render_fn=lambda *a, **k: np.zeros(SR))
    j = svc.SvcRenderer(ref_wav=ref, world=w, runner=lambda *a: {}).job("a.wav", "b.wav")
    assert j["fp16"] is True and j["cache"] is True
    j = svc.SvcRenderer(ref_wav=ref, world=w, runner=lambda *a: {}, fp16=False, cache=False).job("a", "b")
    assert j["fp16"] is False and j["cache"] is False
    src = open(os.path.join(ROOT, "lyricsmith", "main.py"), encoding="utf-8").read()
    assert 'add_argument("--svc-fp16"' in src and 'add_argument("--no-cache"' in src


def test_fp16_default_per_quality():
    from lyricsmith import svc_settings as ss
    assert ss.default_fp16("fast") is False and ss.default_fp16("balanced") is False
    assert ss.default_fp16(None) is False and ss.default_fp16("best") is True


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
