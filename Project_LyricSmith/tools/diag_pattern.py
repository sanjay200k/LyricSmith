"""Delivery-pattern diagnosis (read only): how long is each word, and why?

Run:  .venv311\\Scripts\\python.exe tools\\diag_pattern.py --score out\\final_ta_B\\score_final_ta_B.json --lang ta
      .venv311\\Scripts\\python.exe tools\\diag_pattern.py --dir out\\final_en_B --lang en [--render RENDER_JSON]
Out:  out\\diag\\pattern_<name>.csv (one row per word) + pattern_<name>.txt (table + summary).

Per word: text, class (small / key / normal), small reason, levels, score ms, effective ms
(dur_s x gate, what WORLD gets), beats, gap before/after, pause_after, the rule that gave the level,
an ESTIMATE of the vowel left after the onset fix (next word's consonant lead may take up to half
of this note), and whether a Seed-VC chunk join lands inside the word (with --render).
Small word = in data\\small_words_<lang>.txt (or FUNC). Key = importance.py class "key".
No audio is read; nothing is written outside out\\diag.
"""
import argparse
import csv
import glob
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from lyricsmith import importance                       # noqa: E402
from lyricsmith.lyrics_parser import FUNC               # noqa: E402

LEVEL_BEATS = {1: 0.25, 2: 0.5, 3: 0.75, 4: 1.25}       # melody_generator.LEVELS x BEAT_UNIT
CONS_MS = 55        # estimate: one onset consonant (renderer copies consonants 1:1)
CONS_MAX_MS = 120   # vocal_renderer.CONS_MAX = 24 frames x 5 ms
JOIN_NEAR_S = 0.04


def load_small_words(lang, path=None):
    """data/small_words_<lang>.txt -> set (lower case). Missing file -> FUNC / importance lists."""
    p = path or os.path.join(ROOT, "data", f"small_words_{lang}.txt")
    out = set()
    if os.path.exists(p):
        with open(p, encoding="utf-8-sig") as f:
            for ln in f:
                ln = ln.split("#", 1)[0].strip()
                if ln:
                    out.add(ln.lower())
    if not out:
        out = set(FUNC) | (importance.TA_LOW | importance.TANGLISH_LOW if lang == "ta" else importance.EN_LOW)
    return out


def norm(w):
    return re.sub(r"[^\w]", "", str(w).lower())


def words_of(line):
    out, seen = [], {}
    for e in line.get("syllables", []):
        wid = e.get("wid", len(out))
        if wid not in seen:
            seen[wid] = len(out)
            out.append({"word": e.get("word", e.get("t", "")), "wid": wid, "sy": []})
        out[seen[wid]]["sy"].append(e)
    return out


def infer_beat(score):
    """beat (s) from level-tagged syllables: dur_s = LEVEL_BEATS[speed] * beat (rules path)."""
    vals = [e["dur_s"] / LEVEL_BEATS[e["speed"]] for ln in score for e in ln.get("syllables", [])
            if e.get("speed") in LEVEL_BEATS and e.get("dur_s")]
    return round(statistics.median(vals), 4) if vals else 0.75


def onset_cons(e):
    """number of onset consonants of a syllable (from romanized text; estimate)."""
    s = str(e.get("rom") or e.get("t", "")).lower().lstrip("~")
    m = re.match(r"[^aeiouāīūēōyஅ-ஔா-ௌ]*", s)
    lead = m.group(0) if m else ""
    lead = re.sub(r"(th|dh|sh|ch|ng|nj|zh|ḻ)", "x", lead)
    return len(lead)


def rule_of(e, w, is_last_word, key_flag):
    lv = e.get("speed")
    tr = " ".join(e.get("tricks") or [])
    if e.get("template"):
        return "template slot"
    if lv == 1:
        if e.get("style") == "chant":
            return "repeat -> 1"
        if e.get("gate") == 0.75:
            return "FUNC word -> 1"
        return "[fast] tag / model -> 1"
    if e.get("style") == "hold":
        return ("line-end drag" if is_last_word else "emotion/sound drag") + f" -> {lv}"
    if lv == 3:
        return ("slow: key word" if key_flag else "slow: long word") + " -> 3"
    if lv == 4:
        return "drag -> 4"
    if lv == 2 and e.get("length") == "kuril" and ("slow" in tr or any(
            x.get("style") == "hold" for x in w["sy"]) or any(x.get("speed", 0) >= 3 for x in w["sy"])):
        return "kuril cap -> 2"
    return "default -> 2"


