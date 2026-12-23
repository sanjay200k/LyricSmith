"""Phase-0 diagnosis (read only): why two voices, why pack columns sound the same, stale results.

  .venv311\\Scripts\\python.exe tools\\diag_voice.py --packs focus_ta focus_en focus_ta2 [--spk]

Reads finished renders (out\\svc_work\\<pack>_<X>\\) and packs (out\\ab\\<pack>\\); changes nothing else.
Writes out\\diag\\voice_consistency.csv (per line AND per SVC chunk), out\\diag\\pack_columns.csv and
out\\diag\\phase0_report.txt (sections a-g, numbers, plain English).
 a) voice consistency   b) TTS voice   c) stale server   d) cache key   e) pack columns
 f) raw source really raw?   g) audio scan (peaks, chunk level jumps, overlaps, mask edges)
"""
import argparse, csv, glob, hashlib, json, math, os, subprocess, sys, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "workers"))
from lyricsmith.renderers import job as jb          # noqa: E402
import voice_check as vc                            # noqa: E402

SR = 44100
WORK = os.path.join(ROOT, "out", "svc_work")
DIAG = os.path.join(ROOT, "out", "diag")
LEVEL_JUMP_DB = 3.0          # chunk level offset change (SVC vs its source) that counts as a jump
F0_ERR_ST = 5.0


def sha_audio(path):
    y, sr = jb.read_wav_mono(path)
    return hashlib.sha256(np.asarray(y, np.float32).tobytes()).hexdigest()[:16], y, sr


def db(x):
    x = np.asarray(x, np.float64)
    return 10 * math.log10(float(np.mean(x ** 2)) + 1e-12) if len(x) else -120.0


def columns(pack):
    out = []
    for d in sorted(glob.glob(os.path.join(WORK, pack + "_*"))):
        col = os.path.basename(d)[len(pack) + 1:]
        if len(col) == 1:
            out.append((col, os.path.basename(d)))
    return out


def load_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def median_f0(y, sr):
    return vc.median_f0(y, sr) if len(y) > sr // 10 else 0.0


# ---------- a) per line + per chunk ----------
def line_plan_hz(line, octave, semitone):
    """planned pitch of one score line (Hz): median note, weighted by the sung time, moved by the render's
    --octave and SVC semitones. None if the render did not store its octave (then nothing is guessed)."""
    syl = [(s["note"], s["dur_s"] * s.get("gate", 1.0)) for s in line.get("syllables", []) if s.get("note") is not None]
    if octave is None or not syl:
        return None
    syl.sort()
    half, t = sum(d for _, d in syl) / 2, 0.0
    for note, d in syl:
        t += d
        if t >= half:
            break
    return 440.0 * 2 ** ((note - 69 + 12 * octave + semitone) / 12)


def f0_error(f0, plan_hz):
    """semitones between the sung median pitch and the plan; None if one is unknown."""
    return round(12 * math.log2(f0 / plan_hz), 2) if f0 and plan_hz else None


