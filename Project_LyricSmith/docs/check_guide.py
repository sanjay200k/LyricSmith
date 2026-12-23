"""Checks for the guide and the other project docs (docs only; light: no renders, no GPU).

    .venv311\\Scripts\\python.exe docs\\check_guide.py            doc checks (about 1-2 min)
    .venv311\\Scripts\\python.exe docs\\check_guide.py --tests    + every tests\\test_*.py in .venv311 and .venv (3.14,
                                                               optional: a missing package = skipped)
                                                               + tools\\check_golden.py -> out\\docs\\test_results.json

Checks (any failure -> exit 1):
  1 flags     the flag table of the guide == the options of `sing_world.py --help`
  2 docflags  every --flag in the docs exists in some tool's --help (or a known sys.argv flag)
  3 commands  every python command in a ``` block of the guide and of HOW_IT_WORKS.md: script exists, every flag is in its --help,
              input files exist (else the text before the block must say "not run");
              sing_world commands are dry-run with --dump-syllables (no audio)
  4 refs      no old references (4.23-4.28, (11.4), A/B/C chapter numbers), every "chapter N" /
              "section N.M" exists, no placeholder names in commands, no `start ""`
  5 tables    no empty table cell
  6 english   no letters outside Latin, Tamil (examples) and the romanization marks
Run it after docs\\build_guide.py (it reads the expanded text the PDF was built from).
"""
import glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import guide_gen as gg  # noqa: E402

PY311 = os.path.join(ROOT, ".venv311", "Scripts", "python.exe")
PY314 = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
DOCS = ["docs/LyricSmith_Guide.md", "CLAUDE.md", "README.md", "docs/DECISIONS.md", "docs/CHANGELOG.md",
        "docs/NOTION_SYNC.md", "docs/HOW_IT_WORKS.md"]
# flags read from sys.argv (no argparse) or flags of other programs named in the text
ARGV_FLAGS = {"--make": "tools/check_golden.py", "--serve": "workers/svc_worker.py", "--stop": "workers/svc_worker.py",
              "--idle-min": "workers/svc_worker.py", "--semi-tone-shift": "Seed-VC's own inference.py flag",
              "--frames": "eval_voice.py", "--no-heavy-coda-hold": "argparse BooleanOptionalAction",
              "--tests": "docs/check_guide.py", "--no-dry": "docs/check_guide.py",
              "--mood": "not built (CLAUDE.md says so)", "--single-pass": "rejected flag (DECISIONS.md)",
              "--only-binary": "pip", "--python-version": "pip", "--platform": "pip"}
ENV = dict(os.environ, PYTHONIOENCODING="utf-8")
FAIL = []


def fail(check, msg):
    FAIL.append(f"[{check}] {msg}")


def run(cmd, timeout=180, py=PY311):
    r = subprocess.run([py] + cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, env=ENV)
    return r.returncode, r.stdout + r.stderr


HELP = {}