def analyse(score, lang, small, joins=()):
    beat = infer_beat(score)
    tab = {wd["wid"]: wd for ln in importance.word_table(score) for wd in ln["words"]}
    rows = []
    lines = [ln for ln in score if ln.get("syllables")]
    for li, ln in enumerate(lines):
        ws = words_of(ln)
        for wi, w in enumerate(ws):
            sy = w["sy"]
            start = sy[0]["start_s"]
            end_score = sy[-1]["start_s"] + sy[-1]["dur_s"]
            dur = sum(e["dur_s"] for e in sy)
            eff = sum(e["dur_s"] * e.get("gate", 1.0) for e in sy)
            prev_end = (ws[wi - 1]["sy"][-1]["start_s"] + ws[wi - 1]["sy"][-1]["dur_s"]) if wi else None
            nxt = ws[wi + 1]["sy"][0]["start_s"] if wi + 1 < len(ws) else None
            gap_b = (start - prev_end) if prev_end is not None else None
            gap_a = (nxt - end_score) if nxt is not None else None
            n = norm(w["word"])
            in_list = n in small or w["word"] in small
            kuril_only = all(e.get("length") == "kuril" for e in sy) if sy[0].get("length") else False
            cls_imp = tab.get(w["wid"], {}).get("class", "normal")
            cls = "small" if in_list else ("key" if cls_imp == "key" else "normal")
            # vowel estimate: last syllable loses the next word's consonant lead (up to half the note,
            # minus the rest between them); own onset that does not fit before the beat comes late.
            last = sy[-1]
            last_eff = last["dur_s"] * last.get("gate", 1.0)
            steal = 0.0
            if nxt is not None:
                nc = min(CONS_MAX_MS, onset_cons(ws[wi + 1]["sy"][0]) * CONS_MS) / 1000
                rest = max(0.0, gap_a + last["dur_s"] * (1 - last.get("gate", 1.0)))
                steal = max(0.0, min(nc - rest, last_eff / 2))
            vowel_est = max(0.0, eff - steal)
            joined = any(start - JOIN_NEAR_S <= j <= end_score + JOIN_NEAR_S for j in joins)
            rules = sorted({rule_of(e, w, wi == len(ws) - 1, cls_imp == "key") for e in sy})
            rows.append(dict(
                line=li + 1, word=w["word"], cls=cls, imp=cls_imp, small_list=int(in_list),
                nsy=len(sy), kuril_only=int(kuril_only),
                levels="/".join(str(e.get("speed", "")) for e in sy),
                ms=round(dur * 1000), eff_ms=round(eff * 1000), beats=round(dur / beat, 3),
                gap_before_ms="" if gap_b is None else round(gap_b * 1000),
                gap_after_ms="" if gap_a is None else round(gap_a * 1000),
                pause_after=int(gap_a is not None and gap_a > 0.05),
                steal_ms=round(steal * 1000), vowel_est_ms=round(vowel_est * 1000),
                min_syl_eff_ms=round(min(e["dur_s"] * e.get("gate", 1.0) for e in sy) * 1000),
                chunk_join=int(joined), rule="; ".join(rules)))
    return beat, rows


def stats(vals):
    if not vals:
        return dict(n=0, median="", min="", under120="", under180="")
    return dict(n=len(vals), median=round(statistics.median(vals)), min=min(vals),
                under120=round(100 * sum(v < 120 for v in vals) / len(vals), 1),
                under180=round(100 * sum(v < 180 for v in vals) / len(vals), 1))


def summary(rows, key="eff_ms"):
    out = {}
    for c in ("small", "key", "normal", "all"):
        vals = [r[key] for r in rows if c == "all" or r["cls"] == c]
        out[c] = stats(vals)
    sm, nm = out["small"].get("median"), out["normal"].get("median")
    out["ratio_small_normal"] = round(sm / nm, 3) if sm and nm else ""
    rc = {}
    for r in rows:
        if r["cls"] == "small":
            rc[r["rule"]] = rc.get(r["rule"], 0) + 1
    out["small_rules"] = rc
    out["small_vowel_est"] = stats([r["vowel_est_ms"] for r in rows if r["cls"] == "small"])
    out["small_min_syl"] = stats([r["min_syl_eff_ms"] for r in rows if r["cls"] == "small"])
    out["small_at_join"] = sum(r["chunk_join"] for r in rows if r["cls"] == "small")
    return out