def consistency(pack, cols, spk, rep):
    """v3.10: every column is compared with ITS OWN score. Before, all columns were compared with the WORLD
    vocal of column B, which is another song for the English half (D-F) of a pattern_xfer pack."""
    rows, chunk_rows = [], []
    for col, tag in cols:
        wd = os.path.join(WORK, tag)
        if not os.path.isfile(os.path.join(wd, "render.json")):
            rep.append(f"  {pack} {col}: no render.json (render did not finish) -> skipped")
            continue
        lr, mf, ms = vc.check_render(tag, spk, col)
        rj, res = load_json(os.path.join(wd, "render.json")), load_json(os.path.join(wd, "result.json"))
        semi = float(rj.get("semitone") or 0)
        y, sr = jb.read_wav_mono(os.path.join(wd, "svc_final.wav"))
        score = [ln for ln in load_json(os.path.join(ROOT, "out", tag, f"score_{tag}.json")) or [] if ln.get("syllables")]
        if rj.get("octave") is None:
            rep.append(f"  {pack} {col}: octave not stored in render.json -> pitch error not measured")
        for r, ln in zip(lr, score):                    # same lines, same order (voice_check.check_render)
            e = line_plan_hz(ln, rj.get("octave"), semi)
            r["f0_exp"] = round(e, 1) if e else None
            r["f0_err_st"] = f0_error(r["f0"], e)
            r.update(pack=pack, level="line", tag=tag)
        rows += lr
        first = [c for c in res.get("chunks", []) if not c.get("retry_line") and not c.get("gate_retry")]
        gate = {(g["start_s"], g["end_s"]): g for g in (res.get("gate") or [])}
        items = []
        for c in first:
            a, b = c["start_s"], c["end_s"]
            g = gate.get((a, b), {})
            chunk_rows.append({"pack": pack, "level": "chunk", "column": col, "tag": tag, "chunk": c["chunk"],
                               "line": "", "path": g.get("path", "svc (no gate: before voice-1)"),
                               "ref": os.path.basename(rj.get("ref_wav") or ""),
                               "seed": (res.get("seed") or 0) + int(round(a * SR)), "steps": c.get("steps"),
                               "tts_voice": rj.get("tts_voice") or rj.get("voice"), "semitone": semi,
                               "f0": round(median_f0(y[int(a * sr):int(b * sr)], sr), 1),
                               "gate_spk": g.get("spk"), "gate_f0": g.get("f0"), "gate_exp_f0": g.get("exp_f0"),
                               "spk": None, "_a": a, "_b": b})
            items.append((os.path.join(wd, "svc_final.wav"), a, b))
        if spk and items and rj.get("ref_wav"):
            for r, v in zip(chunk_rows[-len(items):], vc.speaker_sims(items, rj["ref_wav"])):
                r["spk"] = None if v is None else round(v, 3)
        cr = [r for r in chunk_rows if r["tag"] == tag]
        for k, r in enumerate(cr):                      # consecutive chunks: speaker drop / pitch jump
            why = []
            if k and r["spk"] is not None and cr[k - 1]["spk"] is not None and cr[k - 1]["spk"] - r["spk"] > vc.SPK_DROP:
                why.append(f"speaker drop {cr[k - 1]['spk'] - r['spk']:.2f} vs previous chunk")
            sims = [x["spk"] for x in cr if x["spk"] is not None]
            if r["spk"] is not None and sims and r["spk"] < float(np.median(sims)) - vc.SPK_DROP:
                why.append("speaker > 0.15 under the song median")
            if k and r["f0"] and cr[k - 1]["f0"] and abs(12 * math.log2(r["f0"] / cr[k - 1]["f0"])) > F0_ERR_ST:
                why.append(f"f0 jump {12 * math.log2(r['f0'] / cr[k - 1]['f0']):+.1f} st vs previous chunk")
            r["suspect"] = "; ".join(why)
    return rows, chunk_rows


# ---------- e) pack columns ----------
def pack_columns(pack, rep):
    pd = os.path.join(ROOT, "out", "ab", pack)
    key = (load_json(os.path.join(pd, "key.json")) or {}).get("key")
    if not key:
        rep.append(f"  {pack}: no pack (key.json) -> skipped")
        return []
    lines = sorted({int(k.split("|")[0]) for k in key})
    out = []
    for ln in lines:
        clips = {}
        for k, col in key.items():
            l, v = k.split("|")
            p = os.path.join(pd, f"{int(l):02d}_{v}.wav")
            if int(l) == ln and os.path.isfile(p):
                clips[col] = jb.read_wav_mono(p)[0]
        ids = sorted(clips)
        for n, a in enumerate(ids):
            for b in ids[n + 1:]:
                x, y = clips[a], clips[b]
                m = min(len(x), len(y))
                d = float(np.sqrt(np.mean((x[:m] - y[:m]) ** 2)) / (np.sqrt(np.mean(x[:m] ** 2)) + 1e-12))
                same = hashlib.sha256(x.tobytes()).digest() == hashlib.sha256(y.tobytes()).digest()
                out.append({"pack": pack, "line": ln, "a": a, "b": b, "identical": same, "rel_rms_diff": round(d, 4),
                            "diff_db": round(20 * math.log10(d + 1e-12), 1)})
    return out


