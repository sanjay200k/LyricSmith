"""tools/eval_svc.py tests: pure helpers only (no torch, no models). Runs in every venv.

   .venv311\\Scripts\\python.exe tests\\test_eval_svc.py
   .venv\\Scripts\\python.exe tests\\test_eval_svc.py
"""
import os, sys, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import eval_svc as ev


def test_strip_markup_tamil():
    assert ev.strip_markup("[slow] [soft] அம்மா~ நீ வா |") == "அம்மா நீ வா"
    assert ev.strip_markup("என் உயிர் நீயே~ ...") == "என் உயிர் நீயே"


def test_strip_markup_english():
    assert ev.strip_markup("[fast] love~~ fa*4 go^ now_ | end") == "love fa go now end"


def test_lang_guess():
    assert ev.lang_guess("அம்மா நீ வா") == "ta"
    assert ev.lang_guess("Rain falls softly") == "en"


def test_edit_distance():
    assert ev.edit_distance("kitten", "sitting") == 3
    assert ev.edit_distance([], [1, 2]) == 2


def test_wer():
    assert ev.wer("Rain falls softly on the street,", "rain falls softly on the street") == 0.0
    assert abs(ev.wer("a b c d", "a x c") - 0.5) < 1e-9          # 1 sub + 1 del
    assert ev.wer("", "") == 0.0


def test_cer_tamil():
    assert ev.cer("அம்மா நீ வா", "அம்மாநீவா") == 0.0              # spaces ignored
    assert 0 < ev.cer("அம்மா நீ வா", "அம்மா நீ") < 1


def test_cosine():
    assert abs(ev.cosine([1, 0], [1, 0]) - 1) < 1e-9
    assert abs(ev.cosine([1, 0], [0, 2])) < 1e-9
    assert ev.cosine([0, 0], [1, 1]) == 0.0


def test_pitch_stats():
    base = np.array([200.0] * 80 + [0.0] * 20)
    test = base.copy()
    test[:40] *= 2 ** (0.2 / 12)                                   # +0.2 st: inside 0.5 st
    test[40:60] *= 2 ** (1.0 / 12)                                 # +1 st: outside
    s = ev.pitch_stats(base, test)
    assert s["frames"] == 80 and abs(s["median_st"] - 0.2) < 1e-6 and s["within_pct"] == 75.0
    assert ev.pitch_stats([0, 0], [100, 100])["median_st"] is None


def test_loud_frames():
    sr = 16000
    y = np.concatenate([np.zeros(sr), 0.5 * np.sin(np.arange(sr) * 0.1)])
    k = ev.loud_frames(y, sr)
    assert abs(len(k) - sr) <= 160


def test_rows_for_gated_and_sweep_jobs():
    assert [k for k, _ in ev.rows_for({})] == ["world", "svc"]
    assert ev.rows_for({"gated_wav": "g.wav"})[-1] == ("svc_gated", "gated_wav")
    import tempfile, shutil
    d = tempfile.mkdtemp()
    for s in ("s15_c0.7_k1", "s25_c0.5_k2"):
        os.makedirs(os.path.join(d, s)); open(os.path.join(d, s, "job.json"), "w").close()
    os.makedirs(os.path.join(d, "empty"))
    js = ev.sweep_jobs(d)
    assert [os.path.basename(os.path.dirname(p)) for p in js] == ["s15_c0.7_k1", "s25_c0.5_k2"]
    shutil.rmtree(d)


def test_clarity_loss():
    assert ev.clarity_loss(0.75, 0.62) == 0.13 and ev.clarity_loss(0.4, 0.5) == -0.1
    assert ev.clarity_loss(None, 0.5) is None and ev.clarity_loss(0.5, None) is None


def test_score_line_spans_and_compare_rows():
    score = [{"text": "நிலா [slow]", "syllables": [{"start_s": 1.0, "dur_s": 0.5}, {"start_s": 1.5, "dur_s": 1.0}]},
             {"text": "", "syllables": []},
             {"text": "வா~~", "syllables": [{"start_s": 0.1, "dur_s": 0.4}]}]
    sp = ev.score_line_spans(score)
    assert sp == [(0.75, 2.85, "நிலா"), (0.0, 0.85, "வா")]           # pre 0.25 clipped at 0, post 0.35
    rows, summ = ev.compare_rows(["நிலா", "வா"], ["நிலா", "வா"], ["நில", "வா"], ev.cer)
    assert rows[0]["err_a"] == 0.0 and rows[0]["loss"] == rows[0]["err_b"] > 0 and rows[1]["loss"] == 0.0
    assert summ["loss"] == ev.clarity_loss(summ["err_b"], summ["err_a"]) and summ["err_a"] == 0.0


