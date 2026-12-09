"""tools/prepare_voice.py tests. Synthetic audio only (no real voice).
Runs in .venv311 (pyworld pitch) and the old .venv (numpy pitch fallback).

   .venv311\\Scripts\\python.exe tests\\test_prepare_voice.py
"""
import json, os, shutil, subprocess, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import prepare_voice as pv
from lyricsmith.renderers import job as jb

TMP = tempfile.mkdtemp(prefix="ls_prep_")
FIELDS = ["source_file", "licence", "source", "music_detected", "music_score", "chosen",
          "pitch_range_all", "pitch_range_ref", "voiced_ratio", "loudness", "confidence", "candidates"]


def sung_note(hz, dur, sr, rng):
    """harmonic tone with vibrato + attack/release, like a sung vowel."""
    t = np.arange(int(dur * sr)) / sr
    vib = 1 + 0.01 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t / 0.3, 0, 1)
    ph = 2 * np.pi * np.cumsum(hz * vib) / sr
    y = sum((0.6 ** k) * np.sin((k + 1) * ph) for k in range(8))
    env = np.minimum(1, np.minimum(t / 0.03, (dur - t) / 0.05).clip(0))
    return 0.25 * y * env


def fake_voice(seconds=45, sr=48000, seed=1, stereo=True):
    """phrases of sung notes (150-400 Hz, random lengths), 0.5-1.5 s rests, 2 s silence at both ends,
    noise floor -65 dBFS."""
    rng = np.random.default_rng(seed)
    out = [np.zeros(2 * sr)]
    t = 2.0
    while t < seconds - 4:
        for _ in range(rng.integers(3, 7)):
            d = float(rng.uniform(0.3, 1.2))
            out.append(sung_note(float(rng.uniform(150, 400)), d, sr, rng)); t += d
        r = float(rng.uniform(0.5, 1.5))
        out.append(np.zeros(int(r * sr))); t += r
    out.append(np.zeros(2 * sr))
    y = np.concatenate(out)
    y = y + 10 ** (-65 / 20) * rng.standard_normal(len(y))
    return np.stack([y, 0.9 * y], axis=1) if stereo else y


def fake_mix(seconds=40, sr=44100, seed=2):
    """voice + bass + kick every 0.5 s + hats: should be 'music detected'."""
    v = fake_voice(seconds, sr, seed, stereo=False)
    n, rng = len(v), np.random.default_rng(seed)
    t = np.arange(n) / sr
    bass = 0.15 * np.sin(2 * np.pi * 55 * t)
    kick, hat = np.zeros(n), np.zeros(n)
    kk = np.arange(int(0.12 * sr)) / sr
    k1 = 0.6 * np.sin(2 * np.pi * (50 + 80 * np.exp(-kk * 30)) * kk) * np.exp(-kk * 20)
    h1 = 0.08 * rng.standard_normal(int(0.03 * sr)) * np.exp(-np.arange(int(0.03 * sr)) / (0.008 * sr))
    from scipy.signal import butter, lfilter
    b, a = butter(2, 9000 / (sr / 2), "high")
    for s in np.arange(0, seconds - 0.2, 0.5):
        i = int(s * sr)
        kick[i:i + len(k1)] += k1[:n - i]
        j = int((s + 0.25) * sr)
        hat[j:j + len(h1)] += lfilter(b, a, h1)[:n - j]
    return v + bass + kick + hat


def write(path, y, sr):
    import soundfile as sf
    sf.write(path, y, sr, subtype="PCM_16")


def run(name, y, sr, **kw):
    src = os.path.join(TMP, name + ".wav")
    write(src, y, sr)
    out = os.path.join(TMP, "voices")
    kw.setdefault("spk_pick", None)                     # no CAMPPlus subprocess in unit tests
    return pv.prepare(src, name, out, quiet=True, **kw), out


def read(p):
    import soundfile as sf
    return sf.info(p)


def test_fake_voice_segment_and_format():
    j, out = run("fake", fake_voice(), 48000)
    assert j["music_detected"] is False, j["music_indicators"]
    d = j["chosen"]["end_s"] - j["chosen"]["start_s"]
    assert 10 <= d <= 30, d
    inf = read(os.path.join(out, "fake_ref.wav"))
    assert inf.samplerate == 44100 and inf.channels == 1
    assert abs(inf.duration - d) < 0.05
    assert j["source"]["sample_rate"] == 48000 and j["source"]["channels"] == 2


def test_info_json_fields():
    j, out = run("fake2", fake_voice(seed=3), 48000)
    with open(os.path.join(out, "fake2_info.json"), encoding="utf-8") as f:
        k = json.load(f)
    for key in FIELDS:
        assert key in k, key
    assert k["licence"] == "unknown - test only"
    r = k["pitch_range_all"]
    assert 130 < r["low_hz"] < r["high_hz"] < 450, r
    assert r["low_note"] and r["high_note"]


def test_candidates_written_and_loudness():
    j, out = run("fake3", fake_voice(seconds=70, seed=4), 48000)
    files = sorted(os.listdir(os.path.join(out, "fake3_candidates")))
    assert files == ["1.wav", "2.wav", "3.wav"], files
    for c in j["candidates"]:
        assert 10 <= c["end_s"] - c["start_s"] <= 30
        assert abs(c["lufs"] - (-20)) < 1.0 or c["peak_limited"], c
    assert j["loudness"]["ref_true_peak_dbtp"] <= -0.9


def test_silence_trimmed():
    j, _ = run("fake4", fake_voice(seed=5), 48000)
    assert 1.5 < j["trimmed"]["start_s"] < 2.1, j["trimmed"]


def test_music_detected_on_fake_mix():
    j, _ = run("mix", fake_mix(), 44100)
    assert j["music_detected"] is True, (j["music_score"], j["music_indicators"])
    assert j["confidence"] == "low"


def test_clipping_reported_and_avoided():
    y = fake_voice(seconds=60, sr=44100, seed=6, stereo=False)
    y[int(5 * 44100):int(8 * 44100)] *= 8                        # clip 3 s near the start
    j, _ = run("clip", np.clip(y, -1, 1), 44100)
    assert any("clipping" in w for w in j["warnings"])
    assert not (j["chosen"]["start_s"] < 8 and j["chosen"]["end_s"] > 5), j["chosen"]


def test_short_file_low_confidence():
    j, _ = run("short", fake_voice(seconds=9, seed=7), 48000)
    assert j["confidence"] == "low"
    assert any("short" in w for w in j["warnings"])


def test_mp3_via_ffmpeg():
    ff = shutil.which("ffmpeg")
    if not ff:
        print("  (skip: no ffmpeg)"); return
    src = os.path.join(TMP, "m.wav"); write(src, fake_voice(seed=8), 48000)
    mp3 = os.path.join(TMP, "m.mp3")
    subprocess.run([ff, "-v", "error", "-y", "-i", src, mp3], check=True)
    y, info = pv.load_audio(mp3)
    assert len(y) > 30 * 44100 and info["orig_sr"] == 48000


def test_hz_note():
    assert pv.hz_note(440) == "A4" and pv.hz_note(261.63) == "C4" and pv.hz_note(0) is None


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
