"""Renderer interface tests (--renderer world|svc|svs). No model needed: WORLD and the SVC
worker are replaced by fakes, so this runs in .venv311 and in the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_renderers.py
"""
import json, os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
from lyricsmith import audio_mixer as am
from lyricsmith.renderers import get_renderer, NAMES
from lyricsmith.renderers import job as jb
from lyricsmith.renderers.world import WorldRenderer
import svc_worker as sw

SR = am.SR
TMP = tempfile.mkdtemp(prefix="ls_rend_")


def fake_world(n=SR):
    """World renderer that returns a 1 s 220 Hz tone (peak 0.9) and records its arguments."""
    calls = []

    def fn(score, voice, octave, formant, seed, expr, onset_fix=False):
        calls.append((voice, octave, formant, seed, expr, onset_fix))
        return 0.9 * np.sin(2 * np.pi * 220 * np.arange(n) / SR)
    return WorldRenderer(render_fn=fn), calls


def ref_wav():
    p = os.path.join(TMP, "ref.wav")
    jb.write_wav_mono(p, 0.5 * np.sin(2 * np.pi * 150 * np.arange(SR) / SR), SR)
    return p


SCORE = [{"id": 1, "syllables": [{"t": "la", "note": 62, "start_s": 0.0, "dur_s": 0.5}]}]


def test_names_and_unknown():
    assert NAMES == ("world", "svc", "svs")
    for n in NAMES:
        assert get_renderer(n).name == n
    try:
        get_renderer("nope"); assert False
    except ValueError:
        pass


def test_world_passes_arguments_unchanged():
    w, calls = fake_world()
    y = w.render_array(SCORE, "ta-IN-PallaviNeural", octave=0, formant=0.1, seed=7, expr=None,
                       onset_fix=True, tag="_x")
    assert calls == [("ta-IN-PallaviNeural", 0, 0.1, 7, None, True)]
    assert len(y) == SR


def test_wav_roundtrip_24bit():
    y = 0.8 * np.sin(np.linspace(0, 50, 4410))
    p = os.path.join(TMP, "rt.wav")
    jb.write_wav_mono(p, y, 22050)
    z, sr = jb.read_wav_mono(p)
    assert sr == 22050 and len(z) == len(y) and np.abs(z - y).max() < 1e-6


def test_resample_and_fit_length():
    y = np.ones(22050)
    z = jb.resample(y, 22050, 44100)
    assert abs(len(z) - 44100) <= 1
    assert len(jb.fit_length(z, 50000)) == 50000 and len(jb.fit_length(z, 100)) == 100


def test_svc_without_setup_falls_back_to_world():
    w, _ = fake_world()
    am.WARN.clear()
    r = get_renderer("svc", ref_wav=os.path.join(TMP, "missing.wav"), world=w,
                     runner=lambda *a: {"ok": True}, workdir=TMP)
    y = r.render_array(SCORE, "v", tag="_fb")
    assert np.allclose(y, w.render_array(SCORE, "v"))
    assert any("reference voice not found" in m for m in am.WARN)


def test_svc_job_contract_and_result():
    w, _ = fake_world()
    seen = {}

    def runner(worker, job, workdir):
        seen.update(job, worker=worker, workdir=workdir)
        x, sr = jb.read_wav_mono(job["in_wav"])            # the dry WORLD vocal was written
        assert sr == SR and len(x) == SR
        jb.write_wav_mono(job["out_wav"], 0.3 * x[::2], 22050)   # model output: other sr, quieter
        return {"ok": True, "seconds": 0.1, "model": "fake"}

    r = get_renderer("svc", ref_wav=ref_wav(), world=w, runner=runner, workdir=TMP)
    assert r.available() == (True, "")
    y = r.render_array(SCORE, "v", tag="_job")
    assert seen["worker"] == "svc_worker.py" and seen["engine"] == "seed-vc"
    assert seen["f0_condition"] is True and seen["auto_f0_adjust"] is False and seen["semitone"] == 0
    assert seen["steps"] == 25 and seen["cfg_rate"] == 0.9 and seen["chunk_lines"] == 2   # balanced default
    assert os.path.isabs(seen["out_wav"]) and seen["ref_wav"].endswith("ref.wav")
    assert len(y) == SR and abs(np.abs(y).max() - 0.9) < 1e-6      # resampled, same length, peak 0.9
    assert r.last["model"] == "fake"


def test_svc_worker_failure_falls_back():
    w, _ = fake_world()
    am.WARN.clear()
    r = get_renderer("svc", ref_wav=ref_wav(), world=w, workdir=TMP,
                     runner=lambda *a: {"ok": False, "error": "CUDA out of memory"})
    y = r.render_array(SCORE, "v", tag="_fail")
    assert np.allclose(y, w.render_array(SCORE, "v"))
    assert any("CUDA out of memory" in m for m in am.WARN)


