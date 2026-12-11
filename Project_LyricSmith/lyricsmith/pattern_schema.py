"""Pattern transfer (2026-12-11, guide v3.8): the pattern file = per-syllable singing TIMING of a reference.

A pattern is a slot map: lines -> slots (one slot = one sung syllable of the reference).
It keeps timing + shape only. text_ref (the reference syllable) and note_midi are PRIVATE:
patterns/ is git-ignored, and note_midi is used only with --pattern-pitch on (test only, never publish).
Schema doc: docs/pattern_schema.md. Standard library only (runs in .venv311 and the old .venv).

  pattern = {schema "pattern/1", name, bpm, key, lang ta|en, source hand|ultrastar|kar|audio,
             confidence 0..1, private true, lines [...]}
  line    = {id, phrase_id, start_ms, dur_ms, gap_after_ms, confidence, flags [], slots [...]}
  slot    = {index, text_ref, word_start, dur_ms, dur_beats, level 1-4, is_hold, vowel_type
             kuril|nedil|open|closed, stress 0|1, loud_db, pause_after_ms, breath, note_midi|None,
             phrase_id, confidence}
line dur_ms = sum(slot dur_ms) + pause_after_ms of every slot but the last.
"""
import json
import os
import re

SCHEMA = "pattern/1"
LEVEL_BEATS = {1: 0.25, 2: 0.5, 3: 0.75, 4: 1.25}        # melody_generator.LEVELS x BEAT_UNIT
SOURCES = ("hand", "ultrastar", "kar", "audio")
VOWEL_TYPES = ("kuril", "nedil", "open", "closed")
SONG_KEYS = ("schema", "name", "bpm", "key", "lang", "source", "confidence", "private", "lines")
LINE_KEYS = ("id", "phrase_id", "start_ms", "dur_ms", "gap_after_ms", "confidence", "flags", "slots")
SLOT_KEYS = ("index", "text_ref", "word_start", "dur_ms", "dur_beats", "level", "is_hold", "vowel_type",
             "stress", "loud_db", "pause_after_ms", "breath", "note_midi", "phrase_id", "confidence")
HOLD_BEATS = 1.0                                         # a slot >= 1 beat is a hold slot
LOW_CONF = 0.5                                           # line confidence below this = flagged
TA_LONG = re.compile(r"(aa|ee|ii|oo|uu|ai|au|[āīūēō])", re.I)


def ms_per_beat(bpm):
    return 60000.0 / float(bpm)


def level_of_beats(b):
    """dur in beats -> level 1-4 (same edges as template fit: 0.375 / 0.625 / 1.0)."""
    return 1 if b <= 0.375 else 2 if b <= 0.625 else 3 if b < 1.0 else 4


def vowel_type(text, lang):
    """kuril / nedil (Tamil: script via tamil_prosody.tag, romanized by long-vowel spelling),
    open / closed (English: ends on a vowel letter or not)."""
    s = (text or "").strip().lower().strip("-~")
    if not s:
        return "open"
    if any("஀" <= ch <= "௿" for ch in s):
        from lyricsmith import tamil_prosody as tp
        return tp.tag(s)["length"]
    if lang == "ta":
        return "nedil" if TA_LONG.search(s) else "kuril"
    return "open" if s[-1] in "aeiouy" else "closed"


def new_slot(index, text, dur_ms, bpm, lang, **kw):
    """one slot with every key; derived: dur_beats, level, is_hold (unless given), vowel_type."""
    db = round(dur_ms / ms_per_beat(bpm), 3)
    lvl = kw.pop("level", None) or level_of_beats(db)
    s = dict(index=index, text_ref=text, word_start=kw.pop("word_start", True), dur_ms=int(round(dur_ms)),
             dur_beats=db, level=lvl, is_hold=bool(kw.pop("is_hold", None) or db >= HOLD_BEATS),
             vowel_type=vowel_type(text, lang), stress=int(kw.pop("stress", 0)),
             loud_db=round(float(kw.pop("loud_db", 0.0)), 1), pause_after_ms=int(round(kw.pop("pause_after_ms", 0))),
             breath=bool(kw.pop("breath", False)), note_midi=kw.pop("note_midi", None),
             phrase_id=int(kw.pop("phrase_id", 0)), confidence=round(float(kw.pop("confidence", 1.0)), 2))
    if kw:
        raise TypeError(f"unknown slot keys: {sorted(kw)}")
    return s


def line_dur(slots):
    return sum(s["dur_ms"] for s in slots) + sum(s["pause_after_ms"] for s in slots[:-1])


def new_line(lid, slots, start_ms, gap_after_ms, confidence=1.0, flags=None):
    if slots:
        slots[-1]["pause_after_ms"] = 0
    for k, s in enumerate(slots):
        s["index"] = k
    return dict(id=lid, phrase_id=slots[0]["phrase_id"] if slots else 0, start_ms=int(round(start_ms)),
                dur_ms=line_dur(slots), gap_after_ms=int(round(gap_after_ms)), confidence=round(confidence, 2),
                flags=list(flags or []), slots=slots)