def svc_out_sharing(pack, cols):
    """which columns got the SAME Seed-VC output (svc_out.wav samples) and the same Seed-VC input."""
    groups_out, groups_in = {}, {}
    for col, tag in cols:
        wd = os.path.join(WORK, tag)
        for name, g in (("svc_out.wav", groups_out), ("dry_world.wav", groups_in)):
            p = os.path.join(wd, name)
            if os.path.isfile(p):
                y, sr = jb.read_wav_mono(p) if name != "svc_out.wav" else _read_any(p)
                g.setdefault(hashlib.sha256(np.asarray(y, np.float32).tobytes()).hexdigest()[:12], []).append(col)
    return groups_in, groups_out


def _read_any(p):
    import soundfile as sf
    y, sr = sf.read(p, dtype="float32", always_2d=True)
    return y.mean(1), sr


# ---------- g) audio scan ----------
def audio_scan(pack, cols, rep):
    out = []
    for col, tag in cols:
        wd = os.path.join(WORK, tag)
        res = load_json(os.path.join(wd, "result.json"))
        if not res or not os.path.isfile(os.path.join(wd, "svc_out.wav")):
            continue
        so, sr = _read_any(os.path.join(wd, "svc_out.wav"))
        src, ssr = jb.read_wav_mono(os.path.join(wd, "dry_world.wav"))
        row = {"pack": pack, "column": col, "svc_out_sr": sr, "svc_out_peak": round(float(np.abs(so).max()), 3),
               "svc_out_over_1": int(np.sum(np.abs(so) >= 0.999))}
        p = os.path.join(wd, "svc_clarity.wav")
        if os.path.isfile(p):
            yc, _ = jb.read_wav_mono(p)
            row["clarity_clipped_samples"] = int(np.sum(np.abs(yc) >= 0.9999))
        first = sorted((c for c in res.get("chunks", []) if not c.get("retry_line") and not c.get("gate_retry")),
                       key=lambda c: c["start_s"])
        offs, ovl = [], 0
        for k, c in enumerate(first):                   # level of SVC vs its source over the chunk's own core
            a, b = c["start_s"], c["end_s"]
            if k and first[k - 1]["end_s"] - a > 0.5 * (b - a):
                ovl += 1
            a2 = max(a, first[k - 1]["end_s"]) if k else a
            b2 = min(b, first[k + 1]["start_s"]) if k + 1 < len(first) else b
            if b2 - a2 < 0.3:
                a2, b2 = a, b
            offs.append(db(so[int(a2 * sr):int(b2 * sr)]) - db(src[int(a2 * ssr):int(b2 * ssr)]))
        jumps = [round(offs[k] - offs[k - 1], 1) for k in range(1, len(offs))]
        row.update(chunks=len(first), level_offsets_db=[round(o, 1) for o in offs], join_level_jumps_db=jumps,
                   max_join_jump_db=max((abs(j) for j in jumps), default=0.0), overlaps_over_half=ovl,
                   fallback_chunks=len(res.get("fallback_chunks") or []))
        out.append(row)
    return out