def test_svc_bad_engine():
    try:
        get_renderer("svc", engine="rvc"); assert False
    except ValueError:
        pass


def test_svs_placeholder_falls_back():
    w, _ = fake_world()
    am.WARN.clear()
    r = get_renderer("svs", world=w)
    assert r.available()[0] is False
    assert len(r.render_array(SCORE, "v")) == SR and any("svs" in m for m in am.WARN)


def test_run_worker_without_python():
    res = jb.run_worker("svc_worker.py", {"python": None}, TMP) if jb.svs_python() is None else {"ok": False}
    assert res["ok"] is False


def test_worker_seedvc_command():
    job = {"in_wav": "a.wav", "ref_wav": "me.wav", "steps": 40, "f0_condition": True,
           "auto_f0_adjust": False, "semitone": 0}
    cmd = sw.seedvc_cmd(job, "py", "outdir")
    s = " ".join(cmd)
    assert cmd[:2] == ["py", "inference.py"]
    for part in ("--source a.wav", "--target me.wav", "--output outdir", "--diffusion-steps 40",
                 "--f0-condition True", "--auto-f0-adjust False", "--semi-tone-shift 0", "--length-adjust 1.0"):
        assert part in s, part


def test_worker_reports_missing_inputs():
    res = sw.run_job({"engine": "seed-vc", "in_wav": "nope.wav", "ref_wav": "nope.wav"})
    assert res["ok"] is False and "in_wav missing" in res["error"]
    assert sw.run_job({"engine": "x"})["ok"] is False
    p = ref_wav()
    res = sw.run_job({"engine": "seed-vc", "in_wav": p, "ref_wav": p, "engine_dir": TMP})
    assert res["ok"] is False and "Seed-VC not found" in res["error"]


def test_svc_presets_job_keys():
    from lyricsmith.svc_settings import SVC_PRESETS
    want = {"fast": (15, 0.9, 2), "balanced": (25, 0.9, 2), "best": (30, 0.9, 1)}
    assert {q: (p["steps"], p["cfg_rate"], p["chunk_lines"]) for q, p in SVC_PRESETS.items()} == want
    for q, (s, c, k) in want.items():
        r = get_renderer("svc", ref_wav=ref_wav(), world=fake_world()[0], runner=lambda *a: {}, quality=q)
        j = r.job("in.wav", "out.wav")
        assert (j["steps"], j["cfg_rate"], j["chunk_lines"], j["length_adjust"]) == (s, c, k, 1.0)
        assert j["setting"]["quality"] == q and j["setting"]["name"] == f"s{s}_c{c}_k{k}"


def test_svc_flags_override_preset():
    r = get_renderer("svc", ref_wav=ref_wav(), world=fake_world()[0], runner=lambda *a: {},
                     quality="best", steps=15, cfg_rate=0.7, chunk_lines=1)       # the old default values
    j = r.job("in.wav", "out.wav")
    assert (j["steps"], j["cfg_rate"], j["chunk_lines"]) == (15, 0.7, 1) and j["setting"]["name"] == "s15_c0.7_k1"
    r = get_renderer("svc", ref_wav=ref_wav(), world=fake_world()[0], runner=lambda *a: {}, steps=20)
    j = r.job("in.wav", "out.wav")
    assert (j["steps"], j["cfg_rate"], j["chunk_lines"]) == (20, 0.9, 2)          # only steps changed
    try:
        get_renderer("svc", ref_wav=ref_wav(), world=fake_world()[0], quality="ultra")
        assert False, "unknown preset must raise"
    except ValueError:
        pass


def test_svc_job_groups_lines_keeps_score_chunks():
    r = get_renderer("svc", ref_wav=ref_wav(), world=fake_world()[0], runner=lambda *a: {})   # k = 2
    lines = [[0.0, 1.0], [1.2, 2.0], [2.5, 3.0]]
    j = r.job("in.wav", "out.wav", lines, ["one", "two", "three"])
    assert j["chunks"] == [[0.0, 2.0], [2.5, 3.0]]
    assert j["score_chunks"] == lines and j["lines"] == ["one", "two", "three"]


def test_main_svc_flags_parse():
    import re
    src = open(os.path.join(ROOT, "lyricsmith", "main.py"), encoding="utf-8").read()
    for flag in ("--svc-quality", "--svc-steps", "--svc-cfg", "--svc-chunk-lines"):
        assert re.search(r'add_argument\("' + flag + '"', src), flag
    assert 'choices=["fast", "balanced", "best"]' in src


def test_worker_main_writes_result_json():
    p = ref_wav()
    jp, rp = os.path.join(TMP, "job.json"), os.path.join(TMP, "res.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump({"engine": "soulx", "in_wav": p, "ref_wav": p, "result_json": rp}, f)
    assert sw.main(["svc_worker.py", jp]) == 1
    with open(rp, encoding="utf-8") as f:
        assert json.load(f)["ok"] is False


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
