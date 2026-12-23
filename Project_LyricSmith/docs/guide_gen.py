"""Generated parts of the guide (docs only; imported by docs/build_guide.py and docs/check_guide.py).

Everything here is read from the code or from result files at build time, so a table cannot
disagree with its source:
  flags        sing_world.py / lyricsmith/main.py argparse calls (AST)        {{table:flags}}
  tools        `--help` usage line of every tool with argparse               {{table:tools}}
  tests        test_* functions per tests/test_*.py + out/docs/test_results.json  {{table:tests}}
  files        every code file: functions, line, arguments, docstring, callers  {{section:files}}
  ratings      out/ab/<pack>/ab.csv (+ key.json for blind packs)             ratings.* / {{table:ratings_X}}
  results      voice_consistency.csv, pack_columns.csv, check_recording, peaks  vc.* rec.* peak.* pack.*
"""
import ast, csv, glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PENDING = "ratings pending"
NOT_MEASURED = "not measured"

# venv each tool runs in (CLAUDE.md "Commands"; .venv_svs = torch)
TOOL_VENV = {"eval_svc": ".venv_svs", "bench_svc": ".venv_svs", "spk_pick": ".venv_svs",
             "sweep_svc": ".venv311 (prep / gate / report), .venv_svs (run)", "svc_worker": ".venv_svs",
             "check_recording": ".venv311 or .venv", "extract_patterns": "any", "doctor": "any"}


def cell(s, n=None):
    s = re.sub(r"\s+", " ", str(s)).strip().replace("|", "\\|")
    s = s.replace("{{", "{ {").replace("}}", "} }")      # a docstring must not look like a guide placeholder
    if n and len(s) > n:
        s = s[:n - 3].rstrip() + "..."
    return s or "-"


def md_table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows])


def _py():
    return sys.executable


# ---------------------------------------------------------------- flags (AST of lyricsmith/main.py)
def parser_flags(path=None):
    """[(flags, choices or metavar, argparse default, help)] in parser order, from the add_argument calls."""
    path = path or os.path.join(ROOT, "lyricsmith", "main.py")
    tree = ast.parse(open(path, encoding="utf-8").read())
    rows = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_argument"):
            continue
        names = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
        if not names or not names[0].startswith("--"):
            continue
        kw = {k.arg: k.value for k in node.keywords}
        def lit(k, d=None):
            try:
                return ast.literal_eval(kw[k]) if k in kw else d
            except ValueError:
                return "\x00" + ast.unparse(kw[k])
        action = lit("action")
        choices = lit("choices")
        if action == "store_true":
            vals = "switch"
        elif isinstance(choices, (list, tuple)):
            vals = " / ".join(map(str, choices))
        elif action is not None and "BooleanOptional" in str(action):
            vals = "switch (also --no-...)"
        else:
            t = lit("type")
            vals = {"int": "number", "float": "number"}.get(str(t), "text") if "type" in kw else "text"
            if "type" in kw:
                vals = {"int": "whole number", "float": "number"}.get(ast.unparse(kw["type"]), "text")
        default = lit("default")
        if action == "store_true" and default is None:
            default = False
        dshow = ("off" if default is False else "on" if default is True
                 else "unset (decided at run time, see text)" if default is None
                 else f"from code: `{default[1:]}`" if isinstance(default, str) and default.startswith("\x00")
                 else str(default))
        helps = lit("help", "") or ""
        rows.append((names, vals, dshow, helps, node.lineno))
    rows.sort(key=lambda r: r[4])
    return rows


