"""File contract between LyricSmith and heavy models in another venv (.venv_svs).

LyricSmith writes job.json and runs:   <SVS_PYTHON> workers/<worker>.py job.json
The worker writes out_wav and result.json ({"ok": bool, "error": str, "seconds": float, ...}).
LyricSmith never imports torch: the heavy venv stays separate.

Also: small WAV read/write + resample helpers (numpy; scipy if present).
"""
import json, os, subprocess, sys, time, wave
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKERS = os.path.join(ROOT, "workers")


def load_env():
    """Read .env (config.load_env) so SVS_PYTHON / SEEDVC_DIR / SVC_REF_WAV can live there."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    try:
        import config
        config.load_env()
    except ImportError:
        pass


def svs_python():
    """Path of the heavy venv's python (env SVS_PYTHON, else ROOT/.venv_svs). None if missing."""
    load_env()
    p = os.environ.get("SVS_PYTHON") or os.path.join(ROOT, ".venv_svs", "Scripts", "python.exe")
    return p if os.path.isfile(p) else None


# ---------- wav helpers ----------
def write_wav_mono(path, y, sr):
    """Mono float -> 24-bit PCM WAV (stdlib wave)."""
    y = np.clip(np.asarray(y, dtype=np.float64).ravel(), -1, 1)
    q = (y * (2 ** 23 - 1)).round().astype("<i4")
    raw = q.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(3); wf.setframerate(sr)
        wf.writeframes(raw)


def read_wav_mono(path):
    """WAV -> (mono float array, sr). soundfile if installed (any format), else stdlib PCM 16/24/32."""
    try:
        import soundfile as sf
        y, sr = sf.read(path, dtype="float64", always_2d=True)
        return y.mean(axis=1), sr
    except ImportError:
        pass
    with wave.open(path, "rb") as wf:
        ch, w, sr, n = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        b = np.frombuffer(wf.readframes(n), dtype=np.uint8)
    if w == 2:
        y = b.view("<i2").astype(np.float64) / 2 ** 15
    elif w == 3:
        b = b.reshape(-1, 3)
        q = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        q = np.where(q >= 2 ** 23, q - 2 ** 24, q)
        y = q.astype(np.float64) / (2 ** 23 - 1)
    elif w == 4:
        y = b.view("<i4").astype(np.float64) / 2 ** 31
    else:
        raise ValueError(f"{path}: {8 * w}-bit WAV not supported without soundfile")
    return y.reshape(-1, ch).mean(axis=1), sr


