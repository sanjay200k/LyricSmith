"""Per-word / per-syllable features for the learned speed model (PLAN v4 step 1). Standard library only.

The same features come from two places:
  - pattern files (tools/extract_patterns.py: UltraStar / MIDI / KAR syllables with real durations)
  - our own lyrics at render time (delivery.build_score, --speed-source learned|auto)

Features (all numbers 0..1, see vector()):
  n_syl        syllables in the word (1..4+, scaled /4)
  vowel_long   1 if the syllable has a long vowel (Tamil nedil; English: double vowel, vowel+e, ay/ow..)
  pos          word position in the line (0 = first, 1 = last)
  line_end     1 for the last word of the line
  punct        1 if the word ends with , . ! ? ; : (a breath / phrase point)
  lang         0 English (Latin script), 1 Tamil script
  last_syl     1 for the last syllable of the word
  func         1 for a small function word (the, a, to, ...: lyrics_parser.FUNC)
"""
import re

PUNCT = set(",.!?;:…")
LONG_EN = re.compile(r"(aa|ee|ii|oo|uu|ai|ay|ea|ei|ey|oa|oi|ou|ow|oy|ue|[aeiou][^aeiou]e$|[aeiouy]$)", re.I)
NAMES = ("n_syl", "vowel_long", "pos", "line_end", "punct", "lang", "last_syl", "func")
WEIGHTS = (1.0, 1.0, 0.8, 1.5, 1.2, 0.5, 1.2, 1.0)      # line end / punctuation / last syllable matter most


def is_tamil(text):
    return any("஀" <= ch <= "௿" for ch in text or "")


def lang_of(text):
    return "ta" if is_tamil(text) else "en"


def func_words():
    try:
        from lyricsmith.lyrics_parser import FUNC
        return set(FUNC)
    except Exception:                                    # noqa: BLE001  (standalone use)
        return {"a", "an", "the", "to", "of", "and", "in", "on", "at", "is", "for", "my", "your", "i"}


FUNC = func_words()


def vowel_long(syl, lang=None):
    """1 if the syllable carries a long vowel. Tamil: nedil (tamil_prosody.tag). English: heuristic."""
    s = (syl or "").strip().lower()
    if not s:
        return 0
    if (lang or lang_of(s)) == "ta":
        try:
            from lyricsmith import tamil_prosody as tp
            return 1 if tp.tag(s).get("length") == "nedil" else 0
        except Exception:                                # noqa: BLE001
            return 0
    return 1 if LONG_EN.search(re.sub(r"[^a-z]", "", s)) else 0


def clean_word(word):
    return re.sub(r"[^\w']", "", word or "", flags=re.UNICODE).lower()


def word_features(word, idx, n_words, n_syl=1, lang=None):
    """features of one word inside its line (idx 0-based, n_words in the line)."""
    w = (word or "").strip()
    lg = lang or lang_of(w)
    return {"n_syl": max(1, int(n_syl)), "pos": idx / (n_words - 1) if n_words > 1 else 1.0,
            "line_end": 1 if idx == n_words - 1 else 0, "punct": 1 if w and w[-1] in PUNCT else 0,
            "lang": lg, "func": 1 if clean_word(w) in FUNC else 0}


def syllable_features(word, idx, n_words, syl, si, n_syl, lang=None):
    """word features + the syllable's own: vowel length, last syllable of the word."""
    f = word_features(word, idx, n_words, n_syl, lang)
    f.update(vowel_long=vowel_long(syl, f["lang"]), last_syl=1 if si == n_syl - 1 else 0)
    return f


def vector(f):
    """feature dict -> weighted list of floats (order NAMES)."""
    raw = (min(f["n_syl"], 4) / 4.0, f.get("vowel_long", 0), f["pos"], f["line_end"], f["punct"],
           1.0 if f["lang"] == "ta" else 0.0, f.get("last_syl", 1), f.get("func", 0))
    return [w * float(x) for w, x in zip(WEIGHTS, raw)]


def rule_level(f):
    """the rule baseline in feature terms (no markup in pattern files): function word -> 1 (fast),
    last syllable of the line -> 3 (slow; auto rules drag closed line ends), else 2 (normal)."""
    if f.get("func") and f["n_syl"] == 1:
        return 1
    if f["line_end"] and f.get("last_syl", 1):
        return 3
    return 2
