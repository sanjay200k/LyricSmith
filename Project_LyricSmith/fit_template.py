"""LyricSmith FIT: pick a delivery template, fit any lyrics onto it.
Needs make_song.py, delivery.py, sing_voice.py in same folder.

Idea: each template = rhythm skeleton (note slots per line, pause point,
favourite hold spots) + loudness curve per stanza. Your line has M syllables,
template line has N slots. Spare slots (N > M) become DRAG on best words, or
fast REPEAT (fa fa fa fa) in chant templates. Speed (slow/normal/fast) is
set once per song by the template; lines never change speed.

Run:
  py fit_template.py --list
  py fit_template.py --lyrics sing.txt                   (auto pick template)
  py fit_template.py --lyrics sing.txt --template ballad
  py fit_template.py --lyrics sing.txt --sing --tag _f1  (also make wav)
  py fit_template.py --markup-to-plan marked_f1.txt [--tag _x]  (-> plan_from_markup_x.json)
  py fit_template.py --lyrics sing.txt --sing --backing --tag _f1   (wav with chords/drums)
Out: plan_X.json (machine plan), marked_X.txt (human edit), fit_X.txt (report)
Edit marked_X.txt then:  py sing_voice.py --lyrics marked_X.txt --auto off --bpm N
Blank line in lyrics = new stanza.
"""
import re, json, argparse, os, sys
import make_song as ms
import delivery as dv
from lyricsmith.song_structure import split_stanzas  # noqa: F401  (moved, day 1)

SPEEDS = ("slow", "normal", "fast")   # one speed per song, from the template
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_JSON = os.path.join(HERE, "templates.json")

# Auto pick: score = -syl*range_miss - pattern*fit_cost + mood*mood_match
#                     + repeat*repeat_match + energy*energy_match   (higher = better)
WEIGHTS = dict(syl=1.0, pattern=0.3, mood=2.0, repeat=1.0, energy=1.0)
NOT_MOOD = {"you", "me", "i", "my", "your", "we", "us", "our", "it", "is", "so", "both"}


def T(id, name, bpm, scale, pats, dyn, pref, end_drag, rep, mood, speed, profile=None):
    assert speed in SPEEDS, speed
    p = dict(profile or PROFILES[id])
    assert len(p["syl"]) == 2 and p["mood"] in MOODS and 0 <= p["energy"] <= 1, id
    return dict(id=id, name=name, bpm=bpm, scale=scale, patterns=pats, dynamics=dyn,
                extra_pref=pref, end_drag=end_drag, allow_repeat=rep, mood=set(mood.split()),
                speed=speed, profile=p)

# mood group -> words (bigger lists than the per-template mood words)
MOODS = {
    "calm": "calm sleep sleeping asleep sleepy night nights moon moonlight quiet gentle gently soft "
            "softly rest lullaby baby sweet dream dreams dreaming drift drifting peaceful peace hush "
            "still slow breeze star stars twinkle cradle hum whisper warm cozy pillow blanket serene "
            "silent silence lazy mellow evening dusk cat purr purrs low",
    "love": "love loving lover loved heart hearts kiss darling forever hold miss missing together "
            "sweetheart romance embrace mine yours touch arms beloved honey dear tender cherish "
            "treasure treasured adore",
    "sad": "cry crying cried sad sadness lonely alone goodbye rain tears tear pain lost broken die "
           "dying cold empty grey gray sorrow hurt hurting fallen dark darkness gone regret ache "
           "weep weeping wound bleed farewell",
    "happy": "happy dance dancing fun sun sunny party smile smiling summer play playing shine shining "
             "bright laugh laughing joy jump beat groove move celebrate tonight kuthu drum crowd "
             "go hey come yeah fa la oh",
    "power": "rise rising fly flying strong strength hope free freedom fight win stand brave sky high "
             "fire burn burning burns thunder roar roars power wild run never mountain champion storm "
             "angry rage loud",
    "prayer": "god light peace pray prayer lord grace holy amen soul heaven bless blessed faith spirit "
              "divine temple temples angel mercy praise",
    "story": "story road village river farm field home mother father old ancient tradition traditions "
             "once remember journey town land seasons ago years tale king",
    "street": "money city street streets game real hustle gang block hood cash grind boss crew flex "
              "ride neon skyscrapers",
}
MOODS = {g: set(w.split()) for g, w in MOODS.items()}

