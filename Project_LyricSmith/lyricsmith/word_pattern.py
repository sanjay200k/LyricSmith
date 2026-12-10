"""Delivery pattern pass (2026-12-10, guide v3.8): small words get audible time.

Runs AFTER build_score / template fit, on the finished score. Every flag off = not called = old score.

Measured cause (tools/diag_pattern.py): English FUNC words get level 1 (0.25 beat) and gate 0.75
-> 141 ms at bpm 80, 62 % of small words under 180 ms; the next word's consonant lead can take
half of that note in the onset-fix renderer. Tamil small words are not short (375-750 ms), but the
grid is flat (small/normal median ratio 1.0).

Flags (lyricsmith.main / delivery.py, defaults off):
  --small-word-floor on   small word at level 1 -> level 2 (gate removed), unless the line has
                          more syllables than normal-level slots (then only --min-word-ms applies).
  --min-word-ms auto|N    hard floor on any word's sung time (dur_s x gate). auto = ta 160 / en 130.
                          Tamil kuril-only word: floor x KURIL_FACTOR.
  --group-small on        small word + next content word = one phrase unit: legato (no gate),
                          the small word's last syllable gets min_vowel_ms (the renderer will not
                          let the next consonant lead eat below it). Tamil: the small word is also
                          made shorter (x TA_CONTRAST, never below its floor) and the freed time goes
                          to the next content word -> short-long contrast instead of a flat grid.
Time budget per line (the extra time a floor/raise needs), in this order:
  1. held syllables (level 3-4) of non-key, non-small words, biggest first, never below level 2;
  2. pauses inside the line (keep >= PAUSE_KEEP_S each), then the gap after the line
     (keep >= LINE_GAP_KEEP_BEATS) -> the next line still starts on time;
  3. what is left: the line gets longer (tempo for that line lower), later lines move later.
Key words (importance.py class "key") are never shortened. Only dur_s / start_s / speed / gate change;
pitch, geminate and kuril/nedil tags stay (renderer caps are untouched).
"""
import copy
import os
import re

from lyricsmith import importance

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVEL_BEATS = {1: 0.25, 2: 0.5, 3: 0.75, 4: 1.25}     # melody_generator.LEVELS x BEAT_UNIT
DEFAULT_MIN_MS = {"ta": 160, "en": 130}
KURIL_FACTOR = 0.8
TA_CONTRAST = 0.75
PAUSE_KEEP_S = 0.06
LINE_GAP_KEEP_BEATS = 0.25
MIN_VOWEL_SHARE = 0.6
MIN_VOWEL_CAP_MS = 120


def load_small_words(lang, path=None):
    """data/small_words_<lang>.txt -> set (lower case; '#' comments). lang 'ta' / 'en'."""
    p = path or os.path.join(ROOT, "data", f"small_words_{lang}.txt")
    out = set()
    with open(p, encoding="utf-8-sig") as f:
        for ln in f:
            ln = ln.split("#", 1)[0].strip()
            if ln:
                out.add(ln.lower())
    return out


def norm(w):
    return re.sub(r"[^\w]", "", str(w).lower())


def song_lang(score):
    """'ta' for Tamil script or Tanglish, else 'en' (tamil_preset.detect)."""
    from lyricsmith.tamil_preset import detect
    return "ta" if detect([ln.get("text", "") for ln in score]) else "en"


def resolve_min_ms(value, lang):
    """'auto' -> DEFAULT_MIN_MS[lang]; '0' / None / 'off' -> 0; number -> int."""
    if value in (None, "", "off"):
        return 0
    if str(value) == "auto":
        return DEFAULT_MIN_MS[lang]
    return int(float(value))


def enabled(small_floor=False, min_word_ms=0, group_small=False):
    return bool(small_floor or min_word_ms or group_small)


def _words(syls):
    out, seen = [], {}
    for j, e in enumerate(syls):
        wid = e.get("wid", j)
        if wid not in seen:
            seen[wid] = len(out)
            out.append({"word": e.get("word", e.get("t", "")), "wid": wid, "idx": []})
        out[seen[wid]]["idx"].append(j)
    return out


def _eff(e):
    return e["dur_s"] * e.get("gate", 1.0)


def _level_of(dur, beat):
    b = dur / beat
    return 1 if b <= 0.375 else 2 if b <= 0.625 else 3 if b <= 1.0 else 4


def _ms(x):
    return int(round(x * 1000))


