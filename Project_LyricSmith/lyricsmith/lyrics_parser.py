"""Lyrics parser: read lyrics text/markup, split lines, words and syllables.

Moved unchanged from make_song.py (read_lyrics, parse, syllables, build_line, ...) and
delivery.py (parse_line, show, EMOTION, SOUND) in refactor day 1. The old modules re-export
every name, so ms.parse / dv.parse_line still work.
"""
import os, re, sys
from lyricsmith import tamil_prosody as tamil


FUNC = set("a an the of in on at to so and but or for with by as is are it its".split())



# a role label needs ":" or "Part":  "Male:", "Males : hi", "Female Part"  (not "Male voices sing")
LABEL = re.compile(r"^(males?|females?)\s*(?:(part)\b\s*:?|:)\s*(.*)$", re.I)

ROLE = {"male": "male_solo", "males": "males_group",
        "female": "female_solo", "females": "females_group"}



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


EMOTION = set("""love heart dream dreams forever fire cry fly gone home alone tears soul
light night sky rain star stars sun moon free hope miss kiss die live tonight
together goodbye darling baby""".split())

SOUND = set("la na oh ooh hey yeah ya yo fa da ah uh mm hmm woah whoa ay aye ha ho oo".split())



# ---------- read one line with markup ----------
def parse_line(line):
    tags = []
    m = re.match(r"^\s*((?:\[[A-Za-z]+\]\s*)+)", line)
    if m:
        tags = [x.lower() for x in re.findall(r"\[([A-Za-z]+)\]", m.group(1))]
        line = line[m.end():]
    words = []
    for tok in line.split():
        if tok == "|":
            words.append(dict(kind="pause")); continue
        rep, drag, emph = 1, 0, ""
        mm = re.search(r"\*(\d+)", tok)
        if mm:
            rep = max(1, min(12, int(mm.group(1)))); tok = tok.replace(mm.group(0), "")
        punct = ""
        mp = re.search(r"([.,;:!?…]+)$", tok)
        if mp:
            punct = mp.group(1); tok = tok[:mp.start()]
        mt = re.search(r"(~+)$", tok)
        if mt:
            drag = min(6, len(mt.group(1))); tok = tok[:mt.start()]
        if "^" in tok:
            emph = "loud"; tok = tok.replace("^", "")
        if tok.endswith("_") and tok.strip("_"):           # soft_ ; inner _ (rock_n_roll) stays
            emph = "soft"; tok = tok.rstrip("_")
        raw_word = tok
        manual_drag, manual_rep = drag > 0, rep > 1
        run = re.search(r"(.)\1{2,}", tok)                      # looove, heyyy
        if run:
            extra = sum(len(g.group(0)) - 1 for g in re.finditer(r"(.)\1{2,}", tok))
            drag = max(drag, min(4, extra)); manual_drag = True
            tok = re.sub(r"(.)\1{2,}", r"\1", tok)
        clean = re.sub(r"[\s.,;:!?…~*^_|\[\]()\"“”]", "", tok).replace("’", "'")
        if not clean:
            if "." in punct or "…" in punct:
                words.append(dict(kind="pause", long=True))
            continue
        words.append(dict(kind="word", disp=tok if tok.replace("'", "").isalpha() else clean,
                          clean=clean, raw=raw_word, drag=drag, rep=rep, emph=emph, punct=punct,
                          manual_drag=manual_drag, manual_rep=manual_rep,
                          slow=False, key=False, rise=False, reasons=[]))
    return tags, words



def show(words, tags):
    parts = []
    for w in words:
        if w["kind"] == "pause":
            parts.append("|" if not w.get("long") else "..."); continue
        s = w["disp"] + ("~" * w["drag"]) + (f"*{w['rep']}" if w["rep"] > 1 else "")
        s += {"loud": "^", "soft": "_"}.get(w["emph"], "")
        parts.append(s + w["punct"])
    return ("".join(f"[{t}] " for t in tags)) + " ".join(parts)
