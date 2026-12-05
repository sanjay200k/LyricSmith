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
    ap.add_argument("--backing", action="store_true", help="with --sing: add chords/bass/drums")
    ap.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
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
    with open(a.lyrics, encoding="utf-8-sig") as f:
        text = f.read()
    tpl, rows = choose(text, a.template)
    bpm, scale = a.bpm or tpl["bpm"], a.scale or tpl["scale"]
    print(f"template: {tpl['id']}, speed: {tpl['speed']}")
    print("template ranking (lower score = better fit):")
    for sc, cost, hits, t in rows[:4]:
        print(f"  {t['id']:13} score {sc:5.2f}  fit-cost {cost:4.2f}  mood-words {hits}")
    print(f"using: {tpl['id']}  speed {tpl['speed']}  bpm {bpm}  scale {scale}\n")
    marked, plan_lines, report, ns = fit_song(text, tpl)
    plan = dict(song=dict(template=tpl["id"], speed=tpl["speed"], bpm=bpm, scale=scale, lang="en", stanzas=ns), lines=plan_lines)
    with open(f"plan{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    with open(f"marked{a.tag}.txt", "w", encoding="utf-8") as f:     # blank line between stanzas
        f.write("".join(("\n" if k == 0 and si else "") + mk + "\n" for mk, si, k in marked))
    with open(f"fit{a.tag}.txt", "w", encoding="utf-8") as f:
        f.write(f"template: {tpl['id']}, speed: {tpl['speed']}\nbpm {bpm} scale {scale}\n\n" + "\n".join(report))
    print("\n".join(report))
    print(f"wrote plan{a.tag}.json marked{a.tag}.txt fit{a.tag}.txt")
    print(f"sing it:  py sing_voice.py --lyrics marked{a.tag}.txt --auto off --bpm {bpm} --scale {scale} --tag {a.tag or '_x'}")
    if a.sing:
        import sing_voice as sv
        score = dv.build_score([("male_solo", mk, si, k) for mk, si, k in marked], bpm, a.seed, scale,
                               False, song_speed=tpl["speed"])[0]
        with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
            json.dump(score, f, ensure_ascii=False, indent=2)
        print("making voice, wait...")
        mix = sv.render_sung(score, a.engine, a.voice, a.shift, a.depth)
        if a.backing:
            back, names = ms.backing_audio(score, bpm, scale, len(mix), a.beat)
            mix = mix * 0.9 + back
            print("chords per bar:", " ".join(names))
        ms.write_wav(f"sing{a.tag}.wav", mix)
        print(f"wrote sing{a.tag}.wav")