# per template: syllables per line it suits, repeat-friendly, mood group, energy 0..1
PROFILES = {
    "lullaby":      dict(syl=[6, 9],   repeat=False, mood="calm",   energy=0.1),
    "ballad":       dict(syl=[5, 8],   repeat=False, mood="love",   energy=0.4),
    "sad_slow":     dict(syl=[4, 6],   repeat=False, mood="sad",    energy=0.2),
    "pop_bounce":   dict(syl=[7, 9],   repeat=False, mood="happy",  energy=0.6),
    "power_chorus": dict(syl=[6, 9],   repeat=False, mood="power",  energy=0.8),
    "hook_chant":   dict(syl=[3, 7],   repeat=True,  mood="happy",  energy=0.85),
    "kuthu":        dict(syl=[3, 8],   repeat=True,  mood="happy",  energy=1.0),
    "rap_burst":    dict(syl=[11, 16], repeat=False, mood="street", energy=0.8),
    "folk_story":   dict(syl=[5, 8],   repeat=False, mood="story",  energy=0.4),
    "prayer":       dict(syl=[3, 6],   repeat=False, mood="prayer", energy=0.1),
}

TEMPLATES = [
    T("lullaby", "Lullaby: soft, long held line ends", 66, "pentatonic",
      ["xxxxxxxxxX", "xxxxx|xxxxXX", "xxxxxxxxXX"], ["soft", "soft", "normal"], 3, 2, False,
      "soft calm sleep night dream dreams moon moonlight quiet gentle cat stars rest lullaby baby sweet", "slow"),
    T("ballad", "Ballad: love song, builds up", 76, "minor",
      ["xxxxxxxxX", "xxxx|xxxxXX", "xxxxxxX"], ["soft", "normal", "loud"], 2, 2, False,
      "love heart miss gone tears alone kiss darling forever you me hold", "normal"),
    T("sad_slow", "Sad slow: heavy holds", 62, "minor",
      ["xxxxxxXX", "xxxXxxxX", "xxxx|xxxXX"], ["soft", "soft", "normal"], 3, 3, False,
      "cry sad lonely goodbye rain tears pain lost broken die", "slow"),
    T("pop_bounce", "Pop bounce: light, steady", 100, "major",
      ["xxxxxxxx", "xxxx|xxxx", "xxxxxxxX"], ["normal", "normal", "loud"], 0, 1, False,
      "happy dance fun sun party smile summer play shine", "normal"),
    T("power_chorus", "Power chorus: big, rising", 88, "major",
      ["xxxxXxxxxX", "xxxx|xxxxXX", "xxxxxxXX"], ["normal", "loud", "loud"], 2, 2, False,
      "rise fly strong hope free fight win stand brave sky high", "normal"),
    T("hook_chant", "Hook chant: repeat words fast", 96, "minor",
      ["xxxxXXX", "xxxx|xxxXXX", "xxxxxxxXX"], ["normal", "loud", "loud"], 3, 0, True,
      "go hey fire night wild run come yeah fa la oh", "fast"),
    T("kuthu", "Kuthu dance: fast, repeats", 112, "minor",
      ["xxxx|xxxxXX", "xxxxxxxxX", "xxXXXX"], ["loud", "loud", "loud"], 2, 0, True,
      "dance kuthu party beat drum crowd jump", "fast"),
    T("rap_burst", "Rap burst: many fast words", 90, "minor",
      ["xxxxxxxxxxxx", "xxxxxxxxxxx|xxx", "xxxxxxxxxx"], ["normal", "loud", "loud"], -2, 0, False,
      "money city street fight game real hustle", "fast"),
    T("folk_story", "Folk story: even, easy", 84, "pentatonic",
      ["xxxxxxx", "xxxxxxxX", "xxxx|xxxx"], ["normal", "normal", "normal"], 1, 1, False,
      "story road village river farm field home mother father old", "normal"),
    T("prayer", "Prayer: slow, very long holds", 60, "minor",
      ["xxxxxXX", "xxxxxxxXXX", "xxxXX"], ["soft", "normal", "soft"], 4, 3, False,
      "god light peace pray lord grace holy amen soul", "slow"),
]
BUILTIN = TEMPLATES                   # fallback when templates.json is missing or broken
BUILTIN_MOODS = MOODS


