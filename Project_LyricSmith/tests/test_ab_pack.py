"""tools/ab_pack.py (listening pack) + SvcRenderer saving svc_final.wav / render.json.
Synthetic only: no TTS, no GPU, no Seed-VC. Runs in .venv311 and the old .venv (3.14).

   .venv311\\Scripts\\python.exe tests\\test_ab_pack.py
"""
import csv, json, os, shutil, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ab_pack as ab
from lyricsmith.renderers import svc
from lyricsmith.renderers import job as jb
from lyricsmith.renderers.world import WorldRenderer

SR = 44100
TMP = tempfile.mkdtemp(prefix="ls_ab_")


def score(lines=3, gap=1.0):
    out, t = [], 0.3
    for k in range(lines):
        syl = []
        for _ in range(3):
            syl.append({"t": "la", "note": 62, "start_s": t, "dur_s": 0.4}); t += 0.4
        out.append({"id": k + 1, "text": f"line [slow] number~ {k + 1}", "syllables": syl}); t += gap
    return out


def tone(seconds, amp, f=220.0, sr=SR):
    return amp * np.sin(2 * np.pi * f * np.arange(int(seconds * sr)) / sr)


def make_pack(name, missing=()):
    sc = score()
    total = 7.0
    audio = {"2_world": (tone(total, 0.5), SR), "3_svc_raw": (tone(total, 0.05, 300, 22050), 22050),
             "4_svc_final": (tone(total, 0.2, 330), SR)}
    for m in missing:
        audio[m] = None
    tts = lambda ln: (tone(1.2, 0.8, 180), SR)                  # noqa: E731
    d = os.path.join(TMP, name)
    return sc, d, ab.build_pack(sc, audio, tts, d, meta={"voice": "fake"})


def test_four_files_per_line_in_order_and_loudness_matched():
    sc, d, rows = make_pack("p1")
    assert [(r["line"], r["stage"]) for r in rows] == [(k, s) for k in (1, 2, 3) for s, _ in ab.STAGES]
    for r in rows:
        assert r["file"] == f"{r['line']:02d}_{r['stage']}.wav" and os.path.isfile(os.path.join(d, r["file"]))
        y, sr = jb.read_wav_mono(os.path.join(d, r["file"]))
        assert sr == SR
        assert abs(ab.loudness(y, sr) - ab.TARGET_LUFS) < 0.5, (r, ab.loudness(y, sr))
        assert np.abs(y).max() <= 10 ** (ab.PEAK_DB / 20) + 1e-3


def test_csv_and_html():
    sc, d, rows = make_pack("p2")
    with open(os.path.join(d, "ab.csv"), encoding="utf-8-sig") as f:
        got = list(csv.reader(f))
    assert got[0] == ["line", "text", "stage", "clear", "voice", "notes"]
    assert len(got) == 1 + 4 * 3 and got[1][1] == "line number 1"    # markup stripped
    page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
    assert page.startswith("<!DOCTYPE html>")
    for r in rows:
        assert r["file"] in page
    for k in (1, 2, 3):
        assert f"line number {k}" in page
    pj = json.load(open(os.path.join(d, "pack.json"), encoding="utf-8"))
    assert pj["meta"]["voice"] == "fake" and pj["missing_stages"] == []


def test_missing_stage_still_writes_others():
    sc, d, rows = make_pack("p3", missing=("3_svc_raw", "4_svc_final"))
    miss = [r for r in rows if r["file"] is None]
    assert {r["stage"] for r in miss} == {"3_svc_raw", "4_svc_final"} and len(miss) == 6
    assert "missing" in open(os.path.join(d, "index.html"), encoding="utf-8").read()
    assert json.load(open(os.path.join(d, "pack.json"), encoding="utf-8"))["missing_stages"] == \
        ["3_svc_raw", "4_svc_final"]


def test_slices_follow_the_line_times():
    sc = score(lines=2, gap=2.0)
    y = np.zeros(int(8 * SR))
    a, b = svc.line_chunks(sc, 8.0)[1]
    i, j = int(a * SR), int(b * SR)
    y[i:j] = 0.5 * np.sin(np.arange(j - i) * 0.03)              # sound only in line 2's window
    d = os.path.join(TMP, "p4")
    rows = ab.build_pack(sc, {"2_world": (y, SR), "3_svc_raw": None, "4_svc_final": None}, None, d)
    got = {(r["line"], r["stage"]): r["file"] for r in rows}
    assert got[(1, "2_world")] is None                           # silent slice -> no file
    assert got[(2, "2_world")] == "02_2_world.wav"


def test_trim_lyrics_keeps_labels():
    src = os.path.join(TMP, "l.txt")
    with open(src, "w", encoding="utf-8-sig") as f:
        f.write("[pallavi]\none\ntwo\n\n[charanam]\nthree\nfour\n")
    dst = os.path.join(TMP, "l3.txt")
    assert ab.trim_lyrics(src, 3, dst) == 3
    assert open(dst, encoding="utf-8").read().split() == ["[pallavi]", "one", "two", "[charanam]", "three"]