def find_score(d):
    c = sorted(glob.glob(os.path.join(d, "score*.json")))
    if not c:
        raise SystemExit(f"no score*.json in {d}")
    return c[0]


def report_text(name, lang, beat, rows, sm):
    L = [f"diag_pattern {name}  lang={lang}  beat={beat:.3f} s ({60 / beat:.0f} bpm)", ""]
    hdr = ["line", "word", "cls", "levels", "ms", "eff_ms", "beats", "gap_before_ms", "gap_after_ms",
           "vowel_est_ms", "chunk_join", "rule"]
    L.append(" | ".join(hdr))
    for r in rows:
        L.append(" | ".join(str(r[h]) for h in hdr))
    L += ["", "SUMMARY (effective ms = dur_s x gate)",
          "class  | n | median | min | %<120 | %<180"]
    for c in ("small", "key", "normal", "all"):
        s = sm[c]
        L.append(f"{c:6} | {s['n']} | {s['median']} | {s['min']} | {s['under120']} | {s['under180']}")
    L.append(f"ratio small/normal median: {sm['ratio_small_normal']}")
    v = sm["small_vowel_est"]
    L.append(f"small words, vowel left after next onset (ESTIMATE): median {v['median']} ms, "
             f"%<120 {v['under120']}, %<180 {v['under180']}")
    m = sm["small_min_syl"]
    L.append(f"small words, shortest syllable: median {m['median']} ms, min {m['min']}")
    L.append(f"small words at a chunk join: {sm['small_at_join']}")
    L.append("rules giving small-word levels: " + ", ".join(f"{k}: {n}" for k, n in sm["small_rules"].items()))
    worst = sorted((r for r in rows if r["cls"] == "small"), key=lambda r: r["eff_ms"])[:5]
    L.append("shortest small words: " + ", ".join(f"L{r['line']} '{r['word']}' {r['eff_ms']} ms" for r in worst))
    return "\n".join(L) + "\n"


def run(score_path, lang, render=None, name=None, small_path=None, out_dir=None, quiet=False):
    with open(score_path, encoding="utf-8") as f:
        score = json.load(f)
    joins = []
    if render and os.path.exists(render):
        with open(render, encoding="utf-8") as f:
            rj = json.load(f)
        joins = [j.get("at_s") for j in rj.get("joins") or [] if j.get("at_s") is not None]
    small = load_small_words(lang, small_path)
    beat, rows = analyse(score, lang, small, joins)
    sm = summary(rows)
    name = name or os.path.splitext(os.path.basename(score_path))[0].replace("score_", "").replace("score", "")
    out_dir = out_dir or os.path.join(ROOT, "out", "diag")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"pattern_{name}.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["line"])
        wr.writeheader()
        wr.writerows(rows)
    txt = report_text(name, lang, beat, rows, sm)
    with open(os.path.join(out_dir, f"pattern_{name}.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    with open(os.path.join(out_dir, f"pattern_{name}.json"), "w", encoding="utf-8") as f:
        json.dump(dict(score=score_path, lang=lang, beat=beat, summary=sm), f, ensure_ascii=False, indent=1)
    if not quiet:
        print(txt)
    return sm


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--score", help="score json")
    g.add_argument("--dir", help="out\\<tag> folder with score*.json")
    ap.add_argument("--lang", choices=["ta", "en"], required=True)
    ap.add_argument("--render", help="render.json (chunk joins), e.g. out\\svc_work\\<tag>\\render.json")
    ap.add_argument("--small-words-file", help="list file (default data\\small_words_<lang>.txt)")
    ap.add_argument("--name", help="output name (default from the score file)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    path = a.score or find_score(a.dir)
    run(path, a.lang, a.render, a.name, a.small_words_file, quiet=a.quiet)


if __name__ == "__main__":
    main()
