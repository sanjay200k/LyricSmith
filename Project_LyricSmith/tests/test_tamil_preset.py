"""Tamil preset (lyricsmith/tamil_preset.py): detection, typed flags win, English unchanged.
Runs in .venv311 and the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_tamil_preset.py
"""
import os, sys, traceback
from argparse import Namespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import tamil_preset as tp

KEYS = list(tp.PRESET)


def ns(**kw):
    d = {k: None for k in KEYS}
    d.update(kw)
    return Namespace(**d)


def test_detect():
    assert tp.detect(["மழை துளி விழும் நேரம்"]) == "ta"
    assert tp.detect("nee enna solla vaa en kadhal") == "tanglish"
    assert tp.detect("you are my sunshine my only sunshine") is None
    assert tp.detect("I love you, en anbe, more than the moon and stars and sky tonight forever") is None  # 2/15 < 15 %
    with open(os.path.join(ROOT, "tests", "data", "ta_40.txt"), encoding="utf-8-sig") as f:
        assert tp.detect(f.read()) == "ta"
    with open(os.path.join(ROOT, "tests", "data", "en_50.txt"), encoding="utf-8-sig") as f:
        assert tp.detect(f.read()) is None


def test_tamil_gets_preset():
    a = ns()
    rows, used = tp.resolve(a, "ta")
    assert used and (a.octave, a.expression, a.bpm, a.stretch_cap) == (0, "light", 80, 2.0)
    assert (a.svc_pitch_match, a.onset_blend, a.clarity_mix) == ("on", 0.4, 0.15)
    assert a.geminate_fix == "on" and a.focus == "on"
    assert tp.describe(rows, "ta").startswith("Tamil preset (Tamil): octave 0, expression light, bpm 80, stretch cap 2x")


def test_typed_flags_win():
    a = ns(octave=-1, onset_blend=0.0, expression="on")
    rows, used = tp.resolve(a, "ta")
    assert used and a.octave == -1 and a.onset_blend == 0.0 and a.expression == "on" and a.clarity_mix == 0.15
    assert "(you set: --octave -1, --expression on, --onset-blend 0.0)" in tp.describe(rows, "ta")


def test_english_keeps_old_defaults():
    a = ns()
    rows, used = tp.resolve(a, None)
    assert not used and (a.octave, a.expression, a.bpm, a.stretch_cap) == (-1, "on", None, None)
    assert (a.onset_blend, a.clarity_mix, a.svc_pitch_match) == (0.0, 0.0, "on")
    assert a.geminate_fix == "off" and a.focus == "off"


def test_tamil_voice_autopick():
    assert tp.tamil_voice(None, "ta") == ("ta-IN-PallaviNeural", None)
    v, note = tp.tamil_voice("en-US-GuyNeural", "ta")
    assert v == "ta-IN-PallaviNeural" and "cannot read Tamil" in note
    assert tp.tamil_voice("ta-IN-ValluvarNeural", "ta") == ("ta-IN-ValluvarNeural", None)
    assert tp.tamil_voice("en-US-GuyNeural", "tanglish") == ("en-US-GuyNeural", None)
    assert tp.tamil_voice(None, None) == (None, None)


def test_modes():
    a = ns()
    assert not tp.resolve(a, "ta", mode="off")[1] and a.octave == -1 and a.expression == "on"
    a = ns()
    assert tp.resolve(a, None, mode="on")[1] and a.octave == 0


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