def apply_pattern(score, beat, lang="auto", min_word_ms=0, small_floor=False, group_small=False,
                  small_words=None):
    """-> (new score, report lines). score is not changed in place. beat = 60 / bpm."""
    score = copy.deepcopy(score)
    if lang == "auto":
        lang = song_lang(score)
    if small_words is None:
        small_words = load_small_words(lang)
    floor_ms = resolve_min_ms(min_word_ms, lang)
    contrast_floor = floor_ms or DEFAULT_MIN_MS[lang]
    keys = {wd["wid"] for ln in importance.word_table(score) for wd in ln["words"] if wd["class"] == "key"}
    lines = [ln for ln in score if ln.get("syllables")]
    rep = [f"pattern pass: lang {lang}, small-word-floor {'on' if small_floor else 'off'}, "
           f"min-word-ms {floor_ms or 'off'}, group-small {'on' if group_small else 'off'}, beat {beat:.3f} s"]
    shift = 0.0
    L2 = LEVEL_BEATS[2] * beat
    for li, ln in enumerate(lines):
        S = ln["syllables"]
        for e in S:
            e["start_s"] = e["start_s"] + shift
        nxt_start = (lines[li + 1]["syllables"][0]["start_s"] + shift) if li + 1 < len(lines) else None
        gaps = [0.0] + [S[j]["start_s"] - (S[j - 1]["start_s"] + S[j - 1]["dur_s"]) for j in range(1, len(S))]
        line_start = S[0]["start_s"]
        old_end = S[-1]["start_s"] + S[-1]["dur_s"]
        dur0 = [e["dur_s"] for e in S]
        words = _words(S)
        is_small = [norm(w["word"]) in small_words or w["word"] in small_words for w in words]
        slots = round((old_end - line_start) / L2)
        overfull = len(S) > slots
        notes = []
        tag = f"line {li + 1}"

        for wi, w in enumerate(words):
            sy = [S[j] for j in w["idx"]]
            name = w["word"]
            chant = any(e.get("style") == "chant" for e in sy)
            if small_floor and is_small[wi] and not chant and any(e.get("speed") == 1 for e in sy):
                if overfull:
                    notes.append(f"line has {len(S)} syllables > {slots} slots: small word '{name}' kept at level 1")
                else:
                    add = 0.0
                    for e in sy:
                        if e.get("speed") == 1:
                            add += L2 - _eff(e)
                            e["dur_s"] = L2
                            e["speed"] = 2
                            e.pop("gate", None)
                    notes.append(f"small word '{name}' raised 1->2 (+{_ms(add)} ms)")
            kuril_only = bool(sy[0].get("length")) and all(e.get("length") == "kuril" for e in sy)
            if floor_ms:
                fl = floor_ms / 1000 * (KURIL_FACTOR if kuril_only else 1.0)
                eff = sum(_eff(e) for e in sy)
                if eff < fl - 1e-9:
                    for e in sy:                                   # gate first (it only cuts time)
                        e.pop("gate", None)
                    eff2 = sum(e["dur_s"] for e in sy)
                    if eff2 < fl:
                        per = (fl - eff2) / len(sy)
                        for e in sy:
                            e["dur_s"] += per
                    notes.append(f"'{name}' {_ms(eff)} ms < floor {_ms(fl)} ms"
                                 f"{' (kuril)' if kuril_only else ''} -> {_ms(sum(_eff(e) for e in sy))} ms")

        if group_small:
            for wi, w in enumerate(words[:-1]):
                if not is_small[wi] or is_small[wi + 1]:
                    continue
                sy = [S[j] for j in w["idx"]]
                nx = [S[j] for j in words[wi + 1]["idx"]]
                name, nname = w["word"], words[wi + 1]["word"]
                if any(e.get("style") in ("chant", "hold") for e in sy):
                    continue
                gated = any("gate" in e for e in sy)
                for e in sy:
                    e.pop("gate", None)
                    e["group"] = f"{li + 1}.{wi + 1}"
                for e in nx:
                    e["group"] = f"{li + 1}.{wi + 1}"
                msg = f"group '{name}'+'{nname}'" + (" legato (gate removed)" if gated else "")
                if lang == "ta" and all(e.get("speed", 2) <= 2 for e in sy):
                    kuril_only = bool(sy[0].get("length")) and all(e.get("length") == "kuril" for e in sy)
                    fl = contrast_floor / 1000 * (KURIL_FACTOR if kuril_only else 1.0)
                    cur = sum(e["dur_s"] for e in sy)
                    new = max(fl, TA_CONTRAST * cur)
                    if new < cur - 0.005:
                        f = new / cur
                        for e in sy:
                            e["dur_s"] *= f
                        nx[0]["dur_s"] += cur - new
                        msg += f"; contrast '{name}' {_ms(cur)}->{_ms(new)} ms, +{_ms(cur - new)} ms to '{nname}'"
                last = sy[-1]
                last["min_vowel_ms"] = int(min(MIN_VOWEL_CAP_MS, MIN_VOWEL_SHARE * last["dur_s"] * 1000))
                notes.append(msg + f", min vowel {last['min_vowel_ms']} ms")

        need = sum(e["dur_s"] for e in S) - sum(dur0)
        if need > 1e-6:
            got = []
            donors = [(S[j]["dur_s"], j, w) for wi, w in enumerate(words) if w["wid"] not in keys and not is_small[wi]
                      for j in w["idx"] if S[j].get("speed", 2) >= 3 and S[j]["dur_s"] > L2 + 1e-6]
            for _, j, w in sorted(donors, key=lambda d: -d[0]):
                if need <= 1e-6:
                    break
                take = min(need, S[j]["dur_s"] - L2)
                lv0 = S[j].get("speed")
                S[j]["dur_s"] -= take
                S[j]["speed"] = _level_of(S[j]["dur_s"], beat)
                need -= take
                got.append(f"{_ms(take)} ms from '{w['word']}' hold (L{lv0}->L{S[j]['speed']})")
            for j in range(1, len(S)):
                if need <= 1e-6:
                    break
                if gaps[j] > PAUSE_KEEP_S:
                    take = min(need, gaps[j] - PAUSE_KEEP_S)
                    gaps[j] -= take
                    need -= take
                    got.append(f"{_ms(take)} ms from pause before '{S[j].get('word', S[j]['t'])}'")
            if need > 1e-6 and nxt_start is not None:
                room = nxt_start - old_end - LINE_GAP_KEEP_BEATS * beat
                if room > 1e-6:
                    take = min(need, room)
                    need -= take
                    got.append(f"{_ms(take)} ms from the gap after the line")
            if need > 1e-6:
                span = old_end - line_start
                got.append(f"line longer by {_ms(need)} ms (tempo for this line -{100 * need / (span + need):.0f} %),"
                           f" later lines move")
                if nxt_start is not None:
                    shift += need
            if got:
                notes.append("time: " + "; ".join(got))
        t = line_start
        for j, e in enumerate(S):
            t += gaps[j]
            e["start_s"] = round(t, 3)
            t += e["dur_s"]
            e["dur_s"] = round(e["dur_s"], 3)
        rep += [f"{tag}: {n}" for n in notes]
    return score, rep


