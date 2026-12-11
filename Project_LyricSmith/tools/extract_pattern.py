"""Pattern transfer: make a pattern json from one reference (2026-12-11, guide v3.8).

  .venv311\\Scripts\\python.exe tools\\extract_pattern.py --hand patterns\\demo_ta.pat -o patterns\\demo_ta.json
  .venv311\\Scripts\\python.exe tools\\extract_pattern.py --ultrastar reference_song\\X.txt -o patterns\\X.json
  .venv311\\Scripts\\python.exe tools\\extract_pattern.py --kar reference_song\\X.kar -o patterns\\X.json
  .venv311\\Scripts\\python.exe tools\\extract_pattern.py --audio reference_song\\X.wav --lyrics reference_song\\X.txt ^
        -o patterns\\X.json [--separate] [--bpm 92]

Sources: C hand pattern text (no models), A UltraStar / KAR (exact timing), B audio + KNOWN lyrics
(heuristic onsets snapped to the syllable count; no aligner model; --separate = Demucs, installed + cached).
Writes NAME.json + readable NAME.txt. Patterns from real songs are PRIVATE (patterns/ is git-ignored):
timing only, never publish text_ref / note_midi. hand / ultrastar / kar run in any venv; audio needs .venv311.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lyricsmith import pattern_schema as ps                    # noqa: E402
from lyricsmith import pattern_sources as src                  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--hand", help="hand pattern text (source C)")
    g.add_argument("--ultrastar", help="UltraStar .txt (source A)")
    g.add_argument("--kar", help=".kar / .mid with lyric events (source A)")
    g.add_argument("--audio", help="wav / mp3 (source B, needs --lyrics)")
    ap.add_argument("--lyrics", help="--audio: the KNOWN lyrics of the reference (one sung line per text line)")
    ap.add_argument("--separate", action="store_true", help="--audio: Demucs vocal split first (default: input is a dry vocal)")
    ap.add_argument("--bpm", type=float, default=None, help="tempo (hand: overrides #bpm; audio: skip the estimate)")
    ap.add_argument("--lang", default="auto", choices=["auto", "ta", "en"], help="language of the reference")
    ap.add_argument("--name", default=None, help="pattern name (default: output file name)")
    ap.add_argument("-o", "--out", required=True, help="output pattern json (patterns\\NAME.json)")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    name = a.name or os.path.splitext(os.path.basename(a.out))[0]
    lang = None if a.lang == "auto" else a.lang
    if a.hand:
        p = src.read_hand(a.hand, bpm=a.bpm, lang=lang)
    elif a.ultrastar:
        p = src.read_ultrastar(a.ultrastar, a.lang)
    elif a.kar:
        p = src.read_kar(a.kar, a.lang)
    else:
        if not a.lyrics:
            ap.error("--audio needs --lyrics (the known words; no free transcription)")
        from lyricsmith import pattern_audio as pa
        with open(a.lyrics, encoding="utf-8-sig") as f:
            p = pa.extract(a.audio, f.read(), name, a.lang, a.bpm, a.separate)
    p["name"] = name
    ps.save(p, a.out)
    low = [ln["id"] for ln in p["lines"] if "low_confidence" in ln["flags"]]
    print(f"{p['source']}: {len(p['lines'])} lines, {sum(len(l['slots']) for l in p['lines'])} slots, "
          f"bpm {p['bpm']:g}, lang {p['lang']}, confidence {p['confidence']:.2f} -> {a.out} (+ .txt)")
    for n in p.get("notes", []):
        print("  note:", n)
    if low:
        print(f"  LOW CONFIDENCE lines (check by eye / ear): {', '.join(str(i + 1) for i in low)}")
    print("  PRIVATE: keep patterns from real songs out of git and out of published outputs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
