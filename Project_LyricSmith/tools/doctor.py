"""LyricSmith doctor: checks the setup and prints OK / FIX lines, each FIX with the exact command.
Standard library only, runs with any Python (it starts the other venvs itself).

   .venv311\\Scripts\\python.exe tools\\doctor.py [--skip-env] [--skip-gpu]

Checks: the 3 venvs (.venv311 main, .venv old 3.14, .venv_svs SVC) and their key packages, torch + CUDA
in .venv_svs, ffmpeg, Seed-VC code + weights, whisper-small (clarity check), free VRAM, free disk,
.env key NAMES (never values), SVC server state. Exit code 0 = all OK (WARN allowed), 1 = something to fix.
"""
import argparse, glob, json, os, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENVS = {
    ".venv311": ("main work venv (Python 3.11: WORLD, edge-tts, template engine)",
                 ["numpy", "scipy", "pyworld", "edge_tts", "soundfile"],
                 "py -3.11 -m venv .venv311; .venv311\\Scripts\\python.exe -m pip install -r requirements.txt"),
    ".venv": ("old venv (Python 3.14: non-WORLD scripts, tests)", ["numpy"],
              "py -3.14 -m venv .venv; .venv\\Scripts\\python.exe -m pip install numpy scipy soundfile"),
    ".venv_svs": ("SVC venv (torch + Seed-VC; --renderer svc)", ["torch", "transformers", "soundfile", "librosa"],
                  "see docs\\LyricSmith_Guide.md 'SVC setup' (torch 2.4.1+cu121; ask before >500 MB downloads)"),
}
ENV_KEYS = {"SVS_PYTHON": "python of .venv_svs (default: .venv_svs found automatically)",
            "SEEDVC_DIR": "Seed-VC checkout (default external\\seed-vc)",
            "SVC_REF_WAV": "default reference voice for --renderer svc",
            "EDGE_VOICE": "default edge-tts voice for sing_voice.py",
            "SOULX_DIR": "SoulX-Singer checkout (engine not wired yet)",
            "ELEVENLABS_API_KEY": "optional, not used by the pipeline yet",
            "GOOGLE_TTS_API_KEY": "optional, not used by the pipeline yet",
            "PIPER_MODEL": "optional, not used by the pipeline yet"}
MIN_DISK_GB = 10.0
MIN_VRAM_MB = 2600                     # Seed-VC SVC peaks ~2.4 GB on the GTX 1650


class Report:
    def __init__(self):
        self.rows, self.fix = [], 0

    def add(self, status, what, detail="", fix=""):
        self.rows.append((status, what, detail, fix))
        if status == "FIX":
            self.fix += 1
        line = f"{status:4s}  {what}" + (f": {detail}" if detail else "")
        print(line + (f"\n      fix: {fix}" if fix and status != "OK" else ""), flush=True)


def py_of(venv):
    return os.path.join(ROOT, venv, "Scripts", "python.exe") if os.name == "nt" else \
        os.path.join(ROOT, venv, "bin", "python")


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=ROOT)
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 99, "", str(e)


def check_venvs(r):
    ok = {}
    for v, (what, mods, fix) in VENVS.items():
        py = py_of(v)
        if not os.path.isfile(py):
            r.add("FIX" if v != ".venv" else "WARN", f"venv {v}", f"missing ({what})", fix); ok[v] = False; continue
        code = ("import importlib.util as u, sys, json; print(json.dumps({'py': sys.version.split()[0], "
                f"'missing': [m for m in {mods!r} if u.find_spec(m) is None]}}))")
        rc, out, err = run([py, "-c", code], 120)
        if rc != 0:
            r.add("FIX", f"venv {v}", f"python does not start: {err[-200:]}", fix); ok[v] = False; continue
        j = json.loads(out.splitlines()[-1])
        if j["missing"]:
            r.add("FIX", f"venv {v}", f"Python {j['py']}, missing {', '.join(j['missing'])}",
                  f"{v}\\Scripts\\python.exe -m pip install {' '.join(m.replace('_', '-') for m in j['missing'])}")
        else:
            r.add("OK", f"venv {v}", f"Python {j['py']}, {', '.join(mods)}")
        ok[v] = True
    return ok


def check_torch(r, skip_gpu):
    py = py_of(".venv_svs")
    if not os.path.isfile(py):
        return None
    code = ("import json, torch; c = torch.cuda.is_available(); "
            "print(json.dumps({'torch': torch.__version__, 'cuda': c, 'gpu': torch.cuda.get_device_name(0) if c "
            "else None, 'free_mb': (torch.cuda.mem_get_info()[0] // 2**20) if c else None, "
            "'total_mb': (torch.cuda.mem_get_info()[1] // 2**20) if c else None}))")
    rc, out, err = run([py, "-c", code], 300)
    if rc != 0:
        r.add("FIX", "torch in .venv_svs", err[-300:],
              ".venv_svs\\Scripts\\python.exe -m pip install torch==2.4.1 --index-url "
              "https://download.pytorch.org/whl/cu121   (about 2.5 GB: ask first)")
        return None
    j = json.loads(out.splitlines()[-1])
    if not j["cuda"]:
        r.add("WARN", "CUDA", f"torch {j['torch']} sees no GPU: SVC runs on the CPU (very slow)",
              "update the NVIDIA driver; check `nvidia-smi` works")
        return j
    r.add("OK", "torch + CUDA", f"torch {j['torch']}, {j['gpu']}")
    if not skip_gpu:
        free = j["free_mb"]
        st = "OK" if free >= MIN_VRAM_MB else "WARN"
        r.add(st, "free VRAM", f"{free} MB of {j['total_mb']} MB (SVC needs about {MIN_VRAM_MB} MB)",
              "close games / browsers using the GPU, or stop the SVC server: "
              ".venv_svs\\Scripts\\python.exe workers\\svc_worker.py --stop")
    return j


