"""Golden check: run the reference Tamil render and compare with golden/.

  .venv311\\Scripts\\python.exe tools\\check_golden.py          -> prints SAME or DIFFERENT
  .venv311\\Scripts\\python.exe tools\\check_golden.py --make   -> rewrites golden/ (only on purpose!)

Runs sing_world.py in a temp folder (committed outputs are never touched).
Compares score.json field by field, and the wav/mid/lrc/delivery files by SHA-256.
"""
import hashlib, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN = os.path.join(ROOT, "golden")
LYRICS = os.path.join(ROOT, "tests", "data", "tamil_one.txt")
ARGS = ["--lyrics", LYRICS, "--voice", "ta-IN-PallaviNeural", "--octave", "0",
        "--seed", "1", "--backing", "--onset-fix", "off", "--tag", "_golden",
        "--tamil-preset", "off", "--out-dir", "."]   # golden = old path, outputs in the temp cwd
HASHED = ["sing_world_golden.wav", "sing_world_golden.mid", "sing_world_golden.lrc",
          "delivery_golden.txt"]


def run(workdir):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "sing_world.py"), *ARGS],
                       cwd=workdir, env=env, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        print(p.stdout[-2000:], p.stderr[-2000:])
        sys.exit("DIFFERENT (pipeline crashed)")
    with open(os.path.join(workdir, "score_golden.json"), encoding="utf-8") as f:
        score = json.load(f)
    hashes = {}
    for name in HASHED:
        with open(os.path.join(workdir, name), "rb") as f:
            hashes[name] = hashlib.sha256(f.read()).hexdigest()
    return score, hashes


def diff(a, b, path="", out=None):
    """List of 'path: golden -> new' strings."""
    out = [] if out is None else out
    if type(a) != type(b):
        out.append(f"{path}: {a!r} -> {b!r}")
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {a.get(k, '<missing>')!r} -> {b.get(k, '<missing>')!r}")
            else:
                diff(a[k], b[k], f"{path}.{k}", out)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f"{path}: length {len(a)} -> {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append(f"{path}: {a!r} -> {b!r}")
    return out


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        score, hashes = run(tmp)
    if "--make" in sys.argv:
        os.makedirs(GOLDEN, exist_ok=True)
        with open(os.path.join(GOLDEN, "score.json"), "w", encoding="utf-8") as f:
            json.dump(score, f, ensure_ascii=False, indent=2)
        with open(os.path.join(GOLDEN, "hashes.json"), "w", encoding="utf-8") as f:
            json.dump(hashes, f, indent=2)
        print("golden written to", GOLDEN)
        sys.exit()
    with open(os.path.join(GOLDEN, "score.json"), encoding="utf-8") as f:
        g_score = json.load(f)
    with open(os.path.join(GOLDEN, "hashes.json"), encoding="utf-8") as f:
        g_hash = json.load(f)
    problems = diff(g_score, score, "score")
    problems += [f"{n}: sha256 changed" for n in HASHED if g_hash.get(n) != hashes[n]]
    if problems:
        print("DIFFERENT")
        print(*problems[:10], sep="\n")
        if len(problems) > 10:
            print(f"... and {len(problems) - 10} more")
        sys.exit(1)
    print("SAME")
