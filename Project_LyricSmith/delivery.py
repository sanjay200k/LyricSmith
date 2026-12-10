"""LyricSmith DELIVERY: read lines, decide where to slow, drag, repeat fast.
Needs make_song.py (v2) in same folder.

Run:   py delivery.py --lyrics sing.txt --bpm 80 --tag _s1
Out:   delivery_s1.txt  (readable plan: what AI decided + why)
       delivery_s1.json (per word actions)
       score_s1.json    (note/time/volume per syllable)
       preview_s1.wav   (robot voice, voice only)

Manual markup (you decide, overrides AI):
   word~     drag word (more ~ = longer):  love~~~
   word*4    repeat word 4 times, fast:    fa*4
   word^     loud / push        word_   soft
   |         short pause
   [slow] [fast] [soft] [loud] [whisper]  at line start = whole line
   looove / heyyy   long spelling = drag
AI auto rules (turn off with --auto off): drag end of line, drag emotion
words, repeat written runs (fa fa fa fa = fa*4), repeat lone sound words
(Hey!), loud on !, rise on ?, slow on long/key words.
"""
import re, json, math, random, argparse
import numpy as np
import make_song as ms
from text_frontend import tamil
from lyricsmith.lyrics_parser import EMOTION, SOUND, parse_line, show  # noqa: F401  (moved, day 1)
from lyricsmith.melody_generator import (BEAT_UNIT, LEVELS, PITCH_WINDOW, speed_level,  # noqa: F401
                                         squeeze_notes, NOTE_NAMES, note_name, level_summary)
from lyricsmith import speed_model as sm
from lyricsmith import word_pattern as wp

SPEED = {"slow": 1.5, "fast": 0.7}          # old per-line factors (kept for reference; tags now move 1 level)
SONG_SPEED = {"slow": 1.15, "normal": 1.0, "fast": 0.87}  # whole song (template); bpm already sets tempo

SCHEMA = 2                         # score.json line key "schema"; 2 = Tamil tags (length, coda, ...)


# ---------- AI decisions ----------
def auto_decide(words, closed, final):
    wl = [w for w in words if w["kind"] == "word"]
    # written repeat: fa fa fa fa -> fa*4
    out, i = [], 0
    while i < len(words):
        w = words[i]
        if w["kind"] == "word" and not w["manual_rep"]:
            j = i
            while (j + 1 < len(words) and words[j + 1]["kind"] == "word"
                   and words[j + 1]["clean"].lower() == w["clean"].lower()
                   and not words[j + 1]["manual_rep"] and not words[j]["punct"]):
                j += 1
            if j - i + 1 >= 3:
                w = dict(words[j]); w["rep"] = j - i + 1
                w["disp"] = words[i]["disp"]
                w["reasons"] = [f"written run x{w['rep']} -> repeat fast"]
                out.append(w); i = j + 1; continue
        out.append(w); i += 1
    words[:] = out
    wl = [w for w in words if w["kind"] == "word"]
    if len(wl) == 1 and wl[0]["clean"].lower() in SOUND and wl[0]["rep"] == 1:
        wl[0]["rep"] = 4; wl[0]["reasons"].append("lone sound word -> repeat x4 fast")
    content = [w for w in wl if w["clean"].lower() not in ms.FUNC]
    if content:
        k = max(content, key=lambda w: len(w["clean"]))
        if len(k["clean"]) >= 5:
            k["key"] = True
    for w in wl:
        lw = w["clean"].lower()
        if lw in EMOTION and not w["manual_drag"] and w["rep"] == 1:
            w["drag"] = 1; w["reasons"].append("emotion word -> drag x1")
        if lw in SOUND and w["rep"] == 1 and len(wl) > 1 and not w["manual_drag"]:
            w["drag"] = max(w["drag"], 1); w["reasons"].append("sound word -> drag x1")
        if "!" in w["punct"] and not w["emph"]:
            w["emph"] = "loud"; w["reasons"].append("! -> loud")
        if w["key"] and not w["slow"]:
            w["slow"] = True; w["reasons"].append("key word -> slow")
        elif len(ms.syllables(w["clean"])) >= 3 and w["drag"] == 0:
            w["slow"] = True; w["reasons"].append("long word -> slow")
    last = wl[-1]
    if not last["manual_drag"] and last["rep"] == 1:
        d = 4 if final else 2 if closed else 1
        last["drag"] = max(last["drag"], d)
        last["reasons"].append(f"end of {'song' if final else 'line'} -> drag x{d}")
    if "?" in last["punct"]:
        last["rise"] = True; last["reasons"].append("? -> pitch rise")


