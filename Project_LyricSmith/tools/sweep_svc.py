"""Sweep Seed-VC settings for clarity (WER/CER) vs speaker match. Three steps, three venvs:

  .venv_svs\\Scripts\\python.exe tools\\sweep_svc.py run  --song en_svc [--only s15_c0.5_k1,...]
  .venv311\\Scripts\\python.exe  tools\\sweep_svc.py gate --song en_svc
  .venv_svs\\Scripts\\python.exe tools\\eval_svc.py --tag sweep_en_svc --sweep out\\sweep\\en_svc
                                 --score out\\full\\score_en_svc.json --extra voices\\test2_candidates\\2.wav
  .venv311\\Scripts\\python.exe  tools\\sweep_svc.py report --song en_svc

run    reuses out/svc_work/<song>/job.json (its dry WORLD vocal + line chunks) and converts it once per
       setting: steps x cfg rate x chunk size (1 = one lyric line per chunk, 2 = two lines).
       length-adjust is fixed at 1.0 (any other value changes our timing). Models load once.
       Settings already done are skipped (resume after a stop). Output: out/sweep/<song>/<setting>/.
gate   applies the renderer's pause gate (renderers/svc.pause_gate) -> svc_gated.wav, job["gated_wav"].
report ranks by clarity (gated WER/CER), then speaker match, then convert time. Close-match rule:
       WER <= 0.18 and speaker >= 0.65. Writes out/eval/sweep_<song>.md.
Standard library only at the top (numpy, soundfile / lyricsmith / svc_worker imported inside the steps).
"""
import argparse, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "out", "svc_work")
SWEEP = os.path.join(ROOT, "out", "sweep")
EVAL = os.path.join(ROOT, "out", "eval")
STEPS = (15, 25, 30)
CFGS = (0.3, 0.5, 0.7, 0.9)
CHUNK = (1, 2)
MAX_ERR, MIN_SPK = 0.18, 0.65
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from lyricsmith.svc_settings import setting_name, group_chunks  # noqa: E402  (stdlib-only module)


PRESET_SET = "s15_c0.9_k2,s25_c0.9_k2,s30_c0.9_k1,s15_c0.7_k1"   # fast, balanced, best, old default
DEFAULT_S_PER_LINE = {15: 26.0, 20: 33.0, 25: 40.0, 30: 74.0}    # 2026-12-09 sweep (GTX 1650), k2 ~ k1


def grid(steps=STEPS, cfgs=CFGS, chunk=CHUNK):
    return [(s, c, k) for k in chunk for s in steps for c in cfgs]


def song_id(song):
    """--song NAME (folder under out/svc_work) or a lyrics file path -> NAME / file stem."""
    if song.lower().endswith(".txt") or os.path.isfile(song):
        return os.path.splitext(os.path.basename(song))[0]
    return song


def parse_seeds(seeds):
    return [int(s) for s in seeds.split(",") if s.strip()] if seeds else []


def run_dir_name(name, seed=None):
    return f"{name}_seed{seed}" if seed is not None else name