def check_ffmpeg(r):
    exe = shutil.which("ffmpeg")
    if not exe:
        r.add("WARN", "ffmpeg", "not on PATH: no .mp3 output, prepare_voice reads only wav/flac",
              "winget install --id Gyan.FFmpeg -e   (no admin), then open a new terminal")
        return
    rc, out, _ = run([exe, "-version"], 30)
    r.add("OK", "ffmpeg", out.splitlines()[0][:70] if out else exe)


def check_seedvc(r):
    repo = os.environ.get("SEEDVC_DIR") or os.path.join(ROOT, "external", "seed-vc")
    if not os.path.isfile(os.path.join(repo, "inference.py")):
        r.add("FIX", "Seed-VC code", f"no inference.py in {repo}",
              "git clone https://github.com/Plachtaa/seed-vc external\\seed-vc   (GPL-3.0, test use)")
        return
    ck = os.path.join(repo, "checkpoints")
    dit = glob.glob(os.path.join(ck, "**", "*f0*44k*.pth"), recursive=True) + \
        glob.glob(os.path.join(ck, "**", "*uvit_whisper_base_f0_44k*"), recursive=True)
    need = {"Seed-VC SVC model (f0, 44 kHz)": dit,
            "CAMPPlus speaker model": glob.glob(os.path.join(ck, "**", "campplus_cn_common.bin"), recursive=True),
            "RMVPE pitch model": glob.glob(os.path.join(ck, "**", "rmvpe.pt"), recursive=True),
            "whisper-small (clarity check)": glob.glob(os.path.join(ck, "**", "models--openai--whisper-small"),
                                                        recursive=True)}
    for what, hits in need.items():
        if hits:
            r.add("OK", what, os.path.relpath(hits[0], ROOT)[:90])
        else:
            r.add("FIX", what, f"not found under {os.path.relpath(ck, ROOT)}",
                  "run one render with --renderer svc (Seed-VC downloads its models on first use; "
                  "whisper-small about 1 GB: ask first)")
    r.add("WARN", "Seed-VC weights licence", "not stated by the authors: TEST USE ONLY, do not publish outputs")


def check_disk(r):
    free = shutil.disk_usage(ROOT).free / 2 ** 30
    st = "OK" if free >= MIN_DISK_GB else "WARN"
    r.add(st, "free disk", f"{free:.1f} GB on the project drive (want >= {MIN_DISK_GB:g} GB)",
          "delete old renders in out\\ (out\\sweep, out\\bench, out\\cache\\svc are safe to delete)")


def check_env(r, skip):
    if skip:
        r.add("WARN", ".env", "skipped (--skip-env)")
        return
    p = os.path.join(ROOT, ".env")
    names = set()
    if os.path.isfile(p):
        with open(p, encoding="utf-8-sig") as f:
            for ln in f:
                ln = ln.strip()
                if ln and not ln.startswith("#") and "=" in ln:
                    k, v = ln.split("=", 1)
                    if v.strip():
                        names.add(k.replace("export ", "").strip())
    else:
        r.add("WARN", ".env", "no .env (all keys optional; defaults are used)",
              "copy .env.example .env   then fill in only what you need")
    for k, what in ENV_KEYS.items():
        if k in names or os.environ.get(k):
            r.add("OK", f".env {k}", "set")
        elif k in ("SVS_PYTHON", "SEEDVC_DIR"):
            r.add("OK", f".env {k}", f"not set, default used ({what})")
    if not (names & {"SVC_REF_WAV"}) and not os.environ.get("SVC_REF_WAV"):
        refs = sorted(os.path.basename(x)[:-8] for x in glob.glob(os.path.join(ROOT, "voices", "*_ref.wav")))
        r.add("WARN", "reference voice", f"SVC_REF_WAV not set; voices found: {', '.join(refs) or 'none'}",
              ".venv311\\Scripts\\python.exe tools\\prepare_voice.py --in input_voice_data\\me.wav --name me, "
              "then use --voice-name me")


def check_server(r):
    p = os.path.join(ROOT, "out", "svc_work", "server", "alive.json")
    try:
        with open(p, encoding="utf-8") as f:
            st = json.load(f)
        fresh = time.time() - float(st.get("beat", 0)) < 15
    except (OSError, ValueError):
        fresh = False
    r.add("OK", "SVC server", "running (models loaded, holds VRAM)" if fresh else "not running (starts with "
          "--svc-server start)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skip-env", action="store_true", help="do not read .env (key names only anyway)")
    ap.add_argument("--skip-gpu", action="store_true", help="do not query free VRAM")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    print(f"LyricSmith doctor - {ROOT}\n")
    r = Report()
    check_venvs(r)
    check_torch(r, a.skip_gpu)
    check_ffmpeg(r)
    check_seedvc(r)
    check_disk(r)
    check_env(r, a.skip_env)
    check_server(r)
    n_warn = sum(1 for s, *_ in r.rows if s == "WARN")
    print(f"\n{len(r.rows)} checks: {len(r.rows) - r.fix - n_warn} OK, {n_warn} WARN, {r.fix} FIX")
    return 1 if r.fix else 0


if __name__ == "__main__":
    sys.exit(main())
