"""Tamil text front-end v0: normalize, akshara syllables, kuril/nedil/coda tags, romanizer.

Pure Python (stdlib only). Used by make_song.syllables (split) and delivery.build_score
(tags + hold rules). Unclear grammar cases are NOT guessed: see TODO_TAMIL.md.

  split_aksharas("அம்மா")  -> ["அம்", "மா"]       (a mei = coda of the previous syllable)
  split_aksharas("ஸ்ரீ")    -> ["ஸ்ரீ"]            (word-initial mei attaches forward)
  tag("மிழ்") -> {text, vowel "இ", length "kuril", coda "ழ்", coda_type "sonorant",
                 weight "heavy", romanized "miḻ"}
"""
import re
import unicodedata

HEAVY_CODA_HOLD = True     # config default: kuril + sonorant coda may hold (False = only nedil holds)

PULLI = "்"           # ்
AYTHAM = "ஃ"          # ஃ
ZW = ("‌", "‍")  # ZWNJ, ZWJ

# independent vowels (uyir) -> romanized
VOWELS = {"அ": "a", "ஆ": "ā", "இ": "i", "ஈ": "ī", "உ": "u", "ஊ": "ū",
          "எ": "e", "ஏ": "ē", "ஐ": "ai", "ஒ": "o", "ஓ": "ō", "ஔ": "au"}
# vowel signs -> the vowel they stand for
SIGNS = {"ா": "ஆ", "ி": "இ", "ீ": "ஈ", "ு": "உ", "ூ": "ஊ",
         "ெ": "எ", "ே": "ஏ", "ை": "ஐ", "ொ": "ஒ", "ோ": "ஓ", "ௌ": "ஔ"}
KURIL = set("அஇஉஎஒ")
NEDIL = set("ஆஈஊஏஐஓஔ")
# consonants (mei) incl. grantha -> romanized (ISO-15919 style)
CONS = {"க": "k", "ங": "ṅ", "ச": "c", "ஞ": "ñ", "ட": "ṭ", "ண": "ṇ", "த": "t", "ந": "n",
        "ப": "p", "ம": "m", "ய": "y", "ர": "r", "ல": "l", "வ": "v", "ழ": "ḻ", "ள": "ḷ",
        "ற": "ṟ", "ன": "ṉ",
        "ஜ": "j", "ஶ": "ś", "ஷ": "ṣ", "ஸ": "s", "ஹ": "h"}
SONORANT = set("மனணஙஞநலளழரயவ")
STOP = set("கசடதபற")


def has_tamil(s):
    return any("஀" <= c <= "௿" for c in s)


def normalize(text):
    """NFC, drop ZWJ/ZWNJ, collapse whitespace. Markup (~ *N ^ _ | ... [tags]) is untouched."""
    t = unicodedata.normalize("NFC", text)
    for z in ZW:
        t = t.replace(z, "")
    return re.sub(r"\s+", " ", t).strip()


def _units(word):
    """-> [(text, kind, vowel, consonant)]  kind: V (vowel-bearing), C (mei or ஃ), X (other)."""
    out, i, n = [], 0, len(word)
    while i < n:
        ch = word[i]
        nxt = word[i + 1] if i + 1 < n else ""
        if ch in VOWELS:
            out.append((ch, "V", ch, "")); i += 1
        elif ch in CONS:
            if nxt == PULLI:
                out.append((ch + nxt, "C", "", ch)); i += 2
            elif nxt in SIGNS:
                out.append((ch + nxt, "V", SIGNS[nxt], ch)); i += 2
            else:
                out.append((ch, "V", "அ", ch)); i += 1       # inherent a
        elif ch == AYTHAM:
            out.append((ch, "C", "", ch)); i += 1
        else:
            out.append((ch, "X", "", "")); i += 1           # digit, Latin, stray sign: glued
    return out


def split_aksharas(word):
    """Word -> syllables. Each vowel unit starts a syllable; mei / ஃ / other chars attach to
    the previous syllable (coda); anything before the first vowel attaches forward."""
    sylls, pending = [], ""
    for text, kind, _, _ in _units(word):
        if kind == "V":
            sylls.append(pending + text); pending = ""
        elif sylls:
            sylls[-1] += text
        else:
            pending += text
    if pending:                                              # no vowel at all
        sylls.append(pending)
    return sylls or [word]