def report_text(rep):
    return "\n".join(rep) + "\n"


def add_flags(ap):
    """--small-word-floor, --min-word-ms, --group-small, --small-words-file (delivery + sing_world)."""
    ap.add_argument("--small-word-floor", default="off", choices=["on", "off"],
                    help="small words (data/small_words_<lang>.txt) never get level 1 unless the line is "
                         "overfull; time comes from non-key holds, then pauses, then a slower line (default off)")
    ap.add_argument("--min-word-ms", default="0",
                    help="hard floor for any word's sung ms: auto (ta 160 / en 130, kuril-only x0.8) | N | "
                         "0 = off (default)")
    ap.add_argument("--group-small", default="off", choices=["on", "off"],
                    help="small word + next content word = one legato unit, vowel protected from the next "
                         "consonant lead; Tamil: small word shorter, time to the next word (default off)")
    ap.add_argument("--small-words-file", default=None,
                    help="small-word list (default data/small_words_<lang>.txt)")


def from_args(score, a, bpm):
    """apply the pass if any pattern flag is on -> (score, report lines or None)."""
    sf = getattr(a, "small_word_floor", "off") == "on"
    gs = getattr(a, "group_small", "off") == "on"
    mw = getattr(a, "min_word_ms", "0")
    if not enabled(sf, resolve_min_ms(mw, "en"), gs):
        return score, None
    lang = song_lang(score)
    sw = load_small_words(lang, getattr(a, "small_words_file", None))
    return apply_pattern(score, 60.0 / bpm, lang, mw, sf, gs, sw)