def help_text(script="sing_world.py"):
    return subprocess.run([_py(), os.path.join(ROOT, script), "--help"], cwd=ROOT, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8")).stdout


def help_entries(text):
    """argparse --help 'options:' section -> [(flag spec, help text)] in print order."""
    sec = text.split("options:", 1)[-1]
    out = []
    for ln in sec.splitlines():
        m = re.match(r"^  (-\S.*?)(?:\s{2,}(\S.*))?$", ln)
        if m and not ln.startswith(" " * 6):
            out.append([m.group(1).strip(), (m.group(2) or "").strip()])
        elif out and ln.strip():
            out[-1][1] = (out[-1][1] + " " + ln.strip()).strip()
    return [(a, b) for a, b in out if not a.startswith("-h")]


def spec_flags(spec):
    return re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", spec)


def help_flags(script="sing_world.py"):
    """set of --flags in the options list of `<script> --help` (the check compares the table with this)."""
    return {f for spec, _ in help_entries(help_text(script)) for f in spec_flags(spec)}


def flags_table():
    """one row per option of `sing_world.py --help`; argparse default from the add_argument calls."""
    defaults, kinds = {}, {}
    for f in ("lyricsmith/main.py", "delivery.py"):
        for names, vals, dshow, helps, _ in parser_flags(os.path.join(ROOT, f)):
            for nm in names:
                defaults[nm], kinds[nm] = dshow, vals
    rows = []
    for spec, helps in help_entries(help_text()):
        fl = spec_flags(spec)
        m = re.search(r"\{([^}]*)\}", spec)
        vals = (" / ".join(m.group(1).split(",")) if m else
                "switch" if re.fullmatch(r"(--[a-z0-9-]+)(, --[a-z0-9-]+)*", spec) else
                kinds.get(fl[0], "text"))
        rows.append([" / ".join(f"`{x}`" for x in fl), vals, defaults.get(fl[0], "see text"),
                     helps or "(no help text)"])
    return md_table(["Flag", "Values", "argparse default", "What it does (from --help)"], rows), len(rows)


# ---------------------------------------------------------------- tools (--help usage lines)
def tool_scripts():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "tools", "*.py"))) + [os.path.join(ROOT, "workers", "svc_worker.py")]:
        src = open(p, encoding="utf-8").read()
        name = os.path.splitext(os.path.basename(p))[0]
        doc = (ast.get_docstring(ast.parse(src)) or "").strip().splitlines()
        out.append((name, os.path.relpath(p, ROOT).replace("\\", "/"), "argparse" in src, doc[0] if doc else ""))
    return out


