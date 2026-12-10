# LyricSmith

Turns lyrics into a sung vocal: rules + templates plan every syllable, a TTS voice says each line, the WORLD
vocoder sings it; optionally Seed-VC (`--renderer svc`) gives it a singer's voice colour. Full guide:
`docs\LyricSmith_Guide.pdf` (v3.7). Status: English works; Tamil works with WORLD; Tamil with SVC is not clear yet.

## Quick start (PowerShell, from this folder)

```powershell
.venv311\Scripts\python.exe tools\doctor.py                                   # 1 setup check (OK / FIX)
.venv311\Scripts\python.exe tools\check_golden.py                             # 2 must print SAME
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --tag _en1          # 3 English song
start out\en1\sing_world_en1.wav                                               # 4 play it
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --dump-syllables   # 5 Tamil syllables
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --voice ta-IN-PallaviNeural --tag _ta1  # 6
start out\ta1\sing_world_ta1.wav                                               # 7 play it
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name test2 --tag _en1svc  # 8 SVC (GPU)
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop                       # 9 stop the SVC server when done
.venv311\Scripts\python.exe docs\check_guide.py                               # 10 docs match the code
```

## Setup (Windows, PowerShell, no admin)

```powershell
py -3.11 -m venv .venv311
.venv311\Scripts\python.exe -m pip install -r requirements.txt
# optional, for MP3 export:
winget install Gyan.FFmpeg        # then open a NEW terminal
```

Python 3.11 is needed because `pyworld` has no Python 3.14 wheel for Windows.
edge-tts needs internet the first time a line is sung; results are cached in `cache/`.

## Run

```powershell
# best voice: WORLD re-sung TTS  -> out\w1\sing_world_w1.wav/.mid/.lrc, score_w1.json, delivery_w1.txt
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --bpm 80 --tag _w1b --backing

# play it
start out\w1\sing_world_w1.wav

# measure it (pitch error, voiced %, true peak, LUFS, frame counts)
.venv311\Scripts\python.exe eval_voice.py out\w1\sing_world_w1.wav out\w1\score_w1.json --frames bright,little
```

Useful `sing_world.py` flags:

| flag | meaning |
|---|---|
| `--voice en-US-GuyNeural` | edge-tts voice. `--voice list` or `--voice list:en-US` shows voices |
| `--octave -1` | sing an octave lower (male range). Warns if the range leaves 75-400 Hz |
| `--wiggle 0.2` | chance a note moves one scale step (`0` = off). Moved notes get `"wiggled": true` |
| `--formant 0.0` | -0.15..0.15, darker / brighter voice colour |
| `--backing --beat ballad\|pop\|none` | chords, bass, drums |
| `--scale minor\|major\|pentatonic --seed N --auto on\|off` | melody key, randomness, auto rules |
| `--split-test "moonlight little"` | print how words split into syllables, no song |

Older tools (also run in `.venv311`, or in the old `.venv` with only numpy):

```powershell
.venv311\Scripts\python.exe make_song.py --lyrics japan.txt --bpm 90 --tag _x     # sine "robot" preview
.venv311\Scripts\python.exe delivery.py  --lyrics sing.txt --bpm 80 --tag _s1     # rules report + preview
.venv311\Scripts\python.exe sing_voice.py --lyrics sing.txt --bpm 80 --tag _v1    # old word-by-word TTS
.venv311\Scripts\python.exe fit_template.py --lyrics sing.txt --tag _f1 [--sing --backing]
.venv311\Scripts\python.exe export.py out\w1\score_w1.json --bpm 80 --octave -1          # .mid + .lrc only
```

All outputs go to the **current folder**. Tip: `cd out` and call `..\sing_world.py`.

## Markup cheat sheet (put it in your lyrics file)

| write | effect |
|---|---|
| `love~` `love~~` | drag the word (each `~` = one more note length) |
| `looove` | same as a drag |
| `fa*4` | repeat the word 4 times, fast |
| `word^` / `word_` | louder (+4 dB) / softer (-4 dB). A `_` inside a word is kept |
| `\|` | short pause (0.4 beat) |
| `word...` | long pause (0.9 beat) |
| `[slow] [fast]` at line start | every syllable one speed level slower / faster |
| `[loud] [soft] [whisper]` at line start | whole line +5 / -5 / -8 dB (whisper is breathy) |
| blank line | new stanza: an extra 1 beat rest |
| `Male:` `Females :` `Male Part` | role label (needs `:` or `Part`) |
| `--auto off` | only your markup, no automatic rules |

## Tests

```powershell
.venv311\Scripts\python.exe tests\test_basic.py        # plain asserts, no pytest needed
```

## Files

`sing_world.py` WORLD singer · `delivery.py` markup + rules -> score · `make_song.py` parser,
syllables, sine preview, backing · `sing_voice.py` old TTS singer · `fit_template.py` templates ·
`export.py` .mid/.lrc · `eval_voice.py` measurements · `HOW_IT_WORKS.txt` · `VOICE_NOTES.txt` ·
`FIX_REPORT.txt`. Never commit audio, zips, keys or `cache/`.
