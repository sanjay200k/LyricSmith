"""Template engine v0 - FIT: template.json + my lyrics -> normal score.json.

  .venv311\\Scripts\\python.exe -m lyricsmith.template_engine.fit ^
        --template templates\\fa_fa_fa.template.json --lyrics songs\\my.txt -o score.json
  flags: --seed 1  --scale minor|major|pentatonic  --layout compact|full  --report PATH

Lyrics: section tags on their own line: [pallavi] [charanam] [hook] [bridge]
(hook = chorus = pallavi, verse = charanam; a number is allowed: [charanam 2]).
- Template sections are walked in order. A sung section takes the next UNUSED lyric block
  with the same label; when none is left it reuses the block of its repeat group (so a
  repeated pallavi sings the same words). layout compact = stop once every block was sung,
  skip instrumental sections (1 bar rest); full = whole template timeline.
- Syllables come from the normal front-end (delivery.build_score: markup, auto rules,
  Tamil akshara tags). Holdable syllables (nedil, kuril + sonorant coda) want LONG slots,
  the rest want SHORT slots. A small DP lines syllables up with slots (it may merge two
  slots for one syllable or split one slot for two). Outside +-20 % -> warning
  "line N: 14 syllables, slot fits 10-12".
- Melody is NEW: per line from the contour shape + range of the template line, the chosen
  SCALES, and a seeded rng (same repeat group + line = same tune). The template has no
  notes, so reference notes can never be copied.
"""
import argparse, copy, json, math, os, random, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import delivery as dv                                         # noqa: E402  (build_score: front-end)
from lyricsmith import tamil_prosody as tamil                 # noqa: E402
from lyricsmith.lyrics_parser import parse                    # noqa: E402
from lyricsmith.melody_generator import TONIC, SCALES, squeeze_notes  # noqa: E402
from lyricsmith.template_engine.schema import SUNG, validate  # noqa: E402

TAG = re.compile(r"^\[\s*(pallavi|charanam|hook|chorus|bridge|verse)\s*(\d*)\s*\]$", re.I)
ALIAS = {"hook": "pallavi", "chorus": "pallavi", "verse": "charanam"}
TOL = 0.20                                  # +-20 % syllables vs slots before a warning
MAX_GROUP = 4                               # DP: at most 4 syllables in a slot / 4 slots per syllable
MIN_LONG_S = 0.25                           # a long-wanting syllable (nedil, heavy coda) on a slot
                                            # shorter than this is very costly -> it merges slots
MAX_REST_SLOTS = 2                          # cells of the following rest a line may borrow


# ---------- lyrics ----------
def read_blocks(path):
    """-> [dict(label, name, lines=[(file_line_no, raw)])]. Untagged lines before the first
    tag form a 'pallavi' block (with a warning)."""
    if not os.path.isfile(path):
        sys.exit(f"lyrics file not found: {path}")
    with open(path, encoding="utf-8-sig") as f:
        raw = f.read().splitlines()
    blocks, cur, warns = [], None, []
    for no, line in enumerate(raw, 1):
        s = line.strip().lstrip("﻿")
        m = TAG.match(s)
        if m:
            lab = ALIAS.get(m.group(1).lower(), m.group(1).lower())
            cur = dict(label=lab, name=s, lines=[])
            blocks.append(cur)
            continue
        if not s:
            continue
        if cur is None:
            warns.append(f"line {no}: text before any [section] tag -> treated as [pallavi]")
            cur = dict(label="pallavi", name="[pallavi] (untagged)", lines=[])
            blocks.append(cur)
        cur["lines"].append((no, s))
    blocks = [b for b in blocks if b["lines"]]
    if not blocks:
        sys.exit(f"no lyrics in {path}")
    return blocks, warns


def block_score(block, bpm, seed, scale, auto, heavy_coda_hold):
    """Run the normal front-end on one block -> score lines (syllables with Tamil tags,
    markup, auto rules), each with its file line number."""
    text = "\n".join(r for _, r in block["lines"])
    lines = parse(text)
    sc, _ = dv.build_score(lines, bpm, seed, scale, auto, wiggle=0.0, heavy_coda_hold=heavy_coda_hold)
    nos = [no for no, _ in block["lines"]]
    n = len(sc)
    for l in sc:
        l["_no"] = nos[l["id"]] if l["id"] < len(nos) else nos[-1]
        f = l["id"] / max(1, len(lines) - 1)
        for e in l["syllables"]:
            e["_vol_rel"] = e["vol_db"] - (-14 + 5 * f)          # markup/word accents, without line base
    return [l for l in sc if l["syllables"]] if n else []


