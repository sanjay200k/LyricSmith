"""--voice-name / pitch advice / per-line chunks / worker OOM fallback. Seed-VC is MOCKED:
no torch, no model. Runs in .venv311 and the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_svc_voice.py
"""
import json, os, shutil, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
from lyricsmith.renderers import svc
from lyricsmith.renderers import job as jb
from lyricsmith.renderers.world import WorldRenderer
import svc_worker as sw

SR = 44100
TMP = tempfile.mkdtemp(prefix="ls_svcv_")


def score(notes=(62, 64, 66), lines=2, gap=2.0):
    out, t = [], 0.0
    for k in range(lines):
        syl = []
        for n in notes:
            syl.append({"t": "la", "note": n, "start_s": t, "dur_s": 0.4}); t += 0.4
        out.append({"id": k + 1, "syllables": syl}); t += gap
    return out


def make_voice(name, median_midi=57.7):
    d = os.path.join(TMP, "voices"); os.makedirs(d, exist_ok=True)
    jb.write_wav_mono(os.path.join(d, f"{name}_ref.wav"), 0.3 * np.sin(np.arange(SR) * 0.05), SR)
    with open(os.path.join(d, f"{name}_info.json"), "w", encoding="utf-8") as f:
        json.dump({"pitch_range_ref": {"median_midi": median_midi}}, f)
    return d


def test_voice_paths_found_and_missing():
    d = make_voice("t2")
    ref, info = svc.voice_paths("t2", d)
    assert ref.endswith("t2_ref.wav") and info.endswith("t2_info.json")
    try:
        svc.voice_paths("nobody", d); assert False
    except FileNotFoundError as e:
        assert "t2" in str(e)                                  # lists the voices that exist


def test_ref_median_midi():
    d = make_voice("t3", 55.0)
    assert svc.ref_median_midi(os.path.join(d, "t3_info.json")) == 55.0
    assert svc.ref_median_midi(os.path.join(d, "missing.json")) is None


def test_pitch_advice_far_and_near():
    sc = score(notes=(62, 62, 62))                             # D4; octave -1 -> D3 = 50
    adv = svc.pitch_advice(sc, -1, 57.7)
    assert adv and "--svc-semitone +8" in adv, adv
    assert svc.pitch_advice(sc, -1, 52.0) is None              # 2 st: fine
    assert svc.pitch_advice(sc, -1, 57.7, semitone=8) is None  # already shifted
    adv = svc.pitch_advice(sc, -1, 62.0)                       # 12 st away -> octave hint too
    assert "--octave +0" in adv, adv
    assert svc.pitch_advice(sc, -1, None) is None


def test_line_chunks_one_per_line_and_merge():
    sc = score(lines=3, gap=2.0)
    ch = svc.line_chunks(sc, 20.0)
    assert len(ch) == 3 and ch[0][0] == 0.0
    assert all(b > a for a, b in ch)
    close = svc.line_chunks(score(lines=3, gap=0.3), 20.0)    # lines nearly touch -> still one
    assert len(close) == 3 and close[0][1] > close[1][0]      # chunk per line, overlapping (crossfade)
    assert len(svc.line_chunks(score(lines=3, gap=0.3), 20.0, gap=0.15)) == 1   # old merge rule


def test_renderer_sends_chunks_and_semitone():
    d = make_voice("t4")
    seen = {}

    def fake_world(score_, voice, octave, formant, seed, expr, onset_fix=False):
        return 0.5 * np.sin(np.arange(int(8 * SR)) * 0.03)

    def runner(worker, job, workdir):
        seen.update(job)
        jb.write_wav_mono(job["out_wav"], 0.4 * np.ones(int(8 * SR)) * np.sin(np.arange(int(8 * SR)) * 0.02), SR)
        return {"ok": True, "seconds": 1.0, "chunks": [{"chunk": 0, "start_s": 0, "end_s": 1.5, "steps": 15,
                                                       "seconds": 1.0, "device": "cuda", "peak_vram_mb": 1800}],
                "peak_vram_mb": 1800, "peak_vram_reserved_mb": 2100, "device": "fake", "fp16": True}
    r = svc.SvcRenderer(ref_wav=os.path.join(d, "t4_ref.wav"), steps=15, semitone=3,
                        world=WorldRenderer(render_fn=fake_world), runner=runner,
                        workdir=os.path.join(TMP, "work"))
    y = r.render_array(score(), "v", octave=0, formant=0, seed=1, expr=None, tag="_t")
    assert seen["semitone"] == 3 and seen["steps"] == 15
    assert len(seen["score_chunks"]) == 2 and len(seen["lines"]) == 2     # one per lyric line
    assert len(seen["chunks"]) == 1                                       # balanced: 2 lines per chunk
    assert abs(np.abs(y).max() - 0.9) < 1e-6
    r.chunk_lines = 1                                                     # old: one chunk per line
    r.render_array(score(), "v", octave=0, formant=0, seed=1, expr=None, tag="_t")
    assert len(seen["chunks"]) == 2