def help_of(target):
    """target = script path or '-m module' -> (flags set, help text) from --help in .venv311."""
    if target not in HELP:
        cmd = target.split() + ["--help"] if target.startswith("-m ") else [os.path.join(ROOT, target), "--help"]
        code, out = run(cmd)
        HELP[target] = (set(re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", out)), out, code)
    return HELP[target]


GUIDE = os.path.join(HERE, "LyricSmith_Guide.md")
HOW = os.path.join(HERE, "HOW_IT_WORKS.md")


def expanded(path):
    """a doc's text with every {{...}} filled in, as its PDF was built (build_guide.expand_numbers)."""
    import build_guide as bg
    nums, tables = bg.collect_numbers()
    with open(path, encoding="utf-8") as f:
        return bg.expand_numbers(f.read(), nums, tables)


FLAG_TITLE = "Every flag of sing_world.py"


def section(md, title):
    """text of the ### section with this title, whatever its number is; None if there is none."""
    m = re.search(r"^###[ \t]+(?:[\w.]+[ \t]+)?" + re.escape(title) + r"[ \t]*$(.*?)(?=^#{1,3} |\Z)",
                  md.replace("`sing_world.py`", "sing_world.py"), re.M | re.S)
    return m.group(1) if m else None


def check_flags(md):
    want = gg.help_flags()
    table = section(md, FLAG_TITLE)
    if table is None:
        fail("flags", f"no heading '### N.M {FLAG_TITLE}' in the guide, so the flag table cannot be checked")
        return
    got = {f for ln in table.splitlines() if ln.startswith("| `--") for f in re.findall(r"`(--[a-z0-9-]+)`", ln.split(" | ")[0])}
    if want != got:
        fail("flags", f"table vs --help differ: only in help {sorted(want - got)}, only in table {sorted(got - want)}")
    else:
        print(f"1 flags: OK ({len(got)} flags in the table = sing_world.py --help)")


def all_help_flags():
    targets = ["sing_world.py", "make_song.py", "delivery.py", "sing_voice.py", "fit_template.py", "eval_voice.py",
               "export.py", "-m lyricsmith.template_engine.analyze", "-m lyricsmith.template_engine.fit"]
    targets += [os.path.relpath(p, ROOT).replace("\\", "/") for p in sorted(glob.glob(os.path.join(ROOT, "tools", "*.py")))
                if "argparse" in open(p, encoding="utf-8").read()]
    flags = set()
    for t in targets:
        flags |= help_of(t)[0]
    return flags


def check_docflags():
    known = all_help_flags() | set(ARGV_FLAGS)
    bad = {}
    for d in DOCS:
        p = os.path.join(ROOT, d)
        if not os.path.isfile(p):
            fail("docflags", f"{d} missing"); continue
        txt = open(p, encoding="utf-8").read()
        if d.endswith("LyricSmith_Guide.md"):
            txt = re.sub(r"\{\{[^}]*\}\}", "", txt)
        for f in set(re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*[a-z0-9])", txt)):
            if f not in known:
                bad.setdefault(f, []).append(d)
    for f, ds in sorted(bad.items()):
        fail("docflags", f"{f} (in {', '.join(ds)}) is in no --help")
    if not bad:
        print(f"2 docflags: OK (every --flag in {len(DOCS)} docs exists in a --help or is a known sys.argv flag)")


FUTURE = ("input_voice_data\\me_", "voices\\me_", "--voice-name me")       # the owner's own voice: not recorded yet


def blocks(md):
    """``` code blocks with the 600 characters of text before each."""
    out, pos = [], 0
    for m in re.finditer(r"```[a-z]*\n(.*?)```", md, re.S):
        out.append((md[max(pos, m.start() - 600):m.start()], m.group(1)))
        pos = m.end()
    return out


def check_commands(md, dry=True, doc="LyricSmith_Guide.md"):
    n_ok, n_nr = 0, 0
    def fail(check, msg):                                # name the doc in every message
        globals()["fail"](check, f"{doc}: {msg}")
    for before, body in blocks(md):
        not_run = "not run" in before.lower()
        for ln in body.splitlines():
            ln = ln.strip()
            if re.match(r"start ['\"]{2}", ln):
                fail("commands", f"empty quotes after start: {ln}")
            m = re.match(r"\.(venv311|venv_svs|venv)\\Scripts\\python\.exe (.+)", ln)
            if not m:
                continue
            args = m.group(2).split()
            if args[0] == "-m":
                target, rest = "-m " + args[1], args[2:]
            else:
                target, rest = args[0].replace("\\", "/"), args[1:]
                if not os.path.isfile(os.path.join(ROOT, target)):
                    fail("commands", f"script not found: {target} in: {ln}"); continue
            if re.search(r"\b(FILE|FOLDER|TAG|NAME|PACK|SONG)\b|<[a-z]+>", " ".join(rest)) and not not_run:
                fail("commands", f"placeholder name in: {ln}")
            if target.endswith(("svc_worker.py", "check_golden.py", "check_guide.py", "build_guide.py")) or target.startswith("tests/"):
                n_ok += 1; continue
            flags, htxt, code = help_of(target)
            if target == "tools/ab_pack.py":                 # ab_pack passes any other flag on to sing_world
                flags = flags | help_of("sing_world.py")[0]
            for f in [a for a in rest if a.startswith("--")]:
                if f not in flags and f not in ARGV_FLAGS:
                    fail("commands", f"{f} not in `{target} --help`: {ln}")
            missing = []
            for k, a in enumerate(rest):
                prev = rest[k - 1] if k else ""
                looks = re.search(r"\.(txt|wav|json|mp3)$", a) or prev in ("--in", "--lyrics", "--job", "--score",
                                                                            "--template", "--compare", "--sweep")
                if looks and not a.startswith("-") and prev not in ("-o", "--out", "--db", "--tag") \
                        and not os.path.exists(os.path.join(ROOT, a.replace("\\", os.sep))):
                    missing.append(a)
            future = any(x in ln for x in FUTURE)
            if missing or future:
                if not_run:
                    n_nr += 1
                else:
                    fail("commands", f"input {missing or 'own voice'} does not exist and the text does not say "
                                     f"'not run': {ln}")
                continue
            if dry and target == "sing_world.py":
                code, out = run(["sing_world.py"] + rest + ["--dump-syllables"], timeout=300)
                if code:
                    fail("commands", f"dry run failed ({code}): {ln}\n      {out.strip().splitlines()[-1][:160]}")
                    continue
            n_ok += 1
    print(f"3 commands ({doc}): {n_ok} checked (--help flags + inputs; sing_world dry-run), {n_nr} marked 'not run'")


def check_refs(md):
    heads = set(re.findall(r"^#{2,3} (\d{1,2}(?:\.\d{1,2})?)[. ]", md, re.M))
    plain = re.sub(r"```.*?```", "", md, flags=re.S)
    plain = re.sub(r"`[^`]*`", "", plain)
    for pat, why in ((r"\b4\.2[3-8]\b", "old ref 4.23-4.28"), (r"\(11\.4\)", "old ref (11.4)"),
                     (r"(?<![\w/\\.-])[ABC]\d{1,2}(?:\.\d{1,2})?(?![\w%-])", "old A/B/C chapter number"),
                     (r"chapter 21|Phase 8 copies", "stale DECISIONS header")):
        for m in re.finditer(pat, plain):
            ctx = plain[max(0, m.start() - 40):m.end() + 20].replace("\n", " ")
            if why.startswith("old A/B/C") and re.search(r"column|columns|variant|pack|[A-G]-[A-G]|[A-G]/[A-G]|A4 = 69", ctx):
                continue
            fail("refs", f"{why}: ...{ctx}...")
    for m in re.finditer(r"\b(chapters?|section) (\d{1,2}(?:\.\d{1,2})?)\b", plain):
        if m.group(2) not in heads:
            fail("refs", f"'{m.group(0)}' points to no heading")
    print(f"4 refs: checked ({len(heads)} numbered headings)")


def check_tables(md):
    n = 0
    for ln in md.splitlines():
        if ln.startswith("|") and not re.fullmatch(r"\|(\s*:?-{2,}:?\s*\|)+", ln.strip()):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip())[1:-1]]
            n += 1
            if any(c == "" for c in cells[1:]) or (cells and cells[0] == "" and not ln.startswith("|  | variant")):
                fail("tables", f"empty cell: {ln[:120]}")
    print(f"5 tables: {n} rows checked")