def romanize(s):
    out = []
    for text, kind, vowel, cons in _units(s):
        if kind == "V":
            out.append(CONS.get(cons, "") + VOWELS[vowel])
        elif kind == "C":
            out.append("ḵ" if cons == AYTHAM else CONS[cons])
        else:
            out.append(text)
    return "".join(out)


def tag(syl):
    """-> {text, vowel, length, coda, coda_type, weight, romanized}.
    coda = mei / ஃ after the vowel (str) or None. coda_type: "stop" if any stop mei in it,
    "sonorant" if all sonorant, else None (grantha / ஃ: unclear, see TODO_TAMIL.md).
    weight: heavy = nedil or kuril + any coda; light = open kuril."""
    us = _units(syl)
    vi = next((k for k, u in enumerate(us) if u[1] == "V"), None)
    vowel = us[vi][2] if vi is not None else ""
    coda_us = [u for u in us[vi + 1:] if u[1] == "C"] if vi is not None else []
    coda = "".join(u[0] for u in coda_us) or None
    if not coda_us:
        ctype = None
    elif any(u[3] in STOP for u in coda_us):
        ctype = "stop"
    elif all(u[3] in SONORANT for u in coda_us):
        ctype = "sonorant"
    else:
        ctype = None
    length = "nedil" if vowel in NEDIL else "kuril"          # no vowel -> kuril (never held)
    return dict(text=syl, vowel=vowel, length=length, coda=coda, coda_type=ctype,
                weight="heavy" if length == "nedil" or coda else "light",
                romanized=romanize(syl))


def syllables_tagged(word):
    return [tag(s) for s in split_aksharas(word)]


def holdable(t, heavy_coda_hold=None):
    """May this syllable hold / stretch? nedil yes; kuril + sonorant coda only if heavy_coda_hold."""
    if heavy_coda_hold is None:
        heavy_coda_hold = HEAVY_CODA_HOLD
    if t["length"] == "nedil":
        return True
    return bool(heavy_coda_hold and t["coda_type"] == "sonorant")


def hold_index(tags, heavy_coda_hold=None):
    """Which syllable of a word takes its drag/hold (same word only), or None = keep short.
    last holdable -> last; stop-coda kuril -> nearest earlier nedil;
    open kuril (or other kuril) -> nearest earlier holdable syllable."""
    if not tags:
        return None
    last = len(tags) - 1
    if holdable(tags[last], heavy_coda_hold):
        return last
    if tags[last]["coda_type"] == "stop":
        ok = lambda t: t["length"] == "nedil"
    else:
        ok = lambda t: holdable(t, heavy_coda_hold)
    for k in range(last - 1, -1, -1):
        if ok(tags[k]):
            return k
    return None


def _onset_cons(syl):
    """first consonant of a syllable's vowel unit ("" = starts on a vowel)."""
    us = _units(syl)
    v = next((u for u in us if u[1] == "V"), None)
    return v[3] if v else ""


def _coda_cons(syl):
    """last mei consonant after the vowel ("" = open syllable)."""
    us = _units(syl)
    vi = next((k for k, u in enumerate(us) if u[1] == "V"), None)
    if vi is None:
        return ""
    cs = [u[3] for u in us[vi + 1:] if u[1] == "C"]
    return cs[-1] if cs else ""


def junctions(word):
    """--geminate-fix: one entry per syllable boundary of the word (len(syllables) - 1):
      "gem_stop"     same stop on both sides      ப்|பு  த்|த  க்|க  ட்|ட  ற்|ற  ச்|ச
      "gem_son"      same sonorant on both sides  ம்|ம  ல்|ல  ன்|ன  ண்|ண  ள்|ள
      "stop_cluster" stop coda + a different stop onset   ட்|கு (கேட்குது)
      None           anything else (open syllable, nasal + stop, ...)"""
    sy = split_aksharas(word)
    return [junction(a, b) for a, b in zip(sy, sy[1:])]


def junction(a, b):
    """two neighbouring syllables of ONE word -> "gem_stop" | "gem_son" | "stop_cluster" | None."""
    c, o = _coda_cons(a), _onset_cons(b)
    if not c or not o:
        return None
    if c == o and c in STOP:
        return "gem_stop"
    if c == o and c in SONORANT:
        return "gem_son"
    if c in STOP and o in STOP:
        return "stop_cluster"
    return None


def dump_word(word):
    """Debug: 'அம் | மா' style rows."""
    return [f"{t['text']} | {t['length']} | {t['coda_type'] or '-'} | {t['weight']} | {t['romanized']}"
            for t in syllables_tagged(word)]