def guess_voice(path):
    """voice + octave for a test lyric file: Tamil letters -> ta-IN-PallaviNeural 0, 'tanglish' in the
    name -> en-IN-PrabhatNeural -1, else en-US-GuyNeural -1 (the voices used for en_svc / ta_svc)."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    if any("஀" <= ch <= "௿" for ch in text):
        return "ta-IN-PallaviNeural", 0
    if "tanglish" in os.path.basename(path).lower():
        return "en-IN-PrabhatNeural", -1
    return "en-US-GuyNeural", -1


def estimate_s(n_lines, settings, n_seeds, s_per_line=None, load_s=130.0):
    """rough run time: lines x s/line(steps) per setting and seed + one model load."""
    spl = s_per_line or DEFAULT_S_PER_LINE
    per = 0.0
    for s, _c, _k in settings:
        near = min(spl, key=lambda x: abs(x - s))
        per += n_lines * spl[near] * s / near
    return load_s + per * max(1, n_seeds)


def measured_s_per_line():
    """s per line by steps from out/eval/speed.json (fp16 rows) if the benchmark ran, else None."""
    p = os.path.join(EVAL, "speed.json")
    if not os.path.isfile(p):
        return None
    rows = [r for r in load_json(p).get("rows", []) if r.get("precision") == "fp16"]
    return {int(r["steps"]): float(r["s_per_line"]) for r in rows} or None


def make_job(base, steps, cfg, k, out_dir, seed=None):
    """one sweep job from the song's base job. Per-line chunks come from base score_chunks (new
    renderer jobs, already grouped in base chunks) or base chunks (old jobs: one per line).
    No ASR retry and no cache: the sweep measures plain conversions."""
    j = {key: base[key] for key in ("task", "engine", "in_wav", "ref_wav", "f0_condition", "auto_f0_adjust",
                                    "semitone", "sr_hint", "lines") if key in base}
    lines = base.get("score_chunks") or base.get("chunks")
    st = {"name": setting_name(steps, cfg, k), "steps": int(steps), "cfg_rate": float(cfg),
          "chunk_lines": int(k), "length_adjust": 1.0}
    if seed is not None:
        st.update(seed=int(seed), run=run_dir_name(st["name"], seed))
    j.update({"steps": int(steps), "cfg_rate": float(cfg), "length_adjust": 1.0, "chunk_lines": int(k),
              "chunks": group_chunks(lines, k), "score_chunks": lines, "setting": st,
              "asr_retry": False, "cache": False,
              "out_wav": os.path.join(out_dir, "svc_out.wav"),
              "result_json": os.path.join(out_dir, "result.json")})
    if seed is not None:
        j["seed"] = int(seed)
    return j


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json(p, obj):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def done(d):
    r = os.path.join(d, "result.json")
    return os.path.isfile(r) and os.path.isfile(os.path.join(d, "svc_out.wav")) and load_json(r).get("ok")


def pick(only):
    todo = grid()
    if only:
        want = set(x.strip() for x in only.split(",") if x.strip())
        todo = [g for g in todo if setting_name(*g) in want]
        missing = want - {setting_name(*g) for g in todo}
        if missing:                                   # allow settings outside the default grid
            for m in sorted(missing):
                s, c, k = m.split("_")
                todo.append((int(s[1:]), float(c[1:]), int(k[1:])))
    return todo


# ---------- run (.venv_svs) ----------
def cmd_prep(a):
    """(.venv311) lyrics file -> out/full/score_<id>.json + out/svc_work/<id>/{dry_world.wav, job.json}
    via sing_world --renderer svc --svc-job-only (WORLD render only, no conversion). Then prints the
    run command and an estimated time, and stops."""
    import subprocess
    src = os.path.abspath(a.song)
    if not os.path.isfile(src):
        raise SystemExit(f"prep needs a lyrics file: {a.song} not found")
    sid = song_id(a.song)
    voice, octave = guess_voice(src)
    voice, octave = a.voice or voice, octave if a.octave is None else a.octave
    full = os.path.join(ROOT, "out", "full")
    os.makedirs(full, exist_ok=True)
    py311 = os.path.join(ROOT, ".venv311", "Scripts", "python.exe")
    cmd = [py311 if os.path.isfile(py311) else sys.executable, os.path.join(ROOT, "sing_world.py"),
           "--lyrics", src, "--voice", voice, "--octave", str(octave), "--renderer", "svc",
           "--voice-name", a.voice_name, "--svc-job-only", "--tag", "_" + sid, "--out-dir", full,
           "--tamil-preset", "off", "--svc-pitch-match", "off"]      # same WORLD input as the v3.2 sweeps
    print("prep:", " ".join(cmd), flush=True)
    p = subprocess.run(cmd, cwd=full)
    jp = os.path.join(WORK, sid, "job.json")
    if p.returncode != 0 or not os.path.isfile(jp):
        raise SystemExit(f"prep failed (exit {p.returncode}); no {jp}")
    n_lines = len(load_json(jp).get("score_chunks") or [])
    settings, seeds = pick(a.only or PRESET_SET), parse_seeds(a.seeds or "1,2,3")
    est = estimate_s(n_lines, settings, len(seeds), measured_s_per_line())
    print(f"\nprep done: {jp} ({n_lines} lines), score out\\full\\score_{sid}.json")
    print(f"next (NOT started; about {est / 60:.0f} min on the GTX 1650 for {len(settings)} settings x "
          f"{len(seeds)} seeds x {n_lines} lines):")
    print(f"  .venv_svs\\Scripts\\python.exe tools\\sweep_svc.py run --song {sid} --only {','.join(setting_name(*s) for s in settings)} --seeds {','.join(map(str, seeds))}")
    print(f"  .venv311\\Scripts\\python.exe tools\\sweep_svc.py gate --song {sid}")
    print(f"  .venv_svs\\Scripts\\python.exe tools\\eval_svc.py --tag sweep_{sid} --sweep out\\sweep\\{sid} "
          f"--score out\\full\\score_{sid}.json")
    print(f"  .venv311\\Scripts\\python.exe tools\\sweep_svc.py report --song {sid}")
    return 0


def cmd_run(a):
    sys.path.insert(0, os.path.join(ROOT, "workers"))
    import svc_worker as sw
    a.song = song_id(a.song)
    base = load_json(os.path.join(WORK, a.song, "job.json"))
    root = os.path.join(SWEEP, a.song)
    seeds = parse_seeds(a.seeds) or [None]
    todo = [(s, c, k, sd) for (s, c, k) in pick(a.only) for sd in seeds]
    t_all, n_done = time.time(), 0
    for n, (s, c, k, sd) in enumerate(todo, 1):
        name = run_dir_name(setting_name(s, c, k), sd)
        d = os.path.join(root, name)
        if done(d):
            print(f"[{n}/{len(todo)}] {name}: done before, skip", flush=True); continue
        os.makedirs(d, exist_ok=True)
        job = make_job(base, s, c, k, d, seed=sd)
        save_json(os.path.join(d, "job.json"), job)
        print(f"[{n}/{len(todo)}] {name}: {len(job['chunks'])} chunks ...", flush=True)
        res = sw.run_job(job)
        save_json(job["result_json"], res)
        n_done += 1
        el = time.time() - t_all
        print(f"[{n}/{len(todo)}] {name}: ok={res.get('ok')} convert {res.get('convert_s')} s "
              f"peak VRAM {res.get('peak_vram_mb')} MB {res.get('error', '')} | elapsed {el / 60:.1f} min, "
              f"ETA {el / n_done * (len(todo) - n) / 60:.0f} min", flush=True)
    return 0


# ---------- gate (.venv311) ----------
def cmd_gate(a):
    sys.path.insert(0, ROOT)
    import numpy as np
    import soundfile as sf
    from lyricsmith.renderers.svc import pause_gate
    root = os.path.join(SWEEP, song_id(a.song))
    for name in sorted(os.listdir(root)):
        d = os.path.join(root, name)
        jp = os.path.join(d, "job.json")
        if not (os.path.isfile(jp) and done(d)):
            continue
        job = load_json(jp)
        dry, sr = sf.read(job["in_wav"], dtype="float64", always_2d=True)
        y, sr2 = sf.read(job["out_wav"], dtype="float64", always_2d=True)
        if sr2 != sr:
            print(f"{name}: sample rate {sr2} != {sr}, skip"); continue
        g = pause_gate(y.mean(axis=1), dry.mean(axis=1), sr=sr)
        job["gated_wav"] = os.path.join(d, "svc_gated.wav")
        sf.write(job["gated_wav"], g.astype(np.float32), sr, subtype="FLOAT")
        save_json(jp, job)
        print(f"{name}: gated", flush=True)
    return 0


# ---------- report (any venv) ----------
def collect(ev, song_root):
    """eval rows -> one dict per setting (gated + raw numbers, time) + base rows."""
    by, world, ceiling = {}, None, None
    for r in ev["rows"]:
        if r["kind"] == "extra":
            ceiling = r["spk_sim"] if ceiling is None else max(ceiling, r["spk_sim"]); continue
        st = r.get("setting") or {}
        if r["kind"] == "world":
            world = r; continue
        if not st:
            continue
        e = by.setdefault(st.get("run", st["name"]), dict(st))
        e["err_name"] = r["err_name"]
        if r["kind"] == "svc":
            e["err_ungated"], e["spk_ungated"], e["_un"] = r["err"], r["spk_sim"], r
        else:
            e["err"], e["spk"], e["err_raw"], e["cap"] = r["err"], r["spk_sim"], r.get("err_raw"), r.get("error_cap")
            p = r.get("pitch")
            e["pitch_in"] = p.get("within_pct") if isinstance(p, dict) else None
            e["err_lines"] = r.get("err_per_line")
    for name, e in by.items():
        un = e.pop("_un", {})                        # no gated row: use the one before the pause gate
        e.setdefault("err", e.get("err_ungated")); e.setdefault("spk", e.get("spk_ungated"))
        e.setdefault("err_raw", un.get("err_raw")); e.setdefault("cap", un.get("error_cap"))
        rp = os.path.join(song_root, name, "result.json")
        e["convert_s"] = load_json(rp).get("convert_s") if os.path.isfile(rp) else None
        jp = os.path.join(song_root, name, "job.json")
        n_lines = len(load_json(jp).get("score_chunks") or []) if os.path.isfile(jp) else 0
        e["s_per_line"] = round(e["convert_s"] / n_lines, 1) if e["convert_s"] and n_lines else None
        e["passes"] = e["err"] is not None and e["err"] <= MAX_ERR and e["spk"] >= MIN_SPK
    return by, world, ceiling


def mean_sd(vals):
    """-> (mean, sample SD) of the non-None values; SD None with fewer than 2 values."""
    v = [float(x) for x in vals if x is not None]
    if not v:
        return None, None
    m = sum(v) / len(v)
    sd = (sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 if len(v) > 1 else None
    return m, sd


def group_seeds(rows):
    """per-run rows (one per seed) -> one row per setting with mean +- SD of err, speaker, s/line."""
    groups = {}
    for e in rows:
        groups.setdefault(e["name"], []).append(e)
    out = []
    for name, g in groups.items():
        r = {k: g[0][k] for k in ("name", "steps", "cfg_rate", "chunk_lines", "err_name") if k in g[0]}
        r["seeds"] = sorted(x.get("seed") for x in g if x.get("seed") is not None)
        for key in ("err", "spk", "s_per_line", "convert_s"):
            r[key], r[key + "_sd"] = mean_sd([x.get(key) for x in g])
        r["passes"] = r["err"] is not None and r["err"] <= MAX_ERR and (r["spk"] or 0) >= MIN_SPK
        r["n"] = len(g)
        out.append(r)
    return out


def pm(m, sd, nd=3):
    if m is None:
        return "-"
    return f"{m:.{nd}f}" + (f" ± {sd:.{nd}f}" if sd is not None else "")


def seed_table(ranked, world):
    name = ranked[0]["err_name"] if ranked else "WER"
    en = name == "WER"
    out = [f"| # | setting | seeds | {name} mean ± SD | speaker mean ± SD | s / line mean ± SD | close match |",
           "|---|---|---|---|---|---|---|"]
    for i, e in enumerate(ranked, 1):
        ok = ("PASS" if e["passes"] else "no") if en else "n/a (CER)"
        out.append(f"| {i} | {e['name']} | {','.join(map(str, e['seeds'])) or e['n']} | {pm(e['err'], e['err_sd'])} | "
                   f"{pm(e['spk'], e['spk_sd'])} | {pm(e['s_per_line'], e['s_per_line_sd'], 1)} | {ok} |")
    if world:
        out.append(f"| - | dry WORLD (base) | - | {world['err']:.3f} | {world['spk_sim']:.3f} | - | - |")
    return out


def rank(rows):
    return sorted(rows, key=lambda e: (e["err"] if e["err"] is not None else 9, -(e["spk"] or 0),
                                       e["convert_s"] or 1e9))


def table(ranked, world, ceiling):
    en = ranked and ranked[0].get("err_name") == "WER"
    name = ranked[0]["err_name"] if ranked else "WER"
    out = [f"| # | setting | steps | cfg | lines/chunk | {name} gated | {name} before gate | {name} uncapped | speaker gated | % of ceiling "
           f"| pitch in 0.5 st | convert s | close match |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(ranked, 1):
        raw = "not recomputed" if e.get("err_raw") is None else f"{e['err_raw']:.3f}"
        pc = f"{100 * e['spk'] / ceiling:.0f}%" if ceiling else "-"
        ok = ("PASS" if e["passes"] else "no") if en else "n/a (CER)"
        out.append(f"| {i} | {e['name']} | {e['steps']} | {e['cfg_rate']} | {e['chunk_lines']} | {e['err']:.3f} | "
                   f"{e.get('err_ungated', float('nan')):.3f} | {raw} | {e['spk']:.3f} | {pc} | {e.get('pitch_in') or '-'} | "
                   f"{e['convert_s']} | {ok} |")
    if world:
        pc = f"{100 * world['spk_sim'] / ceiling:.0f}%" if ceiling else "-"
        out.append(f"| - | dry WORLD (base) | - | - | - | {world['err']:.3f} | - | "
                   + ("-" if world.get("err_raw") is None else f"{world['err_raw']:.3f}") + f" | {world['spk_sim']:.3f} | "
                   f"{pc} | base | - | - |")
    if ceiling:
        out.append(f"| - | ceiling: candidate 2 | - | - | - | - | - | - | {ceiling:.3f} | 100% | - | - | - |")
    return out


def cmd_report(a):
    a.song = song_id(a.song)
    tag = a.tag or f"sweep_{a.song}"
    ev = load_json(os.path.join(EVAL, f"eval_{tag}.json"))
    by, world, ceiling = collect(ev, os.path.join(SWEEP, a.song))
    if any(e.get("seed") is not None for e in by.values()):      # seeds: mean +- SD per setting
        ranked = rank(group_seeds(list(by.values())))
        lines = [f"# Seed-VC sweep: {a.song} ({ev.get('date')}), mean ± SD over seeds", "",
                 f"Rank: clarity (gated {ranked[0]['err_name'] if ranked else 'WER'} mean) -> speaker -> time. "
                 f"Close match on the means: WER <= {MAX_ERR} and speaker >= {MIN_SPK}. s / line = Seed-VC "
                 "convert time / lyric lines (models already loaded). SD = sample standard deviation.", ""]
        lines += seed_table(ranked, world)
        lines += ["", "## Best 3 (means)"]
        for i, e in enumerate(ranked[:3], 1):
            lines.append(f"{i}. {e['name']}: {e['err_name']} {pm(e['err'], e['err_sd'])}, speaker "
                         f"{pm(e['spk'], e['spk_sd'])}, {pm(e['s_per_line'], e['s_per_line_sd'], 1)} s per line")
        print("\n".join(lines))
        p = os.path.join(EVAL, f"sweep_{a.song}.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"\nwrote {p}")
        return 0
    ranked = rank(list(by.values()))
    lines = [f"# Seed-VC sweep: {a.song} ({ev.get('date')})", "",
             f"Rank: clarity (gated {ranked[0]['err_name'] if ranked else 'WER'}) -> speaker -> time. "
             f"Close match: WER <= {MAX_ERR} and speaker >= {MIN_SPK}. length-adjust fixed 1.0. "
             "Gated = after the renderer's pause gate. Each line's error is capped at 1.0 (ERR_CAP); "
             "uncapped = without the cap. Speaker = CAMPPlus cosine (biased toward SVC).", ""]
    lines += table(ranked, world, ceiling)
    lines += ["", "## Best 3"]
    for i, e in enumerate(ranked[:3], 1):
        lines.append(f"{i}. {e['name']}: {e['err_name']} {e['err']:.3f}, speaker {e['spk']:.3f}, "
                     f"{e['convert_s']} s" + (", close match" if e["passes"] else ""))
    print("\n".join(lines))
    p = os.path.join(EVAL, f"sweep_{a.song}.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"\nwrote {p}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["prep", "run", "gate", "report"])
    ap.add_argument("--song", default="en_svc",
                    help="folder name under out/svc_work (has job.json), or a lyrics file (prep; later steps "
                         "use its file name without .txt)")
    ap.add_argument("--only", help="comma list of settings, e.g. s15_c0.5_k1,s30_c0.7_k2 (prep default: the 3 "
                                   "presets + the old default)")
    ap.add_argument("--seeds", help="comma list, e.g. 1,2,3: every setting once per seed (<setting>_seedN)")
    ap.add_argument("--tag", help="eval tag for report (default sweep_<song>)")
    ap.add_argument("--voice", help="prep: edge voice (default by language: en-US-GuyNeural, "
                                    "en-IN-PrabhatNeural for tanglish files, ta-IN-PallaviNeural)")
    ap.add_argument("--octave", type=int, help="prep: --octave for sing_world (default -1 English, 0 Tamil)")
    ap.add_argument("--voice-name", default="test2", help="prep: voices/NAME_ref.wav (default test2)")
    a = ap.parse_args(argv)
    return {"prep": cmd_prep, "run": cmd_run, "gate": cmd_gate, "report": cmd_report}[a.step](a)


if __name__ == "__main__":
    sys.exit(main())