def check_english(md):
    bad = set()
    for ch in md:
        o = ord(ch)
        if o < 0x250 or 0x0B80 <= o <= 0x0BFF or 0x1E00 <= o <= 0x1EFF or 0x2000 <= o <= 0x22FF or o in (0xB7, 0x200C, 0x200D):
            continue
        bad.add(ch)
    if bad:
        fail("english", f"letters outside Latin / Tamil / romanization: {''.join(sorted(bad))}")
    else:
        print("6 english: OK (only Latin text, Tamil examples and romanization marks)")


def own_modules():
    """names of our own Python modules: a missing one is a bug, never an environment problem."""
    out = {"lyricsmith", "text_frontend"}
    for d in (".", "tools", "workers", "docs", "tests"):
        out |= {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(ROOT, d, "*.py"))}
    return out


def test_outcome(venv, code, out):
    """-> (text for the table, failure message or None). code None = that Python does not exist.
    .venv (3.14) is optional: tests that stop only because an outside package is missing there are
    "skipped (env)". Everything else that does not pass is a failure, in both venvs."""
    optional = venv == ".venv"
    if code is None:
        return ("skipped (env: no Python)", None) if optional else ("no Python", f"{venv} not found")
    m = re.findall(r"(\d+)/(\d+) passed", out)
    skips = len(re.findall(r"\bSKIP\b", out))
    lost = [x.split(".")[0] for x in re.findall(r"^ModuleNotFoundError: No module named '([^']+)'", out, re.M)]
    env = optional and lost and not set(lost) & own_modules()
    names = ", ".join(sorted(set(lost)))
    if not m:
        if env:
            return f"skipped (env: no {names})", None
        return f"no result (exit {code})", f"no 'N/N passed' line (exit {code}): {out.strip()[-200:]}"
    a, b = map(int, m[-1])
    if a != b and env and len(lost) == b - a == len(re.findall(r"^FAIL ", out, re.M)):
        return f"{a}/{b} ({b - a} skipped, env: no {names})", None
    text = f"{a}/{b}" + (f" ({skips} skip)" if skips else "") + ("" if code == 0 else f" exit {code}")
    return text, (f"{a}/{b}, exit {code}" if a != b or code else None)


