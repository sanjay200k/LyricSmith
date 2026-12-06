"""LyricSmith v2: lyrics -> score.json (with singer tricks) -> preview.wav
Input = plain lyrics. Program decides phrasing, dynamics, vibrato, etc.

Run:   py make_song.py --lyrics japan.txt --bpm 90
Flags: --scale minor|major|pentatonic   --seed N   --tag _name
       --beat pop|ballad|none   drum style (default pop)
       --no-backing       voice only, no chords/bass/drums
       --stems            also save _voice.wav and _backing.wav
       --plain            all tricks off (compare)
       --off vibrato,scoop   turn some tricks off
Tricks: dynamics rubato backphrase emphasis cadence scoop fall vibrato
        swell portamento melisma breath staccato drift fermata
Voice is still a robot sine tone. Backing = chords + bass + drums (synth).
"""
import json, os, re, random, math, sys, wave, argparse
from collections import Counter
import numpy as np
from text_frontend import tamil

SR = 22050                                           # preview / sing_voice rate (sing_world: 44.1k)
TONIC = 62                                           # D4
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10],
          "major": [0, 2, 4, 5, 7, 9, 11],
          "pentatonic": [0, 2, 4, 7, 9]}
FUNC = set("a an the of in on at to so and but or for with by as is are it its".split())
ALL_TRICKS = ["dynamics", "rubato", "backphrase", "emphasis", "cadence", "scoop",
              "fall", "vibrato", "swell", "portamento", "melisma", "breath",
              "staccato", "drift", "fermata"]
# a role label needs ":" or "Part":  "Male:", "Males : hi", "Female Part"  (not "Male voices sing")
LABEL = re.compile(r"^(males?|females?)\s*(?:(part)\b\s*:?|:)\s*(.*)$", re.I)
ROLE = {"male": "male_solo", "males": "males_group",
        "female": "female_solo", "females": "females_group"}
STANZA_GAP = 1.0                                     # extra beats of rest between stanzas


