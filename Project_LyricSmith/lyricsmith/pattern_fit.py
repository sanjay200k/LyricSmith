"""Pattern transfer FIT (2026-12-11, guide v3.8): new lyrics onto a pattern's slots -> normal score.json.

Runs on the score that delivery.build_score already made (syllables, Tamil tags, markup, own melody), so the
whole renderer chain (WORLD, Seed-VC, clarity, master) works unchanged. Only TIMING changes (start_s, dur_s,
speed, style hold, gate) - plus the note when --pattern-pitch on (test only: reference melody, never publish).

Lyric line k uses pattern line k (the pattern repeats when the lyrics are longer).
Per line, syllables n vs slots m:
  n == m          1:1, then neighbour swaps of slot lengths where that puts long vowels on holds
  |n - m| <= 2    a small DP picks where to SPLIT a slot (2 syllables in 1 slot, each part >= SYL_FLOOR_MS)
                  or MERGE two slots (1 syllable over 2 slots); it never squashes a syllable under the floor
  |n - m| > 2     the line is REFUSED (rule timing kept, moved onto the pattern's line start) - or with
                  --pattern-loose stretched over the pattern line's time
Placement costs (lower = better): long vowel (Tamil nedil / holdable, English open or long) off a hold,
short (kuril / closed) on a hold, small word on a hold, key word on neither a stressed nor a hold slot.
After placement every word gets at least --min-word-ms (auto when the flag is 0: ta 160 / en 130); the time
comes from the longest other syllables of the same line, so the line keeps the pattern's length.
"""
import copy
import re

from lyricsmith import pattern_schema as ps

MAX_ADJUST = 2                       # |syllables - slots| a line may differ by before refuse / loose
SYL_FLOOR_MS = 90                    # a split never makes a part shorter than this
COST_SPLIT = 0.5
COST_MERGE = 0.5
SWAP_GAIN = 0.5                      # a neighbour swap must save at least this much cost
INF = 1e9
LONG_EN = re.compile(r"(aa|ee|ii|oo|uu|ai|ay|ea|ei|ey|oa|oi|ou|ow|oy|ue|[aeiou][^aeiou]e$)", re.I)


# ---------- syllable side ----------
def syl_info(e, lang, small, key, hch):
    """score entry -> dict(long, short, small, key, vtype)."""
    t = str(e.get("t", "")).lower()
    if e.get("length"):                                       # Tamil tags (schema 2)
        from lyricsmith import tamil_prosody as tp
        lng = tp.holdable(dict(length=e["length"], coda_type=e.get("coda_type")), hch)
        vt = e["length"]
    else:
        w = re.sub(r"[^a-z]", "", t)
        open_ = bool(w) and w[-1] in "aeiouy"
        lng = bool(LONG_EN.search(w)) and not small            # a real long vowel / diphthong (not just open)
        vt = "open" if open_ else "closed"
    return dict(long=bool(lng) and e.get("style") != "chant", small=small, key=key, vtype=vt)


def slot_cost(si, sl):
    c = 0.0
    if si["long"] and not sl["is_hold"]:
        c += 0.3 + (0.3 if sl["level"] == 1 else 0.0)
    if not si["long"] and sl["is_hold"]:
        c += 0.8
    if si["small"] and sl["is_hold"]:
        c += 0.3
    if si["key"] and not (sl["stress"] or sl["is_hold"]):
        c += 0.2
    return c


def _derive(sl, bpm):
    sl["dur_beats"] = round(sl["dur_ms"] / ps.ms_per_beat(bpm), 3)
    sl["level"] = ps.level_of_beats(sl["dur_beats"])
    return sl


def merged(a, b, bpm):
    m = dict(a)
    m["dur_ms"] = a["dur_ms"] + a["pause_after_ms"] + b["dur_ms"]
    m["pause_after_ms"] = b["pause_after_ms"]
    m["breath"] = b["breath"]
    m["stress"] = max(a["stress"], b["stress"])
    m["is_hold"] = a["is_hold"] or b["is_hold"] or m["dur_ms"] >= ps.HOLD_BEATS * ps.ms_per_beat(bpm)
    return _derive(m, bpm)