def test_extra_flags_pass_through_unchanged():
    import argparse
    seen = {}
    real = ab.subprocess.run
    ab.subprocess.run = lambda cmd, cwd=None: seen.setdefault("cmd", cmd) and argparse.Namespace(returncode=1)
    try:
        ab.main(["--lyrics", "x.txt", "--voice-name", "test2", "--tag", "t_x", "--voice", "ta-IN-PallaviNeural"])
    finally:
        ab.subprocess.run = real
        shutil.rmtree(os.path.join(ROOT, "out", "ab", "t_x"), ignore_errors=True)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--voice-name") + 1] == "test2"
    assert cmd[cmd.index("--voice") + 1] == "ta-IN-PallaviNeural" and cmd[-2:] == ["--voice", "ta-IN-PallaviNeural"]


def test_svc_renderer_writes_final_and_render_json():
    ref = os.path.join(TMP, "ref.wav")
    jb.write_wav_mono(ref, tone(1.0, 0.3), SR)

    def fake_world(score_, voice, octave, formant, seed, expr, onset_fix=False, **kw):
        return tone(7.0, 0.5)

    def runner(worker, job, workdir):
        jb.write_wav_mono(job["out_wav"], tone(7.0, 0.3, 300), SR)
        return {"ok": True, "seconds": 1.0}
    r = svc.SvcRenderer(ref_wav=ref, world=WorldRenderer(render_fn=fake_world), runner=runner,
                        workdir=os.path.join(TMP, "work"))
    y = r.render_array(score(), "ta-IN-PallaviNeural", octave=0, formant=0, seed=1, expr=None, tag="_ab",
                       stretch_cap=2.0)
    wd = os.path.join(TMP, "work", "ab")
    fin, _ = jb.read_wav_mono(os.path.join(wd, "svc_final.wav"))
    assert len(fin) == len(y) and np.allclose(fin, y, atol=1e-5)
    info = json.load(open(os.path.join(wd, "render.json"), encoding="utf-8"))
    assert info["voice"] == "ta-IN-PallaviNeural" and info["octave"] == 0 and info["stretch_cap"] == 2.0
    assert info["setting"]["steps"] == r.steps


def test_ablation_columns_line_fns_and_natural_rating():
    stages = [("A_tts", "A"), ("B_x", "B"), ("C_bad", "C"), ("G_svc", "G")]

    def bad(ln):
        raise RuntimeError("boom")
    fns = {"A_tts": lambda ln: (tone(1.0, 0.8, 180), SR), "B_x": lambda ln: (tone(1.5, 0.1, 250, 22050), 22050),
           "C_bad": bad}
    d = os.path.join(TMP, "abl")
    rows = ab.build_pack(score(), {"G_svc": (tone(7.0, 0.2, 330), SR)}, None, d, meta={"mode": "ablation"},
                         stages=stages, line_fns=fns, rate=ab.ABL_RATE)
    assert [(r["line"], r["stage"]) for r in rows] == [(k, s) for k in (1, 2, 3) for s, _ in stages]
    got = {(r["line"], r["stage"]): r for r in rows}
    for k in (1, 2, 3):
        assert got[(k, "C_bad")]["file"] is None                  # a failing variant -> missing, rest OK
        for st in ("A_tts", "B_x", "G_svc"):
            r = got[(k, st)]
            y, sr = jb.read_wav_mono(os.path.join(d, r["file"]))
            assert sr == SR and abs(ab.loudness(y, sr) - ab.TARGET_LUFS) < 0.5
    with open(os.path.join(d, "ab.csv"), encoding="utf-8-sig") as f:
        assert next(csv.reader(f)) == ["line", "text", "stage", "natural", "clear", "notes"]
    page = open(os.path.join(d, "index.html"), encoding="utf-8").read()
    assert '|natural"' in page and '|voice"' not in page and "B_x" in page
    pj = json.load(open(os.path.join(d, "pack.json"), encoding="utf-8"))
    assert pj["rate"] == ["natural", "clear"] and [s for s, _ in pj["stages"]] == [s for s, _ in stages]
    assert "C_bad@1" in pj["missing_stages"]


def test_ablation_needs_from():
    try:
        ab.main(["--ablation", "--tag", "t_y"])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("no error without --from")
    finally:
        shutil.rmtree(os.path.join(ROOT, "out", "ab", "t_y"), ignore_errors=True)



def test_focus_blind_order_and_three_ratings():
    order = ab.blind_order(4, ["A", "B", "G", "H"], 13)
    assert all(sorted(v) == ["A", "B", "G", "H"] for v in order.values())
    assert len({tuple(v) for v in order.values()}) > 1                     # not the same order on every line
    assert order == ab.blind_order(4, ["A", "B", "G", "H"], 13)            # seeded
    rows = [{"line": 1, "text": "x y", "stage": "v1", "file": None}]
    with tempfile.TemporaryDirectory() as d:
        ab.write_csv(os.path.join(d, "ab.csv"), rows, ab.FOCUS_RATE)
        with open(os.path.join(d, "ab.csv"), encoding="utf-8-sig") as f:
            assert next(csv.reader(f)) == ["line", "text", "stage", "natural", "clear_important", "clear_all", "notes"]
        ab.write_html(os.path.join(d, "i.html"), rows, {}, [("v1", "1")], ab.FOCUS_RATE, {1: "<b>x</b> y"})
        page = open(os.path.join(d, "i.html"), encoding="utf-8").read()
        assert '|clear_all"' in page and "<b>x</b> y" in page and "B_" not in page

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