def tool_usage(rel):
    r = subprocess.run([_py(), os.path.join(ROOT, rel), "--help"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=120, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    txt = r.stdout
    m = re.search(r"usage:(.*?)(\n\s*\n|$)", txt, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else None


def tools_table():
    rows = []
    for name, rel, has_ap, doc in tool_scripts():
        venv = TOOL_VENV.get(name, ".venv311")
        if has_ap:
            u = tool_usage(rel)
            usage = f"`{u}`" if u else "usage not printed (needs its venv)"
        elif name == "svc_worker":
            usage = "`svc_worker.py JOB.json` / `--serve [--idle-min 30]` / `--stop` (reads sys.argv)"
        elif name == "check_golden":
            usage = "`check_golden.py [--make]` (reads sys.argv)"
        else:
            usage = "no command-line flags (imported by other tools)"
        rows.append([f"`{rel}`", venv, cell(doc, 120) if doc else "(no docstring)", usage])
    return md_table(["Tool", "venv", "What it is (docstring)", "Usage (from --help)"], rows)


# ---------------------------------------------------------------- tests
TEST_RESULTS = os.path.join(ROOT, "out", "docs", "test_results.json")


def test_files():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py"))):
        t = ast.parse(open(p, encoding="utf-8").read())
        n = sum(1 for x in t.body if isinstance(x, ast.FunctionDef) and x.name.startswith("test_"))
        out.append((os.path.basename(p), n))
    return out


def tests_table():
    res = {}
    if os.path.isfile(TEST_RESULTS):
        res = json.load(open(TEST_RESULTS, encoding="utf-8"))
    rows, tot = [], 0
    for f, n in test_files():
        tot += n
        r = res.get("files", {}).get(f, {})
        rows.append([f"`{f}`", str(n), r.get(".venv311", "not run"), r.get(".venv", "not run")])
    rows.append(["**Total**", f"**{tot}**", res.get("total", {}).get(".venv311", "not run"),
                 res.get("total", {}).get(".venv", "not run")])
    return md_table(["File", "Tests", ".venv311 (3.11)", ".venv (3.14)"], rows), res


# ---------------------------------------------------------------- files: functions, callers (AST)
CODE_GROUPS = [("Entry point", ["sing_world.py"]),
               ("lyricsmith package", ["lyricsmith/*.py", "lyricsmith/renderers/*.py",
                                       "lyricsmith/template_engine/*.py"]),
               ("SVC worker (.venv_svs)", ["workers/*.py"]),
               ("Tools", ["tools/*.py"]),
               ("Older scripts and helpers", ["make_song.py", "delivery.py", "sing_voice.py", "fit_template.py",
                                              "export.py", "eval_voice.py", "config.py", "expression.py",
                                              "text_frontend/*.py"])]


def code_files():
    seen, out = set(), []
    for g, pats in CODE_GROUPS:
        for pat in pats:
            for p in sorted(glob.glob(os.path.join(ROOT, pat))):
                rel = os.path.relpath(p, ROOT).replace("\\", "/")
                if rel not in seen:
                    seen.add(rel); out.append((g, rel))
    return out


def mod_of(rel):
    return rel[:-3].replace("/", ".")


def _defs(tree):
    """[(qualname, node)] top-level functions and class methods."""
    out = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append((n.name, n))
        elif isinstance(n, ast.ClassDef):
            out.append((n.name, n))
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append((f"{n.name}.{m.name}", m))
    return out


def _aliases(tree, known):
    """name -> module rel for `import x as y`, `from pkg import mod as y`; func name -> rel for
    `from mod import f`. known = {module dotted: rel}."""
    mods, funcs = {}, {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name in known:
                    mods[a.asname or a.name] = known[a.name]
        elif isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names:
                full = f"{n.module}.{a.name}"
                if full in known:
                    mods[a.asname or a.name] = known[full]
                elif n.module in known:
                    funcs[a.asname or a.name] = (known[n.module], a.name)
    return mods, funcs


def _enclosing(tree):
    """line -> enclosing function name (for 'called from file:line function')."""
    spans = []
    for q, n in _defs(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            spans.append((n.lineno, n.end_lineno, q.split(".")[-1]))
    def at(line):
        best = None
        for a, b, q in spans:
            if a <= line <= b and (best is None or a >= best[0]):
                best = (a, q)
        return best[1] if best else "main"
    return at


def call_sites(files):
    """{(rel, name): ['file:line caller', ...]} resolved through imports; unique names also by bare name."""
    known = {mod_of(r): r for _, r in files}
    trees = {r: ast.parse(open(os.path.join(ROOT, r), encoding="utf-8").read()) for _, r in files}
    test_files_ = [os.path.relpath(p, ROOT).replace("\\", "/") for p in glob.glob(os.path.join(ROOT, "tests", "*.py"))]
    for r in test_files_:
        trees[r] = ast.parse(open(os.path.join(ROOT, r), encoding="utf-8").read())
    owners = {}
    for _, r in files:
        for q, n in _defs(trees[r]):
            owners.setdefault(q.split(".")[-1], set()).add(r)
    sites, values = {}, set()
    for r, t in trees.items():
        mods, funcs = _aliases(t, known)
        at = _enclosing(t)
        for n in ast.walk(t):
            if isinstance(n, ast.Call):
                f, target = n.func, None
                if isinstance(f, ast.Name):
                    if f.id in funcs:
                        target = funcs[f.id]
                    elif f.id in owners and (r in owners[f.id] or len(owners[f.id]) == 1):
                        target = (r if r in owners[f.id] else next(iter(owners[f.id])), f.id)
                elif isinstance(f, ast.Attribute):
                    if isinstance(f.value, ast.Name) and f.value.id in mods:
                        target = (mods[f.value.id], f.attr)
                    elif isinstance(f.value, ast.Name) and f.value.id == "self":
                        target = None                     # methods: listed without callers
                if target:
                    sites.setdefault(target, []).append(f"{r}:{n.lineno} {at(n.lineno)}")
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in owners:
                values.add(n.id)
            elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and n.attr in owners:
                values.add(n.attr)
    return sites, values, trees


def old_descriptions(md_text):
    """hand-written 'What it does' cells of the previous guide's file tables: {(rel, func): text}."""
    out, cur = {}, None
    for ln in md_text.splitlines():
        m = re.match(r"#{3,4} .*?`([\w/.]+\.py)`", ln)
        if m:
            cur = m.group(1); continue
        m = re.match(r"\| `([\w.]+)` :\d+ \|", ln)
        if m and cur:
            cells = [c.strip() for c in ln.strip().strip("|").split(" | ")]
            if len(cells) >= 4:
                out[(cur, m.group(1))] = cells[3]
    return out


def first_sentence(doc, n=170):
    if not doc:
        return None
    s = re.sub(r"\s+", " ", doc.strip())
    m = re.match(r"(.+?[.!?])(\s|$)", s)
    s = m.group(1) if m and len(m.group(1)) > 25 else s
    return cell(s, n)


FUNC_NOTES = os.path.join(HERE, "func_notes.json")


def files_section(sec_no):
    """markdown for the appendix 'Every code file': one ### per file with a function table."""
    files = code_files()
    sites, values, trees = call_sites(files)
    old = {}
    if os.path.isfile(FUNC_NOTES):
        for k, v in json.load(open(FUNC_NOTES, encoding="utf-8"))["notes"].items():
            r, f = k.split("::", 1)
            old[(r, f)] = v
    parts, k, group = [], 0, None
    nfunc = 0
    for g, rel in files:
        t = trees[rel]
        defs = _defs(t)
        lines = len(open(os.path.join(ROOT, rel), encoding="utf-8").read().splitlines())
        mod_doc = first_sentence(ast.get_docstring(t), 260) or "(no module docstring)"
        k += 1
        if g != group:
            group = g
        nf = sum(1 for _, n in defs if not isinstance(n, ast.ClassDef))
        nfunc += nf
        parts.append(f"#### {k}. `{rel}` ({nf} functions, {lines} lines)\n")
        parts.append(f"Group: {g}. {mod_doc}\n")
        if not defs:
            parts.append("No functions: " + ("a thin wrapper / package marker." if lines < 60 else "module-level code only.") + "\n")
            continue
        rows = []
        for q, n in defs:
            name = q.split(".")[-1]
            if isinstance(n, ast.ClassDef):
                rows.append([f"`{q}` :{n.lineno}", "class", first_sentence(ast.get_docstring(n)) or "(no docstring)", "-"])
                continue
            try:
                args = ast.unparse(n.args)
            except Exception:
                args = "?"
            what = first_sentence(ast.get_docstring(n)) or old.get((rel, q)) or old.get((rel, name)) or "(no docstring)"
            if "." in q:
                calls = "method (called on the object)"
            else:
                s = sites.get((rel, name), [])
                s = [x for x in s if not x.startswith(f"{rel}:{n.lineno} ")]
                if s:
                    calls = ", ".join(f"`{x}`" for x in s[:4]) + (f" (+{len(s) - 4} more)" if len(s) > 4 else "")
                elif name == "main":
                    calls = "the `__main__` block"
                elif name in values:
                    calls = "used as a value (passed or picked), or through a re-export"
                else:
                    calls = "no caller found by the AST scan"
            rows.append([f"`{q}` :{n.lineno}", f"`{cell(args, 90)}`" if args else "-", what, calls])
        parts.append(md_table(["Function :line", "Arguments", "What it does (docstring)", "Called from"], rows) + "\n")
    head = (f"Generated from the code at build time (Python `ast`): {len(files)} files, {nfunc} functions. "
            "\"What it does\" is the first sentence of the function's docstring; where a function has none, the "
            "hand-written text of guide v3.6 (`docs/func_notes.json`) is used, else \"(no docstring)\". \"Called from\" lists real "
            "call sites `file:line function`, resolved through the imports (tests included); line numbers are the "
            "current ones.\n")
    return head + "\n" + "\n".join(parts), len(files), nfunc


# ---------------------------------------------------------------- decisions (docs/DECISIONS.md)
def decisions_table():
    rows = []
    for ln in open(os.path.join(HERE, "DECISIONS.md"), encoding="utf-8"):
        if re.match(r"\| 20\d\d-", ln):
            c = [x.strip() for x in ln.strip().strip("|").split(" | ")]
            rows.append(c[:5] + [""] * (5 - len(c)))
    rows = [[r[0], r[1], r[2], r[3], r[4] or "-"] for r in rows]
    return "\n".join(["| Date | Phase | Decision | Why | Undo |", "|---|---|---|---|---|"]
                     + ["| " + " | ".join(r) + " |" for r in rows])


# ---------------------------------------------------------------- ratings
RATE_COLS = ("natural", "clear", "voice", "clear_important", "clear_all", "rhythm_ok", "robotic", "voice_ok")


NO_RATING = ("", "-", "n/a", "na", "none", "skip", "skipped")      # typed on purpose: no rating, no warning


def parse_rating(cell_text):
    """one 1-5 cell typed by hand -> (value or None, readable?). "4", "3.5/5" -> 3.5, "3-4" -> 3.5 (mean);
    n/a, skip or empty -> (None, True); anything else or outside 1-5 -> (None, False)."""
    x = str(cell_text or "").strip().lower()
    if x in NO_RATING:
        return None, True
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:\s*-\s*(\d+(?:\.\d+)?))?(?:\s*/\s*5)?", x)
    if not m:
        return None, False
    vals = [float(v) for v in m.groups() if v is not None]
    if not all(1 <= v <= 5 for v in vals):
        return None, False
    return sum(vals) / len(vals), True


def parse_yes_no(cell_text):
    """voice_ok cell -> (100.0 yes / 0.0 no / None, readable?)."""
    x = str(cell_text or "").strip().lower()
    if x in NO_RATING:
        return None, True
    if x in ("yes", "y", "1", "true"):
        return 100.0, True
    return (0.0, True) if x in ("no", "n", "0", "false") else (None, False)


def test_counts(n):
    """tests.total / tests.files now; tests.v1 = test functions at git tag v1-working (before the refactor)."""
    tf = test_files()
    n["tests.total"] = str(sum(k for _, k in tf)); n["tests.files"] = str(len(tf))
    try:
        names = subprocess.run(["git", "ls-tree", "-r", "--name-only", "v1-working"], cwd=ROOT, capture_output=True,
                               text=True, timeout=20).stdout.split()
        tot = 0
        for nm in names:
            if nm.startswith("tests/test_") and nm.endswith(".py"):      # ls-tree paths are relative to ROOT
                src = subprocess.run(["git", "show", f"v1-working:./{nm}"], cwd=ROOT, capture_output=True,
                                     text=True, encoding="utf-8", timeout=20).stdout
                tot += sum(1 for x in ast.parse(src).body if isinstance(x, ast.FunctionDef) and x.name.startswith("test_"))
        if tot:
            n["tests.v1"] = str(tot)
    except Exception:
        pass


# every listening pack named in the docs; a new pack goes here, then {{ratings.<pack>.status}} works
PACKS = ("ab_ta", "ab_en", "abl_ta", "abl_en", "focus_ta", "focus_en", "focus_ta2", "focus_en2",
         "final_ta", "final_en", "pattern_xfer")


def ratings(n, tables):
    """per pack and variant: mean of every rating column (voice_ok = % yes) -> n['ratings.<pack>.<V>.<col>'].
    Returns the list of rating files read."""
    src = []
    for tag in PACKS:
        d = os.path.join(ROOT, "out", "ab", tag)
        p = os.path.join(d, "ab.csv")
        if not os.path.isfile(p):
            n[f"ratings.{tag}.status"] = NOT_MEASURED + " (pack not built)"
            continue
        src.append(p)
        key = {}
        kp = os.path.join(d, "key.json")
        if os.path.isfile(kp):
            key = json.load(open(kp, encoding="utf-8")).get("key", {})
        with open(p, encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            rows, at = [], []                         # at = line number of each row in the file
            for r in rd:
                rows.append(r); at.append(rd.line_num)
        if not {"line", "stage"} <= set(rd.fieldnames or []):
            print(f"WARN: ratings {tag}: old pack format, skipped (ab.csv has no `line` / `stage` column)")
            n[f"ratings.{tag}.status"] = NOT_MEASURED + " (old format)"
            continue
        cols = [c for c in RATE_COLS if rows and c in rows[0]]
        agg, rated, bad = {}, 0, []
        for r, ln in zip(rows, at):
            v = key.get(f"{r['line']}|{r['stage']}", r["stage"])
            any_ = False
            for c in cols:
                val, ok = (parse_yes_no if c == "voice_ok" else parse_rating)(r.get(c))
                if not ok:
                    bad.append(f"line {ln} {c} {(r.get(c) or '').strip()!r}")
                if val is None:
                    continue
                any_ = True
                agg.setdefault(v, {}).setdefault(c, []).append(val)
            rated += any_
        if bad:
            print(f"WARN: ratings {tag}: {len(bad)} cell(s) not readable as 1-5 (or yes / no), skipped: "
                  + "; ".join(bad))
        n[f"ratings.{tag}.rows"] = str(len(rows))
        n[f"ratings.{tag}.rated"] = str(rated)
        n[f"ratings.{tag}.status"] = (f"{rated} of {len(rows)} rows rated" if rated else PENDING)
        variants = sorted({key.get(f"{r['line']}|{r['stage']}", r["stage"]) for r in rows})
        body = []
        for v in variants:
            line = [v]
            for c in cols:
                xs = agg.get(v, {}).get(c, [])
                if xs:
                    m = sum(xs) / len(xs)
                    n[f"ratings.{tag}.{v}.{c}"] = f"{m:.2f}" if c != "voice_ok" else f"{m:.0f}"
                    n[f"ratings.{tag}.{v}.{c}_n"] = str(len(xs))
                    line.append((f"{m:.2f}" if c != "voice_ok" else f"{m:.0f} % yes") + f" (n {len(xs)})")
                else:
                    line.append(PENDING)
            body.append(line)
        tables[f"ratings_{tag}"] = md_table(["variant"] + [c + (" (1-5)" if c != "voice_ok" else "") for c in cols], body)
    return src


# ---------------------------------------------------------------- other results
def results(n, tables):
    """voice check, pack columns, recording check, peaks ... Returns the list of files under out/ read."""
    src = []
    ear = os.path.join(HERE, "owner_ear.json")       # owner listening notes without a rating file (v3.9)
    if os.path.isfile(ear):
        for e in json.load(open(ear, encoding="utf-8")).get("notes", []):
            for k in ("text", "date", "source"):
                n[f"ear.{e['key']}.{k}"] = e[k]
    vc = os.path.join(ROOT, "out", "diag", "voice_consistency.csv")
    if os.path.isfile(vc):
        src.append(vc)
        allr = list(csv.DictReader(open(vc, encoding="utf-8-sig")))
        bad = lambda r: (r.get("suspect") or "").strip() not in ("", "0", "no", "False")
        n["vc.all_rows"] = str(len(allr)); n["vc.all_suspect"] = str(sum(map(bad, allr)))
        n["vc.packs"] = ", ".join(sorted({r["pack"] for r in allr}))
        rows = [r for r in allr if r["pack"] == "final_ta"]          # the current-code pack
        n["vc.rows"] = str(len(rows)); n["vc.suspect"] = str(sum(map(bad, rows)))
        n["vc.lines"] = str(sum(1 for r in rows if r.get("level") == "line"))
        n["vc.chunks"] = str(sum(1 for r in rows if r.get("level") == "chunk"))
    pc = os.path.join(ROOT, "out", "diag", "pack_columns.csv")
    if os.path.isfile(pc):
        src.append(pc)
        rows = list(csv.DictReader(open(pc, encoding="utf-8-sig")))
        for r in rows:
            if r["pack"] == "final_ta":
                n[f"pack.final_ta.{r['line']}.{r['a']}-{r['b']}"] = f"{100 * float(r['rel_rms_diff']):.2f}"
        ft = [r for r in rows if r["pack"] == "final_ta"]
        n["pack.final_ta.pairs"] = str(len(ft))
        n["pack.final_ta.under1"] = str(sum(1 for r in ft if float(r["rel_rms_diff"]) < 0.01))
    rc = os.path.join(ROOT, "out", "diag", "check_recording_test2.json")
    if os.path.isfile(rc):
        src.append(rc)
        txt = open(rc, encoding="utf-8").read()
        d = json.loads(txt[txt.index("\n{") + 1:] if not txt.lstrip().startswith("{") else txt)
        for k in ("voice_length_s", "peak_dbfs", "clip_pct", "noise_floor_dbfs", "snr_db", "echo_ms", "rms_dbfs"):
            n[f"rec.test2.{k}"] = str(d[k])
        n["rec.test2.result"] = "PASS" if d["ok"] else "FAIL"
        n["rec.test2.failed"] = ", ".join(k for k, ok in d["checks"].items() if not ok)
    info = os.path.join(ROOT, "voices", "test2_info.json")
    if os.path.isfile(info):
        d = json.load(open(info, encoding="utf-8"))
        n["rec.test2.source_clip_pct"] = str(d["source"]["clipped_frames_pct"])
        n["rec.test2.source_peak_dbfs"] = str(d["source"]["peak_dbfs"])
    try:
        import numpy as np, soundfile as sf
        for v in "BCDEFG":
            for f, short in (("svc_clarity", "clarity"), ("svc_final", "final")):
                p = os.path.join(ROOT, "out", "svc_work", f"final_ta_{v}", f + ".wav")
                if os.path.isfile(p):
                    y, _ = sf.read(p, always_2d=True)
                    a = np.abs(y)
                    n[f"peak.final_ta_{v}.{short}"] = f"{a.max():.3f}"
                    n[f"peak.final_ta_{v}.{short}_full"] = str(int((a >= 0.9999).sum()))
            p = os.path.join(ROOT, "out", f"final_ta_{v}", f"sing_world_final_ta_{v}.wav")
            if os.path.isfile(p):
                y, _ = sf.read(p, always_2d=True)
                n[f"peak.final_ta_{v}.output"] = f"{np.abs(y).max():.3f}"
    except ImportError:
        pass
    kp = os.path.join(ROOT, "out", "ab", "final_ta", "key.json")
    if os.path.isfile(kp):
        src.append(kp)
        k = json.load(open(kp, encoding="utf-8"))
        if k.get("f_pick"):
            n["final.final_ta.f_why"] = k["f_pick"]["why"]
        body = []
        for v, desc in sorted((k.get("variants") or {}).items()):
            m = (k.get("metric_summary") or {}).get(v, {})
            name = re.sub(r"\s*\[.*?\]\s*", " ", desc).replace(" tag final_ta_" + v, "").strip()
            body.append([v, name] + [str(m.get(c, "-")) if m else "reference (no metric)" for c in
                                      ("dtw", "burst_kept_pct", "vuv_flips", "spk_sim", "f0_err_st_abs",
                                       "level_jump_db", "fallback_chunks")])
        tables["final_ta_named"] = md_table(["", "variant", "word DTW", "bursts kept %", "V/UV flips", "voice match",
                                             "pitch error st", "level jump dB", "fallback chunks"], body)
    for tag in ("final_ta", "focus_ta"):
        p = os.path.join(ROOT, "out", "diag", tag, "stage_means.json")
        if os.path.isfile(p):
            src.append(p)
            d = json.load(open(p, encoding="utf-8"))
            names = {"S0w": "S0w same TTS through WORLD, nothing changed", "S1": "S1 WORLD stretch + pitch",
                     "S2": "S2 + expression", "S3": "S3 Seed-VC", "S4": "S4 + onset blend + clarity mix"}
            body = [[names[s], str(d[s]["dtw"]), f"{d[s]['burst_kept_pct']} % of {d[s]['burst_words']} words",
                     str(d[s]["vuv_flips"])] for s in ("S0w", "S1", "S2", "S3", "S4") if s in d]
            tables[f"stages_{tag}"] = md_table(["stage", "word distance to the TTS (lower = closer)",
                                                "consonant burst kept", "voiced/unvoiced flips"], body)
    return src