def mask_edges(pack, cols):
    """focus columns: key-word onset region start vs the score word start (ms) and region_mask edge vs
    round(a*sr) - ramp (samples)."""
    from lyricsmith import clarity as cl, importance as im
    res = []
    for col, tag in cols:
        rj = load_json(os.path.join(WORK, tag, "render.json")) or {}
        if not rj.get("focus"):
            continue
        sp = os.path.join(ROOT, "out", tag, f"score_{tag}.json")
        score = load_json(sp)
        dry, sr = jb.read_wav_mono(os.path.join(WORK, tag, "dry_world.wav"))
        table = im.word_table(score)
        regs = cl.focus_regions(table, dry, sr, rj["focus"].get("strength", 0.7), rj.get("onset_blend", 0.4),
                                rj.get("clarity_mix", 0.15))
        words = [w for row in table for w in row["words"]]
        offs = [1000 * (r["a"] + 0.005 - words[r["w"]]["start"]) for r in regs if r["kind"] == "blend"
                and words[r["w"]]["class"] == "key" and abs(r["a"] + 0.005 - words[r["w"]]["start"]) < 0.5]
        edge_err = []
        for r in regs[:40]:
            m = cl.region_mask([r], len(dry), sr, r["kind"])
            nz = np.nonzero(m)[0]
            if len(nz):
                edge_err.append(int(nz[0]) - max(0, int(round(r["a"] * sr)) - max(1, int(r["ramp"] * sr))))
        res.append({"pack": pack, "column": col, "key_regions": len(offs),
                    "onset_minus_word_start_ms_median": round(float(np.median(offs)), 1) if offs else None,
                    "onset_minus_word_start_ms_max": round(float(np.max(np.abs(offs))), 1) if offs else None,
                    "mask_edge_err_samples_max": int(max(np.abs(edge_err))) if edge_err else None})
    return res


# ---------- d) cache key ----------
def cache_key_table():
    import svc_worker as sw
    src = np.zeros(4410, np.float32)
    job = {"cfg_rate": 0.9, "semitone": -12, "engine": "seed-vc", "code_hash": "c0",
           "setting": {"name": "s25_c0.9_k2", "quality": "balanced"},
           "client": {"voice": "ta-IN-PallaviNeural", "svc_source": "world", "focus": True, "expression": "h1",
                      "geminate_fix": None, "importance": "i1", "focus_strength": 0.7}}
    base = sw.cache_key(src, SR, "ref1", job, 25, 1234, True, True)
    tests = {
        "svc-source": lambda j: j["client"].update(svc_source="raw"),
        "focus": lambda j: j["client"].update(focus=False),
        "expression": lambda j: j["client"].update(expression="h2"),
        "geminate-fix": lambda j: j["client"].update(geminate_fix=True),
        "importance": lambda j: j["client"].update(importance="i2"),
        "TTS voice": lambda j: j["client"].update(voice="en-US-GuyNeural"),
        "preset name (same numbers)": lambda j: j["setting"].update(name="other"),
        "code hash (job)": lambda j: j.update(code_hash="c1"),
    }
    rows = []
    for name, f in tests.items():
        j = json.loads(json.dumps(job))
        f(j)
        rows.append((name, sw.cache_key(src, SR, "ref1", j, 25, 1234, True, True) != base))
    rows += [("seed", sw.cache_key(src, SR, "ref1", job, 25, 1235, True, True) != base),
             ("steps", sw.cache_key(src, SR, "ref1", job, 20, 1234, True, True) != base),
             ("fp16", sw.cache_key(src, SR, "ref1", job, 25, 1234, True, False) != base),
             ("reference audio hash", sw.cache_key(src, SR, "ref2", job, 25, 1234, True, True) != base)]
    return rows


def code_hash_files():
    import inspect
    import svc_worker as sw
    from lyricsmith import voice_gate as vg
    return inspect.getsource(sw.code_hash), inspect.getsource(vg.worker_code_hash)