def run_tests():
    res = {"files": {}, "total": {}}
    tot = {".venv311": [0, 0, 0], ".venv": [0, 0, 0]}
    for p in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
        f = os.path.basename(p)
        res["files"][f] = {}
        for venv, py in ((".venv311", PY311), (".venv", PY314)):
            code, out = run([p], timeout=900, py=py) if os.path.isfile(py) else (None, "")
            res["files"][f][venv], problem = test_outcome(venv, code, out)
            m = re.findall(r"(\d+)/(\d+) passed", out)
            if m:
                tot[venv][0] += int(m[-1][0]); tot[venv][1] += int(m[-1][1])
                tot[venv][2] += len(re.findall(r"\bSKIP\b", out))
            if problem:
                fail("tests", f"{f} in {venv}: {problem}")
            print(f"   {f:28s} {venv:9s} {res['files'][f][venv]}")
    for venv, (a, b, s) in tot.items():
        res["total"][venv] = f"**{a}/{b}**" + (f" ({s} skip)" if s else "")
    code, out = run([os.path.join(ROOT, "tools", "check_golden.py")], timeout=900)
    res["golden"] = "SAME" if "SAME" in out and code == 0 else f"DIFFERENT / error (exit {code})"
    if res["golden"] != "SAME":
        fail("tests", "golden check: " + out.strip()[-300:])
    print("   golden:", res["golden"])
    import datetime
    res["date"] = datetime.date.today().isoformat()
    os.makedirs(os.path.dirname(gg.TEST_RESULTS), exist_ok=True)
    json.dump(res, open(gg.TEST_RESULTS, "w", encoding="utf-8"), indent=1)
    print("wrote", gg.TEST_RESULTS)


def main():
    if "--tests" in sys.argv:
        run_tests()
    md = expanded(GUIDE)
    check_flags(md)
    check_docflags()
    check_commands(md, dry="--no-dry" not in sys.argv)
    check_commands(expanded(HOW), dry="--no-dry" not in sys.argv, doc="HOW_IT_WORKS.md")
    check_refs(md)
    check_tables(md)
    check_english(md)
    if FAIL:
        print(f"\n{len(FAIL)} problem(s):")
        for f in FAIL:
            print("  " + f)
        sys.exit(1)
    print("\nall doc checks passed")


if __name__ == "__main__":
    main()
