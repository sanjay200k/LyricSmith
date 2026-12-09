"""--svc-pitch-match (pitch gap auto-fix) and --source-voice auto. Synthetic tones only, no models.
Runs in .venv311 and the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_pitch_match.py
"""
import os, sys, traceback
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import pitch_gap as pg

SR = 16000


def tone(midi, s=2.0, sr=SR):
    t = np.arange(int(s * sr)) / sr
    f = 440.0 * 2 ** ((midi - 69) / 12)
    return 0.5 * np.sin(2 * np.pi * f * t) + 0.2 * np.sin(4 * np.pi * f * t)


def centre(y):
    return pg.hz_midi(pg.median_f0(y, SR))


def test_tones_measure_their_centre():
    assert abs(centre(tone(67)) - 67) < 0.2 and abs(centre(tone(56)) - 56) < 0.2


def test_gap_11_from_tones_shifts_one_octave():
    song, ref = centre(tone(67)), centre(tone(56))         # the tamilC case: -11 st
    for backing in (True, False):
        m = pg.plan_match(song, ref, backing=backing)
        assert m["convert"] == -12 and m["shift_back"] == 0 and m["warn"] is None, m
        assert abs(m["centre"] - 55) < 0.3                 # 1 st from the reference: comfortable


def test_small_gap_no_shift():
    m = pg.plan_match(60, 63)
    assert m["convert"] == 0 and m["shift_back"] == 0 and m["centre"] == 60


def test_gap_7_without_backing_uses_semitones_and_keeps_ref_range():
    m = pg.plan_match(67, 60, backing=False)
    assert m["convert"] == -7                              # octave would be 5 st off
    assert m["shift_back"] == 0 and m["warn"] and "kept the reference range" in m["warn"]
    assert m["centre"] == 60


def test_gap_7_with_backing_stays_in_key_and_warns():
    m = pg.plan_match(67, 60, backing=True)
    assert m["convert"] == -12 and m["shift_back"] == 0 and "whole octaves" in m["warn"]


def test_octave_first_tolerance():
    m = pg.plan_match(67, 58.5, backing=False, tol=3)            # gap -8.5: octave 3.5 off > 3
    assert m["convert"] == -8 and m["shift_back"] == 0 and m["warn"]
    m = pg.plan_match(67, 58.5, backing=False, tol=3.6)
    assert m["convert"] == -12 and m["warn"] is None             # within 3.6: the octave itself


def test_unknown_centre_is_none():
    assert pg.plan_match(None, 56) is None and pg.plan_match(60, None) is None
    assert "unknown" in pg.describe_match(None)


def test_source_voice_low_ref_picks_male_one_octave_down():
    v, o, why = pg.pick_source(67.0, 56.2, "ta")
    assert (v, o) == ("ta-IN-ValluvarNeural", -1) and "male" in why


def test_source_voice_high_ref_picks_female_octave_0():
    v, o, _ = pg.pick_source(67.0, 66.0, "ta")
    assert (v, o) == ("ta-IN-PallaviNeural", 0)
    v, o, _ = pg.pick_source(60.0, 50.0, "en")
    assert (v, o) == ("en-US-GuyNeural", -1)
    assert pg.pick_source(None, 50, "en") is None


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