# ---------- worker with a mocked Seed-VC ----------
class FakeCuda:
    def is_available(self): return True
    def reset_peak_memory_stats(self): pass
    def empty_cache(self): pass
    def max_memory_allocated(self): return 1500 * 2 ** 20
    def max_memory_reserved(self): return 1900 * 2 ** 20
    def get_device_name(self, i): return "Fake GPU"


class FakeTorch:
    cuda = FakeCuda()


class FakeSeedVC:
    """identity 'conversion'; raises out-of-memory `oom` times first."""
    def __init__(self, oom=0, oom_until_cpu=False):
        self.torch, self.oom, self.cpu, self.calls = FakeTorch(), oom, False, []
        self.oom_until_cpu = oom_until_cpu

    @property
    def on_gpu(self): return not self.cpu

    def use_cpu(self): self.cpu = True

    def convert(self, src, ref, steps, semitone, auto_f0=False, cfg_rate=0.7, length_adjust=1.0):
        import soundfile as sf
        self.calls.append((steps, semitone, self.cpu))
        self.cfg = (cfg_rate, length_adjust)
        if (self.oom > 0 or self.oom_until_cpu) and not self.cpu:
            self.oom -= 1
            raise RuntimeError("CUDA out of memory. Tried to allocate 20.00 MiB")
        od = tempfile.mkdtemp(dir=TMP)
        y, sr = sf.read(src)
        p = os.path.join(od, "vc.wav"); sf.write(p, 0.5 * y, sr)
        return p, od


def worker_job(seconds=6.0, chunks=None):
    import soundfile as sf
    p = os.path.join(TMP, "dry.wav")
    sf.write(p, 0.5 * np.sin(np.arange(int(seconds * SR)) * 0.03), SR)
    return {"in_wav": p, "ref_wav": p, "out_wav": os.path.join(TMP, "out.wav"), "steps": 15,
            "semitone": 2, "chunks": chunks}


def test_worker_chunks_and_vram():
    eng = FakeSeedVC()
    res = sw.run_seedvc_lib(worker_job(chunks=[[0, 2], [3, 5]]), TMP, engine=eng)
    assert res["ok"] and len(res["chunks"]) == 2 and res["peak_vram_mb"] == 1500
    assert res["peak_vram_reserved_mb"] == 1900 and res["fp16"] is True
    assert eng.calls == [(15, 2.0, False), (15, 2.0, False)]
    import soundfile as sf
    y, sr = sf.read(os.path.join(TMP, "out.wav"))
    assert sr == SR and len(y) == int(6 * SR)
    assert np.abs(y[int(2.3 * SR):int(2.9 * SR)]).max() == 0     # gap between chunks stays silent


def test_worker_oom_fewer_steps_then_cpu():
    eng = FakeSeedVC(oom=1)
    res = sw.run_seedvc_lib(worker_job(chunks=[[0, 2]]), TMP, engine=eng)
    assert res["chunks"][0]["steps"] == 7 and any("7 steps" in w for w in res["warnings"])
    eng = FakeSeedVC(oom_until_cpu=True)
    res = sw.run_seedvc_lib(worker_job(chunks=[[0, 2]]), TMP, engine=eng)
    assert res["chunks"][0]["device"] == "cpu" and any("CPU" in w for w in res["warnings"])


def test_worker_oom_shorter_chunks():
    eng = FakeSeedVC(oom=3)                          # 15->7->5 steps, then split a 10 s chunk
    res = sw.run_seedvc_lib(worker_job(seconds=12, chunks=[[0, 10]]), TMP, engine=eng)
    assert len(res["chunks"]) == 2 and any("shorter" in w for w in res["warnings"])