def to_json(tpls, moods):
    """Templates + mood lists -> the templates.json structure (sets -> sorted text)."""
    keys = ("id", "name", "bpm", "scale", "patterns", "dynamics", "extra_pref", "end_drag",
            "allow_repeat", "mood", "speed", "profile")
    return dict(_help="Edit freely. profile.syl = syllables per line it suits, profile.mood = one of "
                      "moods, energy 0..1. Missing/broken file -> built-in list in fit_template.py.",
                moods={g: " ".join(sorted(w)) for g, w in moods.items()},
                templates=[{k: (" ".join(sorted(t[k])) if k == "mood" else t[k]) for k in keys}
                           for t in tpls])


def load_templates(path=TEMPLATES_JSON):
    """-> (templates, moods, source). Reads templates.json; falls back to the built-in list."""
    global MOODS
    if not os.path.isfile(path):
        MOODS = BUILTIN_MOODS
        return BUILTIN, BUILTIN_MOODS, "built-in (no templates.json)"
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
        MOODS = {g: set(str(w).lower().split()) for g, w in d["moods"].items()}
        tpls = [T(t["id"], t["name"], int(t["bpm"]), t["scale"], list(t["patterns"]),
                  list(t["dynamics"]), t["extra_pref"], t["end_drag"], bool(t["allow_repeat"]),
                  t["mood"], t["speed"], t["profile"]) for t in d["templates"]]
        assert tpls and all(t["scale"] in ms.SCALES for t in tpls)
        for t in tpls:
            for p in t["patterns"]:
                assert parse_pat(p)["N"] > 0, p
        return tpls, MOODS, os.path.basename(path)
    except Exception as ex:
        print(f"WARN: {os.path.basename(path)} not usable ({ex.__class__.__name__}: {ex}); "
              f"using built-in templates")
        MOODS = BUILTIN_MOODS
        return BUILTIN, BUILTIN_MOODS, "built-in (templates.json broken)"


VOL = {"soft": -4, "normal": 0, "loud": 4}


def parse_pat(p):
    N = sum(1 for c in p if c in "xX")
    pause = p.index("|") if "|" in p else None
    pause_slots = sum(1 for c in p[:pause] if c in "xX") if pause is not None else None
    xs, k = [], 0
    for c in p:
        if c in "xX":
            if c == "X":
                xs.append(k)
            k += 1
    return dict(src=p, N=N, pause=pause_slots, X=xs)


TEMPLATES, MOODS, SOURCE = load_templates()
BY_ID = {t["id"]: t for t in TEMPLATES}


def tokens(line):
    out = []
    for tok in line.split():
        m = re.match(r"^(.*?)([.,;:!?…]*)$", tok)
        core, punct = m.group(1).strip("\"'“”‘’()[]"), m.group(2)
        if not core:
            continue
        out.append(dict(core=core, punct=punct, clean=core.lower().replace("’", "'"),
                        n=len(ms.syllables(core))))
    return out


def line_cost(M, tpl, k_in_stanza):
    pats = [parse_pat(p) for p in tpl["patterns"]]
    exp = k_in_stanza % len(pats)
    return min(abs(M + tpl["extra_pref"] - p["N"]) + (0 if i == exp else 1.0)
               for i, p in enumerate(pats))