def new_pattern(name, bpm, lang, source, lines, key=None):
    conf = min((ln["confidence"] for ln in lines), default=1.0)
    return dict(schema=SCHEMA, name=name, bpm=round(float(bpm), 3), key=key, lang=lang, source=source,
                confidence=round(conf, 2), private=True, lines=lines)


def validate(p):
    """-> list of error strings (empty = valid)."""
    errs = []
    if not isinstance(p, dict):
        return ["pattern is not an object"]
    for k in SONG_KEYS:
        if k not in p:
            errs.append(f"missing song key {k}")
    if errs:
        return errs
    if p["schema"] != SCHEMA:
        errs.append(f"schema {p['schema']!r} != {SCHEMA}")
    if not (isinstance(p["bpm"], (int, float)) and 20 <= p["bpm"] <= 400):
        errs.append(f"bpm {p['bpm']!r} not in 20..400")
    if p["lang"] not in ("ta", "en"):
        errs.append(f"lang {p['lang']!r} not ta/en")
    if p["source"] not in SOURCES:
        errs.append(f"source {p['source']!r} not in {SOURCES}")
    if not p["lines"]:
        errs.append("no lines")
    for ln in p["lines"]:
        tag = f"line {ln.get('id', '?')}"
        for k in LINE_KEYS:
            if k not in ln:
                errs.append(f"{tag}: missing key {k}")
        if not ln.get("slots"):
            errs.append(f"{tag}: no slots"); continue
        for s in ln["slots"]:
            st = f"{tag} slot {s.get('index', '?')}"
            miss = [k for k in SLOT_KEYS if k not in s]
            if miss:
                errs.append(f"{st}: missing {miss}"); continue
            if not (isinstance(s["dur_ms"], int) and s["dur_ms"] > 0):
                errs.append(f"{st}: dur_ms must be a positive int")
            if s["level"] not in LEVEL_BEATS:
                errs.append(f"{st}: level {s['level']!r} not 1-4")
            if s["vowel_type"] not in VOWEL_TYPES:
                errs.append(f"{st}: vowel_type {s['vowel_type']!r}")
            if s["stress"] not in (0, 1):
                errs.append(f"{st}: stress must be 0/1")
            if s["pause_after_ms"] < 0:
                errs.append(f"{st}: pause_after_ms < 0")
            if s["note_midi"] is not None and not 0 <= s["note_midi"] <= 127:
                errs.append(f"{st}: note_midi out of 0..127")
        if "dur_ms" in ln and all("dur_ms" in s and "pause_after_ms" in s for s in ln["slots"]) \
                and ln["dur_ms"] != line_dur(ln["slots"]):
            errs.append(f"{tag}: dur_ms {ln['dur_ms']} != slots {line_dur(ln['slots'])}")
    return errs


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        p = json.load(f)
    errs = validate(p)
    if errs:
        raise ValueError(f"{path}: not a valid pattern:\n  " + "\n  ".join(errs[:10]))
    return p


def to_text(p):
    """readable table (the .txt written next to the json)."""
    r = [f"PATTERN {p['name']}  source {p['source']}  lang {p['lang']}  bpm {p['bpm']:g}  "
         f"confidence {p['confidence']:.2f}  (PRIVATE: timing only, never publish text_ref / notes)", ""]
    for ln in p["lines"]:
        fl = f"  FLAGS {','.join(ln['flags'])}" if ln["flags"] else ""
        r.append(f"line {ln['id']}  start {ln['start_ms']} ms  dur {ln['dur_ms']} ms  gap {ln['gap_after_ms']} ms  "
                 f"conf {ln['confidence']:.2f}{fl}")
        for s in ln["slots"]:
            mark = ("H" if s["is_hold"] else " ") + ("*" if s["stress"] else " ")
            note = "" if s["note_midi"] is None else f" note {s['note_midi']}"
            pa = f" +{s['pause_after_ms']}ms{' breath' if s['breath'] else ''}" if s["pause_after_ms"] else ""
            r.append(f"  {s['index']:>2} {mark} {s['text_ref']:<8} {s['dur_ms']:>5} ms {s['dur_beats']:>5.2f} b "
                     f"L{s['level']} {s['vowel_type']:<6} {s['loud_db']:+5.1f} dB{note}{pa}")
    return "\n".join(r) + "\n"


def save(p, path):
    """write <path>.json + readable <path without .json>.txt; refuses an invalid pattern."""
    errs = validate(p)
    if errs:
        raise ValueError("not a valid pattern:\n  " + "\n  ".join(errs[:10]))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)
    with open(os.path.splitext(path)[0] + ".txt", "w", encoding="utf-8") as f:
        f.write(to_text(p))
    return path
