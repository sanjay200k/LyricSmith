"""One song = one voice: voice gate, shifted WORLD fallback, chunk joins, cache key, server restart,
one TTS voice, pack duplicate check. Synthetic only; pyworld parts SKIP in the old .venv.

   .venv311\\Scripts\\python.exe tests\\test_voice_gate.py
"""
import io, json, os, sys, tempfile, threading, time, traceback
from contextlib import redirect_stdout
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "workers"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import svc_worker as sw                                              # noqa: E402
import ab_pack as ab                                                 # noqa: E402
from lyricsmith import voice_gate as vg, tamil_preset as tp          # noqa: E402
from lyricsmith.renderers import job as jb                           # noqa: E402

try:
    import pyworld  # noqa: F401
    HAVE_PW = True
except ImportError:
    HAVE_PW = False
SR = 16000
quiet = lambda *a, **k: None                                         # noqa: E731


def _tone(f0, n, sr=SR):
    t = np.arange(n) / sr
    return 0.3 * sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 8))


# ---------- gate
def test_gate_reasons():
    assert sw.gate_reasons({"spk": 0.7, "f0": 200}, 0.7, 200) == []
    assert sw.gate_reasons({"spk": 0.5, "f0": 200}, 0.7, 200)           # speaker drop > 0.15
    assert sw.gate_reasons({"spk": 0.25, "f0": 200}, None, None)         # absolute floor
    assert sw.gate_reasons({"spk": 0.7, "f0": 400}, 0.7, 200)            # an octave off
    assert sw.gate_reasons({"spk": 0.7, "f0": 230}, 0.7, 200) == []      # 2.4 st: fine


def _pieces(n=3, L=1000):
    return [(k * L, (k + 1) * L, np.full(L, 0.1 * (k + 1))) for k in range(n)]


def test_gate_bad_chunk_retries_in_ladder_order_and_is_fixed():
    src = np.zeros(3000)
    bad = {"c": 1}
    calls = []

    def measure(c):
        c = np.asarray(c)
        if not c.any():
            return None, 200.0                                       # the source
        if abs(c[0] - 0.2) < 1e-9 and bad["c"]:
            return 0.30, 200.0                                       # chunk 1: other speaker
        return 0.72, 200.0

    def reconvert(step, i, j):
        calls.append(step)
        if step == "steps":
            return np.full(j - i, 0.9)                               # second rung fixes it
        return np.full(j - i, 0.2)
    pieces, stats, fb = sw.gate_pieces(_pieces(), src, SR, 0.0, measure, reconvert, [], log=quiet)
    assert calls == ["seed", "steps"] and fb == []
    assert stats[1]["path"] == "gate retry (steps)" and np.allclose(pieces[1][2], 0.9)
    assert stats[0]["path"] == stats[2]["path"] == "svc"


def test_gate_never_returns_raw_tts_falls_back_to_world():
    src = np.full(3000, 0.55)                                        # stands for the TTS-voice source
    measure = lambda c: ((0.2 if abs(np.asarray(c)[0] - 0.2) < 1e-9 else 0.7), 200.0)   # noqa: E731
    warns = []
    pieces, stats, fb = sw.gate_pieces(_pieces(), src, SR, 0.0, measure,
                                       lambda st, i, j: np.full(j - i, 0.2), warns, log=quiet)
    assert fb == [(1000, 2000)] and stats[1]["path"] == "fallback" and len(stats[1]["tries"]) == 4
    assert not np.any(pieces[1][2])                                  # silent: the client fills WORLD
    assert not np.allclose(pieces[1][2], src[1000:2000])             # never the source / raw TTS
    assert any("WORLD fallback" in w for w in warns)


def test_fill_fallback_uses_world_and_keeps_rest():
    sr = 44100
    y = np.full(3 * sr, 0.5)
    world = np.full(3 * sr, -0.25)
    out = vg.fill_fallback(y, world, [(1.0, 2.0)], sr)
    assert np.allclose(out[:sr], 0.5) and np.allclose(out[2 * sr + 10:], 0.5)
    mid = out[int(1.2 * sr):int(1.8 * sr)]
    assert np.allclose(mid, -0.5)                                    # world, level-matched to the song (x2)
    assert np.abs(np.diff(out)).max() < 0.1                          # no click at the joins