def resample(y, sr_in, sr_out):
    if sr_in == sr_out:
        return y
    try:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr_in), int(sr_out))
        return resample_poly(y, sr_out // g, sr_in // g)
    except ImportError:                                  # numpy-only fallback (linear)
        n = int(round(len(y) * sr_out / sr_in))
        return np.interp(np.arange(n) * sr_in / sr_out, np.arange(len(y)), y)


def fit_length(y, n):
    """Pad with zeros or cut so the converted vocal lines up with the score timeline."""
    return y[:n] if len(y) >= n else np.concatenate([y, np.zeros(n - len(y))])


# ---------- persistent worker (svc_worker.py --serve) ----------
SERVER_DIR = os.path.join(ROOT, "out", "svc_work", "server")
STALE_S = 15.0                    # same as svc_worker.STALE_S


def server_state(server_dir=SERVER_DIR):
    """alive.json of a running svc server (fresh heartbeat), else None."""
    try:
        with open(os.path.join(server_dir, "alive.json"), encoding="utf-8") as f:
            st = json.load(f)
    except (OSError, ValueError):
        return None
    return st if time.time() - float(st.get("beat", 0)) < STALE_S else None


def start_server(py, worker="svc_worker.py", server_dir=SERVER_DIR, wait_s=900, idle_min=30):
    """start `worker --serve` detached (keeps running after this render) and wait until its
    models are loaded. -> alive.json dict or None."""
    st = server_state(server_dir)
    if st:
        return st
    os.makedirs(server_dir, exist_ok=True)
    stale = os.path.join(server_dir, "stop")       # a 'stop' left from an old --stop with no server
    if os.path.exists(stale):                      # would make the new server exit right after loading
        os.remove(stale)
    log = open(os.path.join(server_dir, "server.log"), "a", encoding="utf-8")
    cmd = [py, "-u", os.path.join(WORKERS, worker), "--serve", "--idle-min", str(idle_min)]
    kw = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if os.name == "nt":
        # hidden console (NOT DETACHED_PROCESS: the venv launcher's child dies without a console);
        # break away from the caller's job object so the server outlives this render if allowed
        base = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            subprocess.Popen(cmd, creationflags=base | 0x01000000, **kw)     # CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(cmd, creationflags=base, **kw)
    else:
        subprocess.Popen(cmd, start_new_session=True, **kw)
    print(f"svc server starting (models load once, stays {idle_min} min after the last job)...")
    t0 = time.time()
    while time.time() - t0 < wait_s:
        st = server_state(server_dir)
        if st and st.get("ready"):
            print(f"svc server ready after {time.time() - t0:.0f} s (pid {st.get('pid')})")
            return st
        time.sleep(1.0)
    return None


def local_code_hash(worker="svc_worker.py"):
    """code_hash() of the worker file on disk now (what a fresh server would run)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("svc_worker_codehash", os.path.join(WORKERS, worker))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.code_hash()


def ensure_fresh_server(py, worker="svc_worker.py", server_dir=SERVER_DIR, expected=None, wait_s=1800,
                        start=None):
    """a running server whose code hash (alive.json "code") is not the code on disk is stopped (stop
    file, wait for it to exit, stop file removed) and started again: a job never runs on stale code.
    -> alive.json dict of the server to use, or None (no server running)."""
    st = server_state(server_dir)
    if not st:
        return None
    want = expected or local_code_hash(worker)
    if st.get("code") == want:
        return st
    print(f"server restarted: code changed (server {st.get('code') or 'no hash (older worker)'}, "
          f"files now {want})", flush=True)
    stop = os.path.join(server_dir, "stop")
    open(stop, "w").close()
    t0 = time.time()
    while server_state(server_dir) and time.time() - t0 < wait_s:
        time.sleep(1.0)
    if os.path.exists(stop):
        os.remove(stop)
    if server_state(server_dir):
        print("server did not stop in time; this job runs one-shot", flush=True)
        return None
    return (start or start_server)(py, worker, server_dir)


def run_on_server(job, workdir, timeout=1800, server_dir=SERVER_DIR):
    """hand job.json to the running server; same result dict as run_worker. None = no server."""
    if not server_state(server_dir):
        return None
    os.makedirs(workdir, exist_ok=True)
    job = dict(job, result_json=os.path.join(workdir, "result.json"))
    if os.path.exists(job["result_json"]):
        os.remove(job["result_json"])
    jp = os.path.join(workdir, "job.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    qdir = os.path.join(server_dir, "queue")
    os.makedirs(qdir, exist_ok=True)
    tp = os.path.join(qdir, f"{time.time():.6f}_{os.getpid()}.json")
    with open(tp + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"job": os.path.abspath(jp)}, f)
    os.replace(tp + ".tmp", tp)
    t0 = time.time()
    while time.time() - t0 < timeout:
        if os.path.exists(job["result_json"]):
            try:
                with open(job["result_json"], encoding="utf-8") as f:
                    res = json.load(f)
                res.setdefault("seconds", round(time.time() - t0, 1))
                return res
            except ValueError:
                pass                                         # being written
        if not server_state(server_dir):
            if os.path.exists(tp):
                os.remove(tp)
            return {"ok": False, "error": "svc server stopped before the job finished"}
        time.sleep(0.3)
    if os.path.exists(tp):
        os.remove(tp)
    return {"ok": False, "error": f"svc server: no result after {timeout} s"}


# ---------- running a worker ----------
def run_worker(worker, job, workdir, timeout=1800, server="auto"):
    """Write job.json in workdir, run the worker with the heavy venv's python, return result dict.
    server: "auto" = use a running svc server if there is one; "start" = start one if needed
    (it stays alive between renders); "off" = always a one-shot process.
    Never raises for worker failures: returns {"ok": False, "error": ...} instead."""
    py = job.get("python") or svs_python()
    if not py:
        return {"ok": False, "error": "SVS_PYTHON not set and .venv_svs not found"}
    if worker == "svc_worker.py" and server != "off":
        try:
            ensure_fresh_server(py, worker)              # never run a job on stale server code
        except Exception as e:                           # noqa: BLE001  (hash check must not kill a render)
            print(f"server code check skipped: {type(e).__name__}: {e}", flush=True)
        if server == "start":
            start_server(py, worker)
        res = run_on_server(job, workdir, timeout)
        if res is not None:
            return res
    os.makedirs(workdir, exist_ok=True)
    job = dict(job, result_json=os.path.join(workdir, "result.json"))
    jp = os.path.join(workdir, "job.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    t0 = time.time()
    try:
        p = subprocess.run([py, os.path.join(WORKERS, worker), jp], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"worker timed out after {timeout} s"}
    with open(os.path.join(workdir, "worker.log"), "w", encoding="utf-8") as f:
        f.write(p.stdout + "\n--- stderr ---\n" + p.stderr)
    try:
        with open(job["result_json"], encoding="utf-8") as f:
            res = json.load(f)
    except (OSError, ValueError):
        res = {"ok": False, "error": f"worker exit {p.returncode}, no result.json; see "
                                     f"{os.path.join(workdir, 'worker.log')}"}
    res.setdefault("seconds", round(time.time() - t0, 1))
    return res
