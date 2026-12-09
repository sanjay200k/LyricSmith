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


def setting_name(steps, cfg, k):
    return f"s{int(steps)}_c{float(cfg):.1f}_k{int(k)}"


def grid(steps=STEPS, cfgs=CFGS, chunk=CHUNK):
    return [(s, c, k) for k in chunk for s in steps for c in cfgs]


def group_chunks(chunks, k):
    """line chunks [[a, b], ...] -> one chunk per k lines: [a_first, b_last]."""
    if not chunks or k <= 1:
        return [list(c) for c in (chunks or [])]
    return [[g[0][0], max(c[1] for c in g)] for g in (chunks[i:i + k] for i in range(0, len(chunks), k))]


def make_job(base, steps, cfg, k, out_dir):
    j = {key: base[key] for key in ("task", "engine", "in_wav", "ref_wav", "f0_condition", "auto_f0_adjust",
                                    "semitone", "sr_hint") if key in base}
    j.update({"steps": int(steps), "cfg_rate": float(cfg), "length_adjust": 1.0,
              "chunks": group_chunks(base.get("chunks"), k), "score_chunks": base.get("chunks"),
              "setting": {"name": setting_name(steps, cfg, k), "steps": int(steps), "cfg_rate": float(cfg),
                          "chunk_lines": int(k), "length_adjust": 1.0},
              "out_wav": os.path.join(out_dir, "svc_out.wav"),
              "result_json": os.path.join(out_dir, "result.json")})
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
def cmd_run(a):
    sys.path.insert(0, os.path.join(ROOT, "workers"))
    import svc_worker as sw
    base = load_json(os.path.join(WORK, a.song, "job.json"))
    root = os.path.join(SWEEP, a.song)
    todo = pick(a.only)
    t_all, n_done = time.time(), 0
    for n, (s, c, k) in enumerate(todo, 1):
        name = setting_name(s, c, k)
        d = os.path.join(root, name)
        if done(d):
            print(f"[{n}/{len(todo)}] {name}: done before, skip", flush=True); continue
        os.makedirs(d, exist_ok=True)
        job = make_job(base, s, c, k, d)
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
    root = os.path.join(SWEEP, a.song)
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
        e = by.setdefault(st["name"], dict(st))
        e["err_name"] = r["err_name"]
        if r["kind"] == "svc":
            e["err_raw"], e["spk_raw"] = r["err"], r["spk_sim"]
        else:
            e["err"], e["spk"] = r["err"], r["spk_sim"]
            p = r.get("pitch")
            e["pitch_in"] = p.get("within_pct") if isinstance(p, dict) else None
            e["err_lines"] = r.get("err_per_line")
    for name, e in by.items():
        e.setdefault("err", e.get("err_raw")); e.setdefault("spk", e.get("spk_raw"))
        rp = os.path.join(song_root, name, "result.json")
        e["convert_s"] = load_json(rp).get("convert_s") if os.path.isfile(rp) else None
        e["passes"] = e["err"] is not None and e["err"] <= MAX_ERR and e["spk"] >= MIN_SPK
    return by, world, ceiling


def rank(rows):
    return sorted(rows, key=lambda e: (e["err"] if e["err"] is not None else 9, -(e["spk"] or 0),
                                       e["convert_s"] or 1e9))


def table(ranked, world, ceiling):
    en = ranked and ranked[0].get("err_name") == "WER"
    name = ranked[0]["err_name"] if ranked else "WER"
    out = [f"| # | setting | steps | cfg | lines/chunk | {name} gated | {name} raw | speaker gated | % of ceiling "
           f"| pitch in 0.5 st | convert s | close match |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(ranked, 1):
        pc = f"{100 * e['spk'] / ceiling:.0f}%" if ceiling else "-"
        ok = ("PASS" if e["passes"] else "no") if en else "n/a (CER)"
        out.append(f"| {i} | {e['name']} | {e['steps']} | {e['cfg_rate']} | {e['chunk_lines']} | {e['err']:.3f} | "
                   f"{e.get('err_raw', float('nan')):.3f} | {e['spk']:.3f} | {pc} | {e.get('pitch_in') or '-'} | "
                   f"{e['convert_s']} | {ok} |")
    if world:
        pc = f"{100 * world['spk_sim'] / ceiling:.0f}%" if ceiling else "-"
        out.append(f"| - | dry WORLD (base) | - | - | - | {world['err']:.3f} | - | {world['spk_sim']:.3f} | "
                   f"{pc} | base | - | - |")
    if ceiling:
        out.append(f"| - | ceiling: candidate 2 | - | - | - | - | - | {ceiling:.3f} | 100% | - | - | - |")
    return out


def cmd_report(a):
    tag = a.tag or f"sweep_{a.song}"
    ev = load_json(os.path.join(EVAL, f"eval_{tag}.json"))
    by, world, ceiling = collect(ev, os.path.join(SWEEP, a.song))
    ranked = rank(list(by.values()))
    lines = [f"# Seed-VC sweep: {a.song} ({ev.get('date')})", "",
             f"Rank: clarity (gated {ranked[0]['err_name'] if ranked else 'WER'}) -> speaker -> time. "
             f"Close match: WER <= {MAX_ERR} and speaker >= {MIN_SPK}. length-adjust fixed 1.0. "
             "Gated = after the renderer's pause gate. Speaker = CAMPPlus cosine (biased toward SVC).", ""]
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
    ap.add_argument("step", choices=["run", "gate", "report"])
    ap.add_argument("--song", default="en_svc", help="folder name under out/svc_work (has job.json)")
    ap.add_argument("--only", help="comma list of settings, e.g. s15_c0.5_k1,s30_c0.7_k2")
    ap.add_argument("--tag", help="eval tag for report (default sweep_<song>)")
    a = ap.parse_args(argv)
    return {"run": cmd_run, "gate": cmd_gate, "report": cmd_report}[a.step](a)


if __name__ == "__main__":
    sys.exit(main())
