# LyricSmith — context for Claude sessions

## What it is
Python project that turns lyrics into a sung vocal, using rules + templates + TTS word
voices. No ML yet. Owner is a learner: explain in short simple sentences, do small steps.

Pipeline:
```
lyrics.txt ──(fit_template.py: template)──> marked_X.txt / plan_X.json
     │                                          │
     └──(delivery.py: markup + auto rules)──────┘
                         │
                    score_X.json  (one entry per syllable)
                         │
   make_song.voice_audio (sine "robot")  or  sing_voice.render_sung (TTS + phase vocoder)
                         │  + make_song.backing_audio (chords/bass/drums)
                    preview_X.wav / sing_X.wav
```

## Environment
- Windows, PowerShell, PyCharm. Main work venv: `.venv311` (Python 3.11.9, numpy scipy pyworld
  edge-tts soundfile, pinned in requirements.txt). Old `.venv` (3.14, numpy) still runs the
  non-WORLD scripts. pyworld has no 3.14 wheel.
- Run with: `.venv311\Scripts\python.exe <script>.py ...`. Tests: `tests\test_basic.py`.
- **Git root is the PARENT folder** (`...\MainFIle\LyricSmith`); this folder is `Project_LyricSmith/`.
- Windows console is cp1252: scripts call `make_song.utf8_console()`; ad-hoc `python -c`
  that prints Tamil still needs `PYTHONIOENCODING=utf-8`.
- sing_world.py = best renderer (WORLD). export.py = .mid/.lrc. eval_voice.py = measurements.
  Renders go to `out\` (git-ignored). FIX_REPORT.txt lists the 2026-12-05 fix round.
- PROJECT_SCAN.txt = full reference (pipeline, flags, numbers, file:line). Old scans in `docs\`.

## File map
| File | Purpose | Key functions |
|---|---|---|
| make_song.py | v2: lyrics -> 15 singer tricks -> score -> sine voice + backing | parse, syllables, build_line, annotate, voice_audio, pick_chords, backing_audio, write_wav |
| delivery.py | markup language + auto rules -> score + report | parse_line, auto_decide, show, build_score |
| sing_voice.py | TTS each word (sapi/edge/espeak), pitch-shift + time-stretch to score | synth_all, est_f0, stretch, shift_stretch, render_sung |
| fit_template.py | 10 hand templates; fit lyrics to a template; markup -> plan | TEMPLATES, parse_pat, split_stanzas, tokens, fit_line, fit_song, choose, markup_to_plan |
| sing.txt cat.txt hook.txt japan.txt lyrics.txt soft.txt angry.txt | sample lyrics (soft/angry have a UTF-8 BOM; lyrics.txt has Male/Males labels + Tanglish) | |

Imports: delivery -> make_song; sing_voice -> make_song, delivery; fit_template -> all three.
Outputs are written to the **current folder** as `score{tag}.json`, `preview{tag}.wav`,
`delivery{tag}.txt/.json`, `sing{tag}.wav`, `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt`.
Without `--tag` they overwrite `score.json` / `preview.wav`.

## Score JSON (list of lines -> `syllables`)
Line: `id, role, text, syllables`. Syllable: `t` (text, "~" = melisma tail), `note` (MIDI,
tonic D4=62), `start_s`, `dur_s`, `vol_db` (-30..-3), `style` (normal/hold/chant/shout),
optional `gate`, `glide_from`, `bend_start_st`, `bend_end_st`, `vib_cents`, `vib_delay`,
`shape` (swell/fade), `breath`, `detune_cents`, `tricks`. delivery.py also adds
`word, wid, sidx, nsy` (needed by sing_voice). `start_s` is absolute (not recomputed).

## Markup (delivery.py, sing_voice.py, marked_X.txt)
`love~~` drag · `fa*4` fast repeat · `word^` loud · `word_` soft · `|` pause ·
`[slow] [fast] [soft] [loud] [whisper]` at line start · `looove` = drag.
`--auto off` = only manual markup.

## Commands
```
py make_song.py --lyrics japan.txt --bpm 90 [--scale minor|major|pentatonic] [--seed N] [--tag _x]
                [--beat pop|ballad|none] [--no-backing] [--stems] [--plain] [--off vibrato,scoop]
py delivery.py  --lyrics sing.txt --bpm 80 --tag _s1 [--auto on|off] [--backing] [--beat ...]
py sing_voice.py --list-voices
py sing_voice.py --lyrics sing.txt --bpm 80 --tag _v1 [--engine sapi|edge|espeak] [--voice NAME]
                 [--shift N] [--depth 0.7] [--backing] [--auto off]
py fit_template.py --list
py fit_template.py --lyrics sing.txt [--template auto|ballad|...] [--sing] --tag _f1
py fit_template.py --markup-to-plan marked_f1.txt      (writes plan_from_markup.json)
```
Audit tip: run from a scratch folder with full script paths so committed outputs are not overwritten.

## Rules
- Small changes. Run the sample commands after every change and show output.
- Never break or rename existing CLI flags; only add new ones.
- Prefer numpy/scipy. Before any other library, check it installs on Python 3.14 Windows and say so.
- No admin rights. API keys only from environment variables (e.g. `ELEVENLABS_API_KEY`).
- Never commit audio files, zips, or keys. No scraping copyrighted lyrics/audio; check and
  report every dataset license.
- At end of each task: what changed, files touched, exact test commands, what was uncertain.
- After any code change, update PROJECT_SCAN.txt (sections affected + CHANGELOG). Keep it the
  single source of truth.

## Known issues
Audit 2026-12-04 issues 1-4 and 6-11 were fixed on 2026-12-05 (details: FIX_REPORT.txt).
Still open:
- sing_voice.py (old renderer) keeps speech intonation; superseded by sing_world.py.
- Tamil script words = one syllable each. No `--mood`. No plan -> markup converter.
- Old git commits still contain .wav/.zip files (needs a history rewrite to remove).
- sing_world "note life" (drift/shimmer) effect is not measurable yet; judged by ear.
- parse() now returns (role, text, stanza, k_in_stanza); use make_song.line_info() to read it.

## Roadmap
1. Audit + CLAUDE.md — done
2. Hygiene: requirements.txt, README, tests — done (2026-12-05)
3. Edit loop: `--score score.json`, recompute start_s, CSV export/import
4. Stanza pause (done) + `--mood`
5. learn_templates.py from GTSinger (check license) -> templates.json
6. Tamil syllables, Tanglish helper, ta-IN edge voices
7. Optional ElevenLabs Music adapter
