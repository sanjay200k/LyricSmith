"""Importance map: which words must be crisp, which may flow (stdlib only).

A real singer does not sing every word equally clearly. Key words (content, line end, chorus,
rhyme) get a crisp onset; filler words (particles, pronouns, articles) may be soft and fast.

score per word, 0..1 (sum of the parts below, clipped):
  content word (not a filler)                    +0.45   (filler: base 0.05)
  last word of the line                          +0.20   (fillers +0.05)
  first word of the line                         +0.05
  chorus line (same text appears >= 2 times)     +0.10   (content words)
  rhyme word (line end, same ending as another
    line-end word)                               +0.10
  stressed first syllable (Tamil: heavy = nedil
    or closed; other: content word >= 4 letters) +0.05
  held note (a syllable >= HELD_S long)          +0.05   (sung: pitch matters, onset still crisp)
classes: key = top KEY_SHARE of words by score (never a filler), soft = fillers + score <= 0.20,
normal = the rest. Markup '^' on a word (vol / emph) forces key.

word_table(score) -> per line {"line", "text", "words": [{word, wid, start, end, score, class,
held, first_syllable_end}]} (times in s, absolute, from the score).
"""
import re

from lyricsmith.lyrics_parser import FUNC

KEY_SHARE = 0.30          # about 25-35 % of the words are key
SOFT_MAX = 0.20
HELD_S = 0.45
# Tamil / Tanglish words that carry little meaning on their own: pronouns, particles,
# postpositions, "all". Edit freely (owner's list: உன்னை என் ஒரு எல்லாம் are low).
TA_LOW = set("""
உன்னை என்னை உன் என் நான் நீ நாம் நாங்கள் நீங்கள் அவன் அவள் அவர் அது இது அந்த இந்த ஒரு
எல்லாம் எல்லா தான் கூட போல மேல உடன் ஏன் என்ன உனக்கு எனக்கு நம் நம்ம உம் ஓ ஆ
""".split())
TANGLISH_LOW = set("""
unnai ennai un en naan nee naam avan aval avar adhu athu idhu ithu antha andha intha indha oru
ellam ellaam thaan dhaan kooda pola mela udan yen enna unakku enakku nam namma
""".split())
EN_LOW = set(FUNC) | set("""
i me my you your we our he she him her they them their this that these those be was were been
am do does did have has had will would can could just not no oh ooh yeah la na from up down
""".split())


def norm(w):
    return re.sub(r"[^\w]", "", str(w).lower())


def is_filler(w):
    n = norm(w)
    return n in EN_LOW or n in TANGLISH_LOW or w in TA_LOW or n in TA_LOW


def _words(line):
    """score line -> [(word, wid, [syllables])] in order (melisma '~' tails belong to their word)."""
    out, seen = [], {}
    for e in line.get("syllables", []):
        wid = e.get("wid", len(out))
        if wid not in seen:
            seen[wid] = len(out)
            out.append((e.get("word", e.get("t", "")), wid, []))
        out[seen[wid]][2].append(e)
    return out


def _rhyme_key(w, sy):
    rom = "".join(e.get("rom", "") for e in sy if not str(e.get("t", "")).startswith("~"))
    s = norm(rom or w)
    return s[-2:] if len(s) >= 2 else s


def _line_text(line):
    return norm(" ".join(w for w, _, _ in _words(line)))


def word_table(score, key_share=KEY_SHARE):
    lines = [ln for ln in score if ln.get("syllables")]
    texts = [_line_text(ln) for ln in lines]
    chorus = {t for t in texts if t and texts.count(t) >= 2}
    ends = []
    for ln in lines:
        ws = _words(ln)
        ends.append(_rhyme_key(ws[-1][0], ws[-1][2]) if ws else "")
    table, flat = [], []
    for li, ln in enumerate(lines):
        ws = _words(ln)
        row = {"line": li, "text": ln.get("text", ""), "words": []}
        for k, (w, wid, sy) in enumerate(ws):
            filler = is_filler(w)
            last, first = k == len(ws) - 1, k == 0
            s = 0.05 if filler else 0.45
            if last:
                s += 0.05 if filler else 0.20
            if first:
                s += 0.05
            if not filler and texts[li] in chorus:
                s += 0.10
            if last and ends[li] and ends.count(ends[li]) >= 2:
                s += 0.10
            sy0 = next((e for e in sy if not str(e.get("t", "")).startswith("~")), sy[0])
            stressed = (sy0.get("weight") == "heavy") if "weight" in sy0 else len(norm(w)) >= 4
            if stressed and not filler:
                s += 0.05
            held = max(e.get("dur_s", 0) for e in sy) >= HELD_S
            if held:
                s += 0.05
            forced = any(e.get("emph") == "loud" or "^" in str(e.get("t", "")) for e in sy)
            s = 1.0 if forced else min(1.0, round(s, 3))
            start = min(e["start_s"] for e in sy)
            end = max(e["start_s"] + e["dur_s"] for e in sy)
            item = {"word": w, "wid": wid, "start": round(start, 3), "end": round(end, 3),
                    "score": s, "class": "normal", "held": held, "filler": filler,
                    "first_syllable_end": round(sy0["start_s"] + sy0["dur_s"], 3),
                    "syllables": [round(e["start_s"], 3) for e in sy if not str(e.get("t", "")).startswith("~")],
                    "texts": [e.get("t", "") for e in sy if not str(e.get("t", "")).startswith("~")]}
            row["words"].append(item)
            flat.append(item)
        table.append(row)
    n_key = round(key_share * len(flat))
    order = sorted((x for x in flat if not x["filler"]), key=lambda x: (-x["score"], x["start"]))
    for x in order[:n_key]:
        x["class"] = "key"
    for x in flat:
        if x["class"] != "key" and (x["filler"] or x["score"] <= SOFT_MAX):
            x["class"] = "soft"
        if x["score"] >= 1.0:
            x["class"] = "key"
    return table


def summary(table):
    flat = [w for r in table for w in r["words"]]
    n = max(1, len(flat))
    c = {k: sum(w["class"] == k for w in flat) for k in ("key", "normal", "soft")}
    return f"importance: {len(flat)} words, key {c['key']} ({100 * c['key'] / n:.0f} %), " \
           f"normal {c['normal']}, soft {c['soft']}"


def dump(table):
    """compact text: one line per lyric line, KEY in capitals-marker *, soft in (brackets)."""
    out = []
    for r in table:
        ws = []
        for w in r["words"]:
            t = f"{w['word']}:{w['score']:.2f}"
            ws.append(f"*{t}*" if w["class"] == "key" else f"({t})" if w["class"] == "soft" else t)
        out.append(f"{r['line'] + 1:>3}  " + "  ".join(ws))
    return "\n".join(out)


def to_json(table):
    keep = ("word", "start", "end", "score", "class")
    return [{"line": r["line"] + 1, "text": r["text"], "words": [{k: w[k] for k in keep} for w in r["words"]]}
            for r in table]