# ---------- 0. shared helpers ----------
def utf8_console():
    """Print Tamil etc. on a cp1252 Windows console without crashing."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def read_lyrics(path):
    """Read a lyrics file (BOM-safe) -> parse() lines. Clean exit on missing/empty file."""
    if not os.path.isfile(path):
        sys.exit(f"lyrics file not found: {path}")
    with open(path, encoding="utf-8-sig") as f:
        lines = parse(f.read())
    if not lines:
        sys.exit(f"no lyrics to sing in {path} (file is empty or has only labels)")
    return lines


def require_notes(score, path=""):
    if not any(l["syllables"] for l in score):
        sys.exit(f"nothing to sing in {path or 'the lyrics'}: no words found")


def end_punct(text):
    """Punctuation at the end of a line, markup removed: 'night~~.' -> '.'."""
    t = re.sub(r"[\s~^_|*\d]+$", "", text.rstrip())
    m = re.search(r"([.,;:!?…]+)[~^_]*$", t)
    return m.group(1) if m else ""


def is_closed(punct, k, final=False):
    """Shared line-ending rule. Closed = sounds finished: melody goes home, longer rest.
    k = line index inside its stanza (lines without punctuation alternate open/closed)."""
    if final:
        return True
    if "..." in punct or "…" in punct:
        return False
    if punct[:1] in (".", "!", "?"):
        return True
    return punct == "" and k % 2 == 1


def line_gap(closed, stanza_end, beat):
    """Rest after a line, in seconds."""
    return ((0.9 if closed else 0.5) + (STANZA_GAP if stanza_end else 0.0)) * beat


def line_info(lines, i):
    """-> (role, text, stanza, k_in_stanza, last_in_stanza). Accepts old (role, text) pairs."""
    it = lines[i]
    if len(it) >= 4:
        role, raw, st, k = it[:4]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        return role, raw, st, k, nxt is None or len(nxt) < 4 or nxt[2] != st
    return it[0], it[1], 0, i, i == len(lines) - 1


# ---------- 1. parse ----------
def parse(text):
    """-> [(role, text, stanza, k_in_stanza)]. Blank lines start a new stanza."""
    role, out, st, k, gap = "male_solo", [], 0, 0, False
    for raw in text.splitlines():
        raw = raw.strip().lstrip("﻿")
        if tamil.has_tamil(raw):
            raw = tamil.normalize(raw)               # NFC, no ZWJ/ZWNJ, single spaces
        if not raw:
            gap = True
            continue
        m = LABEL.match(raw)
        if m:
            role = ROLE[m.group(1).lower()]
            raw = m.group(3).strip()
            if not raw:
                continue
        if gap and out:
            st, k = st + 1, 0
        gap = False
        out.append((role, raw, st, k))
        k += 1
    return out


# consonant groups that can start an English syllable (for moon|light, lit|tle, un|der)
ONSETS = set("bl br ch cl cr dr fl fr gl gr kn ph pl pr qu sc sh sk sl sm sn sp st sw th tr tw wh wr "
             "chr sch scr shr spl spr squ str thr".split())


def _onset_ok(c):
    return len(c) <= 1 or c in ONSETS


def syllables(word):
    """Spelling syllables. Tamil script -> aksharas (text_frontend.tamil). Other words with
    no a/e/i/o/u/y stay one syllable."""
    if tamil.has_tamil(word):
        return tamil.split_aksharas(word)
    w = word.lower().replace("'", "").replace("’", "")
    parts = re.findall(r"[^aeiouy]*[aeiouy]+(?:[^aeiouy]*$)?", w)
    if not parts:
        return [w]
    if len(parts) > 1 and re.fullmatch(r"[^aeiouy]+e", parts[-1]) and not parts[-1].endswith("le"):
        last = parts.pop()                           # silent e: dance, peace
        parts[-1] += last
    for i in range(1, len(parts)):                   # give an illegal onset's head to the previous part
        c = re.match(r"[^aeiouy]*", parts[i]).group(0)
        if re.fullmatch(r"[^aeiouy]+le", parts[i]):  # syllabic -le keeps one consonant: lit|tle
            c = c[:-1]
        k = 0
        while not _onset_ok(c[k:]):
            k += 1
        if k:
            parts[i - 1] += c[:k]
            parts[i] = parts[i][k:]
    return parts


def build_line(line):
    """Split line into phrases at , ; : . ! ?  Return (phrases, end punctuation list).
    Any script counts as a word (Tamil too); tokens without letters are skipped."""
    toks = re.findall(r"[^\s,;:.!?…\"“”()\[\]]+|[,;:.!?]", line)
    phrases, ends, cur = [], [], []
    for tk in toks:
        if any(ch.isalpha() for ch in tk):
            cur.append(tk.strip("'’"))
        elif cur:
            phrases.append(cur); ends.append(tk); cur = []
    if cur:
        phrases.append(cur); ends.append("")
    return phrases, ends


def midi_hz(m):
    return 440 * 2 ** ((m - 69) / 12)


# ---------- 2. annotate: singer tricks ----------
def annotate(lines, bpm, seed=1, scale="minor", off=frozenset()):
    rnd = random.Random(seed)
    on = lambda k: k not in off
    iv = SCALES[scale]; n = len(iv)
    dom = iv.index(7) if 7 in iv else n - 1
    note_of = lambda d: TONIC + iv[d % n] + 12 * (d // n)
    beat = 60 / bpm
    N = len(lines)
    t, score = 0.0, []

    for lid in range(N):
        role, line, _, k_st, st_end = line_info(lines, lid)
        phrases, ends = build_line(line)
        if not phrases:
            continue
        group = role.endswith("group")
        final_line = lid == N - 1
        f = lid / max(1, N - 1)
        base_db = (-17 + 9 * f) if on("dynamics") else -12
        closed = is_closed(end_punct(line), k_st, final_line)
        if not on("cadence"):
            closed = True

        # chant line: fa fa fa fa
        allsyl = [s for ph in phrases for w in ph for s in syllables(w)]
        if len(allsyl) >= 4 and len(set(allsyl)) == 1:
            out, st = [], t
            for s in allsyl:
                out.append(dict(t=s, note=note_of(0), start_s=round(st, 3),
                                dur_s=round(0.25 * beat, 3),
                                vol_db=-14 + (4 if group else 0),
                                style="chant", tricks=["chant"]))
                st += 0.25 * beat
            score.append(dict(id=lid, role=role, text=line, syllables=out))
            t = st + line_gap(False, st_end and not final_line, beat)
            continue

        if final_line and on("dynamics"):
            t += 0.5 * beat                           # breath before last line
        off_s = (0.05 if f < 0.5 else -0.03) if on("backphrase") else 0.0
        t = max(0.0, t + off_s)                       # laid back early, ahead late
        out = []

        for pi, (ph, endch) in enumerate(zip(phrases, ends)):
            last_phrase = pi == len(phrases) - 1
            content = [w for w in ph if w.lower() not in FUNC]
            keyw = max(content, key=len) if content else None
            recs = []
            for w in ph:
                sy = syllables(w)
                func = w.lower() in FUNC
                stretch = bool(re.search(r"[aeiou]{2}", w.lower())) and not func
                for k, s in enumerate(sy):
                    recs.append(dict(t=s, func=func, first=(k == 0),
                                     key=(w == keyw and k == 0), stretch=stretch))
            m = len(recs)
            target = (0 if closed else dom) if last_phrase else 2
            start_deg = 1 if pi == 0 else 2
            peak = 2 + 2 * f
            pn, scooped = None, False

            for j, r in enumerate(recs):
                p = j / (m - 1) if m > 1 else 1.0
                is_end = j == m - 1
                tricks = []

                # melody: arch, then settle on cadence note
                arch = start_deg + peak * math.sin(math.pi * p)
                deg = round(arch * (1 - p ** 3) + target * p ** 3)
                if r["key"]:
                    deg += 1
                if rnd.random() < 0.2 and not is_end:
                    deg += rnd.choice([-1, 1])
                deg = max(0, deg)
                if is_end:
                    deg = target
                note = note_of(deg)

                # length
                if not on("emphasis"):
                    b = 0.5
                else:
                    b = 0.35 if r["func"] else 1.0 if r["key"] else 0.75 if r["first"] else 0.55
                    if r["stretch"]:
                        b *= 1.3; tricks.append("vowel_stretch")
                    if r["key"]:
                        tricks.append("key_word")
                if is_end:
                    b *= 2.2 if not last_phrase else (3.0 if closed else 2.4)
                    if final_line and last_phrase and on("fermata"):
                        b *= 2.2; tricks.append("fermata")
                if on("rubato"):
                    rf = 1 + 0.07 * math.sin(2 * math.pi * p + lid)
                    if j == m - 2 and m > 2:
                        rf *= 1.12
                    if is_end:
                        rf *= 1.25
                        tricks.append("ritardando")
                    b *= rf
                dur = b * beat

                # volume
                vol = base_db
                if on("dynamics"):
                    if r["first"] and not r["func"]:
                        vol += 4
                    if r["func"]:
                        vol -= 4
                    vol += 3 * math.sin(math.pi * p / 2) - 2 * p ** 3
                    if r["key"]:
                        vol += 3
                if group:
                    vol += 4
                vol = max(-30, min(-3, round(vol, 1)))

                e = dict(t=r["t"], note=note, dur_s=dur, vol_db=vol,
                         style=("hold" if is_end and last_phrase else "shout" if group else "normal"))

                if on("staccato") and r["func"]:
                    e["gate"] = 0.7; tricks.append("staccato")
                if on("scoop") and not scooped and not r["func"] and r["first"] and j <= 1:
                    e["bend_start_st"] = -1.0; tricks.append("scoop"); scooped = True
                if on("portamento") and pn is not None and abs(note - pn) >= 3:
                    e["glide_from"] = pn; tricks.append("portamento")
                if on("breath"):
                    if lid == 0 or (pi == 0 and j == 0):
                        e["breath"] = 0.3; tricks.append("breath_onset")
                    if base_db < -15:
                        e["breath"] = max(e.get("breath", 0), 0.15)
                        if "breathy" not in tricks:
                            tricks.append("breathy")
                if on("drift"):
                    e["detune_cents"] = round(rnd.uniform(-8, 8), 1)
                if on("vibrato") and dur >= 0.55:
                    big = final_line and is_end
                    e["vib_cents"] = 45 if big else 35
                    e["vib_delay"] = 0.3 if big else 0.4
                    tricks.append("delayed_vibrato")
                if on("swell") and dur >= 0.8:
                    if final_line and is_end:
                        e["shape"] = "fade"; tricks.append("fade_out")
                    else:
                        e["shape"] = "swell"; tricks.append("messa_di_voce")

                did_run = False
                if (on("melisma") and closed and not final_line and is_end
                        and last_phrase and dur >= 1.2 * beat):
                    did_run = True
                    parts = [(deg + 2, 0.35), (deg + 1, 0.30), (deg, 0.35)]
                    for q, (d2, frac) in enumerate(parts):
                        ee = dict(e); ee["t"] = r["t"] if q == 0 else "~"
                        ee["note"] = note_of(d2); ee["dur_s"] = dur * frac
                        if q < 2:
                            ee.pop("vib_cents", None); ee.pop("vib_delay", None)
                            ee.pop("shape", None)
                        if q > 0:
                            ee.pop("bend_start_st", None); ee.pop("breath", None)
                            ee.pop("glide_from", None)
                        ee["tricks"] = tricks + ["melisma"]
                        out.append(ee)
                    pn = note_of(deg)
                if (not did_run and on("fall") and is_end and last_phrase
                        and closed and not final_line):
                    e["bend_end_st"] = -1.2; tricks.append("fall")
                if not did_run:
                    e["tricks"] = tricks
                    out.append(e)
                    pn = note

            t_ph = 0.35 * beat if not last_phrase else 0.0
            # place syllables of this phrase on the time grid
            # (start times assigned after loop to keep one pass)
            out.append(dict(_pause=t_ph))

        # assign start times, drop pause markers
        final_out, tt = [], t
        for e in out:
            if "_pause" in e:
                tt += e["_pause"]
                continue
            e["start_s"] = round(tt, 3)
            e["dur_s"] = round(e["dur_s"], 3)
            tt += e["dur_s"]
            final_out.append(e)
        t = tt - off_s + line_gap(closed, st_end and not final_line, beat)
        score.append(dict(id=lid, role=role, text=line, syllables=final_out))
    return score


# ---------- 3. voice render ----------
def voice_audio(score, sr=SR):
    syl = [s for l in score for s in l["syllables"]]
    if not syl:                                        # empty lyrics: 1 s of silence
        return np.zeros(sr)
    end = max(s["start_s"] + s["dur_s"] for s in syl) + 1.0
    audio = np.zeros(int(end * sr) + sr)
    rng = np.random.default_rng(0)
    for l in score:
        for s in l["syllables"]:
            dur = s["dur_s"]
            n = int(dur * sr)
            if n < 20:
                continue
            tt = np.arange(n) / sr
            semis = np.zeros(n)
            g = s.get("glide_from")
            if g is not None:                                  # portamento
                semis += (g - s["note"]) * np.exp(-tt / 0.035)
            if s.get("bend_start_st"):                         # scoop
                semis += s["bend_start_st"] * np.exp(-tt / 0.05)
            if s.get("bend_end_st"):                           # fall
                semis += s["bend_end_st"] * np.clip((tt / dur - 0.7) / 0.3, 0, 1)
            vc = s.get("vib_cents", 0)
            if vc:                                             # delayed vibrato
                ramp = np.clip((tt - s.get("vib_delay", 0.4) * dur) / 0.2, 0, 1)
                semis += ramp * (vc / 100) * np.sin(2 * np.pi * 5.5 * tt)
            semis += s.get("detune_cents", 0) / 100
            ph = 2 * np.pi * np.cumsum(midi_hz(s["note"] + semis)) / sr
            w = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.3 * np.sin(3 * ph)
                 + 0.15 * np.sin(4 * ph))
            sound = dur * s.get("gate", 1.0)
            env = np.minimum(1, tt / 0.02) * np.clip((sound - tt) / 0.05, 0, 1)
            shape = s.get("shape")
            if shape == "swell":                               # messa di voce
                env *= 0.55 + 0.45 * np.sin(np.pi * tt / dur)
            elif shape == "fade":
                env *= 1 - 0.6 * np.clip((tt / dur - 0.4) / 0.6, 0, 1)
            br = s.get("breath", 0)
            if br:                                             # breath noise
                w = w + rng.standard_normal(n) * br * 0.5 * (0.3 + 0.7 * np.exp(-tt / 0.12))
            a = int(s["start_s"] * sr)
            audio[a:a + n] += w * env * 10 ** (s["vol_db"] / 20)
    return audio / max(1e-9, np.abs(audio).max())


# ---------- 4. backing: chords + bass + drums ----------
ROMAN = {"minor": ["i", "ii°", "III", "iv", "v", "VI", "VII"],
         "major": ["I", "ii", "iii", "IV", "V", "vi", "vii°"]}


def pick_chords(score, bpm, scale):
    """One chord per bar. Choose triad that fits melody notes in that bar."""
    key = "minor" if scale == "minor" else "major"
    sc = SCALES[key]
    triads = []
    for d in range(7):
        third = sc[(d + 2) % 7] + (12 if d + 2 >= 7 else 0)
        fifth = sc[(d + 4) % 7] + (12 if d + 4 >= 7 else 0)
        triads.append([sc[d], third, fifth])
    syl = [(s["start_s"], s["dur_s"], s["note"]) for l in score for s in l["syllables"]]
    bar = 4 * 60 / bpm
    if not syl:                                        # nothing sung: one home chord
        return [0], triads, bar, key
    total = max(a + b for a, b, _ in syl)
    nbars = int(total / bar) + 1
    prog = [0, 5, 2, 6] if key == "minor" else [0, 4, 5, 3]   # i VI III VII / I V vi IV
    chords, prev = [], 0
    for b in range(nbars):
        lo, hi = b * bar, (b + 1) * bar
        w = [0.0] * 7
        for st, d, nt in syl:
            ov = min(hi, st + d) - max(lo, st)
            if ov <= 0:
                continue
            pc = (nt - TONIC) % 12
            for k, tr in enumerate(triads):
                if pc in [x % 12 for x in tr]:
                    w[k] += ov
        if sum(w) == 0:
            chords.append(prev)
            continue
        w[prog[b % 4]] += 0.6 * bar                    # pop progression wins ties
        prev = max(range(7), key=lambda k: w[k])
        chords.append(prev)
    chords[-1] = 0                                     # end on home chord
    return chords, triads, bar, key


def _add(audio, sig, start_s, sr, gain):
    a = int(start_s * sr)
    n = min(len(sig), len(audio) - a)
    if n > 0 and a >= 0:
        audio[a:a + n] += sig[:n] * gain


def _pad(freq, dur, sr):
    n = int(dur * sr); tt = np.arange(n) / sr
    w = sum(np.sin(2 * np.pi * freq * k * tt) / k for k in (1, 2, 3, 4))
    w += sum(np.sin(2 * np.pi * freq * 1.004 * k * tt) / k for k in (1, 2, 3))
    env = np.minimum(1, tt / 0.12) * np.clip((dur - tt) / 0.3, 0, 1)
    return w * env


def _bass(freq, dur, sr):
    n = int(dur * sr); tt = np.arange(n) / sr
    w = np.sin(2 * np.pi * freq * tt) + 0.4 * np.sin(2 * np.pi * 2 * freq * tt)
    env = np.minimum(1, tt / 0.01) * np.exp(-tt / 0.9) * np.clip((dur - tt) / 0.05, 0, 1)
    return w * env


def _kick(sr):
    n = int(0.28 * sr); tt = np.arange(n) / sr
    ph = 2 * np.pi * np.cumsum(45 + 95 * np.exp(-tt / 0.035)) / sr
    return np.sin(ph) * np.exp(-tt / 0.10)


def _snare(sr, rng):
    n = int(0.22 * sr); tt = np.arange(n) / sr
    return (rng.standard_normal(n) * np.exp(-tt / 0.06) * 0.7
            + np.sin(2 * np.pi * 190 * tt) * np.exp(-tt / 0.05) * 0.5)


def _hat(sr, rng):
    n = int(0.07 * sr); tt = np.arange(n) / sr
    return np.diff(rng.standard_normal(n + 1)) * np.exp(-tt / 0.015)


def backing_audio(score, bpm, scale, length, beat_style="pop", sr=SR):
    rng = np.random.default_rng(1)
    chords, triads, bar, key = pick_chords(score, bpm, scale)
    beat = bar / 4
    audio = np.zeros(length)
    for b, deg in enumerate(chords):
        t0 = b * bar
        tr = triads[deg]
        for semi in tr:                                # pad chord, whole bar
            _add(audio, _pad(midi_hz(TONIC - 12 + semi), bar, sr), t0, sr, 0.05)
        root = midi_hz(TONIC - 24 + tr[0])
        _add(audio, _bass(root, 1.9 * beat, sr), t0, sr, 0.35)         # beat 1
        _add(audio, _bass(root, 1.9 * beat, sr), t0 + 2 * beat, sr, 0.28)  # beat 3
        if beat_style == "none":
            continue
        kick, snare, hat = _kick(sr), _snare(sr, rng), _hat(sr, rng)
        if beat_style == "pop":
            for bt in (0, 2):
                _add(audio, kick, t0 + bt * beat, sr, 0.45)
            if b % 2 == 1:
                _add(audio, kick, t0 + 3.5 * beat, sr, 0.3)
            for bt in (1, 3):
                _add(audio, snare, t0 + bt * beat, sr, 0.28)
            for k in range(8):
                _add(audio, hat, t0 + k * beat / 2, sr, 0.10 if k % 2 == 0 else 0.06)
        else:                                          # ballad
            _add(audio, kick, t0, sr, 0.38)
            _add(audio, snare, t0 + 2 * beat, sr, 0.18)
            for bt in range(4):
                _add(audio, hat, t0 + bt * beat, sr, 0.05)
    names = [ROMAN[key][c] for c in chords]
    return audio, names


def write_wav(path, audio, sr=SR):
    audio = audio / max(1e-9, np.abs(audio).max())
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
        wf.writeframes((audio * 0.8 * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="lyrics.txt")
    ap.add_argument("--bpm", type=int, default=90)
    ap.add_argument("--scale", default="minor", choices=list(SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plain", action="store_true", help="all tricks off")
    ap.add_argument("--off", default="", help="comma list of tricks to turn off")
    ap.add_argument("--tag", default="", help="suffix for output names")
    ap.add_argument("--beat", default="pop", choices=["pop", "ballad", "none"])
    ap.add_argument("--no-backing", action="store_true")
    ap.add_argument("--stems", action="store_true")
    a = ap.parse_args()
    utf8_console()
    off = set(ALL_TRICKS) if a.plain else {x.strip() for x in a.off.split(",") if x.strip()}
    bad = off - set(ALL_TRICKS)
    if bad:
        ap.error(f"unknown trick(s): {', '.join(sorted(bad))}. valid: {', '.join(ALL_TRICKS)}")
    score = annotate(read_lyrics(a.lyrics), a.bpm, a.seed, a.scale, frozenset(off))
    require_notes(score, a.lyrics)
    jf, wf_ = f"score{a.tag}.json", f"preview{a.tag}.wav"
    with open(jf, "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    voice = voice_audio(score)
    if a.no_backing:
        mix = voice
    else:
        back, names = backing_audio(score, a.bpm, a.scale, len(voice), a.beat)
        mix = voice * 0.9 + back
        print("chords per bar:", " ".join(names))
        if a.stems:
            write_wav(f"preview{a.tag}_voice.wav", voice)
            write_wav(f"preview{a.tag}_backing.wav", back)
    write_wav(wf_, mix)
    cnt = Counter(x for l in score for s in l["syllables"] for x in s.get("tricks", []))
    print(f"lines={len(score)} syllables={sum(len(l['syllables']) for l in score)}")
    print("tricks used:", dict(cnt) if cnt else "none")
    print("wrote", jf, wf_)