def wants_long(e, hch):
    """True = this syllable wants a long slot."""
    if e.get("style") == "chant":
        return False
    if e.get("length"):                                          # Tamil: holdable rule
        return tamil.holdable(dict(length=e["length"], coda_type=e.get("coda_type")), hch)
    return e.get("speed", 2) >= 3                                # English: slow / held syllables


# ---------- syllables -> slots ----------
def rest_slots(slots, cpb, n_rest):
    """Up to n_rest 1-cell 'virtual' slots in the rest right after the line."""
    end = slots[-1]["bar"] * cpb + slots[-1]["pos"] + slots[-1]["len"]
    return [dict(bar=(end + k) // cpb, pos=(end + k) % cpb, len=1, type="short", stress=False,
                 virtual=True) for k in range(n_rest)]


def align(want, slots, sub, cell_s=None, n_rest=0, cpb=None):
    """DP. want[i] bool (long), slots[j] dicts. -> list of (i0, a, j0, b): a syllables on
    b slots (a == 1 or b == 1), over slots + up to n_rest virtual slots in the following rest.
    Costs: long syllable on a short slot 1.0 (3.0 when the slot is < MIN_LONG_S seconds), so
    when counts are equal a nedil takes the next slot too and a kuril moves into the rest.
    Each borrowed rest cell costs 0.6, so the template rhythm wins whenever it fits."""
    s_real = len(slots)
    if n_rest and cpb:
        slots = slots + rest_slots(slots, cpb, n_rest)
    n, s = len(want), len(slots)
    INF = 1e9
    D = [[INF] * (s + 1) for _ in range(n + 1)]
    P = [[None] * (s + 1) for _ in range(n + 1)]
    D[0][0] = 0.0
    moves = [(1, b) for b in range(1, MAX_GROUP + 1)] + [(a, 1) for a in range(2, MAX_GROUP + 1)]
    for i in range(n + 1):
        for j in range(s + 1):
            if D[i][j] >= INF:
                continue
            for a, b in moves:
                if i + a > n or j + b > s:
                    continue
                sl = slots[j]
                if a == 1 and b == 1:
                    lw, ls = want[i], sl["type"] == "long"
                    tiny = cell_s is not None and sl["len"] * cell_s < MIN_LONG_S
                    c = 0.0 if lw == ls else ((3.0 if tiny else 1.0) if lw else 0.4)
                elif a == 1:
                    c = 0.9 * (b - 1) + (0.0 if want[i] else 0.3 * (b - 1))
                else:
                    c = 0.9 * (a - 1) + 0.6 * sum(want[i:i + a]) + (0.3 * (a - 1) if sl["len"] < 2 else 0)
                c += 0.6 * sum(1 for x in slots[j:j + b] if x.get("virtual"))
                if D[i][j] + c < D[i + a][j + b]:
                    D[i + a][j + b] = D[i][j] + c
                    P[i + a][j + b] = (i, a, j, b)
    j = min(range(s_real, s + 1), key=lambda jj: (D[n][jj], jj))   # all real slots, some rest
    if D[n][j] >= INF:
        return None
    out, i = [], n
    while i or j:
        i0, a, j0, b = P[i][j]
        out.append((i0, a, j0, b))
        i, j = i0, j0
    return out[::-1]


def uniform(n, slots, cpb):
    """Fallback: n syllables spread evenly from the first slot start to the last slot end."""
    c0 = slots[0]["bar"] * cpb + slots[0]["pos"]
    c1 = slots[-1]["bar"] * cpb + slots[-1]["pos"] + slots[-1]["len"]
    step = (c1 - c0) / n
    return [(c0 + k * step, step) for k in range(n)]


