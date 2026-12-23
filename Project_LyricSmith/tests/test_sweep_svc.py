"""tools/sweep_svc.py pure helpers (no torch, no audio). Runs in every venv.

   .venv311\\Scripts\\python.exe tests\\test_sweep_svc.py
"""
import json, os, shutil, sys, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import sweep_svc as sv


def test_grid_and_names():
    g = sv.grid()
    assert len(g) == 24 and len({sv.setting_name(*x) for x in g}) == 24
    assert sv.setting_name(15, 0.7, 1) == "s15_c0.7_k1"


def test_group_chunks():
    ch = [[0, 3.3], [3.1, 7.3], [8.1, 12.5], [12.2, 17.0], [18.0, 20.0]]
    assert sv.group_chunks(ch, 1) == ch
    assert sv.group_chunks(ch, 2) == [[0, 7.3], [8.1, 17.0], [18.0, 20.0]]
    assert sv.group_chunks(None, 2) == []


def test_make_job_keeps_line_chunks_and_timing():
    base = {"engine": "seed-vc", "in_wav": "d.wav", "ref_wav": "r.wav", "steps": 15, "semitone": 0.0,
            "chunks": [[0, 1], [1, 2], [2, 3]], "result_json": "old.json"}
    j = sv.make_job(base, 25, 0.5, 2, "D")
    assert j["steps"] == 25 and j["cfg_rate"] == 0.5 and j["length_adjust"] == 1.0
    assert j["chunks"] == [[0, 2], [2, 3]] and j["score_chunks"] == base["chunks"]
    assert j["setting"]["name"] == "s25_c0.5_k2" and j["result_json"] == os.path.join("D", "result.json")


def test_pick_only_and_outside_grid():
    assert [sv.setting_name(*x) for x in sv.pick("s15_c0.5_k1, s30_c0.9_k2")] == ["s15_c0.5_k1", "s30_c0.9_k2"]
    assert sv.pick("s20_c0.0_k1") == [(20, 0.0, 1)]
    assert len(sv.pick(None)) == 24


def test_collect_rank_rule():
    d = tempfile.mkdtemp()

    def st(name, s, c, k):
        os.makedirs(os.path.join(d, name), exist_ok=True)
        with open(os.path.join(d, name, "result.json"), "w") as f:
            json.dump({"ok": True, "convert_s": s * 10}, f)
        return {"name": name, "steps": s, "cfg_rate": c, "chunk_lines": k, "length_adjust": 1.0}
    a, b, c = st("s15_c0.7_k1", 15, 0.7, 1), st("s30_c0.5_k1", 30, 0.5, 1), st("s25_c0.5_k1", 25, 0.5, 1)
    rows = [{"kind": "world", "err": 0.13, "spk_sim": 0.40, "err_name": "WER", "setting": a},
            {"kind": "extra", "spk_sim": 0.94}]
    for s_, raw, gated, spk in ((a, 0.30, 0.28, 0.73), (b, 0.20, 0.15, 0.70), (c, 0.20, 0.15, 0.68)):
        rows.append({"kind": "svc", "err": raw, "spk_sim": spk, "err_name": "WER", "setting": s_})
        rows.append({"kind": "svc_gated", "err": gated, "spk_sim": spk, "err_name": "WER", "setting": s_,
                     "pitch": {"within_pct": 90.0}})
    by, world, ceil = sv.collect({"rows": rows}, d)
    assert ceil == 0.94 and world["err"] == 0.13
    r = sv.rank(list(by.values()))
    assert [e["name"] for e in r] == ["s30_c0.5_k1", "s25_c0.5_k1", "s15_c0.7_k1"]   # tie on err -> speaker
    assert r[0]["passes"] and not r[2]["passes"] and r[2]["err_ungated"] == 0.30
    t = sv.table(r, world, ceil)
    assert "PASS" in t[2] and "ceiling" in t[-1]
    shutil.rmtree(d)