def onset_edges(tag, search):
    """words whose vowel onset sits at the -80 ms search-window edge (find_onset v1 bug)."""
    from lyricsmith import clarity as cl, importance as im
    score = load_json(os.path.join(ROOT, "out", tag, f"score_{tag}.json"))
    dry, sr = jb.read_wav_mono(os.path.join(WORK, tag, "dry_world.wav"))
    ws = [w for r in im.word_table(score) for w in r["words"]]
    rms, zcr, h = cl._frames(dry, sr)
    o = [cl.find_onset(rms, zcr, h, sr, w["start"], search)[1] - w["start"] for w in ws]
    return sum(x < -0.075 for x in o), len(o)


def phase0_numbers(packs, lines, pairs, scans):
    """flat {key: text} for the guide (docs/build_guide.py: {{p0.KEY}})."""
    n = {}
    for pack in packs:
        for col in sorted({r["column"] for r in lines if r["pack"] == pack}):
            L = [r for r in lines if r["pack"] == pack and r["column"] == col]
            sims = [r["spk"] for r in L if r.get("spk") is not None]
            errs = [abs(r["f0_err_st"]) for r in L if r.get("f0_err_st") is not None]
            if sims:
                n[f"{pack}.{col}.spk"] = f"{np.median(sims):.2f}"
            if errs:
                n[f"{pack}.{col}.f0err"] = f"{np.median(errs):.1f}"
            n[f"{pack}.{col}.f0"] = f"{np.median([r['f0'] for r in L]):.0f}"
            n[f"{pack}.{col}.oct_max"] = f"{max(r['oct_pct'] for r in L):.1f}"
        by = {}
        for p in pairs:
            if p["pack"] == pack:
                by.setdefault(f"{p['a']}-{p['b']}", []).append(p["rel_rms_diff"])
        for k, v in by.items():
            n[f"{pack}.diff.{k}"] = f"{100 * np.median(v):.0f}"
        for s_ in scans:
            if s_["pack"] == pack:
                n[f"{pack}.{s_['column']}.join_jump_db"] = f"{s_['max_join_jump_db']:.1f}"
                n[f"{pack}.{s_['column']}.level_offsets"] = ", ".join(f"{x:+.1f}" for x in s_["level_offsets_db"])
        h = f"{pack}_H"
        if os.path.isfile(os.path.join(WORK, h, "dry_world.wav")):
            for v in ("v1", "v2"):
                e, t = onset_edges(h, v)
                n[f"{pack}.onset_edge.{v}"] = str(e)
                n[f"{pack}.onset_words"] = str(t)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--packs", nargs="+", default=["focus_ta", "focus_en", "focus_ta2"])
    ap.add_argument("--spk", action="store_true", help="speaker similarity (CAMPPlus, .venv_svs, CPU)")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    os.makedirs(DIAG, exist_ok=True)
    R = ["PHASE 0 DIAGNOSIS  " + time.strftime("%Y-%m-%d %H:%M"), ""]
    all_lines, all_chunks, pairs, scans, masks = [], [], [], [], []
    R.append("a) VOICE CONSISTENCY (per line / per chunk; spk = CAMPPlus vs reference)")
    for pack in a.packs:
        cols = columns(pack)
        if not cols:
            R.append(f"  {pack}: no renders"); continue
        lr, cr = consistency(pack, cols, a.spk, R)
        all_lines += lr; all_chunks += cr
        for col in sorted({r["column"] for r in lr}):
            L = [r for r in lr if r["column"] == col]
            C = [r for r in cr if r["column"] == col]
            errs = [abs(r["f0_err_st"]) for r in L if r.get("f0_err_st") is not None]
            sims = [r["spk"] for r in L if r["spk"] is not None]
            R.append(f"  {pack} {col}: f0 median {np.median([r['f0'] for r in L]):.0f} Hz, |f0 err vs own score| "
                     f"median {np.median(errs) if errs else float('nan'):.1f} st max {max(errs) if errs else float('nan'):.1f} st, "
                     f"octave-off frames max {max(r['oct_pct'] for r in L):.1f} %, "
                     + (f"spk median {np.median(sims):.2f} min {min(sims):.2f}, " if sims else "")
                     + f"suspect lines {sum(bool(r['suspect']) for r in L)}, suspect chunks {sum(bool(r['suspect']) for r in C)}, "
                     f"paths {sorted({r['path'] for r in C})}")
        pairs += pack_columns(pack, R)
        scans += audio_scan(pack, cols, R)
        try:
            masks += mask_edges(pack, cols)
        except Exception as e:                       # noqa: BLE001
            R.append(f"  mask check {pack}: {type(e).__name__}: {e}")
        gi, go = svc_out_sharing(pack, cols)
        R.append(f"  {pack}: Seed-VC INPUT groups {list(gi.values())}; Seed-VC OUTPUT groups {list(go.values())}")
    R.append("")
    R.append("b) TTS VOICE")
    for pack in a.packs:
        for col, tag in columns(pack):
            rj = load_json(os.path.join(WORK, tag, "render.json")) or {}
            fb = rj.get("tts_fallback_lines")
            R.append(f"  {pack} {col}: voice {rj.get('tts_voice') or rj.get('voice')}, SAPI lines "
                     f"{'not recorded (render before voice-1)' if fb is None else len(fb)}")
    cache = os.path.join(ROOT, "cache")
    sapi = glob.glob(os.path.join(cache, "*_sapi.wav"))
    R.append(f"  SAPI fallback files ever written in {cache}: {len(sapi)}"
             + (" (newest " + time.strftime("%Y-%m-%d %H:%M", time.localtime(max(map(os.path.getmtime, sapi)))) + ")" if sapi else ""))
    for pack in a.packs:
        sc = load_json(os.path.join(ROOT, "out", f"{pack}_B", f"score_{pack}_B.json")) or []
        txt = [ln.get("text", "") for ln in sc if ln.get("syllables")]
        mixed = [t for t in txt if any("a" <= ch.lower() <= "z" for ch in t) and any("஀" <= ch <= "௿" for ch in t)]
        R.append(f"  {pack}: {len(txt)} lines, {len(mixed)} mixed Tamil+English lines")
    R.append("")
    R.append("c) SVC SERVER")
    sv = os.path.join(WORK, "server")
    alive = load_json(os.path.join(sv, "alive.json"))
    import svc_worker as sw
    from lyricsmith import voice_gate as vg
    now = sw.code_hash()
    R.append(f"  alive.json: {'running, code ' + str(alive.get('code')) if alive else 'none (no server running)'}")
    lg = os.path.join(sv, "server.log")
    if os.path.isfile(lg):
        R.append(f"  server.log last write {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(lg)))}")
    commit = subprocess.run(["git", "log", "-1", "--format=%ci %h"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    R.append(f"  last commit {commit}; worker code hash on disk now {now} (client view {vg.worker_code_hash()})")
    for pack in a.packs:
        for col, tag in columns(pack):
            res = load_json(os.path.join(WORK, tag, "result.json")) or {}
            if res.get("code"):
                R.append(f"  {pack} {col}: worker code at render {res['code']}{'' if res['code'] == now else '  (OLD CODE)'}")
    R.append("")
    R.append("d) CACHE KEY: does changing X give a new key?")
    for name, ch in cache_key_table():
        R.append(f"  {name:<28} {'yes' if ch else 'NO'}")
    src1, src2 = code_hash_files()
    R.append("  code hash covers: svc_worker.py, Seed-VC inference.py, lyricsmith/svc_settings.py "
             "(not renderers/svc.py, voice_gate.py, clarity.py, svc_source.py)" if "svc.py" not in src1 else "  code hash: see source")
    R.append("")
    R.append("e) PACK COLUMNS (relative RMS of the difference; < 1 % = sounds the same)")
    for pack in a.packs:
        P = [p for p in pairs if p["pack"] == pack]
        if not P:
            continue
        dup = [p for p in P if p["identical"] or p["rel_rms_diff"] < 0.01]
        by = {}
        for p in P:
            by.setdefault(f"{p['a']}-{p['b']}", []).append(p["rel_rms_diff"])
        R.append(f"  {pack}: {len(P)} pairs, {len(dup)} under 1 %; median difference per pair:")
        R.append("    " + ", ".join(f"{k} {100 * np.median(v):.0f}%" for k, v in sorted(by.items(), key=lambda kv: np.median(kv[1]))))
    R.append("")
    R.append("f) SVC SOURCE RAW: what Seed-VC got (sha256 of the whole file)")
    for pack in a.packs:
        tags = dict(columns(pack))
        if "I" not in tags:
            continue
        wi, wb = os.path.join(WORK, tags["I"]), os.path.join(WORK, tags.get("B", ""))
        h_in = sha_audio(os.path.join(wi, "dry_world.wav"))[0]
        h_raw = sha_audio(os.path.join(wi, "raw_source.wav"))[0] if os.path.isfile(os.path.join(wi, "raw_source.wav")) else None
        h_b = sha_audio(os.path.join(wb, "dry_world.wav"))[0] if os.path.isfile(os.path.join(wb, "dry_world.wav")) else None
        jj = load_json(os.path.join(wi, "job.json")) or {}
        R.append(f"  {pack} I: Seed-VC input {h_in}, raw_source {h_raw}, column B (WORLD) input {h_b}; "
                 f"input == raw: {h_in == h_raw}; input == WORLD: {h_in == h_b}; job in_wav {os.path.basename(jj.get('in_wav', '?'))}")
    R.append("")
    R.append("g) AUDIO SCAN")
    for s in scans:
        R.append(f"  {s['pack']} {s['column']}: svc_out {s['svc_out_sr']} Hz peak {s['svc_out_peak']} "
                 f"(>=1: {s['svc_out_over_1']}), clarity clipped {s.get('clarity_clipped_samples', '-')}, "
                 f"{s['chunks']} chunks, level vs source per chunk {s['level_offsets_db']} dB, "
                 f"max join jump {s['max_join_jump_db']} dB, overlaps > half chunk {s['overlaps_over_half']}, "
                 f"fallback {s['fallback_chunks']}")
    for m in masks:
        R.append(f"  mask {m['pack']} {m['column']}: {m['key_regions']} key onsets, onset - word start median "
                 f"{m['onset_minus_word_start_ms_median']} ms (max |{m['onset_minus_word_start_ms_max']}| ms), "
                 f"mask edge error max {m['mask_edge_err_samples_max']} samples")
    cols = ["pack", "level", "column", "line", "chunk", "path", "ref", "seed", "steps", "tts_voice", "semitone",
            "f0", "f0_exp", "f0_err_st", "oct_pct", "spk", "gate_spk", "gate_f0", "gate_exp_f0", "suspect"]
    with open(os.path.join(DIAG, "voice_consistency.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader(); w.writerows(all_lines + all_chunks)
    with open(os.path.join(DIAG, "pack_columns.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, ["pack", "line", "a", "b", "identical", "rel_rms_diff", "diff_db"])
        w.writeheader(); w.writerows(pairs)
    with open(os.path.join(DIAG, "phase0_scan.json"), "w", encoding="utf-8") as f:
        json.dump({"scan": scans, "masks": masks}, f, indent=1)
    nums = phase0_numbers(a.packs, all_lines, pairs, scans)
    with open(os.path.join(DIAG, "phase0_numbers.json"), "w", encoding="utf-8") as f:
        json.dump(nums, f, indent=1, sort_keys=True)            # docs/build_guide.py reads these
    txt = "\n".join(R)
    with open(os.path.join(DIAG, "phase0_report.txt"), "w", encoding="utf-8") as f:
        f.write(txt + "\n")
    print(txt)
    print("\nwrote out\\diag\\voice_consistency.csv, pack_columns.csv, phase0_report.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
