"""Shared fixture for the expression tests + golden "old output" maker.

   .venv311\\Scripts\\python.exe tests\\expr_fixture.py --make-golden
   (run ONCE at the baseline commit; writes tests\\data\\expr_off_golden.json)
"""
import hashlib, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import make_song as ms
import delivery as dv

GOLDEN = os.path.join(HERE, "data", "expr_off_golden.json")
TAMIL_ONE = os.path.join(HERE, "data", "tamil_one.txt")
VOICE_TA = "ta-IN-PallaviNeural"
FPS = 200.0


def synth_line():
    """Fake line, no TTS: 2 words, 6 syllables, a repeated note, a held nedil note,
    a 0.35 s '|' gap. -> (syls, offs, cores, N). Frames are 5 ms."""
    spec = [  # (word id, note, start, dur, extra)
        (0, 62, 0.00, 0.20, {}),
        (0, 62, 0.20, 0.20, {}),                                   # repeated note
        (0, 65, 0.40, 0.90, dict(style="hold", length="nedil", vib_cents=35, vib_delay=0.35)),
        (1, 64, 1.65, 0.35, {}),                                   # after the '|' gap
        (1, 67, 2.00, 0.25, dict(glide_from=64)),
        (1, 65, 2.25, 0.50, {}),                                   # phrase end
    ]
    syls, offs, cores = [], [], []
    for k, (wid, note, st, du, ex) in enumerate(spec):
        e = dict(t=f"s{k}", note=note, start_s=st, dur_s=du, vol_db=-8.0, style="normal",
                 word=f"w{wid}", wid=wid, sidx=k if wid == 0 else k - 3, nsy=3, length="kuril")
        e.update(ex)
        o = int(round(st * FPS)); T = int(round(du * FPS))
        c0 = o + min(8, T // 5); c1 = o + T - min(4, T // 8)
        syls.append(e); offs.append(o); cores.append((c0, c1))
    N = int(np.ceil(2.75 * FPS)) + 4
    return syls, offs, cores, N


def pitch_off(sw):
    syls, offs, cores, N = synth_line()
    return sw.pitch_curve(syls, offs, cores, N, -1, np.random.default_rng(7))


def tamil_one_score():
    with open(TAMIL_ONE, encoding="utf-8-sig") as f:
        return dv.build_score(ms.parse(f.read()), 80, 1, "minor", True)[0]


def tamil_cached(sw, sc):
    words = [w for w, _ in sw.line_words(sc[0])]
    return os.path.exists(os.path.join(sw.CACHE, sw._key(" ".join(words), VOICE_TA) + ".mp3"))


def render_sha(y):
    return hashlib.sha256(np.asarray(y, np.float32).tobytes()).hexdigest()


if __name__ == "__main__" and "--make-golden" in sys.argv:
    import sing_world as sw
    sc = tamil_one_score()
    if not tamil_cached(sw, sc):
        sys.exit("tamil_one line is not in cache\\ - render tests\\data\\tamil_one.txt once first")
    g = dict(pitch=[round(float(v), 9) for v in pitch_off(sw)],
             render=render_sha(sw.render_world(sc, VOICE_TA, -1, 0.0, 1)))
    with open(GOLDEN, "w", encoding="utf-8") as f:
        json.dump(g, f)
    print("wrote", GOLDEN, "render sha", g["render"][:16], "pitch frames", len(g["pitch"]))