def test_short_joins_one_take_at_a_time_and_level_matched():
    sr = 1000
    a = (0, 600, np.full(600, 1.0))
    b = (400, 1000, np.full(600, 0.6))                               # same voice, 4.4 dB quieter take
    out = sw.assemble([a, b], 1000, sr, joins="short")
    x0, n, g = sw.join_points([a, b], sr)[1]
    assert abs(g - 1 / 0.6) < 1e-6 and 400 <= x0 and x0 + n <= 600 and n == 40
    assert np.allclose(out[x0 + n:985], 1.0)                         # later take, level-matched
    assert np.allclose(out[10:x0], 1.0)
    q = (400, 1000, np.full(600, 0.1))                               # 20 dB: clamped at +6 dB
    assert abs(sw.join_points([a, q], sr)[1][2] - 10 ** (6 / 20)) < 1e-6
    old = sw.assemble([a, b], 1000, sr)                              # default = the old long crossfade
    assert abs(old[500] - out[500]) > 0.1


# ---------- shift / raw path
def test_shift_dry_zero_is_identity_and_minus12_halves_f0():
    y = _tone(200, 44100, 44100)
    assert vg.shift_dry(y, 0) is y
    if not HAVE_PW:
        print("  SKIP (no pyworld)"); return
    import pyworld as pw
    z = vg.shift_dry(y, -12, 44100)
    f0, _ = pw.dio(np.ascontiguousarray(z), 44100, frame_period=10)
    assert abs(np.median(f0[f0 > 0]) - 100) < 8


def test_raw_repitch_gets_the_pitch_match_shift():
    src = open(os.path.join(ROOT, "lyricsmith", "renderers", "svc.py"), encoding="utf-8").read()
    assert "ss.repitch(y, raw[0] + raw[2]" in src                    # melody + pitch-match semitones
    if not HAVE_PW:
        print("  SKIP functional part (no pyworld)"); return
    from lyricsmith import svc_source as ss
    y = _tone(220, 44100, 44100)
    nf = int(1000 / 5) + 1
    midi = np.full(nf, 69.0)
    out = ss.repitch(y, midi + (-12), np.ones(nf, bool), 44100)
    import pyworld as pw
    f0, _ = pw.dio(np.ascontiguousarray(out), 44100, frame_period=10)
    assert abs(np.median(f0[f0 > 0]) - 220) < 12                     # A3, not A4


# ---------- one TTS voice
def test_one_tts_voice_for_mixed_song():
    lines = ["காலை வெயில் love you", "my heart பாடுது", "just English here"]
    assert tp.detect(lines) == "ta"
    v, note = tp.tamil_voice("en-US-GuyNeural", "ta")
    assert v == "ta-IN-PallaviNeural" and note                       # one voice, chosen once for all lines


def test_edge_retry_before_sapi():
    if not HAVE_PW:
        print("  SKIP (no pyworld)"); return
    from lyricsmith import vocal_renderer as vr
    calls = {"n": 0}
    old_edge, old_cache, old_sleep = vr._edge, vr.CACHE, vr.time.sleep

    async def flaky(text, voice, mp3, rate=0):
        calls["n"] += 1
        if calls["n"] < 2:
            raise OSError("network")
        import soundfile as sf
        sf.write(mp3.replace(".mp3", ".wav"), np.zeros(4410), 44100)
        os.replace(mp3.replace(".mp3", ".wav"), mp3)
        return [["hi", 0.0, 0.1]]
    with tempfile.TemporaryDirectory() as d:
        vr._edge, vr.CACHE, vr.time.sleep = flaky, d, (lambda s: None)
        n0 = len(vr.TTS_FALLBACK)
        try:
            try:
                vr.tts_line("hi there", "en-US-GuyNeural")
            except Exception:                                    # noqa: BLE001  (wav-as-mp3 read may fail)
                pass
        finally:
            vr._edge, vr.CACHE, vr.time.sleep = old_edge, old_cache, old_sleep
    assert calls["n"] == 2 and len(vr.TTS_FALLBACK) == n0            # retried, no SAPI voice switch


