"""Print a pattern as a table + ASCII bar timeline, to check it by eye (2026-12-11).

  .venv311\\Scripts\\python.exe tools\\show_pattern.py patterns\\demo_ta.json [--width 100] [--no-text]

Bar per syllable: '=' sung (one char ~ ms_per_char), '#' = hold, '.' pause, '~' breath; '*' marks stress.
--no-text hides text_ref (private reference syllables) when you share the output.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import pattern_schema as ps                    # noqa: E402


def timeline(ln, ms_per_char):
    bar, lab = "", ""
    for s in ln["slots"]:
        n = max(1, int(round(s["dur_ms"] / ms_per_char)))
        seg = ("#" if s["is_hold"] else "=") * n
        if s["stress"]:
            seg = "*" + seg[1:]
        bar += "|" + seg
        lab += " " + str(s["index"]).ljust(n)
        if s["pause_after_ms"]:
            k = max(1, int(round(s["pause_after_ms"] / ms_per_char)))
            bar += ("~" if s["breath"] else ".") * k
            lab += " " * k
    return bar + "|", lab


def show(p, width=100, text=True):
    longest = max(ln["dur_ms"] for ln in p["lines"])
    mpc = max(10.0, longest / max(20, width - 12))
    out = [f"PATTERN {p['name']}  source {p['source']}  lang {p['lang']}  bpm {p['bpm']:g}  "
           f"confidence {p['confidence']:.2f}  lines {len(p['lines'])}   (1 char = {mpc:.0f} ms)", ""]
    for ln in p["lines"]:
        fl = f"  FLAGS {','.join(ln['flags'])}" if ln["flags"] else ""
        out.append(f"line {ln['id'] + 1}: {len(ln['slots'])} slots  {ln['dur_ms']} ms  gap {ln['gap_after_ms']} ms  "
                   f"conf {ln['confidence']:.2f}{fl}")
        out.append(f"  {'#':>2} {'text' if text else '':<8} {'ms':>5} {'beats':>5} L  hold str  vowel   loud  note pause")
        for s in ln["slots"]:
            note = "" if s["note_midi"] is None else str(s["note_midi"])
            pa = f"{s['pause_after_ms']}{'~' if s['breath'] else ''}" if s["pause_after_ms"] else ""
            out.append(f"  {s['index']:>2} {(s['text_ref'] if text else ''):<8} {s['dur_ms']:>5} {s['dur_beats']:>5.2f} "
                       f"{s['level']}  {'H' if s['is_hold'] else '.':^4} {'*' if s['stress'] else '.':^3} "
                       f"{s['vowel_type']:<6} {s['loud_db']:+5.1f} {note:>4} {pa}")
        bar, lab = timeline(ln, mpc)
        out += ["  " + bar, "  " + lab, ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pattern", help="pattern json")
    ap.add_argument("--width", type=int, default=100, help="timeline width in characters")
    ap.add_argument("--no-text", action="store_true", help="hide text_ref (private reference syllables)")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    print(show(ps.load(a.pattern), a.width, not a.no_text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
