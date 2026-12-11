"""Lyric helper for pattern transfer (2026-12-11): the SHAPE new lyrics must match, per pattern line.
Offline, no API (an optional --llm is planned later, not built).

  .venv311\\Scripts\\python.exe tools\\lyric_shape.py patterns\\demo.json
  .venv311\\Scripts\\python.exe tools\\lyric_shape.py patterns\\demo_ta.json --check tests\\data\\test_ta8.txt

Shape per line: syllable count, where the holds are (need a LONG vowel: Tamil nedil / kuril + m n l r..,
English open or long vowel), stress spots (good for key words), pauses, and the rhyme position (last
syllable of the line). Plain text: give it to a person or paste it into a chat to write new lines.
The reference words are never printed (text_ref is private).
--check FILE: each lyric line against its pattern line (the same fit as --pattern): PASS / FAIL + reasons.
PASS = fit status ok/adjusted, fit score >= PASS_SCORE, no short vowel on a hold, every word floor reached.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import pattern_schema as ps                    # noqa: E402

PASS_SCORE = 70


def mask(ln):
    """one char group per slot: 'da' short, 'DA' stressed, 'daa-' hold, '|' pause, '~' breath."""
    out = []
    for s in ln["slots"]:
        t = "daa-" if s["is_hold"] else "da" if s["level"] <= 2 else "daa"
        out.append(t.upper() if s["stress"] else t)
        if s["pause_after_ms"]:
            out.append("~" if s["breath"] else "|")
    return " ".join(out)


def shape_text(p):
    long_ = "nedil or kuril + m/n/l/r (Tamil)" if p["lang"] == "ta" else "an open or long vowel (English)"
    r = [f"LYRIC SHAPE  {p['name']}  ({len(p['lines'])} lines, {p['lang']}, {p['bpm']:g} bpm)",
         f"Write ONE new line per pattern line, with NEW words and a NEW meaning (never the reference words).",
         f"Syllable count must match (+-2 is fixed automatically, more is refused). H = hold: put {long_} there.",
         f"* = stress: a good spot for an important word. Rhyme = the last syllable of the line.", ""]
    for ln in p["lines"]:
        sl = ln["slots"]
        holds = [s["index"] + 1 for s in sl if s["is_hold"]]
        stress = [s["index"] + 1 for s in sl if s["stress"]]
        pauses = [s["index"] + 1 for s in sl if s["pause_after_ms"]]
        words = sum(1 for s in sl if s["word_start"])
        r.append(f"line {ln['id'] + 1}: {len(sl)} syllables (about {words} words)")
        r.append(f"   rhythm : {mask(ln)}")
        r.append(f"   holds  : {', '.join(map(str, holds)) or 'none'}  (syllable numbers: long vowel needed)")
        r.append(f"   stress : {', '.join(map(str, stress)) or 'none'}")
        r.append(f"   pause after syllable: {', '.join(map(str, pauses)) or 'none'}   rhyme: syllable {len(sl)}"
                 f"{' (held)' if sl[-1]['is_hold'] else ''}")
    return "\n".join(r) + "\n"


def check(p, lyrics_path, min_word_ms="0"):
    """-> (text, n_pass, n_lines)."""
    import delivery as dv
    import make_song as ms
    from lyricsmith import importance, word_pattern as wp
    from lyricsmith import pattern_fit as pf
    score, _ = dv.build_score(ms.read_lyrics(lyrics_path), int(round(p["bpm"])), 1, "minor", True, wiggle=0.0)
    sung = [ln for ln in score if ln.get("syllables")]
    lang = wp.song_lang(sung)
    floor = wp.resolve_min_ms("auto" if str(min_word_ms) == "0" else min_word_ms, lang)
    try:
        small = wp.load_small_words(lang)
    except OSError:
        small = set()
    table = importance.word_table(sung)
    out, npass = [], 0
    for li, ln in enumerate(sung):
        pl = p["lines"][li % len(p["lines"])]
        keys = {w["wid"] for w in table[li]["words"] if w["class"] == "key"}
        _, r = pf.fit_line(ln["syllables"], pl["slots"], p["bpm"], lang, small, keys, None, floor, False)
        why = []
        if r["n_syl"] != r["n_slots"]:
            why.append(f"{r['n_syl']} syllables vs {r['n_slots']} slots (off by {abs(r['n_syl'] - r['n_slots'])})")
        for mp in r.get("map", []):
            if "on a hold (no better slot)" in mp["why"]:
                why.append(f"'{mp['t']}' is short ({mp['why'].split(' on')[0]}) on a hold: use a long vowel")
            elif mp["why"].startswith("long vowel on a short slot"):
                why.append(f"'{mp['t']}' has a long vowel on a short slot: a short syllable fits better")
        why += r["warnings"]
        why += [m for m in r["moves"] if m.startswith(("split", "merge", "swap"))]
        ok = r["status"] in ("ok", "adjusted") and r["score"] >= PASS_SCORE and not r.get("short_on_hold") \
            and not any("floor short" in w for w in r["warnings"])
        npass += ok
        out.append(f"{'PASS' if ok else 'FAIL'} line {li + 1} -> pattern line {pl['id'] + 1}: fit {r['score']}/100, "
                   f"{r['status']}  |  {ln.get('text', '')}")
        out += [f"     - {w}" for w in why]
    out.append(f"\n{npass}/{len(sung)} lines PASS (PASS = fit >= {PASS_SCORE}, no short vowel on a hold, floors kept)")
    return "\n".join(out) + "\n", npass, len(sung)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pattern", help="pattern json")
    ap.add_argument("--check", metavar="LYRICS", help="check a lyrics file against the shape: PASS / FAIL per line")
    ap.add_argument("--min-word-ms", default="0", help="word floor for --check (0 = auto: ta 160 / en 130)")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    p = ps.load(a.pattern)
    if a.check:
        txt, n_ok, n = check(p, a.check, a.min_word_ms)
        print(txt)
        return 0 if n_ok == n else 1
    print(shape_text(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