def split(sl, s1, s2, bpm):
    """one slot -> two parts (long syllable gets 60 %). None when a part would go under SYL_FLOOR_MS."""
    share = 0.6 if s1["long"] and not s2["long"] else 0.4 if s2["long"] and not s1["long"] else 0.5
    d1 = int(round(sl["dur_ms"] * share))
    d2 = sl["dur_ms"] - d1
    if min(d1, d2) < SYL_FLOOR_MS:
        return None
    a, b = dict(sl), dict(sl)
    a.update(dur_ms=d1, pause_after_ms=0, breath=False)
    b.update(dur_ms=d2, stress=0)
    for x in (a, b):
        x["is_hold"] = sl["is_hold"] and x["dur_ms"] >= ps.HOLD_BEATS * ps.ms_per_beat(bpm)
        _derive(x, bpm)
    return a, b


def align(sinfo, slots, bpm):
    """DP -> (cost, [(syllable idxs, slot idxs, placed slots)]) or (INF, None)."""
    n, m = len(sinfo), len(slots)
    d = n - m
    D = [[INF] * (m + 1) for _ in range(n + 1)]
    P = [[None] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if D[i][j] >= INF:
                continue
            if i < n and j < m:                                       # 1 : 1
                c = D[i][j] + slot_cost(sinfo[i], slots[j])
                if c < D[i + 1][j + 1]:
                    D[i + 1][j + 1], P[i + 1][j + 1] = c, (i, j, [slots[j]])
            if d > 0 and i + 1 < n and j < m:                         # 2 syllables : 1 slot (split)
                parts = split(slots[j], sinfo[i], sinfo[i + 1], bpm)
                if parts:
                    c = D[i][j] + COST_SPLIT + slot_cost(sinfo[i], parts[0]) + slot_cost(sinfo[i + 1], parts[1])
                    if c < D[i + 2][j + 1]:
                        D[i + 2][j + 1], P[i + 2][j + 1] = c, (i, j, list(parts))
            if d < 0 and i < n and j + 1 < m:                         # 1 syllable : 2 slots (merge)
                mg = merged(slots[j], slots[j + 1], bpm)
                c = D[i][j] + COST_MERGE + slot_cost(sinfo[i], mg)
                if c < D[i + 1][j + 2]:
                    D[i + 1][j + 2], P[i + 1][j + 2] = c, (i, j, [mg])
    if D[n][m] >= INF:
        return INF, None
    out, i, j = [], n, m
    while (i, j) != (0, 0):
        pi, pj, placed = P[i][j]
        out.append((list(range(pi, i)), list(range(pj, j)), placed))
        i, j = pi, pj
    return D[n][m], out[::-1]


def loose_slots(slots, n, bpm):
    """n slots over the same line time: lengths follow the old slot at the same relative position,
    pauses stay near their old relative position."""
    m = len(slots)
    weights = [slots[min(m - 1, int(k * m / n))]["dur_ms"] for k in range(n)]
    total = sum(s["dur_ms"] for s in slots)
    out = []
    for k in range(n):
        s = dict(slots[min(m - 1, int(k * m / n))])
        s.update(dur_ms=max(1, int(round(total * weights[k] / sum(weights)))), pause_after_ms=0, breath=False)
        out.append(s)
    out[-1]["dur_ms"] += total - sum(s["dur_ms"] for s in out)
    for j, s in enumerate(slots[:-1]):
        if s["pause_after_ms"]:
            k = min(n - 2, int(round((j + 1) * n / m)) - 1)
            out[max(0, k)]["pause_after_ms"] += s["pause_after_ms"]
            out[max(0, k)]["breath"] = out[max(0, k)]["breath"] or s["breath"]
    for s in out:
        s["is_hold"] = s["dur_ms"] >= ps.HOLD_BEATS * ps.ms_per_beat(bpm)
        _derive(s, bpm)
    return out


def swap_pass(sinfo, placed, bpm):
    """1:1 neighbours inside one phrase (no pause between): swap slot lengths when that saves >= SWAP_GAIN."""
    moves = []
    for k in range(len(placed) - 1):
        a, b = placed[k], placed[k + 1]
        if a["pause_after_ms"]:
            continue
        before = slot_cost(sinfo[k], a) + slot_cost(sinfo[k + 1], b)
        na, nb = dict(a), dict(b)
        for key in ("dur_ms", "is_hold"):
            na[key], nb[key] = b[key], a[key]
        _derive(na, bpm); _derive(nb, bpm)
        if before - (slot_cost(sinfo[k], na) + slot_cost(sinfo[k + 1], nb)) >= SWAP_GAIN:
            placed[k], placed[k + 1] = na, nb
            moves.append(f"swap slots {k}/{k + 1}: long vowel onto the hold")
    return moves


def word_floor(evs, placed, floor_ms, lang, kuril_factor):
    """every word >= its floor; time from the longest other syllables (they keep their own word's floor).
    -> list of moves; changes placed[k]['dur_ms'] in place."""
    if floor_ms <= 0:
        return [], []
    words = {}
    for k, e in enumerate(evs):
        words.setdefault(e.get("wid", k), []).append(k)

    def wfloor(ks):
        kur = lang == "ta" and all(evs[k].get("length") == "kuril" for k in ks)
        return floor_ms * (kuril_factor if kur else 1.0)
    moves, fails = [], []
    for wid, ks in words.items():
        need = wfloor(ks) - sum(placed[k]["dur_ms"] for k in ks)
        if need <= 0:
            continue
        donors = sorted((k for k in range(len(placed)) if k not in ks), key=lambda k: -placed[k]["dur_ms"])
        got = 0
        for k in donors:
            dw = next(w for w, kk in words.items() if k in kk)
            spare_w = sum(placed[x]["dur_ms"] for x in words[dw]) - wfloor(words[dw])
            give = int(min(need - got, placed[k]["dur_ms"] - SYL_FLOOR_MS, max(0, spare_w)))
            if give <= 0:
                continue
            placed[k]["dur_ms"] -= give
            got += give
            if got >= need:
                break
        if got:
            per = got // len(ks)
            for x in ks:
                placed[x]["dur_ms"] += per
            placed[ks[-1]]["dur_ms"] += got - per * len(ks)
            moves.append(f"word {evs[ks[0]].get('word', '?')}: +{got} ms to reach the {int(wfloor(ks))} ms floor")
        if got < need:
            fails.append(f"word {evs[ks[0]].get('word', '?')}: floor short by {int(need - got)} ms (no spare time)")
    return moves, fails


def fit_line(evs, pslots, bpm, lang, small_set, key_wids, hch, floor_ms, loose, kuril_factor=0.8):
    """-> (placed slots or None, line report)."""
    sinfo = [syl_info(e, lang, _norm(e.get("word", "")) in small_set, e.get("wid") in key_wids, hch) for e in evs]
    n, m = len(evs), len(pslots)
    rep = dict(n_syl=n, n_slots=m, moves=[], warnings=[], status="ok")
    if abs(n - m) > MAX_ADJUST and not loose:
        rep.update(status="refused", score=0,
                   warnings=[f"{n} syllables vs {m} slots (off by {abs(n - m)} > {MAX_ADJUST}): rule timing kept; "
                             f"rewrite the line or use --pattern-loose"])
        return None, rep
    if abs(n - m) > MAX_ADJUST:
        base = loose_slots(pslots, n, bpm)
        rep["status"] = "loose"
        rep["moves"].append(f"loose: {m} slots stretched to {n}")
        cost, path = align(sinfo, base, bpm)
    else:
        cost, path = align(sinfo, [dict(s) for s in pslots], bpm)
        if path is None:                                          # a split would go under the floor
            if not loose:
                rep.update(status="refused", score=0,
                           warnings=[f"{n} syllables vs {m} slots: no split keeps every part >= {SYL_FLOOR_MS} ms"])
                return None, rep
            base = loose_slots(pslots, n, bpm)
            rep["status"] = "loose"
            cost, path = align(sinfo, base, bpm)
    placed, src = [], []
    for sy, sl, parts in path:
        if len(sy) == 2:
            rep["moves"].append(f"split slot {sl[0]} for '{evs[sy[0]]['t']}' + '{evs[sy[1]]['t']}'")
        elif len(sl) == 2:
            rep["moves"].append(f"merge slots {sl[0]}+{sl[1]} for '{evs[sy[0]]['t']}'")
        for k, p in enumerate(parts):
            placed.append(dict(p)); src.append(sl[0] if len(sl) == 1 else f"{sl[0]}+{sl[1]}")
    if rep["status"] == "ok" and n != m:
        rep["status"] = "adjusted"
    rep["moves"] += swap_pass(sinfo, placed, bpm)
    fm, ff = word_floor(evs, placed, floor_ms, lang, kuril_factor)
    rep["moves"] += fm
    rep["warnings"] += ff
    for x in placed:
        _derive(x, bpm)
    mis_long = sum(1 for si, p in zip(sinfo, placed) if si["long"] and not si["small"] and not p["is_hold"]
                   and p["level"] == 1)
    short_hold = sum(1 for si, p in zip(sinfo, placed) if not si["long"] and p["is_hold"])
    nedil_hold = sum(1 for si, p in zip(sinfo, placed) if si["vtype"] == "nedil" and p["is_hold"])
    n_adj = sum(1 for x in rep["moves"] if x.startswith(("split", "merge")))
    n_swap = sum(1 for x in rep["moves"] if x.startswith("swap"))
    score = 100 - 15 * n_adj - 10 * short_hold - 8 * mis_long - 3 * n_swap - 5 * len(fm) - 10 * len(ff) \
        - (20 if rep["status"] == "loose" else 0)
    rep.update(score=max(0, min(100, score)), cost=round(cost, 2), holds_on_nedil=nedil_hold,
               short_on_hold=short_hold,
               map=[dict(t=e["t"], slot=src[k], dur_ms=placed[k]["dur_ms"], level=placed[k]["level"],
                         hold=placed[k]["is_hold"], long=sinfo[k]["long"], why=_why(sinfo[k], placed[k]))
                    for k, e in enumerate(evs)])
    return placed, rep


def _why(si, p):
    if si["long"] and p["is_hold"]:
        return f"{si['vtype']} on a hold"
    if not si["long"] and p["is_hold"]:
        return f"{si['vtype']} on a hold (no better slot)"
    if si["long"] and not si["small"] and p["level"] == 1:
        return "long vowel on a short slot (no better slot)"
    if si["small"]:
        return "small word, short slot"
    if si["key"] and (p["stress"] or p["is_hold"]):
        return "key word on a stressed slot"
    return "in order"


def _norm(w):
    return re.sub(r"[^\w]", "", str(w).lower())


def apply(score, pattern, bpm, lang="auto", min_word_ms="0", pitch=False, loose=False, heavy_coda_hold=None,
          small_words=None):
    """score (from build_score) + pattern -> (new score, report dict). Input score is not changed."""
    from lyricsmith import importance, word_pattern as wp
    from lyricsmith import tamil_prosody as tp
    score = copy.deepcopy(score)
    hch = tp.HEAVY_CODA_HOLD if heavy_coda_hold is None else heavy_coda_hold
    lang = wp.song_lang(score) if lang == "auto" else lang
    floor = wp.resolve_min_ms("auto" if str(min_word_ms) in ("0", "", "off", "None") else min_word_ms, lang)
    try:
        small = small_words if small_words is not None else wp.load_small_words(lang)
    except OSError:
        small = set()
    table = importance.word_table(score)
    sung = [ln for ln in score if ln.get("syllables")]
    keys = {li: {w["wid"] for w in row["words"] if w["class"] == "key"} for li, row in enumerate(table)}
    beat = 60.0 / bpm
    plines = pattern["lines"]
    t = sung[0]["syllables"][0]["start_s"] if sung else 0.0
    rep_lines = []
    pmid = _pattern_shift(pattern, sung) if pitch else 0
    for li, ln in enumerate(sung):
        pl = plines[li % len(plines)]
        evs = ln["syllables"]
        placed, r = fit_line(evs, pl["slots"], bpm, lang, small, keys.get(li, set()), hch, floor, loose)
        r.update(line=li, pattern_line=pl["id"], text=ln.get("text", ""), pattern_ms=pl["dur_ms"])
        if placed is None:                                        # refused: rule timing, moved to the cursor
            off = t - evs[0]["start_s"]
            for e in evs:
                e["start_s"] = round(e["start_s"] + off, 3)
            end = max(e["start_s"] + e["dur_s"] for e in evs)
            r["fitted_ms"] = int(round((end - t) * 1000))
        else:
            cur = t
            prev = None
            for e, p in zip(evs, placed):
                d = p["dur_ms"] / 1000.0
                e["start_s"] = round(cur, 3)
                e["dur_s"] = round(d, 3)
                db = p["dur_ms"] / (beat * 1000)
                e["speed"] = 1 if db <= 0.375 else 2 if db <= 0.625 else 3 if db <= 1.0 else 4
                e.pop("wiggled", None)
                if e.get("style") != "chant":
                    e.pop("gate", None)
                    e["style"] = "hold" if (p["is_hold"] and db >= 1.0) else "normal"
                    if e["style"] == "hold" and e["dur_s"] >= 0.55:
                        e.setdefault("vib_cents", 35); e.setdefault("vib_delay", 0.35)
                    elif e["style"] == "normal":
                        e.pop("vib_cents", None); e.pop("vib_delay", None)
                e["vol_db"] = round(max(-30.0, min(-3.0, e["vol_db"] + 0.5 * p["loud_db"] + (2 if p["stress"] else 0))), 1)
                if p["stress"]:
                    e["stress"] = True
                if pitch and p.get("note_midi") is not None:
                    e["note"] = int(p["note_midi"]) + pmid
                    e.pop("glide_from", None)
                    if prev is not None and abs(e["note"] - prev) >= 3 and e.get("style") != "chant":
                        e["glide_from"] = prev
                    prev = e["note"]
                tr = [x for x in e.get("tricks", []) if not x.startswith("pattern")]
                e["tricks"] = tr + [f"pattern slot L{p['level']}{' hold' if p['is_hold'] else ''}"]
                cur += d + p["pause_after_ms"] / 1000.0
            last = placed[-1]
            end = cur - last["pause_after_ms"] / 1000.0
            r["fitted_ms"] = int(round((end - t) * 1000))
        ln["pattern_line"] = pl["id"]
        ln["pattern_fit"] = r["score"]
        rep_lines.append(r)
        t = end + (pl["gap_after_ms"] or beat * 1000) / 1000.0
    rep = dict(pattern=pattern["name"], source=pattern["source"], bpm=bpm, lang=lang, floor_ms=floor,
               pitch="on" if pitch else "off", loose=loose, lines=rep_lines,
               mean_score=round(sum(r["score"] for r in rep_lines) / max(1, len(rep_lines)), 1),
               refused=sum(1 for r in rep_lines if r["status"] == "refused"))
    return score, rep


def _pattern_shift(pattern, sung):
    """whole octaves that move the pattern's median note nearest to our own melody's median."""
    pn = sorted(s["note_midi"] for ln in pattern["lines"] for s in ln["slots"] if s["note_midi"] is not None)
    on = sorted(e["note"] for ln in sung for e in ln["syllables"])
    if not pn or not on:
        return 0
    d = on[len(on) // 2] - pn[len(pn) // 2]
    return 12 * int(round(d / 12.0))


def report_text(rep):
    r = [f"PATTERN FIT  pattern {rep['pattern']} ({rep['source']})  bpm {rep['bpm']}  lang {rep['lang']}  "
         f"word floor {rep['floor_ms']} ms  pitch {rep['pitch']}{'  loose' if rep['loose'] else ''}",
         f"mean fit score {rep['mean_score']} / 100   refused lines {rep['refused']}", ""]
    for x in rep["lines"]:
        r.append(f"line {x['line'] + 1} -> pattern line {x['pattern_line']}: {x['status']}  score {x['score']}  "
                 f"{x['n_syl']} syllables / {x['n_slots']} slots  time {x.get('fitted_ms')} ms "
                 f"(pattern {x['pattern_ms']} ms)  |  {x['text']}")
        for mv in x["moves"]:
            r.append(f"    move: {mv}")
        for w in x["warnings"]:
            r.append(f"    WARNING: {w}")
        for k, mp in enumerate(x.get("map", [])):
            r.append(f"    {mp['t']:<8} -> slot {mp['slot']!s:<5} {mp['dur_ms']:>5} ms L{mp['level']}"
                     f"{' H' if mp['hold'] else '  '}  {mp['why']}")
    return "\n".join(r) + "\n"


def add_flags(ap):
    """--pattern, --pattern-pitch, --pattern-loose (sing_world / lyricsmith.main, fit_template)."""
    ap.add_argument("--pattern", default=None,
                    help="pattern json (tools/extract_pattern.py): take per-syllable TIMING from it instead of the "
                         "rules; the pattern bpm is used unless --bpm is typed (default none = old behaviour)")
    ap.add_argument("--pattern-pitch", default="off", choices=["on", "off"],
                    help="with --pattern: on = sing the pattern's notes (TEST ONLY, never publish: reference "
                         "melody); off = own melody rules (default)")
    ap.add_argument("--pattern-loose", action="store_true",
                    help="with --pattern: a line off by more than 2 syllables is stretched over the pattern "
                         "line instead of refused")


def from_args(score, a, bpm):
    """main.py hook: --pattern set -> (score, report) else (score, None)."""
    if not getattr(a, "pattern", None):
        return score, None
    p = ps.load(a.pattern)
    return apply(score, p, bpm, min_word_ms=getattr(a, "min_word_ms", "0"),
                 pitch=getattr(a, "pattern_pitch", "off") == "on", loose=getattr(a, "pattern_loose", False),
                 heavy_coda_hold=getattr(a, "heavy_coda_hold", None))


def pattern_bpm(path):
    return ps.load(path)["bpm"]