# ---------- cache key / settings
def test_cache_key_has_code_and_client_settings():
    src = np.zeros(100, np.float32)
    j = {"cfg_rate": 0.9, "code_hash": "aaa", "client": {"focus": True}}
    k = sw.cache_key(src, SR, "r", j, 25, 1, True, False)
    assert k == sw.cache_key(src, SR, "r", dict(j), 25, 1, True, False)
    assert k != sw.cache_key(src, SR, "r", dict(j, code_hash="bbb"), 25, 1, True, False)
    for flag in ({"focus": False}, {"focus": True, "svc_source": "raw"}, {"focus": True, "expr": "x"}):
        assert k != sw.cache_key(src, SR, "r", dict(j, client=flag), 25, 1, True, False)
    for flag in ({"focus": True, "onset_search": "v2"}, {"focus": True, "svc_level_match": True},
                 {"focus": True, "svc_raw_register": True}, {"focus": True, "geminate_fix": True}):
        assert k != sw.cache_key(src, SR, "r", dict(j, client=flag), 25, 1, True, False)
    for kw in ({"steps": 20}, {"seed": 2}, {"fp16": True}):            # every worker setting too
        args = dict(steps=25, seed=1, fp16=False)
        args.update(kw)
        assert k != sw.cache_key(src, SR, "r", j, args["steps"], args["seed"], True, args["fp16"])
    assert k != sw.cache_key(src, SR, "r2", j, 25, 1, True, False)        # other reference voice
    assert k != sw.cache_key(src, SR, "r", dict(j, setting={"name": "s30_c0.9_k1"}), 25, 1, True, False)
    assert sw.CACHE_VERSION == 3


def test_client_settings_stable_and_sensitive():
    class E:                                                          # like expression.Expr
        def __init__(self):
            self.cfg, self.gamaka, self.rng = {"scoop": {"cents": 30}}, False, object()
    a = vg.client_settings("v", {"octave": 0, "expr": E()}, focus=True)
    b = vg.client_settings("v", {"octave": 0, "expr": E()}, focus=True)
    assert a == b and vg.settings_hash(a) == vg.settings_hash(b)     # no object address in the key
    assert a != vg.client_settings("v", {"octave": 0, "expr": E()}, focus=False)
    assert a != vg.client_settings("v", {"octave": -1, "expr": E()}, focus=True)


def test_code_hash_changes_with_file():
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "inference.py"), "w").write("a = 1\n")
        h1 = sw.code_hash(d)
        open(os.path.join(d, "inference.py"), "w").write("a = 2\n")
        assert h1 != sw.code_hash(d) and len(h1) == 16


# ---------- server restart
def test_server_restart_on_code_change():
    with tempfile.TemporaryDirectory() as d:
        alive = os.path.join(d, "alive.json")
        json.dump({"pid": 1, "ready": True, "code": "old", "beat": time.time()}, open(alive, "w"))
        stop = os.path.join(d, "stop")

        def fake_server():                                            # exits when the stop file appears
            t0 = time.time()
            while time.time() - t0 < 10:
                if os.path.exists(stop):
                    os.remove(alive); return
                json.dump({"pid": 1, "ready": True, "code": "old", "beat": time.time()}, open(alive, "w"))
                time.sleep(0.1)
        th = threading.Thread(target=fake_server); th.start()
        started = []
        buf = io.StringIO()
        with redirect_stdout(buf):
            st = jb.ensure_fresh_server("py", server_dir=d, expected="new", wait_s=10,
                                        start=lambda py, w, sd: started.append(sd) or {"code": "new"})
        th.join()
        assert "server restarted: code changed" in buf.getvalue()
        assert started == [d] and st == {"code": "new"} and not os.path.exists(stop)
        json.dump({"pid": 2, "ready": True, "code": "new", "beat": time.time()}, open(alive, "w"))
        assert jb.ensure_fresh_server("py", server_dir=d, expected="new",
                                      start=lambda *a: started.append("x"))["pid"] == 2
        assert started == [d]                                         # same code: no restart


# ---------- pack duplicate check
def test_pack_duplicate_columns_and_reason():
    x = np.random.default_rng(1).standard_normal(1000)
    clips = {"B": x, "G": x.copy(), "H": x * 1.001, "I": -x, "A": None}
    d = {(a, b) for a, b, _ in ab.duplicate_columns(clips)}
    assert d == {("B", "G"), ("B", "H"), ("G", "H")}
    why = ab.duplicate_reason({"cache": {"hits": 4}, "source": {"sha": "s"}, "onset_blend": 0.4},
                              {"cache": {"hits": 4}, "source": {"sha": "s"}, "onset_blend": 0.4})
    assert "cached" in why and "same Seed-VC input" in why and "same post-processing" in why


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
