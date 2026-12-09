"""Raw edge-tts speech, one wav per lyric line (01.wav, 02.wav ...): the clarity CEILING for the
ASR metric (plain speech, no singing). Uses the same TTS cache as the WORLD renderer.

  .venv311\\Scripts\\python.exe tools\\tts_lines.py --lyrics tamil.txt --voice ta-IN-PallaviNeural --out out\\eval\\tts_tamil

Then score it like a render (folder instead of a wav):
  .venv_svs\\Scripts\\python.exe tools\\eval_svc.py --compare out\\eval\\tts_tamil sing_worldX.wav --score scoreX.json
"""
import argparse, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))


def lyric_lines(path):
    """non-empty lines, no [section] labels / comments, BOM removed."""
    with open(path, encoding="utf-8-sig") as f:
        out = []
        for ln in f:
            t = ln.strip()
            if not t or t.startswith("#") or (t.startswith("[") and t.endswith("]")):
                continue
            out.append(t)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("--voice", default="ta-IN-PallaviNeural")
    ap.add_argument("--out", required=True, help="folder for 01.wav 02.wav ...")
    a = ap.parse_args(argv)
    import soundfile as sf
    from lyricsmith.vocal_renderer import tts_line, SR
    from eval_svc import strip_markup
    os.makedirs(a.out, exist_ok=True)
    for k, line in enumerate(lyric_lines(a.lyrics), 1):
        y, _ = tts_line(strip_markup(line), a.voice)
        p = os.path.join(a.out, f"{k:02d}.wav")
        sf.write(p, y.astype("float32"), SR)
        print(f"{p}  {len(y) / SR:.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
