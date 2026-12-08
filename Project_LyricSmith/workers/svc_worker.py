"""SVC worker: runs inside the heavy venv (.venv_svs), NOT inside .venv311 / .venv.

    <.venv_svs python> workers/svc_worker.py job.json

job.json (written by lyricsmith/renderers/svc.py):
  engine        "seed-vc" (wired) | "soulx" (not wired yet)
  in_wav        dry WORLD vocal (source: melody + timing + words)
  ref_wav       recording of the target voice (YOUR voice, 1-30 s)
  out_wav       where to write the converted vocal
  f0_condition  true (singing mode: keep the source melody)
  auto_f0_adjust false, semitone 0, steps (diffusion steps, 30-50 for singing)
  result_json   where to write {"ok", "error", "seconds", "model", "cmd"}

Seed-VC flags are copied from its README (github.com/Plachtaa/seed-vc, GPL-3.0). We call
its inference.py as a separate process, so no Seed-VC code is copied into LyricSmith.
The Seed-VC checkout folder comes from job["engine_dir"] or env SEEDVC_DIR.
This file uses only the standard library so tests can import it from any venv.
"""
import glob, json, os, shutil, subprocess, sys, tempfile, time


def seedvc_cmd(job, python, out_dir):
    """The Seed-VC V1 command for singing voice conversion (f0-conditioned)."""
    return [python, "inference.py",
            "--source", job["in_wav"],
            "--target", job["ref_wav"],
            "--output", out_dir,
            "--diffusion-steps", str(int(job.get("steps", 30))),
            "--length-adjust", "1.0",                       # keep our timing exactly
            "--inference-cfg-rate", "0.7",
            "--f0-condition", "True" if job.get("f0_condition", True) else "False",
            "--auto-f0-adjust", "True" if job.get("auto_f0_adjust", False) else "False",
            "--semi-tone-shift", str(int(round(float(job.get("semitone", 0))))),
            "--fp16", "True"]


def run_seedvc(job):
    repo = job.get("engine_dir") or os.environ.get("SEEDVC_DIR")
    if not repo or not os.path.isfile(os.path.join(repo, "inference.py")):
        return {"ok": False, "error": f"Seed-VC not found (engine_dir/SEEDVC_DIR = {repo!r})"}
    out_dir = tempfile.mkdtemp(prefix="seedvc_")
    cmd = seedvc_cmd(job, sys.executable, out_dir)
    p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
    sys.stdout.write(p.stdout); sys.stderr.write(p.stderr)
    wavs = sorted(glob.glob(os.path.join(out_dir, "*.wav")), key=os.path.getmtime)
    if p.returncode != 0 or not wavs:                     # output file name is not documented: take newest
        return {"ok": False, "cmd": cmd,
                "error": f"Seed-VC exit {p.returncode}, {len(wavs)} wav(s); last stderr: {p.stderr[-400:]}"}
    shutil.copyfile(wavs[-1], job["out_wav"])
    shutil.rmtree(out_dir, ignore_errors=True)
    return {"ok": True, "cmd": cmd, "model": "seed-vc seed-uvit-whisper-base (auto)"}


def run_soulx(job):
    # SoulX-Singer SVC (cli.inference_svc) also needs prompt/target f0 .npy files made by its
    # preprocess pipeline. Wired after the POC shows which engine wins.
    return {"ok": False, "error": "soulx engine not wired yet (POC step: run example/infer_svc.sh by hand)"}


ENGINES = {"seed-vc": run_seedvc, "soulx": run_soulx}


def run_job(job):
    t0 = time.time()
    fn = ENGINES.get(job.get("engine"))
    if fn is None:
        res = {"ok": False, "error": f"unknown engine {job.get('engine')!r}"}
    else:
        for k in ("in_wav", "ref_wav"):
            if not os.path.isfile(job.get(k, "")):
                res = {"ok": False, "error": f"{k} missing: {job.get(k)}"}
                break
        else:
            try:
                res = fn(job)
            except Exception as e:                      # report, never crash silently
                res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    res["seconds"] = round(time.time() - t0, 1)
    return res


def main(argv):
    if len(argv) != 2:
        print(__doc__); return 2
    with open(argv[1], encoding="utf-8") as f:
        job = json.load(f)
    res = run_job(job)
    if job.get("result_json"):
        with open(job["result_json"], "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