def fit_line(words, tpl, k, dyn, closed, final):
    M = sum(w["n"] for w in words)
    pats = [parse_pat(p) for p in tpl["patterns"]]
    exp = k % len(pats)
    bi = min(range(len(pats)), key=lambda i: abs(M + tpl["extra_pref"] - pats[i]["N"]) + (0 if i == exp else 1.0))
    pat = pats[bi]; N = pat["N"]
    extras, surplus = max(0, N - M), max(0, M - N)
    last = len(words) - 1
    cum, c = [], 0
    for w in words:
        c += w["n"]; cum.append(c)
    prio = []
    for i, w in enumerate(words):
        p = 0
        if w["clean"] in ms.FUNC:
            p = -5
        else:
            if i == last:
                p += 4 + (1 if closed else 0)
            if w["clean"] in dv.EMOTION:
                p += 2
            if w["clean"] in dv.SOUND:
                p += 1
        prio.append(p)
    content = [i for i, w in enumerate(words) if w["clean"] not in ms.FUNC]
    if content:
        kw = max(content, key=lambda i: len(words[i]["clean"]))
        if len(words[kw]["clean"]) >= 5:
            prio[kw] += 1
    for xs in pat["X"]:
        s = min(max(1, int(round((xs + 0.5) / N * M))), M)
        wi = next(i for i, cc in enumerate(cum) if cc >= s)
        if words[wi]["clean"] not in ms.FUNC:
            prio[wi] += 2
    drag, rep, why = [0] * len(words), [1] * len(words), []
    e = extras
    if tpl["allow_repeat"] and e >= 3:
        cands = [i for i, w in enumerate(words) if w["n"] == 1 and w["clean"] not in ms.FUNC and prio[i] >= 1]
        if cands:
            ri = max(cands, key=lambda i: prio[i])
            rep[ri] = min(6, 1 + e); e = 0; prio[ri] = -9
            why.append(f"{words[ri]['core']}: repeat x{rep[ri]} ({extras} spare slots)")
    for _ in range(e):
        i = max(range(len(words)), key=lambda i: prio[i])
        if prio[i] < -2:
            break
        drag[i] = min(5, drag[i] + 1); prio[i] -= 2.5
    ed = tpl["end_drag"]
    if ed and rep[last] == 1 and words[last]["clean"] not in ms.FUNC:
        drag[last] = max(drag[last], ed)
    if final and rep[last] == 1:   # song ending: hold the last word end_drag more
        drag[last] = min(5, drag[last] + ed)
    for i, d in enumerate(drag):
        if d:
            why.append(f"{words[i]['core']}: drag x{d}")
    pause_at = None
    if pat["pause"] and len(words) > 2:
        s = round(pat["pause"] / N * M)
        for i, cc in enumerate(cum):
            if cc >= s:
                pause_at = i; break
        if pause_at is None or pause_at >= last or words[pause_at]["punct"]:
            pause_at = None
        else:
            why.append(f"pause after {words[pause_at]['core']}")
    tags = [dyn] if dyn != "normal" else []   # loudness only; no per-line speed
    # markup + plan words
    parts, pw = [], []
    for i, w in enumerate(words):
        s = w["core"] + "~" * drag[i] + (f"*{rep[i]}" if rep[i] > 1 else "") + w["punct"]
        parts.append(s)
        if pause_at == i:
            parts.append("|")
        pw.append(dict(w=w["core"], punct=w["punct"], dur=1 + drag[i], repeat=rep[i],
                       vol=VOL[dyn], pitch=pitch_hint(w["punct"], i == last, closed),
                       pause_after=0.4 if pause_at == i else 0.35 if w["punct"][:1] in (",", ";", ":") else 0.0))
    markup = "".join(f"[{t}] " for t in tags) + " ".join(parts)
    return markup, dict(pattern=pat["src"], slots=N, syllables=M, extras=extras, surplus=surplus,
                        tags=tags, words=pw), why


def fit_song(text, tpl):
    stanzas = split_stanzas(text)
    total = sum(len(s) for s in stanzas)
    n, marked, plan_lines, report = 0, [], [], []
    for si, st in enumerate(stanzas):
        dyn = tpl["dynamics"][si % len(tpl["dynamics"])]
        for k, line in enumerate(st):
            n += 1
            words = tokens(line)
            if not words:
                continue
            final = n == total
            closed = ms.is_closed(words[-1]["punct"], k, final)
            mk, pl, why = fit_line(words, tpl, k, dyn, closed, final)
            marked.append((mk, si, k))
            pl.update(id=n, stanza=si + 1, text=line)
            plan_lines.append(pl)
            report.append(f"L{n} stanza{si + 1} [{dyn}] syl={pl['syllables']} pattern {pl['pattern']} "
                          f"slots={pl['slots']} spare={pl['extras']}\n   in : {line}\n   out: {mk}\n"
                          + "".join(f"   - {w}\n" for w in why))
    return marked, plan_lines, report, len(stanzas)


def _in(w, group):                       # "dreams" also matches "dream"
    return w in group or (len(w) > 3 and w.endswith("s") and w[:-1] in group)


