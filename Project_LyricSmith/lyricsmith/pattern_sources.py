"""Pattern transfer sources C (hand file) and A (UltraStar .txt, MIDI .kar/.mid). Standard library only.
Source B (audio) is lyricsmith/pattern_audio.py.

Source C - hand pattern text (one lyric line per text line):
    #name demo_ta      #bpm 80      #lang ta      #gap_ms 750      (headers, optional; # comments too)
    ka:1 lai:3 | ve:1 yil:2 mel:1 la:4 ~ va:1 ru:1 thu:4 .
  syllable token  TEXT:N[^][!][@MIDI]
      N 1-4 (whole number)  = level  (beats = 0.25 / 0.5 / 0.75 / 1.25)
      N >= 20               = milliseconds
      Nb  (e.g. 1.5b)       = beats
      ^ = stressed, ! = hold, @64 = MIDI note (only used with --pattern-pitch on)
      a leading '-' (e.g. -lai:3) = same word as the syllable before (default: each token starts a word)
  |  short pause 150 ms   |N  pause of N ms   ~  breath 300 ms   ~N  breath of N ms
  .  line end (optional)  gap:N  this line's gap to the next line in ms (default #gap_ms, else 1 beat)
Source A - UltraStar: tools/extract_patterns.parse_ultrastar + ultrastar_syllables (one beat = 4 file units,
  ms = beats x 60000 / #BPM, #GAP = offset). KAR/MIDI: parse_smf + midi_syllables, tempo from the first FF 51
  event (one tempo per song; a tempo change later is ignored and reported).
"""
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

from lyricsmith import pattern_schema as ps                    # noqa: E402

PAUSE_MS = 150
BREATH_MS = 300
TOKEN = re.compile(r"^(-?)([^:\s]+):(\d+(?:\.\d+)?)(b?)(\^?)(!?)(?:@(\d+))?$")


# ---------- Source C: hand pattern ----------
def parse_hand(text, name="hand", bpm=None, lang=None):
    head, body = {}, []
    for raw in text.splitlines():
        s = raw.strip().lstrip("﻿")
        if not s:
            continue
        if s.startswith("#"):
            m = re.match(r"#\s*(\w+)\s+(.+)$", s)
            if m and m.group(1).lower() in ("name", "bpm", "lang", "gap_ms", "key"):
                head[m.group(1).lower()] = m.group(2).strip()
            continue
        body.append(s)
    bpm = float(bpm or head.get("bpm", 80))
    lang = lang or head.get("lang", "en")
    mpb = ps.ms_per_beat(bpm)
    gap_default = float(head.get("gap_ms", mpb))
    lines, t, phrase = [], 0.0, 0
    for li, s in enumerate(body):
        slots, gap = [], gap_default
        for tok in s.split():
            if tok == ".":
                continue
            m = re.fullmatch(r"([|~])(\d*)", tok)
            if m:
                if not slots:
                    raise ValueError(f"hand line {li + 1}: pause '{tok}' before any syllable")
                ms_ = int(m.group(2)) if m.group(2) else (PAUSE_MS if m.group(1) == "|" else BREATH_MS)
                slots[-1]["pause_after_ms"] += ms_
                if m.group(1) == "~":
                    slots[-1]["breath"] = True
                    phrase += 1
                continue
            m = re.fullmatch(r"gap:(\d+)", tok)
            if m:
                gap = float(m.group(1)); continue
            m = TOKEN.match(tok)
            if not m:
                raise ValueError(f"hand line {li + 1}: cannot read token {tok!r} (want text:N, |, ~, .)")
            cont, txt, num, isb, st, hold, note = m.groups()
            v = float(num)
            level = None
            if isb:
                dur = v * mpb
            elif v.is_integer() and 1 <= v <= 4:
                level = int(v); dur = ps.LEVEL_BEATS[level] * mpb
            elif v >= 20:
                dur = v
            else:
                raise ValueError(f"hand line {li + 1}: {tok!r}: number must be a level 1-4, ms >= 20, or Nb")
            slots.append(ps.new_slot(len(slots), txt, dur, bpm, lang, level=level, word_start=not cont,
                                     stress=1 if st else 0, is_hold=bool(hold) or None,
                                     loud_db=3.0 if st else 0.0, note_midi=int(note) if note else None,
                                     phrase_id=phrase))
        if not slots:
            continue
        ln = ps.new_line(len(lines), slots, t, gap)
        lines.append(ln)
        t += ln["dur_ms"] + ln["gap_after_ms"]
        phrase += 1
    if not lines:
        raise ValueError("hand pattern has no lines")
    return ps.new_pattern(head.get("name", name), bpm, lang, "hand", lines, key=head.get("key"))