def timings(want, slots, sub, cpb, cell_s=None, n_rest=0):
    """-> [(start_cell, len_cells)] per syllable (cells from the section start)."""
    plan = align(want, slots, sub, cell_s, n_rest, cpb)
    if plan is None:
        return uniform(len(want), slots, cpb)
    if n_rest:
        slots = slots + rest_slots(slots, cpb, n_rest)
    at = lambda x: x["bar"] * cpb + x["pos"]
    out = [None] * len(want)
    for i0, a, j0, b in plan:
        if a == 1:
            first, last = slots[j0], slots[j0 + b - 1]
            if want[i0]:
                out[i0] = (at(first), at(last) + last["len"] - at(first))
            else:                                                # short syllable: first slot only,
                out[i0] = (at(first), min(first["len"], sub))   # never stretched past one beat
        else:
            sl = slots[j0]
            step = sl["len"] / a
            for k in range(a):
                out[i0 + k] = (at(sl) + k * step, step)
    return out


# ---------- melody ----------
SHAPE_F = {"up": lambda p: p, "down": lambda p: 1 - p, "arch": lambda p: math.sin(math.pi * p),
           "dip": lambda p: 1 - math.sin(math.pi * p), "hold": lambda p: 0.5,
           "flat": lambda p: 0.5 + 0.5 * math.sin(2 * math.pi * p)}   # flat = small wave inside its range


def chord_tones(n):
    return {0, 2, 4} if n == 7 else {0, 2, 3}


def line_degrees(n_syl, shape, range_st, energy, label, rnd):
    """Scale degrees for one line: NEW melody from shape + range (relative), seeded."""
    amp = max(1 if shape == "hold" or n_syl < 4 else 2, min(4, round(range_st / 1.75)))
    if shape == "flat" and rnd.random() < 0.5:
        amp = -amp                                               # wave goes down first
    base = round(2 * energy) + (1 if label == "pallavi" else 0)
    f = SHAPE_F.get(shape, SHAPE_F["flat"])
    wig = 0.35 if shape == "flat" else 0.2
    degs = []
    for i in range(n_syl):
        p = i / (n_syl - 1) if n_syl > 1 else 1.0
        d = base + round(amp * (f(p) - 0.5))
        if 0 < i < n_syl - 1 and rnd.random() < wig:
            d += rnd.choice([-1, 1])
        degs.append(d)
    return degs


def snap(d, ok):
    """Nearest degree whose (d mod 7/5) is in ok, preferring down."""
    for k in (0, -1, 1, -2, 2):
        if (d + k) in ok:
            return d + k
    return d


