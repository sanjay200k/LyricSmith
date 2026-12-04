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
  py fit_template.py --markup-to-plan marked_f1.txt      (markup -> plan json)
Out: plan_X.json (machine plan), marked_X.txt (human edit), fit_X.txt (report)
Edit marked_X.txt then:  py sing_voice.py --lyrics marked_X.txt --auto off --bpm N
Blank line in lyrics = new stanza.
"""
import re, json, argparse, os, sys
import make_song as ms
import delivery as dv

SPEEDS = ("slow", "normal", "fast")   # one speed per song, from the template


def T(id, name, bpm, scale, pats, dyn, pref, end_drag, rep, mood, speed):
    assert speed in SPEEDS, speed
    return dict(id=id, name=name, bpm=bpm, scale=scale, patterns=pats, dynamics=dyn,
                extra_pref=pref, end_drag=end_drag, allow_repeat=rep, mood=set(mood.split()),
                speed=speed)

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
BY_ID = {t["id"]: t for t in TEMPLATES}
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


def split_stanzas(text):
    st, cur = [], []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            if cur:
                st.append(cur); cur = []
            continue
        m = ms.LABEL.match(s)
        if m:
            s = m.group(3).strip()
            if not s:
                continue
        cur.append(s)
    if cur:
        st.append(cur)
    return st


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
                       vol=VOL[dyn], pitch=("up" if "?" in w["punct"] else "fall" if (i == last and closed) else "mid"),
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
            lp = words[-1]["punct"]
            closed = lp[:1] in (".", "!", "?") or (lp == "" and k % 2 == 1)
            final = n == total
            mk, pl, why = fit_line(words, tpl, k, dyn, closed, final)
            marked.append(mk)
            pl.update(id=n, stanza=si + 1, text=line)
            plan_lines.append(pl)
            report.append(f"L{n} stanza{si + 1} [{dyn}] syl={pl['syllables']} pattern {pl['pattern']} "
                          f"slots={pl['slots']} spare={pl['extras']}\n   in : {line}\n   out: {mk}\n"
                          + "".join(f"   - {w}\n" for w in why))
    return marked, plan_lines, report, len(stanzas)


def choose(text, name):
    stanzas = split_stanzas(text)
    words = [w for s in stanzas for l in s for w in tokens(l)]
    rows = []
    for t in TEMPLATES:
        costs = [line_cost(sum(w["n"] for w in tokens(l)), t, k) for s in stanzas for k, l in enumerate(s)]
        hits = sum(1 for w in words if w["clean"] in t["mood"])
        rows.append((sum(costs) / max(1, len(costs)) - 0.6 * min(hits, 5), sum(costs) / max(1, len(costs)), hits, t))
    rows.sort(key=lambda r: r[0])
    pick = BY_ID[name] if name != "auto" else rows[0][3]
    return pick, rows


def markup_to_plan(path):
    lines = [l.strip() for l in open(path, encoding="utf-8") if l.strip()]
    out = []
    for i, raw in enumerate(lines, 1):
        tags, ws = dv.parse_line(raw)
        words, pause_next = [], False
        for w in ws:
            if w["kind"] == "pause":
                if words:
                    words[-1]["pause_after"] = 0.4
                continue
            words.append(dict(w=w["clean"], punct=w["punct"], dur=1 + w["drag"], repeat=w["rep"],
                              vol=VOL["soft" if "soft" in tags else "loud" if "loud" in tags else "normal"]
                              + (4 if w["emph"] == "loud" else -4 if w["emph"] == "soft" else 0),
                              pitch="mid", pause_after=0.35 if w["punct"][:1] in (",", ";", ":") else 0.0))
        out.append(dict(id=i, text=re.sub(r"\*\d+|[~^_|]|\[\w+\]\s*", "", raw), tags=tags, words=words))
    return dict(song=dict(template="custom", speed="normal", lang="en"), lines=out)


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
    ap.add_argument("--engine", default="sapi" if os.name == "nt" else "espeak", choices=["sapi", "edge", "espeak"])
    ap.add_argument("--voice", default="")
    ap.add_argument("--shift", type=float, default=0.0)
    ap.add_argument("--depth", type=float, default=1.0)
    a = ap.parse_args()
    if a.list:
        for t in TEMPLATES:
            print(f"{t['id']:13} bpm {t['bpm']:3} {t['scale']:10} {t['name']}")
        sys.exit()
    if a.markup_to_plan:
        plan = markup_to_plan(a.markup_to_plan)
        json.dump(plan, open("plan_from_markup.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("wrote plan_from_markup.json"); sys.exit()
    text = open(a.lyrics, encoding="utf-8").read()
    tpl, rows = choose(text, a.template)
    bpm, scale = a.bpm or tpl["bpm"], a.scale or tpl["scale"]
    print(f"template: {tpl['id']}, speed: {tpl['speed']}")
    print("template ranking (lower score = better fit):")
    for sc, cost, hits, t in rows[:4]:
        print(f"  {t['id']:13} score {sc:5.2f}  fit-cost {cost:4.2f}  mood-words {hits}")
    print(f"using: {tpl['id']}  speed {tpl['speed']}  bpm {bpm}  scale {scale}\n")
    marked, plan_lines, report, ns = fit_song(text, tpl)
    plan = dict(song=dict(template=tpl["id"], speed=tpl["speed"], bpm=bpm, scale=scale, lang="en", stanzas=ns), lines=plan_lines)
    json.dump(plan, open(f"plan{a.tag}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(f"marked{a.tag}.txt", "w", encoding="utf-8").write("\n".join(marked) + "\n")
    open(f"fit{a.tag}.txt", "w", encoding="utf-8").write(
        f"template: {tpl['id']}, speed: {tpl['speed']}\nbpm {bpm} scale {scale}\n\n" + "\n".join(report))
    print("\n".join(report))
    print(f"wrote plan{a.tag}.json marked{a.tag}.txt fit{a.tag}.txt")
    print(f"sing it:  py sing_voice.py --lyrics marked{a.tag}.txt --auto off --bpm {bpm} --scale {scale} --tag {a.tag or '_x'}")
    if a.sing:
        import sing_voice as sv
        score = dv.build_score([("male_solo", m) for m in marked], bpm, a.seed, scale, False,
                                song_speed=tpl["speed"])[0]
        json.dump(score, open(f"score{a.tag}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("making voice, wait...")
        mix = sv.render_sung(score, a.engine, a.voice, a.shift, a.depth)
        ms.write_wav(f"sing{a.tag}.wav", mix)
        print(f"wrote sing{a.tag}.wav")