def read_hand(path, **kw):
    with open(path, encoding="utf-8-sig") as f:
        return parse_hand(f.read(), name=os.path.splitext(os.path.basename(path))[0], **kw)


def to_hand(p):
    """pattern -> hand text (round trip: parse_hand(to_hand(p)) == p for hand patterns)."""
    mpb = ps.ms_per_beat(p["bpm"])
    gaps = [ln["gap_after_ms"] for ln in p["lines"]]
    gap_default = max(set(gaps), key=gaps.count)
    out = [f"#name {p['name']}", f"#bpm {p['bpm']:g}", f"#lang {p['lang']}", f"#gap_ms {gap_default}"]
    if p.get("key"):
        out.append(f"#key {p['key']}")
    for ln in p["lines"]:
        toks = []
        for s in ln["slots"]:
            lv = s["level"]
            num = str(lv) if s["dur_ms"] == int(round(ps.LEVEL_BEATS[lv] * mpb)) else str(s["dur_ms"])
            auto_hold = s["dur_beats"] >= ps.HOLD_BEATS
            tok = ("" if s["word_start"] else "-") + f"{s['text_ref']}:{num}" + ("^" if s["stress"] else "") + \
                ("!" if s["is_hold"] and not auto_hold else "") + \
                ("" if s["note_midi"] is None else f"@{s['note_midi']}")
            toks.append(tok)
            if s["pause_after_ms"]:
                sym = "~" if s["breath"] else "|"
                dflt = BREATH_MS if s["breath"] else PAUSE_MS
                toks.append(sym if s["pause_after_ms"] == dflt else f"{sym}{s['pause_after_ms']}")
        if ln["gap_after_ms"] != gap_default:
            toks.append(f"gap:{ln['gap_after_ms']}")
        toks.append(".")
        out.append(" ".join(toks))
    return "\n".join(out) + "\n"


# ---------- Source A: UltraStar / KAR ----------
def norm_bpm(bpm):
    """a file tempo -> a singable score tempo 60..180 (x2 / /2)."""
    b = float(bpm)
    while b > 180:
        b /= 2
    while b < 60:
        b *= 2
    return b


def _from_syllable_lines(syl_lines, ms_of_beat, offset_ms, name, bpm, lang, source):
    """extract_patterns syllable lines (start_beats, dur_beats, pitch, text, new_word) -> pattern."""
    from lyricsmith.features import lang_of
    if lang in (None, "auto"):
        lang = lang_of(" ".join(s["text"] for ln in syl_lines for s in ln))
    lines = []
    flat = [ln for ln in syl_lines if ln]
    for li, sl in enumerate(flat):
        slots = []
        for k, s in enumerate(sl):
            st = offset_ms + s["start_beats"] * ms_of_beat
            en = st + s["dur_beats"] * ms_of_beat
            nxt = (offset_ms + sl[k + 1]["start_beats"] * ms_of_beat) if k + 1 < len(sl) else en
            slots.append(ps.new_slot(k, s["text"], max(1, int(round(en)) - int(round(st))), bpm, lang,
                                     word_start=bool(s["new_word"]), note_midi=int(s["pitch"]),
                                     pause_after_ms=max(0, int(round(nxt)) - int(round(en))), phrase_id=li))
        start = int(round(offset_ms + sl[0]["start_beats"] * ms_of_beat))
        end = start + ps.line_dur(slots)
        nxt_start = int(round(offset_ms + flat[li + 1][0]["start_beats"] * ms_of_beat)) if li + 1 < len(flat) \
            else end + int(round(ps.ms_per_beat(bpm)))
        lines.append(ps.new_line(li, slots, start, max(0, nxt_start - end)))
    if not lines:
        raise ValueError("no sung syllables with lyrics in the file")
    return ps.new_pattern(name, bpm, lang, source, lines)