def song_features(text):
    """Numbers that describe the lyrics (no API, plain rules)."""
    stanzas = split_stanzas(text)
    lines = [l for s in stanzas for l in s]
    toks = [tokens(l) for l in lines]
    syl = [sum(w["n"] for w in t) for t in toks]
    allw = [w["clean"] for t in toks for w in t]
    content = [[w["clean"] for w in t if w["clean"] not in ms.FUNC and w["clean"] not in NOT_MOOD]
               for t in toks]
    norm = [" ".join(w["clean"] for w in t) for t in toks]
    rep_lines = sum(1 for n in norm if n and norm.count(n) > 1)
    flat = [w for c in content for w in c]
    rep_words = sum(1 for c in content for w in c if c.count(w) > 1)       # go wild, go free
    rep_words += sum(1 for w in set(flat) if flat.count(w) >= 3)           # hook word in song
    sound = sum(1 for w in allw if w in dv.SOUND)
    ends = [t[-1]["punct"] if t else "" for t in toks]
    excl = sum(l.count("!") for l in lines)
    ques = sum(l.count("?") for l in lines)
    moods = {g: sum(1 for w in flat if _in(w, ws)) for g, ws in MOODS.items()}
    n, nw = max(1, len(lines)), max(1, len(allw))
    repeat = min(1.0, 1.5 * rep_lines / n + 3 * rep_words / max(1, len(flat)) + 5 * sound / nw)
    hi, lo = moods.get("happy", 0) + moods.get("power", 0), moods.get("calm", 0) + moods.get("sad", 0) + moods.get("prayer", 0)
    mean = float(sum(syl) / n)
    mood_e = ((hi - lo) / (hi + lo) + 1) / 2 if hi + lo else 0.5      # 0 calm .. 1 hype words
    energy = (0.25 * min(1.0, 2 * excl / n) + 0.2 * min(1.0, 8 * sound / nw)     # ! and la/hey
              + 0.2 * min(1.0, max(0.0, (9 - mean) / 5)) + 0.35 * mood_e)        # short lines, words
    return dict(lines=len(lines), stanzas=len(stanzas),
                lines_per_stanza=round(len(lines) / max(1, len(stanzas)), 1),
                syl=syl, syl_mean=round(mean, 1),
                syl_spread=round(float((sum((s - mean) ** 2 for s in syl) / n) ** 0.5), 1),
                repeated_lines=rep_lines, repeated_words=rep_words, sound_words=sound,
                excl=excl, ques=ques, comma_end=sum(1 for e in ends if e[:1] in ",;:"),
                period_end=sum(1 for e in ends if e[:1] in ".!?"),
                moods=moods, repeat=round(repeat, 2), energy=round(min(1.0, energy), 2))


def score_template(t, F, stanzas):
    """-> dict of weighted terms + total for one template."""
    p, W = t["profile"], WEIGHTS
    lo, hi = p["syl"]
    miss = sum(max(0, lo - m, m - hi) for m in F["syl"]) / max(1, len(F["syl"]))
    costs = [line_cost(sum(w["n"] for w in tokens(l)), t, k) for s in stanzas for k, l in enumerate(s)]
    fit = sum(costs) / max(1, len(costs))
    hits, tot = F["moods"][p["mood"]], sum(F["moods"].values())
    mood = hits / tot * min(1.0, tot / 3) if tot else 0.0
    rep = 1 - abs(F["repeat"] - (1.0 if p["repeat"] else 0.0))
    en = 1 - abs(F["energy"] - p["energy"])
    terms = dict(syl=-W["syl"] * miss, pattern=-W["pattern"] * fit, mood=W["mood"] * mood,
                 repeat=W["repeat"] * rep, energy=W["energy"] * en)
    return dict(t=t, total=sum(terms.values()), terms=terms, miss=miss, hits=hits)


def reason(r, F):
    """One plain line: why this template fits (or does not)."""
    t, p = r["t"], r["t"]["profile"]
    lo, hi = p["syl"]
    fits = "fits" if r["miss"] < 0.5 else "misses"
    rp = (f"repeats ({F['repeated_lines']} lines, {F['repeated_words']} words, {F['sound_words']} sound words)"
          if F["repeat"] >= 0.3 else "no repeats")
    lvl = "low" if F["energy"] < 0.35 else "high" if F["energy"] > 0.65 else "mid"
    return (f"{t['id']}: {F['syl_mean']:g} syl/line {fits} {lo}-{hi} range, {r['hits']} {p['mood']} words, "
            f"{rp}, {lvl} energy ({F['energy']:.2f} vs {p['energy']:g})")