def fit(template, lyrics_path, seed=1, scale="minor", layout="compact", auto=True,
        heavy_coda_hold=None, bpm=None):
    """-> (score, report dict). score = normal score.json list (schema 2 lines).
    bpm: None = template tempo rounded to a whole bpm (so backing/MIDI share the same grid)."""
    errs = validate(template)
    if errs:
        sys.exit("template is not valid:\n  " + "\n  ".join(errs[:10]))
    hch = tamil.HEAVY_CODA_HOLD if heavy_coda_hold is None else heavy_coda_hold
    bpm = float(bpm or round(template["tempo_bpm"]))
    beat = 60.0 / bpm
    bpb, sub = template["beats_per_bar"], template["grid"]["subdiv"]
    cpb = template["grid"]["cells_per_bar"]
    bar_s, cell_s = bpb * beat, bpb * beat / cpb
    iv = SCALES[scale]; nsc = len(iv)
    blocks, warns = read_blocks(lyrics_path)
    canon = {g["group"]: g for g in template.get("groups", [])}
    sec_lines = lambda sec: (canon[sec["uses_group"]]["lines"] if sec.get("uses_group") in canon
                             else sec["lines"])           # canonical group pattern wins
    tpl_labels = {s["label"] for s in template["sections"] if s["vocal"] and sec_lines(s)}
    for k, b in enumerate(blocks):
        if b["label"] not in tpl_labels:
            warns.append(f"{b['name']}: template has no {b['label']} section -> sung on charanam/pallavi sections")
            b["label"] = "charanam" if "charanam" in tpl_labels else "pallavi"
        b["score"] = block_score(b, round(bpm), seed + k, scale, auto, hch)
        b["used"] = False
    rows, score, out_bar, group_block, last_of_label = [], [], 0, {}, {}
    lid = 0
    for sec in template["sections"]:
        sung = sec["vocal"] and sec_lines(sec) and sec["label"] in SUNG
        if layout == "compact" and all(b["used"] for b in blocks):
            break
        if not sung:
            if layout == "full":
                rows.append(f"bar {out_bar:>3}  {sec['label']:<10} {sec['bars']:>3} bars  (instrumental: rest)")
                out_bar += sec["bars"]
            elif score:
                out_bar += 1
            continue
        blk = next((b for b in blocks if not b["used"] and b["label"] == sec["label"]), None)
        if blk is None:
            blk = group_block.get(sec["group"]) or last_of_label.get(sec["label"])
            if blk is None or layout == "compact":
                if layout == "full":
                    rows.append(f"bar {out_bar:>3}  {sec['label']:<10} {sec['bars']:>3} bars  (no lyrics: rest)")
                    out_bar += sec["bars"]
                continue
        blk["used"] = True
        group_block.setdefault(sec["group"], blk)
        last_of_label[sec["label"]] = blk
        tl = sec_lines(sec)
        nloops = math.ceil(len(blk["score"]) / len(tl))
        if nloops > 1:
            warns.append(f"{blk['name']}: {len(blk['score'])} lines, template {sec['label']} has "
                         f"{len(tl)} -> section looped x{nloops}")
        used_end = 0
        for k, ln in enumerate(blk["score"]):
            t = tl[k % len(tl)]
            loop = k // len(tl)
            evs = copy.deepcopy(ln["syllables"])
            n, s = len(evs), len(t["slots"])
            lo, hi = math.ceil(s * (1 - TOL)), math.floor(s * (1 + TOL))
            if not lo <= n <= hi:
                warns.append(f"line {ln['_no']}: {n} syllables, slot fits {lo}-{hi}")
            want = [wants_long(e, hch) for e in evs]
            kk = k % len(tl)
            nxt = (tl[kk + 1]["start"]["bar"] * cpb + tl[kk + 1]["start"]["pos"]) if kk + 1 < len(tl)                 else sec["bars"] * cpb
            gap = nxt - (t["end"]["bar"] * cpb + t["end"]["pos"])
            tim = timings(want, t["slots"], sub, cpb, cell_s, max(0, min(MAX_REST_SLOTS, gap)))
            stuck = [evs[i]["t"] for i, w in enumerate(want) if w and tim[i][1] * cell_s < MIN_LONG_S]
            if stuck:
                warns.append(f"line {ln['_no']}: {len(stuck)} long syllable(s) still on short slots "
                             f"({' '.join(stuck)}): no room to merge")
            rnd = random.Random(f"{seed}-{sec['group']}-{k % len(tl)}")
            last_line = k == len(blk["score"]) - 1
            degs = line_degrees(n, t["contour"], t["range_st"], sec["energy"], sec["label"], rnd)
            ok = {d for d in range(-14, 22) if d % nsc in chord_tones(nsc)}
            for i, w in enumerate(want):
                if w:
                    degs[i] = snap(degs[i], ok)
            if t["rhyme"] or last_line:                          # line end: chord tone / home
                degs[-1] = snap(degs[-1], {d for d in ok if d % nsc == 0} if last_line else ok)
            sec0 = (out_bar + loop * sec["bars"]) * bar_s
            prev = None
            for i, e in enumerate(evs):
                c0, L = tim[i]
                d = degs[i]
                note = TONIC + iv[d % nsc] + 12 * (d // nsc)
                for key in ("glide_from", "vib_cents", "vib_delay", "shape", "wiggled"):
                    e.pop(key, None)
                slot_stress = any(x["stress"] and abs((x["bar"] * cpb + x["pos"]) - c0) < 0.5
                                  for x in t["slots"])
                dur = L * cell_s
                e["note"] = note
                e["start_s"] = round(sec0 + c0 * cell_s, 3)
                e["dur_s"] = round(max(0.06, dur * (0.95 if dur > 0.25 else 1.0)), 3)
                e["vol_db"] = round(max(-30, min(-3, -15 + 5 * sec["energy"] + e.pop("_vol_rel", 0.0)
                                                 + (2 if slot_stress else 0))), 1)
                db_ = dur / beat
                e["speed"] = 1 if db_ <= 0.375 else 2 if db_ <= 0.625 else 3 if db_ <= 1.0 else 4
                tricks = [x for x in e.get("tricks", []) if x.startswith("repeat")]
                if e.get("style") != "chant":
                    e["style"] = "hold" if (want[i] and db_ >= 1.0) else "normal"
                if e["style"] == "hold":
                    tricks.append(f"long slot {db_:.1f} beats")
                    if e["dur_s"] >= 0.55:
                        e["vib_cents"], e["vib_delay"] = 35, 0.35
                if prev is not None and abs(note - prev) >= 3 and e.get("style") != "chant":
                    e["glide_from"] = prev; tricks.append("portamento")
                e["slot"] = "long" if want[i] else "short"
                if slot_stress:
                    e["stress"] = True
                e["tricks"] = tricks
                prev = note
            used_end = max(used_end, loop * sec["bars"] + t["end"]["bar"] + 1)
            score.append(dict(id=lid, role=ln["role"], text=ln["text"], syllables=evs, schema=dv.SCHEMA,
                              section=sec["label"], section_id=sec["id"], tpl_line=k % len(tl)))
            lid += 1
        span = max(sec["bars"] * nloops, used_end) if layout == "full" else used_end
        how = (f"uses group {sec['uses_group']} canonical" if sec.get("uses_group") in canon
               else "own measured lines")
        rows.append(f"bar {out_bar:>3}  {sec['label']:<10} {span:>3} bars  <- {blk['name']} "
                    f"({len(blk['score'])} lines, template group {sec['group']}, {how})")
        out_bar += span
    if not score:
        sys.exit("nothing fitted: no sung template section matched the lyric blocks")
    for b in blocks:
        if not b["used"]:
            warns.append(f"{b['name']}: not sung (no matching template section left)")
    warns = list(dict.fromkeys(warns))                       # a repeated block warns once
    last = score[-1]["syllables"][-1]
    last["shape"] = "fade"; last["tricks"].append("fade_out")
    if last.get("style") == "hold":
        last["vib_cents"] = 45
    centre = squeeze_notes(score, scale)
    rep = dict(bpm=round(bpm), bpm_exact=template["tempo_bpm"], scale=scale, seed=seed, layout=layout,
               time_signature=template["time_signature"], beats_per_bar=bpb, map=rows,
               warnings=warns, centre=centre, lines=len(score),
               syllables=sum(len(l["syllables"]) for l in score))
    return score, rep


def report_text(rep, template_path, lyrics_path):
    r = [f"FIT {os.path.basename(lyrics_path)} -> {os.path.basename(template_path)}",
         f"tempo {rep['bpm']} bpm (template {rep['bpm_exact']:g}, {rep['time_signature']}), scale {rep['scale']}, seed {rep['seed']}, "
         f"layout {rep['layout']}, {rep['lines']} lines, {rep['syllables']} syllables", "", "SECTION MAP (output)"]
    r += ["  " + x for x in rep["map"]]
    r += ["", "WARNINGS" if rep["warnings"] else "WARNINGS: none"] + ["  - " + w for w in rep["warnings"]]
    return "\n".join(r) + "\n"


def load_template(path):
    if not os.path.isfile(path):
        sys.exit(f"template not found: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    import make_song as ms
    ap = argparse.ArgumentParser(description="template.json + lyrics -> score.json (new melody)")
    ap.add_argument("--template", required=True)
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("-o", "--out", default="score.json")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--scale", default="minor", choices=list(SCALES))
    ap.add_argument("--layout", default="compact", choices=["compact", "full"])
    ap.add_argument("--auto", default="on", choices=["on", "off"])
    ap.add_argument("--bpm", type=int, help="override the template tempo")
    ap.add_argument("--report", help="fit report path (default: <out>.fit.txt)")
    a = ap.parse_args()
    ms.utf8_console()
    tpl = load_template(a.template)
    score, rep = fit(tpl, a.lyrics, a.seed, a.scale, a.layout, a.auto == "on", bpm=a.bpm)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    text = report_text(rep, a.template, a.lyrics)
    rp = a.report or os.path.splitext(a.out)[0] + ".fit.txt"
    with open(rp, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    print("wrote", os.path.abspath(a.out), os.path.abspath(rp), sep="\n  ")


if __name__ == "__main__":
    main()
