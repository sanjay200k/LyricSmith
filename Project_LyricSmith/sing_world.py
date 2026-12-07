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


# ---------- main (moved to lyricsmith/main.py, refactor day 1) ----------
from lyricsmith.main import main                                  # noqa: E402

if __name__ == "__main__":
    main()