def choose(text, name):
    """-> (template, ranked rows, song features). name='auto' = best score, else forced."""
    stanzas = split_stanzas(text)
    F = song_features(text)
    rows = sorted((score_template(t, F, stanzas) for t in TEMPLATES), key=lambda r: -r["total"])
    pick = BY_ID[name] if name != "auto" else rows[0]["t"]
    return pick, rows, F


def pitch_hint(punct, last, closed):
    """Same pitch rule as fit_line: ? rises, the last word of a closed line falls."""
    return "up" if "?" in punct else "fall" if (last and closed) else "mid"


def markup_to_plan(path):
    """Edited markup file -> plan dict (keeps pitch hints, stanzas and inner '_')."""
    with open(path, encoding="utf-8-sig") as f:
        stanzas = split_stanzas(f.read())
    total = sum(len(s) for s in stanzas)
    out, n = [], 0
    for si, st in enumerate(stanzas):
        for k, raw in enumerate(st):
            n += 1
            tags, ws = dv.parse_line(raw)
            wl = [w for w in ws if w["kind"] == "word"]
            closed = ms.is_closed(wl[-1]["punct"], k, n == total) if wl else False
            words = []
            for w in ws:
                if w["kind"] == "pause":
                    if words:
                        words[-1]["pause_after"] = 0.4
                    continue
                words.append(dict(w=w["raw"], punct=w["punct"], dur=1 + w["drag"], repeat=w["rep"],
                                  vol=VOL["soft" if "soft" in tags else "loud" if "loud" in tags else "normal"]
                                  + (4 if w["emph"] == "loud" else -4 if w["emph"] == "soft" else 0),
                                  pitch=pitch_hint(w["punct"], w is wl[-1], closed),
                                  pause_after=0.35 if w["punct"][:1] in (",", ";", ":") else 0.0))
            text = re.sub(r"\s+", " ", re.sub(r"\*\d+|[~^|]|_(?=[\s.,;:!?…]|$)|\[\w+\]\s*", "", raw))
            out.append(dict(id=n, stanza=si + 1, text=text.strip(), tags=tags, words=words))
    return dict(song=dict(template="custom", speed="normal", lang="en", stanzas=len(stanzas)), lines=out)