def parse_ultrastar_text(text, name="ultrastar", lang="auto"):
    import extract_patterns as ep
    head, raw = ep.parse_ultrastar(text)
    if "BPM" not in head:
        raise ValueError("UltraStar file has no #BPM")
    file_bpm = float(head["BPM"].replace(",", "."))
    gap = float(head.get("GAP", "0").replace(",", "."))
    syl = ep.ultrastar_syllables(head, raw)
    return _from_syllable_lines(syl, 60000.0 / file_bpm, gap, head.get("TITLE", name), norm_bpm(file_bpm),
                                lang, "ultrastar")


def read_ultrastar(path, lang="auto"):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return parse_ultrastar_text(f.read(), os.path.splitext(os.path.basename(path))[0], lang)


def to_ultrastar(p, file_bpm=None):
    """pattern -> UltraStar text (one unit = 60000 / (file_bpm x 4) ms). Exact when every ms is a whole
    number of units (test files); real files round to the nearest unit."""
    fb = float(file_bpm or p["bpm"])
    unit = 60000.0 / (fb * 4)
    out = [f"#TITLE:{p['name']}", f"#BPM:{fb:g}", "#GAP:0"]
    for k, ln in enumerate(p["lines"]):
        if k:
            out.append(f"- {int(round(ln['start_ms'] / unit))}")
        t = ln["start_ms"]
        for s in ln["slots"]:
            u0, ul = int(round(t / unit)), int(round(s["dur_ms"] / unit))
            pitch = (s["note_midi"] if s["note_midi"] is not None else 60) - 60
            out.append(f": {u0} {ul} {pitch} {'' if not s['word_start'] or s['index'] == 0 else ' '}{s['text_ref']}")
            t += s["dur_ms"] + s["pause_after_ms"]
    out.append("E")
    return "\n".join(out) + "\n"


def smf_tempo(data):
    """first tempo (FF 51 03) in microseconds per beat, number of tempo events -> (us, n). 500000 if none."""
    found = [m.start() for m in re.finditer(re.escape(b"\xff\x51\x03"), data)]
    if not found:
        return 500000, 0
    i = found[0] + 3
    return (data[i] << 16) | (data[i + 1] << 8) | data[i + 2], len(found)


def parse_kar_bytes(data, name="kar", lang="auto"):
    import extract_patterns as ep
    tpb, notes, lyr = ep.parse_smf(data)
    us, n_tempo = smf_tempo(data)
    file_bpm = 60e6 / us
    syl = ep.midi_syllables(tpb, notes, lyr)
    p = _from_syllable_lines(syl, us / 1000.0, 0.0, name, norm_bpm(file_bpm), lang, "kar")
    if n_tempo > 1:
        for ln in p["lines"]:
            ln["flags"].append("tempo_change_ignored")
    return p


def read_kar(path, lang="auto"):
    with open(path, "rb") as f:
        return parse_kar_bytes(f.read(), os.path.splitext(os.path.basename(path))[0], lang)


def build_kar(lines, tpb=480, tempo_us=750000):
    """test helper: [[(text, start_tick, dur_tick, pitch), ...], ...] -> KAR bytes (one track,
    tempo event, lyric events FF 05 with '/' at a new line, note on/off). Lyrics carry a leading space
    for a new word."""
    ev = [(0, b"\xff\x51\x03" + struct.pack(">I", tempo_us)[1:])]
    for li, ln in enumerate(lines):
        for k, (txt, st, du, pitch) in enumerate(ln):
            pre = "/" if (li and k == 0) else ""
            payload = (pre + txt).encode("utf-8")
            ev.append((st, b"\xff\x05" + _varlen(len(payload)) + payload))
            ev.append((st, bytes([0x90, pitch, 100])))
            ev.append((st + du, bytes([0x80, pitch, 0])))
    ev.sort(key=lambda e: (e[0], 0 if e[1][0] == 0x80 else 1 if e[1][0] == 0xFF else 2))
    body, t = b"", 0
    for tick, msg in ev:
        body += _varlen(tick - t) + msg
        t = tick
    body += b"\x00\xff\x2f\x00"
    return (b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpb) + b"MTrk" + struct.pack(">I", len(body)) + body)


def _varlen(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append(0x80 | (v & 0x7F)); v >>= 7
    return bytes(reversed(out))