def test_song_id_seeds_and_voice_guess():
    data = os.path.join(os.path.dirname(HERE), "tests", "data")
    assert sv.song_id("en_svc") == "en_svc" and sv.song_id(r"tests\data\en_50.txt") == "en_50"
    assert sv.parse_seeds("1, 2,3") == [1, 2, 3] and sv.parse_seeds(None) == []
    assert sv.run_dir_name("s25_c0.9_k2", 2) == "s25_c0.9_k2_seed2" and sv.run_dir_name("x") == "x"
    assert sv.guess_voice(os.path.join(data, "ta_40.txt")) == ("ta-IN-PallaviNeural", 0)
    assert sv.guess_voice(os.path.join(data, "tanglish_50.txt")) == ("en-IN-PrabhatNeural", -1)
    assert sv.guess_voice(os.path.join(data, "en_50.txt")) == ("en-US-GuyNeural", -1)


def test_make_job_new_base_and_seed():
    base = {"engine": "seed-vc", "in_wav": "d.wav", "ref_wav": "r.wav", "chunks": [[0, 2], [2, 3]],
            "score_chunks": [[0, 1], [1, 2], [2, 3]], "lines": ["a", "b", "c"], "asr_retry": True, "cache": True}
    j = sv.make_job(base, 30, 0.9, 1, "D", seed=3)
    assert j["chunks"] == [[0, 1], [1, 2], [2, 3]] and j["score_chunks"] == base["score_chunks"]
    assert j["seed"] == 3 and j["setting"]["run"] == "s30_c0.9_k1_seed3" and j["lines"] == ["a", "b", "c"]
    assert j["asr_retry"] is False and j["cache"] is False            # sweeps measure plain conversions


def test_group_seeds_mean_sd():
    rows = [{"name": "s25_c0.9_k2", "steps": 25, "cfg_rate": 0.9, "chunk_lines": 2, "err_name": "WER", "seed": s,
             "err": e, "spk": p, "s_per_line": t, "convert_s": t * 7}
            for s, e, p, t in ((1, 0.10, 0.70, 40.0), (2, 0.14, 0.72, 42.0), (3, 0.12, 0.74, 41.0))]
    g = sv.group_seeds(rows)
    assert len(g) == 1 and g[0]["seeds"] == [1, 2, 3] and g[0]["n"] == 3
    assert abs(g[0]["err"] - 0.12) < 1e-9 and abs(g[0]["err_sd"] - 0.02) < 1e-9
    assert abs(g[0]["spk"] - 0.72) < 1e-9 and abs(g[0]["s_per_line"] - 41.0) < 1e-9 and g[0]["passes"]
    assert sv.mean_sd([1.0]) == (1.0, None) and sv.mean_sd([None]) == (None, None)
    t = sv.seed_table(g, None)
    assert "0.120 ± 0.020" in t[2] and "41.0 ± 1.0" in t[2] and "1,2,3" in t[2]


def test_estimate_time():
    s = sv.estimate_s(10, [(25, 0.9, 2)], 3, {25: 40.0}, load_s=0)
    assert s == 10 * 40.0 * 3
    assert sv.estimate_s(10, [(20, 0.9, 2)], 1, {15: 30.0, 25: 40.0}, load_s=0) > 0


def test_test_set_word_counts():
    data = os.path.join(os.path.dirname(HERE), "tests", "data")
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
    import eval_svc as ev
    for name, want in (("en_50.txt", 50), ("tanglish_50.txt", 50), ("ta_40.txt", 40)):
        with open(os.path.join(data, name), encoding="utf-8") as f:
            words = [w for ln in f for w in ev.strip_markup(ln).split()]
        assert len(words) == want, (name, len(words))


def test_report_shows_uncapped_error_and_marks_old_rows():
    st = lambda n: {"name": n, "steps": 15, "cfg_rate": 0.7, "chunk_lines": 1}
    rows = [{"kind": "svc", "err": 0.8, "err_raw": 2.3, "error_cap": 1.0, "spk_sim": 0.6, "err_name": "CER", "setting": st("a")},
            {"kind": "svc", "err": 0.9, "error_cap": "not recomputed", "spk_sim": 0.6, "err_name": "CER", "setting": st("b")}]
    by, world, ceil = sv.collect({"rows": rows}, tempfile.gettempdir())
    t = sv.table(sv.rank(list(by.values())), world, ceil)
    assert "CER uncapped" in t[0] and "| 0.800 |" in t[2] and "| 2.300 |" in t[2]
    assert "not recomputed" in t[3]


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