def pattern_main(a):
    """--pattern: timing from a pattern json (lyricsmith/pattern_fit.py) -> score{tag}.json + fit_report{tag}.txt/.json
    in the current folder; --sing renders with sing_world (WORLD chain, -> out/<tag>/), not sing_voice."""
    import subprocess
    from lyricsmith import pattern_fit as pf, pattern_schema as ps
    p = ps.load(a.pattern)
    bpm, scale = a.bpm or int(round(p["bpm"])), a.scale or "minor"
    score, rep = dv.build_score(ms.read_lyrics(a.lyrics), bpm, a.seed, scale, True)
    score, frep = pf.apply(score, p, bpm, pitch=a.pattern_pitch == "on", loose=a.pattern_loose)
    txt = pf.report_text(frep)
    print(txt)
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"fit_report{a.tag}.txt", "w", encoding="utf-8") as f:
        f.write(txt)
    with open(f"fit_report{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(frep, f, ensure_ascii=False, indent=1)
    print(f"wrote score{a.tag}.json fit_report{a.tag}.txt fit_report{a.tag}.json")
    if not a.sing:
        return 0
    cmd = [sys.executable, os.path.join(HERE, "sing_world.py"), "--lyrics", a.lyrics, "--pattern", a.pattern,
           "--pattern-pitch", a.pattern_pitch, "--tag", a.tag or "_px", "--seed", str(a.seed), "--scale", scale]
    cmd += (["--pattern-loose"] if a.pattern_loose else []) + (["--bpm", str(a.bpm)] if a.bpm else []) \
        + (["--voice", a.voice] if a.voice else []) + (["--backing"] if a.backing else [])
    print("sing:", " ".join(cmd), flush=True)
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="sing.txt")
    ap.add_argument("--template", default="auto", choices=["auto"] + list(BY_ID))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--markup-to-plan")
    ap.add_argument("--bpm", type=int)
    ap.add_argument("--scale", choices=list(ms.SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="")
    ap.add_argument("--sing", action="store_true", help="also render wav with voice")
    ap.add_argument("--engine", default="edge", choices=["sapi", "edge", "espeak"])
    ap.add_argument("--voice", default="")
    ap.add_argument("--shift", type=float, default=0.0)
    ap.add_argument("--depth", type=float, default=1.0)
    ap.add_argument("--backing", action="store_true", help="with --sing: add chords/bass/drums")
    ap.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap.add_argument("--shifter", default="auto", choices=["auto", "vocoder", "world"],
                    help="with --sing: world keeps formants (needs pyworld); auto = world if installed")
    from lyricsmith import pattern_fit as pf
    pf.add_flags(ap)                             # --pattern --pattern-pitch --pattern-loose (pattern transfer)
    a = ap.parse_args()
    ms.utf8_console()
    if a.list:
        for t in TEMPLATES:
            print(f"{t['id']:13} bpm {t['bpm']:3} {t['scale']:10} {t['name']}")
        sys.exit()
    if a.markup_to_plan:
        plan = markup_to_plan(a.markup_to_plan)
        out = f"plan_from_markup{a.tag}.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=2)
        print("wrote", out); sys.exit()
    ms.read_lyrics(a.lyrics)                     # clean exit on missing / empty file
    if a.pattern:
        sys.exit(pattern_main(a))
    with open(a.lyrics, encoding="utf-8-sig") as f:
        text = f.read()
    tpl, rows, F = choose(text, a.template)
    bpm, scale = a.bpm or tpl["bpm"], a.scale or tpl["scale"]
    why_pick = reason(next(r for r in rows if r["t"] is tpl), F)
    if a.template != "auto":
        why_pick += " (chosen by --template)"
    print(f"templates from: {SOURCE}")
    print(f"song: {F['lines']} lines, {F['stanzas']} stanzas, {F['syl_mean']:g}+-{F['syl_spread']:g} syl/line, "
          f"repeat {F['repeat']:.2f}, energy {F['energy']:.2f}, ! {F['excl']}, ? {F['ques']}, "
          f"ends comma {F['comma_end']} / period {F['period_end']}")
    print("mood words: " + (", ".join(f"{g} {n}" for g, n in sorted(F["moods"].items(), key=lambda x: -x[1]) if n)
                            or "none"))
    print("top 3 (higher score = better fit):")
    for i, r in enumerate(rows[:3], 1):
        print(f"  {i}. {r['t']['id']:13} score {r['total']:5.2f} = "
              + " ".join(f"{k} {v:+.2f}" for k, v in r["terms"].items()))
        print(f"     {reason(r, F)}")
    print(f"template: {tpl['id']}, speed: {tpl['speed']}")
    print(f"reason: {why_pick}")
    print(f"using: {tpl['id']}  speed {tpl['speed']}  bpm {bpm}  scale {scale}\n")
    marked, plan_lines, report, ns = fit_song(text, tpl)
    plan = dict(song=dict(template=tpl["id"], speed=tpl["speed"], bpm=bpm, scale=scale, lang="en", stanzas=ns,
                          reason=why_pick), lines=plan_lines)
    with open(f"plan{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    with open(f"marked{a.tag}.txt", "w", encoding="utf-8") as f:     # blank line between stanzas
        f.write("".join(("\n" if k == 0 and si else "") + mk + "\n" for mk, si, k in marked))
    with open(f"fit{a.tag}.txt", "w", encoding="utf-8") as f:
        f.write(f"template: {tpl['id']}, speed: {tpl['speed']}\nreason: {why_pick}\nbpm {bpm} scale {scale}\n\n"
                + "\n".join(report))
    print("\n".join(report))
    print(f"wrote plan{a.tag}.json marked{a.tag}.txt fit{a.tag}.txt")
    print(f"sing it:  py sing_voice.py --lyrics marked{a.tag}.txt --auto off --bpm {bpm} --scale {scale} --tag {a.tag or '_x'}")
    if a.sing:
        import sing_voice as sv
        score = dv.build_score([("male_solo", mk, si, k) for mk, si, k in marked], bpm, a.seed, scale,
                               False, song_speed=tpl["speed"])[0]
        with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
            json.dump(score, f, ensure_ascii=False, indent=2)
        print(dv.level_summary(score))
        print("making voice, wait...")
        mix = sv.render_sung(score, a.engine, a.voice, a.shift, a.depth, a.shifter)
        if a.backing:
            back, names = ms.backing_audio(score, bpm, scale, len(mix), a.beat)
            mix = mix * 0.9 + back
            print("chords per bar:", " ".join(names))
        ms.write_wav(f"sing{a.tag}.wav", mix)
        print(f"wrote sing{a.tag}.wav")