def test_compare_caps_hallucinated_lines():
    rows, summ = ev.compare_rows(["வா"], ["வா" * 8], ["வா"], ev.cer)
    assert rows[0]["raw_a"] == 7.0 and rows[0]["err_a"] == 1.0 and rows[0]["loss"] == -1.0


def test_whisper_model_names():
    assert ev.WHISPER_MODELS["small"] == ev.WHISPER and ev.WHISPER_MODELS["medium"].endswith("whisper-medium")


# ---------- v3.10: one error cap everywhere ----------
def test_capped_error_weights_lines_by_length():
    err, raw = ev.capped_error(["a b c d", "e f"], ["a b c x", "e f"], ev.norm_words)
    assert err == raw == round(1 / 6, 3)                       # no line above 1: same as edits / all words
    err, raw = ev.capped_error(["வா", "நிலா"], ["வா" * 8, "நிலா"], ev.norm_chars)
    n1, n2 = len(ev.norm_chars("வா")), len(ev.norm_chars("நிலா"))
    assert err == round(n1 / (n1 + n2), 3) and raw == round(7 * n1 / (n1 + n2), 3)
    assert ev.capped_error([], [], ev.norm_words) == (None, None)


def test_compare_summary_keeps_raw_values():
    _, s = ev.compare_rows(["வா", "நீ"], ["வா" * 8, "நீ"], ["வா", "நீ"], ev.cer)
    assert s["err_a"] == 0.5 and s["loss"] == -0.5 and s["err_a_raw"] == 3.5 and s["loss_raw"] == -3.5


def test_asr_means_caps_both_sides():
    m = ev.asr_means([{"err": 0.4, "base_err": 4.5}, {"err": 7.0, "base_err": 0.5}, {"err": 0.2, "base_err": 0.2}])
    assert m["mean_err"] == 0.533 and m["mean_err_raw"] == 2.533
    assert m["mean_loss"] == round((-0.6 + 0.5 + 0.0) / 3, 3) and m["mean_loss_raw"] == 0.8
    assert ev.asr_means([{"err": 0.1}])["mean_loss"] is None and ev.asr_means([]) is None


def test_recompute_old_reports_from_disk():
    import json, shutil, tempfile
    d = tempfile.mkdtemp()
    try:
        sc = os.path.join(d, "score_x.json")
        lines = ["வா", "நிலா"]
        json.dump([{"text": t, "syllables": [{"start_s": 0, "dur_s": 1}]} for t in lines], open(sc, "w", encoding="utf-8"))
        row = {"kind": "svc", "lang": "ta", "err": 9.9, "ref_text": " ".join(lines), "hyp_lines": ["வா" * 8, "நிலா"]}
        no_ref = dict(row, ref_text="வேறு", err=2.0)
        json.dump({"rows": [row, no_ref, {"kind": "extra", "err": None}]}, open(os.path.join(d, "eval_t.json"), "w"))
        json.dump({"lang": "ta", "summary": {"err_a": 3.5}, "lines": [
            {"text": "வா", "hyp_a": "வா" * 8, "hyp_b": "வா"}, {"text": "நீ", "hyp_a": "நீ", "hyp_b": "நீ"}]},
            open(os.path.join(d, "compare_c.json"), "w"))
        json.dump({"lang": "ta", "summary": {"err_a": 3.5}, "lines": [{"text": "வா"}]},
                  open(os.path.join(d, "compare_old.json"), "w"))
        for _ in range(2):                                     # a second run changes nothing
            ev.recompute(d, [sc])
            r = json.load(open(os.path.join(d, "eval_t.json"), encoding="utf-8"))["rows"]
            assert r[0]["err"] < 1 and r[0]["err_raw"] > 1 and r[0]["error_cap"] == 1.0
            assert r[1]["err"] == 2.0 and r[1]["error_cap"] == "not recomputed" and "error_cap" not in r[2]
            c = json.load(open(os.path.join(d, "compare_c.json"), encoding="utf-8"))
            assert c["summary"]["err_a"] == 0.5 and c["summary"]["err_a_raw"] == 3.5 and c["error_cap"] == 1.0
            o = json.load(open(os.path.join(d, "compare_old.json"), encoding="utf-8"))
            assert o["summary"] == {"err_a": 3.5} and o["error_cap"] == "not recomputed"
    finally:
        shutil.rmtree(d, ignore_errors=True)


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