def test_assemble_crossfade_keeps_level_and_pauses():
    sr = 1000
    a = (0, 600, np.ones(600))                                 # line 1: 0.0-0.6 s
    b = (400, 1000, np.ones(600))                              # line 2: 0.4-1.0 s (0.2 s overlap)
    c = (1500, 1800, np.ones(300))                             # line 3 after a 0.5 s pause
    out = sw.assemble([b, a, c], 2000, sr)                     # order does not matter
    ov = out[400:600]                                          # equal-power: sin^2+cos^2 = 1
    assert np.all(ov > 0.99) and np.all(ov < 1.42), (ov.min(), ov.max())
    assert np.allclose(out[1000:1500], 0) and np.allclose(out[1800:], 0)   # pause stays silent
    assert abs(out[300] - 1) < 1e-9 and abs(out[1650] - 1) < 1e-9
    assert out[0] < 0.2 and out[1799] < 0.2                    # 10 ms edges at the outer ends


def test_pause_gate_silences_plan_pauses():
    n = 3 * SR
    dry = np.zeros(n); dry[:SR] = 0.5; dry[2 * SR:] = 0.5      # sing, 1 s pause, sing
    y = 0.3 * np.ones(n)                                       # SVC leaves noise in the pause
    g = svc.pause_gate(y, dry)
    assert np.abs(g[int(1.2 * SR):int(1.8 * SR)]).max() < 1e-9
    assert abs(g[int(0.5 * SR)] - 0.3) < 1e-9 and abs(g[int(2.5 * SR)] - 0.3) < 1e-9
    short = 0.5 * np.ones(n); short[int(1.1 * SR):int(1.2 * SR)] = 0          # only a 0.1 s gap
    assert abs(svc.pause_gate(y, short)[int(1.15 * SR)] - 0.3) < 1e-9   # short gaps are kept


def test_server_queue_roundtrip_and_fallback():
    import threading
    sdir = os.path.join(TMP, "server")
    assert jb.run_on_server({"a": 1}, os.path.join(TMP, "w0"), server_dir=sdir) is None   # no server
    seen = []

    def fake_run(job):
        seen.append(job["x"]); return {"ok": True, "echo": job["x"]}
    th = threading.Thread(target=sw.serve, kwargs=dict(server_dir=sdir, idle_min=0.05, preload=False,
                                                       run=fake_run, poll_s=0.05), daemon=True)
    th.start()
    for _ in range(100):
        if jb.server_state(sdir) and jb.server_state(sdir).get("ready"):
            break
        import time; time.sleep(0.05)
    r1 = jb.run_on_server({"x": 1}, os.path.join(TMP, "w1"), timeout=20, server_dir=sdir)
    r2 = jb.run_on_server({"x": 2}, os.path.join(TMP, "w2"), timeout=20, server_dir=sdir)
    assert r1["ok"] and r1["echo"] == 1 and r1["server"] is True and r2["echo"] == 2
    assert seen == [1, 2]
    open(os.path.join(sdir, "stop"), "w").close()
    th.join(timeout=10)
    assert not th.is_alive() and jb.server_state(sdir) is None


def test_worker_cfg_and_length_defaults_unchanged():
    j = {"in_wav": "a.wav", "ref_wav": "b.wav", "steps": 15}
    cmd = sw.seedvc_cmd(j, "py", "o")
    assert cmd[cmd.index("--inference-cfg-rate") + 1] == "0.7"
    assert cmd[cmd.index("--length-adjust") + 1] == "1.0"
    eng = FakeSeedVC()
    res = sw.run_seedvc_lib(worker_job(chunks=[[0, 2]]), TMP, engine=eng)
    assert eng.cfg == (0.7, 1.0) and res["cfg_rate"] == 0.7 and res["length_adjust"] == 1.0


def test_worker_passes_cfg_rate():
    cmd = sw.seedvc_cmd({"in_wav": "a", "ref_wav": "b", "cfg_rate": 0.3}, "py", "o")
    assert cmd[cmd.index("--inference-cfg-rate") + 1] == "0.3"
    eng = FakeSeedVC()
    job = dict(worker_job(chunks=[[0, 2]]), cfg_rate=0.5)
    res = sw.run_seedvc_lib(job, TMP, engine=eng)
    assert eng.cfg == (0.5, 1.0) and res["cfg_rate"] == 0.5


def test_plan_chunks():
    assert sw.plan_chunks(None, 1000, 100) == [(0, 1000)]
    assert sw.plan_chunks([[0, 1], [2, 2.1]], 1000, 100) == [(0, 100)]   # 0.1 s chunk dropped


if __name__ == "__main__":
    fails = 0
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            fails += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - fails}/{len(tests)} passed")
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if fails else 0)
