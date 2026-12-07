"""LyricSmith SING-WORLD: TTS lines re-sung with the WORLD vocoder.

How: edge-tts says a WHOLE line (with word times) -> WORLD splits it into
pitch (f0), spectral envelope (sp) and aperiodicity (ap) -> we throw the
speech pitch away, stretch only the steady vowel core to the score, draw a new
pitch curve from the score -> WORLD re-synthesises the line -> vocal chain -> mix.

Needs Python 3.11 venv (pyworld has no 3.14 wheel):
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1b --backing
Flags: --voice en-US-GuyNeural (--voice list / list:en-US = show voices)
       --octave -1 (male range)  --formant 0.0 (-0.15..0.15)  --wiggle 0.2 (0 = off)
       --expression on|off (default on, settings in expression.json)  --gamaka  --expr-config PATH
       --split-test "moonlight little"  (print syllable splits, no song)
       --scale --seed --auto --beat  (same as sing_voice.py)
Output: sing_world{tag}.wav (24-bit stereo 44.1 kHz), score{tag}.json, delivery{tag}.txt
"""
import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, sys, time, wave
import numpy as np
import pyworld as pw
from scipy import signal
from scipy.ndimage import minimum_filter1d
import make_song as ms
import delivery as dv
import export as ex
from text_frontend import tamil
import expression as xp
from lyricsmith.audio_mixer import (SR, WARN, warn, peaking, env_follow, block_db, deess,  # noqa: F401
                                    compress, _comb, _allpass, COMBS, ALLP, plate_reverb, vocal_chain,
                                    k_weighting, lufs, true_peak_track, true_peak_db, limit, master,
                                    write_wav24, write_mp3)
from lyricsmith.audio_mixer import smooth  # noqa: F401  (moved, day 1: used by limit + renderer)
from lyricsmith.vocal_renderer import *                       # noqa: F401,F403  (moved, day 1)
from lyricsmith.vocal_renderer import _key, _edge, _sapi, _norm   # noqa: F401  private names too


# ---------- main ----------
if __name__ == "__main__":
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--lyrics", default="sing.txt")
    ap_.add_argument("--bpm", type=int, default=80)
    ap_.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--tag", default="")
    ap_.add_argument("--auto", default="on", choices=["on", "off"])
    ap_.add_argument("--voice", default=VOICE,
                     help="edge-tts voice (default en-US-GuyNeural); 'list' or 'list:en-US' shows voices")
    ap_.add_argument("--backing", action="store_true")
    ap_.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap_.add_argument("--formant", type=float, default=0.0, help="-0.15..0.15 envelope warp")
    ap_.add_argument("--octave", type=int, default=-1, help="shift score octaves (-1 = male range)")
    ap_.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    ap_.add_argument("--split-test", help="words to split and print, e.g. \"moonlight little\"")
    ap_.add_argument("--expression", default="on", choices=["on", "off"],
                     help="phase A expression rules: scoop, drift, jitter, late vibrato, glide, release, "
                          "breaths, phrase dynamics, humanized timing (off = old output)")
    ap_.add_argument("--gamaka", action="store_true",
                     help="gamaka v0: held nedil notes get one step up-and-back mid-note (needs --expression on)")
    ap_.add_argument("--expr-config", default=xp.CONFIG, help="expression settings (default expression.json)")
    dv.add_tamil_flags(ap_)
    a = ap_.parse_args()
    ms.utf8_console()
    if a.voice.lower().startswith("list"):
        list_voices(a.voice.split(":", 1)[1] if ":" in a.voice else ""); sys.exit()
    if a.split_test:
        split_test(a.split_test.split(), a.voice); sys.exit()
    if not -0.15 <= a.formant <= 0.15:
        a.formant = float(np.clip(a.formant, -0.15, 0.15)); warn(f"--formant clipped to {a.formant}")
    a.wiggle = float(np.clip(a.wiggle, 0.0, 1.0))
    T0 = time.time()
    lines = ms.read_lyrics(a.lyrics)
    score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle,
                                   heavy_coda_hold=a.heavy_coda_hold)
    ms.require_notes(score, a.lyrics)
    if a.dump_syllables:
        print(dv.dump_syllables(score)); sys.exit()
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
    check_range(score, a.octave)
    expr = None
    if a.expression == "on":
        cfg, notes = xp.load_config(a.expr_config)
        for n_ in notes:
            warn("expression: " + n_)
        expr = xp.Expr(cfg, a.seed, a.gamaka)
    elif a.gamaka:
        warn("--gamaka ignored: needs --expression on")
    print(f"singing {len(score)} lines with {a.voice} (WORLD, expression {a.expression}"
          f"{' + gamaka' if expr and a.gamaka else ''}), wait...")
    dry = render_world(score, a.voice, a.octave, a.formant, a.seed, expr)
    if expr is not None:
        print("expression:", expr.summary())
    st = vocal_chain(dry)
    back = None
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, st.shape[1], a.beat, sr=SR)
        print("chords per bar:", " ".join(names))
    out = master(st, back)
    wav = f"sing_world{a.tag}.wav"
    write_wav24(wav, out)
    mp3 = write_mp3(wav)
    mid = ex.write_midi(f"sing_world{a.tag}.mid", score, a.bpm, a.octave)
    lrc = ex.write_lrc(f"sing_world{a.tag}.lrc", score, os.path.basename(a.lyrics))
    print(f"render time {time.time() - T0:.1f} s | sample peak {20 * np.log10(np.abs(out).max()):.1f} dBFS"
          f" | true peak {true_peak_db(out):.1f} dBTP | {lufs(out):.1f} LUFS")
    if WARN:
        print("fallbacks/warnings:", *WARN, sep="\n  - ")
    print("wrote", *[os.path.abspath(p) for p in (wav, mp3, mid, lrc, f"score{a.tag}.json",
                                                  f"delivery{a.tag}.txt") if p], sep="\n  ")
