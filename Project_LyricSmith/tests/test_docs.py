"""Docs builders and checks (docs/build_guide.py, guide_gen.py, check_guide.py), v3.10. No renders, no GPU.

   .venv311\\Scripts\\python.exe tests\\test_docs.py

Tests that draw a PDF need reportlab (.venv311 only) and print SKIP elsewhere.
"""
import contextlib, io, json, os, shutil, sys, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "docs"))
import build_guide as bg
import check_guide as cg
import guide_gen as gg


@contextlib.contextmanager
def patched(*items):
    """patched((obj, name, value), ...) sets attributes and puts the old ones back."""
    old = [(o, k, getattr(o, k)) for o, k, _ in items]
    try:
        for o, k, v in items:
            setattr(o, k, v)
        yield
    finally:
        for o, k, v in old:
            setattr(o, k, v)


@contextlib.contextmanager
def fake_root(snapshot=None):
    """temp project without out/: -> (root, path of its guide_numbers.json)."""
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "docs"))
    snap = os.path.join(d, "docs", "guide_numbers.json")
    if snapshot is not None:
        with open(snap, "w", encoding="utf-8") as f:
            json.dump(snapshot, f)
    try:
        with patched((bg, "ROOT", d), (bg, "EVAL", os.path.join(d, "out", "eval")), (bg, "NUMBERS", snap),
                     (gg, "ROOT", d), (gg, "HERE", os.path.join(d, "docs"))):
            yield d, snap
    finally:
        shutil.rmtree(d, ignore_errors=True)


def quiet(fn, *a, **k):
    """-> (result, printed text)"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# ---------- 1: numbers snapshot ----------
def test_numbers_come_from_snapshot_without_out():
    snap = {"made": "x", "numbers": {"en.world.err": "0.130", "ratings.final_ta.status": "32 of 56 rows rated"},
            "tables": {"bench": [], "_gen": {"ratings_final_ta": "SAVED"}}}
    with fake_root(snap) as (d, p):
        before = open(p, encoding="utf-8").read()
        (n, tables), out = quiet(bg.collect_numbers)
        assert open(p, encoding="utf-8").read() == before, "snapshot was overwritten"
    assert n["en.world.err"] == "0.130"
    assert n["ratings.final_ta.status"] == "32 of 56 rows rated"      # saved number wins
    assert n["ratings.final_en.status"].startswith(gg.NOT_MEASURED)   # new key is added on top
    assert tables["_gen"]["ratings_final_ta"] == "SAVED"
    assert "snapshot" in out


def test_numbers_written_when_a_result_exists():
    with fake_root({"made": "x", "numbers": {"old": "1"}, "tables": {}}) as (d, p):
        write(os.path.join(d, "out", "svc_work", "t1", "result.json"), json.dumps({"seconds": 2.0}))
        (n, _), out = quiet(bg.collect_numbers)
        saved = json.load(open(p, encoding="utf-8"))
    assert n["run.t1.seconds"] == "2.0" and saved["numbers"]["run.t1.seconds"] == "2.0"
    assert "result file" in out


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