# ---------- words -> notes ----------
def build_score(lines, bpm, seed, scale, auto, song_speed=None, wiggle=0.2, heavy_coda_hold=None,
                speed_model=None):
    """song_speed: None = manual markup, [slow]/[fast] line tags work.
    "slow"/"normal"/"fast" (from fit_template) = one speed for the whole
    song, and [slow]/[fast] line tags are ignored.
    wiggle: chance (0..1) that a melody note moves one scale step (0 = off).
    heavy_coda_hold: Tamil kuril + sonorant coda may hold (None = tamil.HEAVY_CODA_HOLD).
    speed_model: lyricsmith.speed_model.SpeedModel (--speed-source learned|auto) or None = rules only."""
    hch = tamil.HEAVY_CODA_HOLD if heavy_coda_hold is None else heavy_coda_hold
    rnd = random.Random(seed)
    iv = ms.SCALES[scale]; n = len(iv)
    dom = iv.index(7) if 7 in iv else n - 1
    note_of = lambda d: ms.TONIC + iv[d % n] + 12 * (d // n)
    beat = 60 / bpm
    N = len(lines)
    t, score, report = 0.0, [], []
    wid = 0

    for lid in range(N):
        role, raw, _, k_st, st_end = ms.line_info(lines, lid)
        tags, words = parse_line(raw)
        wl = [w for w in words if w["kind"] == "word"]
        if not wl:
            continue
        final = lid == N - 1
        closed = ms.is_closed(wl[-1]["punct"], k_st, final)
        if auto:
            auto_decide(words, closed, final)
        wl = [w for w in words if w["kind"] == "word"]
        # one beat grid for the whole song; [slow]/[fast] move a syllable one LEVEL instead
        speed = SONG_SPEED[song_speed] if song_speed else 1.0
        lvl_tags = [] if song_speed else tags          # template songs ignore line tags (as before)
        unit = BEAT_UNIT * beat * speed
        f = lid / max(1, N - 1)
        base = -14 + 5 * f + (5 if "loud" in tags else 0) - (5 if "soft" in tags else 0) \
               - (8 if "whisper" in tags else 0)
        breathy = 0.5 if "whisper" in tags else 0.0

        # phrases
        phrases, cur = [], []
        for w in words:
            if w["kind"] == "pause":
                if cur:
                    phrases.append(dict(ws=cur, after=0.9 if w.get("long") else 0.4)); cur = []
                continue
            cur.append(w)
            if "..." in w["punct"] or "…" in w["punct"]:
                phrases.append(dict(ws=cur, after=0.9)); cur = []
            elif w["punct"][:1] in (",", ";", ":"):
                phrases.append(dict(ws=cur, after=0.35)); cur = []
        if cur:
            phrases.append(dict(ws=cur, after=0.0))
        phrases[-1]["after"] = 0.0

        out = []
        for pi, ph in enumerate(phrases):
            last_phrase = pi == len(phrases) - 1
            slots = []                                   # one slot per syllable
            for w in ph["ws"]:
                w["_sy"] = ms.syllables(w["clean"])
                w["_tg"] = [tamil.tag(s) for s in w["_sy"]] if tamil.has_tamil(w["clean"]) else None
                w["_hold"] = len(w["_sy"]) - 1               # syllable that takes the word's drag
                if w["_tg"]:
                    w["_hold"] = tamil.hold_index(w["_tg"], hch)
                    if w["drag"] and w["_hold"] != len(w["_sy"]) - 1:
                        w["reasons"].append(
                            f"Tamil: {w['_sy'][-1]} is {w['_tg'][-1]['length']} -> hold moved to "
                            f"{w['_sy'][w['_hold']]} ({w['_tg'][w['_hold']]['length']})"
                            if w["_hold"] is not None else
                            f"Tamil: {w['_sy'][-1]} is {w['_tg'][-1]['length']}, no holdable syllable -> kept short")
                for si in range(len(w["_sy"])):
                    slots.append((w, si))
            m = len(slots)
            rise = any(w["rise"] for w in ph["ws"])
            target = ((0 if closed else dom) + (2 if rise else 0)) if last_phrase else 2
            start_deg = 1 if pi == 0 else 2
            peak = 2 + 2 * f
            degs, wig = [], []
            for j, (w, si) in enumerate(slots):
                p = j / (m - 1) if m > 1 else 1.0
                d = round((start_deg + peak * math.sin(math.pi * p)) * (1 - p ** 3) + target * p ** 3)
                if w["key"] and si == 0:
                    d += 1
                moved = rnd.random() < wiggle and j != m - 1      # random one-step wiggle
                if moved:
                    d += rnd.choice([-1, 1])
                degs.append(max(0, d)); wig.append(moved)
            degs[-1] = target
            k = 0
            pn = None
            for w in ph["ws"]:
                sy, tg = w["_sy"], w["_tg"]
                is_func = w["clean"].lower() in ms.FUNC and w["drag"] == 0 and w["rep"] == 1
                for r in range(w["rep"]):
                    wid += 1
                    for si, s in enumerate(sy):
                        d = degs[k + si]
                        note = note_of(d)
                        tricks = []
                        lastsyl = (si == len(sy) - 1)
                        final_syl = si == w["_hold"] and (r == w["rep"] - 1)   # = last syllable (English)
                        lvl = speed_level(w, is_func, final_syl, lvl_tags)
                        if speed_model is not None:
                            wi = next((i for i, x in enumerate(wl) if x is w), len(wl) - 1)
                            lvl = sm.level_for(speed_model, w, wi, len(wl), s, si, len(sy), lvl, lvl_tags)
                        if tg and not tamil.holdable(tg[si], hch):
                            lvl = min(lvl, 2)                 # kuril (not held): never stretched
                        dur = LEVELS[lvl][1] * unit
                        if w["rep"] > 1:
                            vol = base - 4 + 5 * (r / max(1, w["rep"] - 1))
                            if r == 0: tricks.append(f"repeat x{w['rep']}")
                        else:
                            vol = base + (3 if si == 0 and not is_func else 0) - (3 if is_func else 0)
                            if w["slow"] and si == 0: tricks.append("slow")
                        if w["emph"] == "loud": vol += 4
                        if w["emph"] == "soft": vol -= 4
                        e = dict(t=s, note=note, style="normal", word=w["clean"],
                                 wid=wid, sidx=si, nsy=len(sy))
                        if wig[k + si]:
                            e["wiggled"] = True
                        if tg:
                            e.update(length=tg[si]["length"], coda=tg[si]["coda"],
                                     coda_type=tg[si]["coda_type"], weight=tg[si]["weight"],
                                     rom=tg[si]["romanized"])
                        if w["rep"] > 1:
                            e["style"] = "chant"; e["gate"] = 0.8
                        elif is_func:
                            e["gate"] = 0.75
                        e["speed"] = lvl
                        if final_syl and w["drag"]:
                            e["style"] = "hold"; tricks.append(f"drag x{w['drag']} -> level {lvl}")
                            if dur >= 0.55:
                                e["vib_cents"] = 45 if (final and last_phrase and w is ph["ws"][-1]) else 35
                                e["vib_delay"] = 0.35
                            if w["drag"] >= 2:
                                e["shape"] = "swell"
                            if final and last_phrase and w is ph["ws"][-1]:
                                e["shape"] = "fade"; tricks.append("fade_out")
                        if pn is not None and abs(note - pn) >= 3 and w["rep"] == 1:
                            e["glide_from"] = pn; tricks.append("portamento")
                        if breathy:
                            e["breath"] = breathy
                        e["detune_cents"] = round(rnd.uniform(-6, 6), 1)
                        e["dur_s"] = dur
                        e["vol_db"] = max(-30, min(-3, round(vol, 1)))
                        e["tricks"] = tricks
                        out.append(e); pn = note
                k += len(sy)
            if ph["after"]:
                out.append(dict(_pause=ph["after"] * beat))
        fin, tt = [], t
        for e in out:
            if "_pause" in e:
                tt += e["_pause"]; continue
            e["start_s"] = round(tt, 3); e["dur_s"] = round(e["dur_s"], 3)
            tt += e["dur_s"]; fin.append(e)
        t = tt + ms.line_gap(closed, st_end and not final, beat)
        score.append(dict(id=lid, role=role, text=raw, syllables=fin, schema=SCHEMA))
        report.append(dict(line=lid + 1, closed=closed, input=raw, output=show(words, tags),
                           why=[f"{w['disp']}: " + "; ".join(w["reasons"]) for w in wl if w["reasons"]],
                           words=[{k2: w[k2] for k2 in ("clean", "drag", "rep", "slow", "emph", "key", "rise", "reasons")}
                                  for w in wl]))
    squeeze_notes(score, scale)
    return score, report


def dump_syllables(score):
    """Text rows: syllable | length | coda_type | weight | romanized | level (+HOLD). English = '-'."""
    rows = []
    for l in score:
        rows.append(f"L{l['id'] + 1}: {l['text']}")
        for e in l["syllables"]:
            hold = " HOLD" if e.get("style") == "hold" else ""
            rows.append(f"  {e['t']:<8} | {e.get('length', '-'):<5} | {e.get('coda_type') or '-':<8} | "
                        f"{e.get('weight', '-'):<5} | {e.get('rom', e['t']):<8} | L{e.get('speed', '?')}{hold}")
    return "\n".join(rows)


def add_tamil_flags(ap):
    """--dump-syllables and --heavy-coda-hold / --no-heavy-coda-hold (delivery + sing_world)."""
    ap.add_argument("--dump-syllables", action="store_true",
                    help="print syllable | length | coda_type | weight | romanized per line, no audio")
    ap.add_argument("--heavy-coda-hold", action=argparse.BooleanOptionalAction, default=None,
                    help="Tamil kuril + sonorant coda may hold (default: tamil.HEAVY_CODA_HOLD = on)")
    add_speed_flags(ap)


def add_speed_flags(ap):
    """--speed-source rules|learned|auto and --patterns-db (delivery + sing_world)."""
    ap.add_argument("--speed-source", default="rules", choices=list(sm.SOURCES),
                    help="speed level per syllable: rules (default) | learned (k-NN on patterns.db, rules "
                         "where it has no data) | auto (learned only with >= 500 syllables in the db)")
    ap.add_argument("--patterns-db", default=sm.DEFAULT_DB,
                    help="patterns database from tools/extract_patterns.py (default patterns.db)")
    wp.add_flags(ap)                      # --small-word-floor --min-word-ms --group-small (v3.8)


def speed_model_from_args(a):
    """--speed-source + --patterns-db -> SpeedModel or None (rules); prints what it uses."""
    m = sm.choose(getattr(a, "speed_source", "rules"), getattr(a, "patterns_db", sm.DEFAULT_DB),
                  warn=lambda s: print("WARNING:", s))
    if m is not None:
        print(f"speed source {a.speed_source}: {m.summary()}")
    return m


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="sing.txt")
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--auto", default="on", choices=["on", "off"])
    ap.add_argument("--backing", action="store_true", help="add chords/bass/drums")
    ap.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    add_tamil_flags(ap)
    a = ap.parse_args()
    ms.utf8_console()
    lines = ms.read_lyrics(a.lyrics)
    score, report = build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle,
                                heavy_coda_hold=a.heavy_coda_hold, speed_model=speed_model_from_args(a))
    score, prep = wp.from_args(score, a, a.bpm)
    if prep:
        with open(f"fit{a.tag}.txt", "w", encoding="utf-8") as f:
            f.write(wp.report_text(prep))
        print(wp.report_text(prep))
    ms.require_notes(score, a.lyrics)
    if a.dump_syllables:
        print(dump_syllables(score)); raise SystemExit
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    txt = []
    for r in report:
        txt += [f"=== LINE {r['line']} ({'closed' if r['closed'] else 'open'}) ===",
                f"INPUT : {r['input']}", f"OUTPUT: {r['output']}"]
        txt += [f"  - {x}" for x in r["why"]] or ["  - (no changes)"]
        txt.append("")
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(txt))
    print("\n".join(txt))
    print(level_summary(score))
    voice = ms.voice_audio(score)
    mix = voice
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, len(voice), a.beat)
        mix = voice * 0.9 + back
        print("chords per bar:", " ".join(names))
    ms.write_wav(f"preview{a.tag}.wav", mix)
    print(f"wrote delivery{a.tag}.txt delivery{a.tag}.json score{a.tag}.json preview{a.tag}.wav")
