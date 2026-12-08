# LyricSmith - Complete Project Guide

Guide version 2.0, 2026-12-08. Source of this guide: the code, files and git history at commit `528b9d8` (branch `main`, 37 commits; the code is the same as in `89bf2ae`, the last commit only changed this guide), plus commands run on 2026-12-08 (all 5 test files in both venvs + the golden check). If something could not be checked, it says **unknown**. Items that come only from the owner's plan (PLAN v4, milestones M1-M9) and not from the repo are marked **plan only** or **planned**. What changed in this version: chapter 19.

## 1. What LyricSmith is

**Purpose in one line:** lyrics -> delivery plan -> sung audio.

**Core rule:** which syllables are fast, normal, slow or hold must be decided by the code (later by a learned model), from patterns collected from real songs. It is **not** decided by hand. The manual markup (`love~~`, `fa*4` ...) is for **debugging only**. Today the decision is still made by hand-written rules (`delivery.auto_decide` and the old templates in `templates.json`). The learned version is PLAN v4 (chapter 16).

LyricSmith turns written lyrics into a sung voice. It is a Python project. It uses rules, templates and a text-to-speech (TTS) voice. It does not use a trained AI singing model yet.

**What goes in:** a plain text file with lyrics. English, Tamil script, or a mix. You can add small marks to the text, like `love~~` (hold this word) or `fa*4` (repeat fast). With the template engine, the lyrics file has blocks like `[pallavi]` and `[charanam]`.

**What comes out:** a sung vocal as a WAV file (24-bit stereo, 44.1 kHz), an MP3 (if ffmpeg is installed), a MIDI file with the melody and lyrics, an LRC lyric file, a `score.json` with every note, and a text report that explains every decision.

**How, in one breath:** the program reads the lyrics, cuts words into syllables, decides where to pause, slow down, hold or get louder, and writes a melody. Then a Microsoft neural voice (edge-tts) speaks each line. The WORLD vocoder takes that speech apart, throws away the speaking pitch, stretches only the vowels, and puts the new melody in. A vocal chain (EQ, de-esser, compressor, reverb) and a master stage (loudness -14 LUFS, peak limit -1 dBTP) finish the sound.

**New in the code on 2026-12-07 (no code changes since):**

- **Expression phase A** (`expression.py` + `expression.json`): small human details on the sung pitch, timing and volume - scoop into notes, slow drift, tiny jitter, late vibrato, glide inside a word, release at phrase ends, breaths, phrase dynamics, humanized note starts, and an optional gamaka on long Tamil vowels. On by default (`--expression on`).
- **Onset fix** (in `lyricsmith/vocal_renderer.py`): the first consonant of a syllable is copied unchanged and placed just **before** the beat, so the vowel lands on the beat. Pitch glides over voiced consonants, and cuts get 10 ms crossfades. On by default (`--onset-fix on`).
- **Template engine v0** (`lyricsmith/template_engine/`): `analyze` reads a reference song WAV and keeps only its abstract skeleton (tempo, bars, sections, syllable slots, contour shapes, energy). It never stores notes or lyrics. `fit` puts your own lyrics into that skeleton and writes a **new** melody (`--template`).
- **Refactor day 1**: the code moved into the package `lyricsmith/`. Old scripts still work; they re-export the moved names. A golden check (`tools/check_golden.py`) proves the output did not change.

**Why it exists:** to sing Tamil and English songs from text, with clear words, on a normal Windows PC, without a singing dataset or GPU. Tamil support is version 0 (2026-12-06): Tamil words are split into aksharas (Tamil syllables) and only long or heavy syllables may hold a long note.

**Who it is for:** the owner, who is learning. Every step is a rule you can read in the code.

### 1.1 Current state (2026-12-08)

There are two ways to sing. Both are in the code and both work.

| Part | What it does today | Where in the code |
|---|---|---|
| Best voice | `sing_world.py` (= `python -m lyricsmith.main`): WORLD resynthesis of a whole edge-tts line, vowels stretched, new melody, expression, onset fix. **Only in .venv311.** | `lyricsmith/vocal_renderer.py` `render_world` |
| Delivery path (older voice) | `fit_template.py` -> `delivery.py` -> `sing_voice.py`: one voice per song, cut into word clips (section 2.1) | `sing_voice.render_sung` |
| One voice per song | edge-tts says each **whole line once**. The line is cut into words by the edge WordBoundary times. Every word clip is set to the same loudness (-20 dBFS RMS). Clips are joined with 15 ms crossfades. One pitch centre for the song. | `edge_line`, `word_spans`, `rms_norm`, `render_sung` |
| Voice choice | `--voice` > `EDGE_VOICE` in `.env` > `en-US-JennyNeural` (sing_voice). sing_world default: `en-US-GuyNeural`. | `sing_voice.pick_voice`; `lyricsmith/main.py` |
| 4 speed levels | Every syllable gets one length: fast 0.25, normal 0.5, slow 0.75, hold 1.25 beat (`LEVELS` 0.5 / 1 / 1.5 / 2.5 x `BEAT_UNIT` 0.5) | `lyricsmith/melody_generator.py` `LEVELS`, `BEAT_UNIT`, `speed_level` |
| Stretch cap | A clip is never stretched more than **3x** (`MAX_STRETCH`). A longer note loops the steady middle of the vowel. | `sing_voice.hold_vowel`, `shift_stretch` |
| Pitch cap | Total pitch shift per clip is at most **+-4 semitones** (`MAX_SHIFT`). The melody itself is squeezed to +-4 st. | `sing_voice.render_sung`; `melody_generator.squeeze_notes` |
| Shifter | `--shifter auto`: WORLD (keeps formants) if pyworld is installed = **.venv311**; phase vocoder fallback in **.venv** (3.14) | `world_shift_stretch`, `shift_stretch`, `pick_shifter` |
| Templates | **One template per song.** `--template auto` scores all 10 templates and picks the best, and prints the top 3 with a reason line. | `fit_template.song_features`, `score_template`, `choose`, `reason` |
| Template data | `templates.json` (10 templates + 8 mood word lists, editable). Broken file -> built-in list + WARN. | `fit_template.load_templates` |
| Folders | `out/` = renders (git-ignored). `reference_song/`, `patterns/`, `voices/` exist, are **empty**, and are not used by the code yet: reserved for PLAN v4 (git-ignored except `patterns/`). | `.gitignore` |
| Keys | `.env` (git-ignored) holds keys and settings; `config.load_env()` reads `GOOGLE_TTS_API_KEY`, `ELEVENLABS_API_KEY`, `EDGE_VOICE`, `PIPER_MODEL` (only sing_voice calls it). | `config.py` |
| Who decides speeds | Rules: `delivery.auto_decide` + template patterns (`fit_template.fit_line`). **Not learned yet.** | PLAN v4 phase 3 |

## 2. How it works - big picture

![Full pipeline](img/pipeline.png)

| Stage | What happens | File and function |
|---|---|---|
| 1. Read lyrics | Open the text file (BOM-safe), stop cleanly if empty | `lyricsmith/lyrics_parser.py` `read_lyrics` |
| 2. Parse | Lines, stanzas (blank line), role labels (`Male:`), Tamil text normalized | `lyrics_parser.parse`; `song_structure.line_info`; `tamil_prosody.normalize` |
| 3. Markup | Read `~ *N ^ _ \| ... [slow] [fast] [soft] [loud] [whisper]` | `lyrics_parser.parse_line` |
| 4. Open / closed line | Does the line sound finished? | `song_structure.is_closed` |
| 5. Auto rules | Drag line ends, slow key words, repeat runs, loud on `!`, rise on `?` | `delivery.py` `auto_decide` |
| 6. Syllables | English: spelling rules. Tamil: aksharas + tags | `lyrics_parser.syllables`; `tamil_prosody.split_aksharas`, `tag` |
| 7. Tamil hold rules | Which syllable may hold a long note | `tamil_prosody.holdable`, `hold_index` (called in `delivery.build_score`) |
| 8a. Melody - rules (default) | Arch per phrase, landing note, wiggle, 4 speed levels, squeeze to +-4 semitones | `delivery.build_score`, `melody_generator.speed_level`, `squeeze_notes` |
| 8b. Melody - template (`--template`) | Lyric blocks -> template sections, syllables -> slots (DP), new seeded melody from contour shapes | `template_engine/fit.py` `fit`, `align`, `line_degrees` |
| 9. score.json | One entry per syllable (schema 2) | `lyricsmith/main.py` `main` writes `score{tag}.json` |
| 10. TTS | edge-tts says each whole line + word times (cached) | `vocal_renderer.tts_line`, `_edge` |
| 11. WORLD analysis | f0 + spectral envelope + aperiodicity | `vocal_renderer.analyse` |
| 12. Word and syllable split | Word borders, vowel peaks, vowel cores | `align_words`, `snap_spans`, `split_syllables`, `vowel_core` |
| 13. Onset protect (`--onset-fix on`) | Onset consonant copied 1:1 and led before the beat; vowel on the beat | `onset_consonant`, `map_syllable_fix`, `consonant_leads`, `plan_line_fix` |
| 14. Vowel stretch | Only vowel cores stretch to the note length | `map_syllable` |
| 15. New pitch + expression | Notes, glides; with `--expression on`: scoop, drift, jitter, late vibrato, release, gamaka | `pitch_curve`, `pitch_curve_expr`, `cons_glide`; `expression.pitch_parts` |
| 16. WORLD synthesis | One synthesis per line, 10 ms crossfades at cuts | `synth_line`, `smooth_cuts`, `render_line`, `render_world` |
| 17. Breaths | Before lines after a gap; with expression also before phrases inside a line | `add_breaths`, `add_phrase_breaths`; `expression.breath_marks` |
| 18. Vocal chain | HP, EQ, de-ess, compressor, plate reverb | `audio_mixer.vocal_chain` |
| 19. Backing (optional) | Pad chords, bass, drums | `audio_mixer.backing_audio`, `pick_chords` |
| 20. Master | Balance, -14 LUFS, true-peak limit -1 dBTP | `audio_mixer.master`, `limit`, `lufs` |
| 21. Write files | WAV, MP3, MIDI, LRC | `audio_mixer.write_wav24`, `write_mp3`; `export.py` `write_midi`, `write_lrc` |

There are also two older renderers. `make_song.py` makes a sine "robot" preview. `sing_voice.py` cuts TTS speech into words and bends them with a phase vocoder (or WORLD). `sing_world.py` / `python -m lyricsmith.main` is the best renderer.

### 2.1 Delivery path: lyrics -> fit_template -> plan/marked -> delivery -> sing_voice -> wav

![Delivery path](img/delivery.png)

| Step | What happens | File and function | Output |
|---|---|---|---|
| 1. Read | Lyrics, stanzas (blank line) | `fit_template.py` main, `split_stanzas` | - |
| 2. Measure the song | Syllables per line, repeats, sound words, mood words, energy, `!` `?`, line ends | `fit_template.song_features` | printed |
| 3. Pick ONE template | Score every template (syl, pattern, mood, repeat, energy); best wins; top 3 + reason printed. `--template ID` forces one. | `score_template`, `choose`, `reason` | `template:`, `reason:` lines |
| 4. Fit each line | Match the line to a pattern (`x` slots, `X` favourite holds, `\|` pause). Spare slots become drags or a repeat; a pause may be added. | `fit_song`, `fit_line` | `marked{tag}.txt`, `plan{tag}.json`, `fit{tag}.txt` |
| 5. Delivery | Markup -> speeds, volume, pauses. For a marked file use `--auto off` so the auto rules do not add more. | `delivery.parse_line`, `auto_decide`, `build_score` | `score{tag}.json`, `delivery{tag}.txt/.json` |
| 6. Sing | One edge voice per song, whole line, cut by word times, equal loudness, stretch + pitch to the score, crossfades | `sing_voice.render_sung` (`edge_line`, `word_spans`, `rms_norm`, `world_shift_stretch` or `shift_stretch`) | `sing{tag}.wav` |
| 6b. Backing | Optional chords, bass, drums | `audio_mixer.backing_audio` (`--backing`) | mixed in |

Two ways to run it: `fit_template.py --sing` does steps 1-6 in one go (it calls `delivery.build_score` with auto rules off, then `sing_voice.render_sung`). Or run `fit_template.py`, edit `marked{tag}.txt` if you want, then `sing_voice.py --lyrics marked{tag}.txt --auto off` (the script prints this command).

Note: `plan{tag}.json` is written but **no renderer reads it** (open item O6). The marked text is what gets sung. The same marked file can also be sung by the best voice: `sing_world.py --lyrics marked{tag}.txt --auto off`.

## 3. Folder and file map

### 3.1 Tree (no venvs, no `out/`, no `cache/` contents)

```
Project_LyricSmith/              (git root is the PARENT folder)
  lyricsmith/                    THE PIPELINE PACKAGE (refactor day 1, 2026-12-07)
    __init__.py
    lyrics_parser.py     read lyrics, labels, markup, words, syllables
    tamil_prosody.py     Tamil front-end v0 (aksharas, tags, hold rules)
    song_structure.py    stanzas, open/closed line ends, rests
    melody_generator.py  scales, notes, speed levels, squeeze to +-4 st
    vocal_renderer.py    WORLD renderer + onset fix
    audio_mixer.py       vocal chain, LUFS, limiter, master, writers, backing
    main.py              sing_world command line (main)
    template_engine/     TEMPLATE ENGINE v0
      __init__.py
      analyze.py         reference WAV -> template.json (+ report)
      fit.py             template.json + lyrics -> score.json
      schema.py          validator (forbids note / lyrics keys)
  make_song.py         OLD preview: annotate (15 tricks), sine "robot" voice, CLI; re-exports moved names
  delivery.py          auto rules + build_score + CLI; re-exports moved names
  sing_world.py        THIN WRAPPER: re-exports + lyricsmith.main.main()
  sing_voice.py        OLDER renderer (delivery path): one edge voice, word clips, vocoder / WORLD
  fit_template.py      delivery templates, auto pick + reason, marked text + plan JSON
  expression.py        expression phase A rules
  expression.json      expression settings (clamped to expression.LIMITS)
  export.py            score -> .mid + .lrc
  eval_voice.py        measure a wav against its score
  config.py            tiny .env loader
  text_frontend/
    __init__.py        package marker
    tamil.py           SHIM (old path): re-exports lyricsmith/tamil_prosody.py
  tools/
    check_golden.py    golden check: SAME / DIFFERENT
    debug_onsets.py    onset diagnosis table + PNGs (out/debug_onsets/)
  golden/              score.json + hashes.json + README.md (reference run, no audio)
  templates/           fa_fa_fa.template.json (tracked) + fa_fa_fa.report.txt (git-ignored)
  songs/               my_song.txt, tamil_song.txt, ta_amma.txt (own lyrics)
  refs/                PRIVATE reference songs (fa_fa_fa.wav). Git-ignored. Never commit.
  my_sections.json     section map by ear for fa_fa_fa (same as the docs example)
  tests/
    test_basic.py      30 tests
    test_tamil.py      16 tests
    test_expression.py 18 tests
    test_template.py   21 tests
    test_onset.py      11 tests
    expr_fixture.py    synthetic line + golden maker for test_expression
    data/              tamil_lines.txt, tamil_listen5.txt, tamil_one.txt,
                       tamil_template.txt, expr_off_golden.json
  templates.json       10 old delivery templates + 8 mood word lists (fit_template.py)
  sing.txt cat.txt hook.txt japan.txt lyrics.txt soft.txt angry.txt mine.txt   sample lyrics
  requirements.txt     pinned packages for .venv311
  requirements-template.txt   analyze-only extras (torch CPU, demucs, librosa, torchcrepe)
  README.md  CLAUDE.md  PROJECT_SCAN.txt  TODO_TAMIL.md
  HOW_IT_WORKS.txt  VOICE_NOTES.txt  FIX_REPORT.txt
  .gitignore  .env.example  .claude/settings.json
  Documentation/       OLD PDFs (2026-12-05, no source): LyricSmith_Easy_Guide.pdf,
                       LyricSmith_Project_Scan.pdf. Out of date; replaced by THIS guide
  docs/                THIS guide (.md + .pdf + _prev.pdf = previous build), build_guide.py, img/,
                       template_schema.md, sections_override.example.json,
                       requirements-docs.txt, PROJECT_SCAN_2026-12-04_old.txt
  cache/               edge-tts mp3 + word times + WORLD npz, and stems/<sha16>/ from Demucs
                       (255 files, 394 MB on 2026-12-07, git-ignored)
  out/                 renders (227 files, 390 MB, git-ignored)
  patterns/ reference_song/ voices/   EMPTY, not used by the code yet (reserved for PLAN v4)
  files/ files3/       OLD unpacked zips (git-ignored), not used
```

### 3.2 Every file: purpose, who calls it, what it calls

| File | Purpose | Called by | Calls / imports |
|---|---|---|---|
| `lyricsmith/lyrics_parser.py` (178 lines) | Read lyrics, labels, markup, syllables | make_song, delivery, song_structure, vocal_renderer, template_engine.fit, tests (through re-exports) | tamil_prosody |
| `lyricsmith/tamil_prosody.py` (158) | Tamil front-end v0 | lyrics_parser, delivery, vocal_renderer, template_engine.fit, tests | stdlib (re, unicodedata) |
| `lyricsmith/song_structure.py` (56) | Stanzas, open/closed line, rests | delivery, make_song, fit_template | lyrics_parser (LABEL) |
| `lyricsmith/melody_generator.py` (87) | Scales, notes, speed levels, squeeze | delivery, template_engine.fit, audio_mixer, vocal_renderer, make_song | numpy |
| `lyricsmith/vocal_renderer.py` (867) | WORLD renderer + onset fix | main, sing_world (re-export), sing_voice, eval_voice, tools/debug_onsets, tests | pyworld, scipy, edge-tts, soundfile, expression, audio_mixer, lyrics_parser, melody_generator, tamil_prosody |
| `lyricsmith/audio_mixer.py` (362) | Vocal chain, loudness, limiter, master, writers, backing | main, make_song, delivery, sing_voice, fit_template, eval_voice, tests | numpy, scipy, ffmpeg (MP3 only) |
| `lyricsmith/main.py` (130) | sing_world command line | sing_world.py, `python -m lyricsmith.main` | make_song, delivery, export, expression, audio_mixer, vocal_renderer, template_engine.fit (lazy) |
| `lyricsmith/template_engine/analyze.py` (905) | Reference WAV -> template.json | user (`python -m ...analyze`) | numpy, scipy, soundfile; inside functions: librosa, torch, demucs, torchcrepe |
| `lyricsmith/template_engine/fit.py` (404) | Template + lyrics -> score.json | main (`--template`), user (`python -m ...fit`), tests | delivery.build_score, lyrics_parser, tamil_prosody, melody_generator, schema |
| `lyricsmith/template_engine/schema.py` (128) | Template validator | analyze, fit, tests | stdlib |
| `expression.py` (303) | Expression phase A rules | vocal_renderer, main, tests, tools/debug_onsets | numpy, expression.json |
| `make_song.py` (315) | **Old preview** (sine voice). annotate + sine voice + CLI; **re-exports** parse, syllables, backing_audio, SR ... | delivery, main, fit_template, sing_voice, tests | lyricsmith.* |
| `delivery.py` (307) | auto_decide + build_score (main score builder) + CLI; **re-exports** parse_line, LEVELS, squeeze_notes ... | main, template_engine.fit, sing_voice, fit_template, tests | make_song, lyricsmith.* |
| `sing_world.py` (41) | **Thin wrapper**: imports + re-exports vocal_renderer / audio_mixer names, then `lyricsmith.main.main()` | user (CLI), tools/check_golden, tests | lyricsmith.main |
| `text_frontend/tamil.py` (4) | **Shim**: `from lyricsmith.tamil_prosody import *` (+ `_units`) | old imports | lyricsmith.tamil_prosody |
| `sing_voice.py` (543) | **Older renderer** (delivery path, section 2.1): one voice, edge line cut into words, phase vocoder or WORLD per clip | user (CLI), fit_template `--sing`, tests | make_song, delivery, config, sing_world (optional) |
| `fit_template.py` (490) | 10 old delivery templates, auto pick, marked lyrics + plan JSON | user (CLI), tests | make_song, delivery, sing_voice, templates.json |
| `export.py` (121) | Score -> MIDI (lyrics + notes) and LRC | main, user (CLI), tests | stdlib only |
| `eval_voice.py` (85) | Pitch error, voiced %, peak, true peak, LUFS of a WAV vs its score | user (CLI) | sing_world, pyworld, scipy |
| `config.py` (43) | Loads `.env` into environment variables | sing_voice `pick_voice` | stdlib |
| `tools/check_golden.py` (80) | Golden refactor guard | user | sing_world.py (subprocess) |
| `tools/debug_onsets.py` (174) | Onset diagnosis | user | make_song, delivery, vocal_renderer, expression, matplotlib |
| `expression.json` | Expression settings (data) | expression.load_config | - |
| `templates/*.template.json` | Abstract song skeletons (data, schema v1) | template_engine.fit, main `--template` | - |
| `golden/` | Reference score + hashes | tools/check_golden | - |
| `templates.json` | Old delivery templates + moods (data) | fit_template `load_templates` | - |
| `requirements.txt`, `requirements-template.txt` | Pinned packages + licence notes | pip | - |
| `PROJECT_SCAN.txt` | Full reference ("single source of truth") | people | - |
| `TODO_TAMIL.md` | 14 Tamil cases not guessed in v0 | people | - |
| `.env.example`, `.env` | Key names / secrets. Not opened for this guide (deny rule). The key names config.py reads: `GOOGLE_TTS_API_KEY`, `ELEVENLABS_API_KEY`, `EDGE_VOICE`, `PIPER_MODEL`. | config.py | - |
| `Documentation/*.pdf` | **Old** guides from 2026-12-05 (no source file). Out of date: use this guide. | people | - |
| `docs/PROJECT_SCAN_2026-12-04_old.txt` | **Old** scan, kept for history | people | - |

## 4. File-by-file deep dive

Every function found by a Python `ast` scan of each file on 2026-12-07: **236 definitions** in 20 code files (plus 6 test files with 96 tests). There are **no classes** except `expression.Expr`. "Called from" lists real call sites as `file:line function` (AST scan; calls through the re-export wrappers count). "main" = the `if __name__ == "__main__"` block. "used as a value" = the function is passed or picked as a value (e.g. `plan = plan_line_fix if onset_fix else plan_line`). Line numbers are from the current files (the MODULE MAP in PROJECT_SCAN section 2 has the same numbers).

Thin wrappers (no functions of their own):

- `sing_world.py` (41 lines): docstring, `from lyricsmith.vocal_renderer import *`, audio_mixer names, `from lyricsmith.main import main`, then `main()`. Old commands and `import sing_world as sw; sw.render_world(...)` still work.
- `text_frontend/tamil.py` (4 lines): `from lyricsmith.tamil_prosody import *` and `_units`.
- `make_song.py` and `delivery.py` are **partly** wrappers: they keep their own functions (below) and re-export every moved name.

Not split yet (each does several jobs; to be split later with a golden check): `delivery.build_score`, `delivery.auto_decide`, `make_song.annotate`, `make_song.voice_audio`.

No caller found (checked by AST scan and grep):

- `lyricsmith/tamil_prosody.py:155 dump_word` - debug helper (delivery `dump_syllables` is used instead).
- `fit_template.py:121 to_json` - PROJECT_SCAN says it is a manual helper to regenerate templates.json.

### 4.1 `lyricsmith/lyrics_parser.py` (9 functions, 178 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_lyrics` :21 | `path` | list of parsed lines | Opens the lyrics file (BOM-safe) and parses it. Stops with a clear message if the file is missing or empty. | `delivery.py:280 main`, `fit_template.py:441 main`, `make_song.py:296 main`, `sing_voice.py:525 main` (+4 more) |
| `require_notes` :32 | `score, path=''` | nothing (may exit) | Stops the program if the score has no syllables at all. | `delivery.py:283 main`, `make_song.py:297 main`, `sing_voice.py:527 main`, `lyricsmith/main.py:87 main` |
| `end_punct` :37 | `text` | punctuation string | Finds the punctuation at the end of a line, ignoring markup. | `make_song.py:62 annotate` |
| `parse` :45 | `text` | list of (role, text, stanza, k) | Splits lyrics into lines, finds role labels (Male:, Females Part), counts stanzas, normalizes Tamil lines. | `lyricsmith/lyrics_parser.py:26 read_lyrics`, `lyricsmith/template_engine/fit.py:77 block_score`, `tests/expr_fixture.py:51 tamil_one_score`, `tests/test_basic.py:29 _score` (+6 more) |
| `_onset_ok` :74 | `c` | True / False | Can this consonant group start an English syllable? | `lyricsmith/lyrics_parser.py:95 syllables` |
| `syllables` :78 | `word` | list of syllables | Splits a word into syllables. Tamil words go to tamil.split_aksharas; English uses vowel groups + onset rules. | `delivery.py:73 auto_decide`, `delivery.py:142 build_score`, `fit_template.py:185 tokens`, `make_song.py:67 annotate` (+4 more) |
| `build_line` :103 | `line` | (phrases, end marks) | Splits a line into phrases at , ; : . ! ? | `make_song.py:55 annotate` |
| `parse_line` :126 | `line` | (tags, words) | Reads markup: [tags], ~ drag, *N repeat, ^ loud, _ soft, \| pause, ... long pause, looove drag. | `delivery.py:103 build_score`, `fit_template.py:391 markup_to_plan`, `tests/test_basic.py:135 test_markup_underscore_and_soft` |
| `show` :170 | `words, tags` | text | Writes the words back as markup (for the report OUTPUT line). | `delivery.py:238 build_score` |

### 4.2 `lyricsmith/tamil_prosody.py` (10 functions, 158 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `has_tamil` :37 | `s` | True / False | Does the text contain Tamil letters (U+0B80-0BFF)? | `delivery.py:143 build_score`, `lyricsmith/lyrics_parser.py:50 parse`, `lyricsmith/lyrics_parser.py:81 syllables` |
| `normalize` :41 | `text` | text | NFC, removes ZWJ/ZWNJ, one space. Markup untouched. | `lyricsmith/lyrics_parser.py:51 parse`, `lyricsmith/tamil_prosody.py:43 normalize`, `tests/test_tamil.py:79 test_normalize_keeps_markup`, `tests/test_tamil.py:81 test_normalize_keeps_markup` |
| `_units` :49 | `word` | list of units | Splits a word into letter units: V (vowel-bearing), C (mei or ஃ), X (other). | `lyricsmith/tamil_prosody.py:75 split_aksharas`, `lyricsmith/tamil_prosody.py:89 romanize`, `lyricsmith/tamil_prosody.py:104 tag` |
| `split_aksharas` :71 | `word` | list of syllables | Each vowel unit starts a syllable; a mei joins the syllable before (coda). | `lyricsmith/lyrics_parser.py:82 syllables`, `lyricsmith/tamil_prosody.py:124 syllables_tagged`, `tests/test_tamil.py:191 test_world_borders_match_aksharas` |
| `romanize` :87 | `s` | text | Letter-by-letter ISO-15919-style romanizer. | `lyricsmith/tamil_prosody.py:120 tag`, `lyricsmith/vocal_renderer.py:849 split_test` |
| `tag` :99 | `syl` | dict | Tags a syllable: vowel, kuril/nedil, coda, coda_type, weight, romanized. | `delivery.py:143 build_score`, `lyricsmith/tamil_prosody.py:124 syllables_tagged`, `tests/test_tamil.py:71 test_vowel_and_coda_fields`, `tests/test_tamil.py:73 test_vowel_and_coda_fields` (+1 more) |
| `syllables_tagged` :123 | `word` | list of dicts | split_aksharas + tag. | `lyricsmith/tamil_prosody.py:158 dump_word`, `tests/test_tamil.py:65 test_gold_splits_and_tags`, `tests/test_tamil.py:85 test_hold_index_rules` |
| `holdable` :127 | `t, heavy_coda_hold=None` | True / False | May this syllable hold? nedil yes; kuril + sonorant coda only if heavy_coda_hold. | `delivery.py:185 build_score`, `lyricsmith/tamil_prosody.py:143 hold_index`, `lyricsmith/tamil_prosody.py:148 hold_index`, `lyricsmith/template_engine/fit.py:94 wants_long` |
| `hold_index` :136 | `tags, heavy_coda_hold=None` | index or None | Which syllable of a word takes the drag (same word only). | `delivery.py:146 build_score`, `tests/test_tamil.py:86 test_hold_index_rules`, `tests/test_tamil.py:87 test_hold_index_rules`, `tests/test_tamil.py:88 test_hold_index_rules` (+3 more) |
| `dump_word` :155 | `word` | list of rows | Debug rows for one word. | **no caller found** (AST scan + grep) |

### 4.3 `lyricsmith/song_structure.py` (4 functions, 56 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `is_closed` :13 | `punct, k, final=False` | True / False | Shared rule: does the line sound finished? Final line, . ! ? = closed; ... , ; = open; no punctuation alternates. | `delivery.py:108 build_score`, `fit_template.py:289 fit_song`, `fit_template.py:393 markup_to_plan`, `make_song.py:62 annotate` (+3 more) |
| `line_gap` :25 | `closed, stanza_end, beat` | seconds | Rest after a line: 0.9 beat if closed, 0.5 if open, +1 beat at a stanza end. | `delivery.py:236 build_score`, `make_song.py:77 annotate`, `make_song.py:227 annotate` |
| `line_info` :30 | `lines, i` | (role, text, stanza, k, last_in_stanza) | Reads one parsed line, also works with old 2-item lines. | `delivery.py:102 build_score`, `make_song.py:54 annotate` |
| `split_stanzas` :40 | `text` | list of stanzas | Splits lyrics at blank lines, drops role labels. | `fit_template.py:278 fit_song`, `fit_template.py:306 song_features`, `fit_template.py:370 choose`, `fit_template.py:385 markup_to_plan` |

### 4.4 `lyricsmith/melody_generator.py` (5 functions, 87 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `midi_hz` :18 | `m` | Hz | MIDI note number to frequency (A4 = 69 = 440 Hz). | `make_song.py:260 voice_audio`, `lyricsmith/audio_mixer.py:325 backing_audio`, `lyricsmith/audio_mixer.py:326 backing_audio`, `lyricsmith/vocal_renderer.py:740 synth_line` (+1 more) |
| `speed_level` :30 | `w, is_func, final_syl, tags` | 1..4 | Picks the speed level of a syllable: repeat/small word 1, normal 2, slow word 3, drag x2+ 4. [slow]/[fast] move one level. | `delivery.py:184 build_score` |
| `squeeze_notes` :45 | `score, scale` | centre note or None | Squeezes the melody into centre +-4 semitones and snaps to the scale (keeps the shape). | `delivery.py:242 build_score`, `lyricsmith/template_engine/fit.py:353 fit` |
| `note_name` :72 | `m` | text like 'D4' | MIDI number to note name. | `lyricsmith/melody_generator.py:86 level_summary` |
| `level_summary` :77 | `score` | text | Counts syllables per speed level and the pitch range, for printing. | `delivery.py:299 main`, `fit_template.py:482 main`, `sing_voice.py:535 main` |

### 4.5 `lyricsmith/vocal_renderer.py` (56 functions, 867 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_key` :37 | `text, voice` | 16-char hash | Cache key = sha1('voice|text')[:16]. | `lyricsmith/vocal_renderer.py:76 tts_line`, `lyricsmith/vocal_renderer.py:614 plan_line`, `lyricsmith/vocal_renderer.py:659 plan_line_fix`, `lyricsmith/vocal_renderer.py:844 split_test` (+3 more) |
| `_edge` :41 | `text, voice, mp3` | word marks | Async edge-tts call: saves the mp3 and collects WordBoundary times. | `lyricsmith/vocal_renderer.py:81 tts_line` |
| `_sapi` :55 | `text, wav` | nothing (writes wav) | Fallback: Windows SAPI voice via PowerShell (values in env vars). No word times. | `lyricsmith/vocal_renderer.py:87 tts_line` |
| `to_sr` :65 | `x, sr0` | audio | Resamples audio to 44.1 kHz. | `lyricsmith/vocal_renderer.py:89 tts_line`, `lyricsmith/vocal_renderer.py:96 tts_line` |
| `tts_line` :72 | `text, voice` | (audio, marks or None) | Says one whole line with edge-tts (cached in cache/); falls back to SAPI. | `lyricsmith/vocal_renderer.py:613 plan_line`, `lyricsmith/vocal_renderer.py:658 plan_line_fix`, `lyricsmith/vocal_renderer.py:843 split_test` |
| `list_voices` :99 | `prefix=''` | nothing (prints) | Print edge-tts voices whose name starts with prefix (needs internet). | `lyricsmith/main.py:62 main` |
| `_norm` :109 | `w` | text | Lower-case word without punctuation, for matching. | `lyricsmith/vocal_renderer.py:116 align_words`, `lyricsmith/vocal_renderer.py:123 align_words` |
| `align_words` :113 | `marks, words, total_s` | list of (start_s, end_s) | Matches edge word times to score words; if counts differ, spreads words by letter count (warning). | `lyricsmith/vocal_renderer.py:616 plan_line`, `lyricsmith/vocal_renderer.py:661 plan_line_fix`, `lyricsmith/vocal_renderer.py:846 split_test` |
| `snap_spans` :133 | `spans, en, win_s=0.03` | list of spans | Moves touching word borders to the quietest frame within +-30 ms. | `lyricsmith/vocal_renderer.py:616 plan_line`, `lyricsmith/vocal_renderer.py:661 plan_line_fix`, `lyricsmith/vocal_renderer.py:846 split_test` |
| `analyse` :154 | `x, key` | (f0, sp, ap) | WORLD analysis (harvest, stonemask, cheaptrick, d4c), cached as _world.npz. | `lyricsmith/vocal_renderer.py:614 plan_line`, `lyricsmith/vocal_renderer.py:659 plan_line_fix`, `lyricsmith/vocal_renderer.py:844 split_test` |
| `kbin` :168 | `nb, hz` | bin index | Frequency in Hz to spectrum bin index. | `lyricsmith/vocal_renderer.py:174 band_db`, `lyricsmith/vocal_renderer.py:184 vowel_like`, `lyricsmith/vocal_renderer.py:198 spectral_flux`, `lyricsmith/vocal_renderer.py:206 flatness` (+1 more) |
| `band_db` :173 | `sp, lo, hi` | dB per frame | Energy of a frequency band in dB. | `lyricsmith/vocal_renderer.py:179 frame_energy`, `lyricsmith/vocal_renderer.py:191 vowel_strength` |
| `frame_energy` :177 | `sp` | dB per frame | Energy under 3 kHz, smoothed (vowels high, s/f low). | `lyricsmith/vocal_renderer.py:212 features` |
| `vowel_like` :182 | `f0, ap, thr=0.5` | bool per frame | Voiced and periodic below 3 kHz = vowel-like frame. | `lyricsmith/vocal_renderer.py:211 features`, `lyricsmith/vocal_renderer.py:731 synth_line` |
| `vowel_strength` :188 | `sp, voiced` | dB per frame | 300-3500 Hz energy minus a penalty when the low band dominates (m n l lower). | `lyricsmith/vocal_renderer.py:212 features` |
| `spectral_flux` :196 | `sp` | dB per frame | How fast the spectrum changes (big at sound borders). | `lyricsmith/vocal_renderer.py:212 features` |
| `flatness` :204 | `sp` | 0..1 per frame | Spectral flatness 300-4000 Hz (0 tonal, 1 noisy). | `lyricsmith/vocal_renderer.py:213 features` |
| `features` :210 | `f0, sp, ap` | dict en, vs, fx, fl | All frame features for one line. | `sing_voice.py:175 world_shift_stretch`, `lyricsmith/vocal_renderer.py:615 plan_line`, `lyricsmith/vocal_renderer.py:660 plan_line_fix`, `lyricsmith/vocal_renderer.py:845 split_test` (+1 more) |
| `find_nuclei` :217 | `vs, a, b, n` | frame list | Finds up to n vowel peaks at least 40 ms apart with a 2 dB dip between. | `lyricsmith/vocal_renderer.py:291 syllable_cuts` |
| `has_coda` :232 | `txt` | True / False | Does the spelled syllable end in a consonant? | `lyricsmith/vocal_renderer.py:253 cut_in_valley` |
| `has_onset` :236 | `txt` | True / False | Does the spelled syllable start with a consonant? | `lyricsmith/vocal_renderer.py:253 cut_in_valley` |
| `cut_in_valley` :240 | `lo, hi, left, right, F` | frame | Fallback cut point inside the low vowel-strength valley. | `lyricsmith/vocal_renderer.py:302 syllable_cuts` |
| `cut_between` :263 | `p, q, left, right, F` | frame | Cut between two vowel peaks: consonants go to the syllable that spells them. | `lyricsmith/vocal_renderer.py:293 syllable_cuts` |
| `syllable_cuts` :286 | `a, b, texts, F` | (cuts, peaks) | Cut frames for all syllables of a word. | `lyricsmith/vocal_renderer.py:333 split_syllables` |
| `vowel_core` :306 | `s0, s1, F, peak=None` | (core start, core end) | Steady vowel part: grows from the peak while within 7 dB, low flux, low flatness. | `sing_voice.py:176 world_shift_stretch`, `lyricsmith/vocal_renderer.py:267 cut_between`, `lyricsmith/vocal_renderer.py:268 cut_between`, `lyricsmith/vocal_renderer.py:337 split_syllables` |
| `split_syllables` :330 | `a, b, texts, F` | list of (onset, core0, core1, coda) | Word frames -> per-syllable onset/core/coda frames. | `lyricsmith/vocal_renderer.py:626 plan_line`, `lyricsmith/vocal_renderer.py:667 plan_line_fix`, `lyricsmith/vocal_renderer.py:849 split_test` |
| `drift_walk` :342 | `n, amp, rng` | array | Slow random walk so a held vowel does not sound frozen. | `lyricsmith/vocal_renderer.py:368 map_syllable` |
| `map_syllable` :350 | `seg, T, rng=None, coda_frac=None` | (source frame map, out counts) | Time map: consonants keep speed (x0.3..1.3), only the vowel core stretches; Tamil held coda <= 15 %. | `sing_voice.py:178 world_shift_stretch`, `lyricsmith/vocal_renderer.py:399 map_syllable_fix`, `lyricsmith/vocal_renderer.py:630 plan_line` |
| `onset_consonant` :374 | `seg, F, text=None` | frame k (end of the onset consonant) | Onset consonant of a syllable: frames from its start that are unvoiced/noisy or voiced murmur (> MURMUR_DB 7 dB below the vowel peak); min 30 ms, max 120 ms; text starting with a vowel = none. | `lyricsmith/vocal_renderer.py:668 plan_line_fix`, `tests/test_onset.py:31 test_unvoiced_onset_found`, `tests/test_onset.py:39 test_nasal_murmur_counted`, `tests/test_onset.py:46 test_short_consonant_gets_minimum_but_not_past_core` (+5 more) |
| `map_syllable_fix` :394 | `seg, k, T, rng=None, coda_frac=None` | (consonant frames, vowel-part frames, counts) | --onset-fix: consonant frames copied 1:1 (no time scale, no interpolation); only the vowel part goes through map_syllable. | `lyricsmith/vocal_renderer.py:687 plan_line_fix`, `tests/test_onset.py:72 test_consonant_frames_copied_exactly` |
| `consonant_leads` :403 | `n_cons, offs, Ts, first_room` | (leads, new Ts) | Frames each onset consonant is placed BEFORE its note start (<= consonant, <= 120 ms; uses the rest first, then <= half of the previous note). | `lyricsmith/vocal_renderer.py:672 plan_line_fix`, `tests/test_onset.py:82 test_leads_rules`, `tests/test_onset.py:86 test_leads_rules` |
| `smooth_cuts` :423 | `lsp, ap, src, xf=XF` | nothing (edits lsp, ap) | 10 ms crossfade of log-spectrum + aperiodicity at every cut where the source frame jumps. | `lyricsmith/vocal_renderer.py:722 synth_line`, `tests/test_onset.py:96 test_smooth_cuts_only_at_jumps` |
| `cons_glide` :443 | `midi, spans` | nothing (edits midi) | --onset-fix: f0 over each voiced onset consonant = cosine from the previous note into the new one, arriving at vowel onset. | `lyricsmith/vocal_renderer.py:739 synth_line`, `tests/test_onset.py:108 test_cons_glide_arrives_at_vowel`, `tests/test_onset.py:112 test_cons_glide_arrives_at_vowel`, `tools/debug_onsets.py:34 plan_both` |
| `interp_frames` :455 | `m, src` | array | Linear interpolation of frames at fractional positions. | `sing_voice.py:180 world_shift_stretch`, `sing_voice.py:181 world_shift_stretch`, `lyricsmith/vocal_renderer.py:562 warp_formant`, `lyricsmith/vocal_renderer.py:719 synth_line` (+1 more) |
| `note_midi` :464 | `e, n, octave` | MIDI curve | Pitch over one note core: note + octave + detune + scoop + fall. | `lyricsmith/vocal_renderer.py:522 pitch_curve`, `lyricsmith/vocal_renderer.py:542 pitch_curve_expr` |
| `bridge` :475 | `base, a, b` | nothing (edits array) | Cosine pitch slide between two notes. | `lyricsmith/vocal_renderer.py:450 cons_glide`, `lyricsmith/vocal_renderer.py:526 pitch_curve`, `lyricsmith/vocal_renderer.py:552 pitch_curve_expr` |
| `transition` :482 | `c_prev, c_next, glide` | (a, b) frames | Where the pitch moves between two vowel cores (on the consonant). | `lyricsmith/vocal_renderer.py:524 pitch_curve` |
| `add_vibrato` :500 | `base, syls, offs, cores, rng` | nothing (edits array) | Vibrato on vowel cores: 5.5 Hz +-0.3, depth grows 60 % -> 100 %. | `lyricsmith/vocal_renderer.py:529 pitch_curve` |
| `pitch_curve` :515 | `syls, offs, cores, N, octave, rng, expr=None` | MIDI per frame | The whole new pitch line for a sung line: notes, transitions, vibrato, drift. | `lyricsmith/vocal_renderer.py:737 synth_line`, `tests/expr_fixture.py:46 pitch_off`, `tests/test_expression.py:142 test_glide_inside_word_not_at_word_start`, `tools/debug_onsets.py:32 plan_both` |
| `pitch_curve_expr` :535 | `syls, offs, cores, N, octave, X` | MIDI per frame | --expression on: note + scoop/release/gamaka, bridges (glide only inside a word), then drift + jitter + late vibrato. | `lyricsmith/vocal_renderer.py:519 pitch_curve` |
| `warp_formant` :558 | `sp, alpha` | sp | Shifts the spectral envelope (--formant) for a darker/brighter colour. | `lyricsmith/vocal_renderer.py:730 synth_line` |
| `shimmer` :565 | `n, rng, db=0.35` | gain array | Slow small loudness wobble (3-6 Hz, +-0.35 dB). | `lyricsmith/vocal_renderer.py:587 syllable_gain` |
| `edge_air` :574 | `n` | array | Extra breathiness at note start (30 ms) and end (50 ms). | `lyricsmith/vocal_renderer.py:634 plan_line`, `lyricsmith/vocal_renderer.py:696 plan_line_fix` |
| `syllable_gain` :580 | `e, n, rng` | gain array | Per-frame loudness of a syllable: vol_db, swell, fade, shimmer. | `lyricsmith/vocal_renderer.py:633 plan_line`, `lyricsmith/vocal_renderer.py:694 plan_line_fix` |
| `line_words` :591 | `line` | - | Score words of a line in order: [(word, [syllables])]. | `lyricsmith/vocal_renderer.py:607 plan_line`, `lyricsmith/vocal_renderer.py:652 plan_line_fix`, `tests/expr_fixture.py:55 tamil_cached`, `tests/test_tamil.py:187 test_world_borders_match_aksharas` |
| `plan_line` :604 | `line, voice, octave, rng, expr=None` | plan dict | Everything WORLD needs for one line: TTS, analysis, word borders, syllable split, time map, gains. | `lyricsmith/vocal_renderer.py:861 frame_report`, `tests/test_tamil.py:190 test_world_borders_match_aksharas` |
| `plan_line_fix` :648 | `line, voice, octave, rng, expr=None` | plan dict | --onset-fix version of plan_line: consonants copied 1:1 and led before the beat, vowel on the beat; expression cores start at vowel onset. | used as a value: `lyricsmith/vocal_renderer.py:750`, `tools/debug_onsets.py:31` |
| `synth_line` :712 | `P, octave, formant, rng` | (audio, start_s, breath) | WORLD synthesis of a planned line -> (audio, start_s, breath). | `lyricsmith/vocal_renderer.py:751 render_line` |
| `render_line` :748 | `line, voice, octave, formant, rng, expr=None, onset_fix=False` | (audio, start_s, breath) | plan_line + synth_line for one line. | `lyricsmith/vocal_renderer.py:805 render_world`, `tests/test_basic.py:319 test_render_short_line_world` |
| `breath_noise` :754 | `rng, dur` | audio | Inhale-like noise burst. | used as a value: `lyricsmith/vocal_renderer.py:776`, `lyricsmith/vocal_renderer.py:788`, `lyricsmith/vocal_renderer.py:820` |
| `add_breaths` :769 | `out, marks, rng, clip=None` | nothing (edits audio) | Puts a breath before lines that follow a gap of 0.3 s or more. | `lyricsmith/vocal_renderer.py:816 render_world`, `lyricsmith/vocal_renderer.py:821 render_world` |
| `add_phrase_breaths` :781 | `out, marks, expr` | nothing (edits audio) | Rule 7: soft breath before each phrase inside a line that follows a pause; length gap - 40 ms (max breath.max_len_s), level breath.level_db below the voice peak. | `lyricsmith/vocal_renderer.py:823 render_world` |
| `render_world` :794 | `score, voice=VOICE, octave=-1, formant=0.0, seed=1, expr=None, onset_fix=False` | dry mono audio | Renders every line and places it at its start time; peak 0.9. | `lyricsmith/main.py:107 main`, `tests/expr_fixture.py:69 main`, `tests/test_basic.py:90 test_empty_score_no_crash`, `tests/test_expression.py:229 test_expression_off_render_is_old` (+6 more) |
| `check_range` :828 | `score, octave` | nothing (may warn) | Warns if sung notes leave 75-400 Hz (issue O4). | `lyricsmith/main.py:96 main` |
| `split_test` :840 | `words, voice` | nothing (prints) | --split-test: shows how words said alone are split. | `lyricsmith/main.py:64 main` |
| `frame_report` :855 | `score, voice, octave, names, seed=1` | rows | Source vs output onset/core/coda frame counts (used by eval_voice --frames). | `eval_voice.py:83 main` |

### 4.6 `lyricsmith/audio_mixer.py` (28 functions, 362 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `warn` :27 | `msg` | nothing | Prints a WARN line and remembers it for the end summary. | `lyricsmith/audio_mixer.py:226 write_mp3`, `lyricsmith/main.py:66 main`, `lyricsmith/main.py:77 main`, `lyricsmith/main.py:101 main` (+5 more) |
| `peaking` :33 | `f0, gain_db, q=1.0` | filter (b, a) | Peaking EQ filter design. | `lyricsmith/audio_mixer.py:123 vocal_chain`, `lyricsmith/vocal_renderer.py:760 breath_noise` |
| `env_follow` :40 | `x_db, att_ms, rel_ms, step_ms=1.0` | array | Attack/release smoothing for a dB curve. | `lyricsmith/audio_mixer.py:62 deess`, `lyricsmith/audio_mixer.py:72 compress` |
| `block_db` :51 | `x, blk` | (dB per block, n) | Level per 1 ms block. | `lyricsmith/audio_mixer.py:61 deess`, `lyricsmith/audio_mixer.py:71 compress` |
| `deess` :57 | `x, thr_db=-30, max_cut_db=6` | audio | De-esser: cuts 6-8 kHz up to 6 dB above -30 dB. | `lyricsmith/audio_mixer.py:125 vocal_chain` |
| `compress` :69 | `x, thr_db=-18, ratio=3.0, att=5, rel=80` | audio | Compressor: -18 dB threshold, 3:1, 5 ms attack, 80 ms release. | `lyricsmith/audio_mixer.py:126 vocal_chain` |
| `_comb` :78 | `x, D, fb, damp` | audio | Freeverb comb filter. | `lyricsmith/audio_mixer.py:113 plate_reverb` |
| `_allpass` :91 | `x, D, g=0.5` | audio | Freeverb all-pass filter. | `lyricsmith/audio_mixer.py:115 plate_reverb` |
| `plate_reverb` :107 | `x, fb=0.84, damp=0.3, spread=23, predelay_ms=20` | (left, right) | Plate-style reverb, ~1.2 s decay, 20 ms pre-delay. | `lyricsmith/audio_mixer.py:128 vocal_chain` |
| `vocal_chain` :120 | `x, wet=0.15` | stereo audio | HP 80 Hz -> EQ +2 dB at 3 kHz -> de-ess -> compressor -> peak 0.9 -> reverb 15 % wet. | `lyricsmith/main.py:110 main` |
| `k_weighting` :135 | `sr` | (shelf, hp) filters | BS.1770 K-weighting filters for any sample rate. | `lyricsmith/audio_mixer.py:153 lufs` |
| `lufs` :149 | `st, sr=SR` | LUFS number | Integrated loudness (BS.1770-4, gated). | `eval_voice.py:38 evaluate`, `lyricsmith/audio_mixer.py:202 master`, `lyricsmith/audio_mixer.py:204 master`, `lyricsmith/audio_mixer.py:207 master` (+2 more) |
| `true_peak_track` :170 | `st, os_=4` | array | Per-sample true peak with 4x oversampling. | `lyricsmith/audio_mixer.py:178 true_peak_db`, `lyricsmith/audio_mixer.py:186 limit`, `lyricsmith/audio_mixer.py:191 limit` |
| `true_peak_db` :177 | `st` | dBTP | Highest true peak. | `eval_voice.py:37 evaluate`, `lyricsmith/main.py:122 main`, `tests/test_basic.py:308 test_true_peak_limiter` |
| `limit` :181 | `st, ceil_db=-1.0, look_ms=5` | audio | Lookahead true-peak limiter, ceiling -1 dBTP. | `lyricsmith/audio_mixer.py:206 master`, `tests/test_basic.py:307 test_true_peak_limiter` |
| `master` :197 | `voice_st, back=None, target=-14.0` | audio | Balances backing (voice -3 dB), sets -14 LUFS, limits, re-checks loudness. | `lyricsmith/main.py:115 main` |
| `write_wav24` :214 | `path, st` | nothing (writes file) | 24-bit stereo 44.1 kHz WAV. | `lyricsmith/main.py:117 main` |
| `write_mp3` :223 | `wav` | mp3 path or None | 320 kbit/s MP3 via ffmpeg, only if ffmpeg is on PATH. | `lyricsmith/main.py:118 main` |
| `pick_chords` :239 | `score, bpm, scale` | (chords, triads, bar, key) | One chord per bar: the triad that best covers the sung notes in that bar. | `lyricsmith/audio_mixer.py:318 backing_audio`, `tests/test_basic.py:85 test_empty_score_no_crash` |
| `_add` :277 | `audio, sig, start_s, sr, gain` | nothing | Adds a sound into the audio buffer at a time with a gain. | `lyricsmith/audio_mixer.py:325 backing_audio`, `lyricsmith/audio_mixer.py:327 backing_audio`, `lyricsmith/audio_mixer.py:328 backing_audio`, `lyricsmith/audio_mixer.py:334 backing_audio` (+6 more) |
| `_pad` :284 | `freq, dur, sr` | audio | Soft chord pad tone. | `lyricsmith/audio_mixer.py:325 backing_audio` |
| `_bass` :292 | `freq, dur, sr` | audio | Bass note tone. | `lyricsmith/audio_mixer.py:327 backing_audio`, `lyricsmith/audio_mixer.py:328 backing_audio` |
| `_kick` :299 | `sr` | audio | Synth kick drum. | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `_snare` :305 | `sr, rng` | audio | Synth snare (noise + 190 Hz tone). | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `_hat` :311 | `sr, rng` | audio | Synth hi-hat (short noise). | `lyricsmith/audio_mixer.py:331 backing_audio` |
| `backing_audio` :316 | `score, bpm, scale, length, beat_style='pop', sr=PREVIEW_SR` | (audio, chord names) | Builds the backing track: pad chords, bass on beats 1 and 3, drums (pop / ballad / none). | `delivery.py:303 main`, `fit_template.py:486 main`, `make_song.py:305 main`, `sing_voice.py:539 main` (+1 more) |
| `write_wav` :350 | `path, audio, sr=PREVIEW_SR` | nothing (writes file) | Writes 16-bit mono WAV, peak 0.8. | `delivery.py:306 main`, `fit_template.py:489 main`, `make_song.py:309 main`, `make_song.py:310 main` (+2 more) |
| `smooth` :358 | `x, n` | array | Moving-average smoothing. | `lyricsmith/audio_mixer.py:189 limit`, `lyricsmith/vocal_renderer.py:193 vowel_strength`, `lyricsmith/vocal_renderer.py:346 drift_walk`, `lyricsmith/vocal_renderer.py:528 pitch_curve` (+3 more) |

### 4.7 `lyricsmith/main.py` (1 functions, 130 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `main` :28 | `-` | files + printed summary | sing_world CLI: parse flags, build the score (build_score, or template fit with --template), render_world (expression, onset fix), vocal_chain, optional backing, master, write wav/mp3/mid/lrc/score/delivery. | `sing_world.py:41 main`, `lyricsmith/main.py:130 main` |

### 4.8 `lyricsmith/template_engine/schema.py` (3 functions, 128 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_walk_keys` :18 | `x, path=''` | (path, key) pairs | Walks every key in nested dicts/lists (used to find forbidden keys anywhere). | `lyricsmith/template_engine/schema.py:22 _walk_keys`, `lyricsmith/template_engine/schema.py:25 _walk_keys`, `lyricsmith/template_engine/schema.py:67 validate` |
| `check_lines` :28 | `lines, w, bars, cpb, need, e` | nothing (adds errors to e) | Validate a list of line objects (section lines or group canonical lines). | `lyricsmith/template_engine/schema.py:105 validate`, `lyricsmith/template_engine/schema.py:120 validate` |
| `validate` :57 | `t` | list of error strings ([] = valid) | Checks a template against schema v1: name/version, tempo, meter, 12/8 rule, sections, groups, slots, contour shapes; refuses note/lyrics/audio keys anywhere. | `lyricsmith/template_engine/analyze.py:788 analyze`, `lyricsmith/template_engine/fit.py:224 fit`, `tests/test_template.py:58 test_schema_tiny_template_valid`, `tests/test_template.py:67 test_schema_rejects_bad_values` (+8 more) |

### 4.9 `lyricsmith/template_engine/analyze.py` (29 functions, 905 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `note` :33 | `msg` | nothing | Prints a note and keeps it for the report. | `lyricsmith/template_engine/analyze.py:97 split_vocals`, `lyricsmith/template_engine/analyze.py:99 split_vocals`, `lyricsmith/template_engine/analyze.py:500 pitch_track`, `lyricsmith/template_engine/analyze.py:571 load_override` (+1 more) |
| `sha16` :38 | `path` | 16-char hash | sha1 of the WAV file, first 16 hex chars (stem cache key + source id). | `lyricsmith/template_engine/analyze.py:59 split_vocals`, `lyricsmith/template_engine/analyze.py:774 analyze` |
| `load` :46 | `path, sr=SR` | mono float32 at sr | Reads an audio file as mono at the analysis sample rate. | `lyricsmith/template_engine/analyze.py:64 split_vocals`, `lyricsmith/template_engine/analyze.py:95 split_vocals`, `lyricsmith/template_engine/analyze.py:100 split_vocals`, `lyricsmith/template_engine/analyze.py:607 analyze` |
| `split_vocals` :57 | `path, use_demucs=True` | (vocal, accompaniment, method) | Demucs htdemucs vocal split on CPU, stems cached in cache/stems/<sha16>/ (or the full mix with --no-demucs). | `lyricsmith/template_engine/analyze.py:609 analyze` |
| `beats_and_bars` :105 | `mix, bpm_hint=None` | dict tempo, beats, beats_per_bar, phase, downbeats, meter_scores | librosa beat tracking, then 4 vs 3 beats per bar and downbeat phase from low-band onset accents + chord change per beat. | `lyricsmith/template_engine/analyze.py:611 analyze` |
| `pick_subdiv` :146 | `onset_times, beats, forced=None` | - | Grid cells per beat: 2 (8ths), 3 (triplets / 6/8 feel) or 4 (16ths), by quantize error. | `lyricsmith/template_engine/analyze.py:626 analyze` |
| `bar_features` :169 | `mix, voc, bars` | (features per bar, vocal dB per bar, mix dB per bar) | Chroma + MFCC per bar and RMS levels. | `lyricsmith/template_engine/analyze.py:632 analyze` |
| `ssm` :190 | `F` | bars x bars matrix | Self-similarity matrix (cosine) of the bar features. | `lyricsmith/template_engine/analyze.py:634 analyze` |
| `novelty` :195 | `S, k=4` | value per bar | Checkerboard-kernel novelty on the similarity matrix (peaks = section borders). | `lyricsmith/template_engine/analyze.py:207 segment` |
| `segment` :204 | `S, voiced, min_bars=4, max_bars=16` | - | Boundaries (bar indices) from novelty peaks + vocal on/off changes. | `lyricsmith/template_engine/analyze.py:639 analyze` |
| `seg_similarity` :235 | `S, a, b, shift=2` | - | Mean diagonal similarity of segment a vs b, best of start shifts -shift..shift bars, 0..1. | `lyricsmith/template_engine/analyze.py:256 sim_matrix`, `lyricsmith/template_engine/analyze.py:257 sim_matrix` |
| `sim_matrix` :248 | `S, segs` | (similarity n x n, length-ok n x n) | Section-to-section similarity (symmetric, best of both shifts); pairs with lengths outside 0.6-1.67x are not allowed to group. | `lyricsmith/template_engine/analyze.py:267 group_segments`, `lyricsmith/template_engine/analyze.py:641 analyze` |
| `group_segments` :262 | `S, segs, thr` | - | Average-linkage clustering: merge the two most similar groups while their mean pairwise similarity >= thr (no chaining A~B~C when A and C differ). | `lyricsmith/template_engine/analyze.py:644 analyze` |
| `label_segments` :289 | `segs, gid, vocal_frac` | - | intro / outro / interlude for instrumental parts; pallavi / charanam / bridge for sung. | `lyricsmith/template_engine/analyze.py:654 analyze` |
| `vocal_events` :321 | `voc, gate_db` | (onset times, strengths, gate times, gate, rms dB) | Vocal onsets and an on/off gate from the vocal stem. | `lyricsmith/template_engine/analyze.py:625 analyze` |
| `cell_grid` :336 | `beats, subdiv, end_s` | - | Cell start times: each beat split in `subdiv`, extended past the last beat. | `lyricsmith/template_engine/analyze.py:656 analyze` |
| `notes_on_grid` :347 | `on_t, on_s, tt, gate, cells` | [(cell, len_cells, strength)] | Quantizes onsets to grid cells; one note per cell; a note lasts until the next onset or until the vocal gate closes. | `lyricsmith/template_engine/analyze.py:658 analyze` |
| `split_lines` :376 | `items, cpb, sub, max_slots=16, min_slots=4` | lines (lists of notes) | Cuts notes into sung lines at rests or after about 2 bars / 16 slots. | `lyricsmith/template_engine/analyze.py:684 analyze` |
| `canonical_pattern` :399 | `members, cpb, sub, max_slots=16, min_slots=3` | - | ONE slot pattern for a repeat group (pure function, no audio). | `lyricsmith/template_engine/analyze.py:741 analyze`, `tests/test_template.py:294 test_canonical_pattern_median_and_majority`, `tests/test_template.py:300 test_canonical_pattern_median_and_majority` |
| `bar_rests` :472 | `slots, cpb, sub` | - | Add rest slots (>= one beat of silence) between the notes of one bar. | `lyricsmith/template_engine/analyze.py:701 analyze`, `lyricsmith/template_engine/analyze.py:744 analyze` |
| `pitch_track` :484 | `voc, method='crepe'` | (times, f0 with nan, confidence, method) | torchcrepe tiny (viterbi) pitch of the vocal stem; pyin fallback. | `lyricsmith/template_engine/analyze.py:630 analyze` |
| `bar_voicing` :514 | `voc, pt, conf, bars, vdb` | (voiced per bar, sung share per bar) | Voice gate per bar: crepe confidence > 0.6 and stem within 30 dB of its loud level; 3-bar median. | `lyricsmith/template_engine/analyze.py:633 analyze`, `tests/test_template.py:247 test_bar_voicing_marks_silent_bars_rest` |
| `parse_time` :532 | `x` | seconds | 5 or "1:09.0" -> seconds. | `lyricsmith/template_engine/analyze.py:560 load_override` |
| `load_override` :540 | `path, bars` | [(start_bar, label, group)] | Reads a --sections-override json; times snapped to the nearest bar; adds an intro if the first start is not bar 0. | `lyricsmith/template_engine/analyze.py:635 analyze`, `tests/test_template.py:221 test_sections_override_loader`, `tests/test_template.py:226 test_sections_override_loader` |
| `contour` :576 | `times, f0, t0, t1, n_notes, long_frac` | (shape, range_st) | Pitch SHAPE of a phrase (up/down/flat/hold/arch/dip) + range in semitones, relative to the phrase median; no note values kept. | `lyricsmith/template_engine/analyze.py:710 analyze`, `lyricsmith/template_engine/analyze.py:755 analyze` |
| `analyze` :602 | `path, out_path, bpm_hint=None, use_demucs=True, pitch='crepe', subdiv='auto', report=None, override=None, repeat_threshold=None` | template dict (+ json + report files) | Whole analysis: load, vocal split, beats/bars, onsets, grid, pitch, voicing, sections, groups, labels, slots, canonical patterns, contours, energy; validate; write template + report. | `lyricsmith/template_engine/analyze.py:900 main` |
| `mmss` :804 | `s` | text m:ss.s | Seconds to m:ss.s for the report. | `lyricsmith/template_engine/analyze.py:814 make_report`, `lyricsmith/template_engine/analyze.py:824 make_report`, `lyricsmith/template_engine/analyze.py:825 make_report` |
| `make_report` :808 | `t, secs=0.0` | report text | Human report: tempo, meter, section table, similarity matrix, group patterns, notes. | `lyricsmith/template_engine/analyze.py:796 analyze` |
| `main` :882 | `-` | files | analyze CLI (wav, -o, --report, --bpm-hint, --no-demucs, --pitch, --subdiv, --repeat-threshold, --sections-override). | `lyricsmith/template_engine/analyze.py:905 main` |

### 4.10 `lyricsmith/template_engine/fit.py` (14 functions, 404 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_blocks` :44 | `path` | [dict(label, name, lines)] | Reads [pallavi]/[charanam]/[hook]/[bridge] blocks from the lyrics file. | `lyricsmith/template_engine/fit.py:234 fit` |
| `block_score` :73 | `block, bpm, seed, scale, auto, heavy_coda_hold` | score lines (syllables with Tamil tags, | Run the normal front-end on one block -> score lines (syllables with Tamil tags, markup, auto rules), each with its file line number. | `lyricsmith/template_engine/fit.py:243 fit` |
| `wants_long` :89 | `e, hch` | - | True = this syllable wants a long slot. | `lyricsmith/template_engine/fit.py:283 fit` |
| `rest_slots` :99 | `slots, cpb, n_rest` | - | Up to n_rest 1-cell 'virtual' slots in the rest right after the line. | `lyricsmith/template_engine/fit.py:114 align`, `lyricsmith/template_engine/fit.py:166 timings` |
| `align` :106 | `want, slots, sub, cell_s=None, n_rest=0, cpb=None` | list of (i0, a, j0, b) | DP: syllables -> slots (a syllables on b slots). Long syllable on a short slot costs 1.0 (3.0 when < 0.25 s); each borrowed rest cell 0.6. | `lyricsmith/template_engine/fit.py:162 timings`, `tests/test_template.py:146 test_dp_merges_and_splits`, `tests/test_template.py:147 test_dp_merges_and_splits` |
| `uniform` :152 | `n, slots, cpb` | - | Fallback: n syllables spread evenly from the first slot start to the last slot end. | `lyricsmith/template_engine/fit.py:164 timings` |
| `timings` :160 | `want, slots, sub, cpb, cell_s=None, n_rest=0` | [(start_cell, len_cells)] per syllable | Cell start + length of every syllable from the DP result. | `lyricsmith/template_engine/fit.py:287 fit`, `tests/test_template.py:148 test_dp_merges_and_splits` |
| `chord_tones` :190 | `n` | set of degrees | Chord-tone degrees for a 7-note or 5-note scale. | `lyricsmith/template_engine/fit.py:295 fit` |
| `line_degrees` :194 | `n_syl, shape, range_st, energy, label, rnd` | - | Scale degrees for one line: NEW melody from shape + range (relative), seeded. | `lyricsmith/template_engine/fit.py:294 fit` |
| `snap` :212 | `d, ok` | - | Nearest degree whose (d mod 7/5) is in ok, preferring down. | `lyricsmith/template_engine/fit.py:298 fit`, `lyricsmith/template_engine/fit.py:300 fit` |
| `fit` :220 | `template, lyrics_path, seed=1, scale='minor', layout='compact', auto=True, heavy_coda_hold=None, bpm=None` | (score, report dict) | Template + lyrics -> normal schema-2 score: blocks to sections, syllables to slots, new seeded melody from contour + range, squeeze_notes, warnings. | `lyricsmith/main.py:73 main`, `lyricsmith/template_engine/fit.py:392 main`, `tests/test_template.py:87 test_fit_two_sections_tamil`, `tests/test_template.py:102 test_fit_nedil_gets_long_kuril_short` (+9 more) |
| `report_text` :361 | `rep, template_path, lyrics_path` | text | Fit report: tempo, section map, warnings. | `lyricsmith/main.py:78 main`, `lyricsmith/template_engine/fit.py:395 main` |
| `load_template` :370 | `path` | dict | Reads a template json; exits if the file is missing. | `lyricsmith/main.py:72 main`, `lyricsmith/template_engine/fit.py:391 main` |
| `main` :377 | `-` | score.json + report | fit CLI (--template, --lyrics, -o, --seed, --scale, --layout, --auto, --bpm, --report). | `lyricsmith/template_engine/fit.py:404 main` |

### 4.11 `expression.py` (13 functions, 303 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_config` :54 | `path=None` | (cfg, notes) | Reads expression.json; missing file/keys = defaults; numbers clamped to LIMITS; each *_min <= *_max. | `lyricsmith/main.py:99 main`, `tests/test_expression.py:25 _cfg`, `tests/test_expression.py:40 test_config_defaults_when_missing`, `tests/test_expression.py:48 test_config_clamps_out_of_range` (+3 more) |
| `_u` :105 | `rng, lo, hi` | float | Random number in lo..hi (lo if the range is empty). | `expression.py:147 humanize`, `expression.py:189 pitch_parts`, `expression.py:190 pitch_parts`, `expression.py:201 pitch_parts` (+4 more) |
| `_smooth` :109 | `x, n` | array | Moving average with edge padding. | `expression.py:198 pitch_parts` |
| `_smoothstep` :116 | `p` | 0..1 | Smooth 0->1 curve p*p*(3-2p). | `expression.py:218 pitch_parts`, `expression.py:268 gain_db_parts` |
| `phrases` :121 | `syls, gap_s` | - | Index runs of syllables; a new phrase starts after a time gap >= gap_s (that is where '\|' or '...' put a pause inside a line). | `expression.py:134 phrase_ends`, `expression.py:257 gain_db_parts`, `lyricsmith/vocal_renderer.py:644 plan_line`, `lyricsmith/vocal_renderer.py:708 plan_line_fix` |
| `phrase_ends` :133 | `syls, gap_s` | set of indexes | Last syllable of every phrase. | `expression.py:177 pitch_parts`, `tests/test_expression.py:114 test_release_only_phrase_end` |
| `humanize` :138 | `syls, cfg, rng, stats=None` | - | Copies of syls with note starts moved +-ms_min..ms_max ms (random sign). | `lyricsmith/vocal_renderer.py:609 plan_line`, `lyricsmith/vocal_renderer.py:654 plan_line_fix`, `tests/test_expression.py:174 test_humanize_limits_and_order` |
| `pitch_parts` :172 | `syls, offs, cores, N, cfg, rng, gamaka=False, stats=None` | dict name -> cents per frame | Scoop, release, gamaka, drift, jitter, late vibrato parts of the pitch curve (rules 1-4, 6, 10). | `lyricsmith/vocal_renderer.py:538 pitch_curve_expr`, `tests/test_expression.py:31 _parts`, `tools/debug_onsets.py:36 plan_both` |
| `glide_span` :236 | `c_prev, c_next, cfg, rng` | (a, b) frames | Portamento inside a word: 40-80 ms, ends a little inside the next vowel core. | `lyricsmith/vocal_renderer.py:547 pitch_curve_expr` |
| `word_start_span` :244 | `c_prev, c_next` | - | No glide at a new word: pitch moves only on the consonant gap (max 60 ms), never in a core. | `lyricsmith/vocal_renderer.py:550 pitch_curve_expr` |
| `gain_db_parts` :251 | `syls, offs, N, cfg` | dict(dynamics, fade) dB per frame | Phrase dynamics (-3 -> +2 -> -1.5 dB) and the phrase-end fade (-12 dB over 100 ms). | `lyricsmith/vocal_renderer.py:642 plan_line`, `lyricsmith/vocal_renderer.py:706 plan_line_fix`, `tests/test_expression.py:158 test_dynamics_and_fade_limits` |
| `breath_marks` :273 | `syls, cfg` | - | (start_s of the phrase, gap_s) for every phrase INSIDE a line that follows a pause. | `lyricsmith/vocal_renderer.py:807 render_world`, `tests/test_expression.py:187 test_breath_marks_and_fallback`, `tests/test_expression.py:198 test_breath_marks_from_markup_pause` |
| `breath_clip` :287 | `rng, dur, cfg, noise_fn, sr` | - | Breath of dur seconds, peak 1. | `lyricsmith/vocal_renderer.py:788 add_phrase_breaths`, `lyricsmith/vocal_renderer.py:820 render_world`, `tests/test_expression.py:192 test_breath_marks_and_fallback` |

### 4.12 `make_song.py` (3 functions, 315 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `utf8_console` :33 | `-` | nothing | Sets the console to UTF-8 so Tamil text prints without a crash. | `delivery.py:279 main`, `fit_template.py:430 main`, `make_song.py:291 main`, `sing_voice.py:522 main` (+7 more) |
| `annotate` :43 | `lines, bpm, seed=1, scale='minor', off=frozenset()` | score list | v2 score builder for the sine preview: melody, rhythm and 15 singer tricks. Its score has no word ids, so WORLD cannot sing it. | `make_song.py:296 main`, `tests/test_basic.py:102 test_tamil_line_no_crash` |
| `voice_audio` :233 | `score, sr=SR` | mono audio array | Robot sine voice: plays each syllable as a tone with glide, scoop, fall, vibrato, swell/fade, breath noise. | `delivery.py:300 main`, `make_song.py:301 main`, `tests/test_basic.py:84 test_empty_score_no_crash`, `tests/test_basic.py:104 test_tamil_line_no_crash` (+1 more) |

### 4.13 `delivery.py` (4 functions, 307 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `auto_decide` :36 | `words, closed, final` | nothing (edits words) | Auto rules: repeat runs, sound words, key word slow, emotion drag, ! loud, line-end drag, ? rise. Manual markup wins. | `delivery.py:110 build_score` |
| `build_score` :85 | `lines, bpm, seed, scale, auto, song_speed=None, wiggle=0.2, heavy_coda_hold=None` | (score, report) | MAIN score builder: phrases, syllables, Tamil tags + hold rules, melody arch, speed levels, volume, tricks, start times. | `delivery.py:281 main`, `fit_template.py:478 main`, `sing_voice.py:526 main`, `lyricsmith/main.py:85 main` (+6 more) |
| `dump_syllables` :246 | `score` | text | One row per syllable: text \| length \| coda_type \| weight \| romanized \| level (+HOLD). | `delivery.py:285 main`, `lyricsmith/main.py:89 main`, `tests/test_tamil.py:176 test_dump_syllables_text` |
| `add_tamil_flags` :258 | `ap` | nothing | Adds --dump-syllables and --heavy-coda-hold / --no-heavy-coda-hold to a CLI parser. | `delivery.py:277 main`, `lyricsmith/main.py:58 main` |

### 4.14 `sing_voice.py` (25 functions, 543 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :48 | `path` | (audio, sr) | Reads a WAV clip. | `sing_voice.py:237 synth_all`, `sing_voice.py:243 synth_all` |
| `resample` :61 | `x, sr0` | audio | Simple linear resample. | `sing_voice.py:58 read_wav`, `sing_voice.py:258 synth_all`, `sing_voice.py:309 edge_line` |
| `trim` :68 | `x` | audio | Cuts silence at start/end, normalizes peak. | `sing_voice.py:237 synth_all`, `sing_voice.py:243 synth_all`, `sing_voice.py:258 synth_all` |
| `est_f0` :79 | `x, lo=70, hi=350, n=1024, hop=256, default=120.0` | Hz | Median speaking pitch of a clip. | `sing_voice.py:431 render_sung`, `sing_voice.py:434 render_sung`, `tests/test_basic.py:284 test_world_shift` |
| `_stft` :98 | `x, n=1024, hop=256` | spectrum frames | Short-time Fourier transform. | `sing_voice.py:120 stretch` |
| `_istft` :107 | `S, n=1024, hop=256` | audio | Inverse STFT. | `sing_voice.py:132 stretch` |
| `stretch` :118 | `x, rate, n=1024, hop=256` | audio | Phase-vocoder time stretch. | `sing_voice.py:157 shift_stretch` |
| `hold_vowel` :135 | `seg, need` | audio | Makes a clip longer by looping its steady middle (30-70 %). | `sing_voice.py:155 shift_stretch`, `tests/test_basic.py:264 test_hold_vowel_len` |
| `shift_stretch` :151 | `seg, L, semis` | audio | Phase-vocoder: exact length + pitch shift (stretch cap 3x). | `sing_voice.py:473 render_sung`, `tests/test_basic.py:272 test_stretch_cap` |
| `world_shift_stretch` :165 | `seg, L, semis` | audio | Same with WORLD (keeps formants). | `sing_voice.py:471 render_sung`, `tests/test_basic.py:282 test_world_shift` |
| `pick_shifter` :194 | `shifter` | 'world' or 'vocoder' | auto = world if pyworld is installed. | `sing_voice.py:412 render_sung` |
| `_ps` :202 | `script, env=None` | process result | Runs a fixed PowerShell script (values in env vars). | `sing_voice.py:210 list_voices`, `sing_voice.py:231 synth_all` |
| `list_voices` :209 | `-` | nothing (prints) | Lists Windows SAPI voices (--list-voices). | `sing_voice.py:524 main` |
| `synth_all` :216 | `words, engine, voice, workdir` | dict word -> clip | Old per-word TTS with sapi / espeak / edge. | `sing_voice.py:426 render_sung` |
| `pick_voice` :263 | `engine, voice` | voice name | The one voice for the song: --voice, else EDGE_VOICE from .env, else Jenny. | `sing_voice.py:413 render_sung`, `tests/test_basic.py:172 test_pick_voice_single`, `tests/test_basic.py:176 test_pick_voice_single`, `tests/test_basic.py:181 test_pick_voice_single` |
| `_key` :273 | `text, voice` | 16-char hash | Cache key = sha1('voice|text')[:16] (same cache as sing_world). | `sing_voice.py:297 edge_line`, `tests/expr_fixture.py:56 tamil_cached`, `tests/test_basic.py:316 test_render_short_line_world`, `tests/test_tamil.py:188 test_world_borders_match_aksharas` |
| `_edge` :277 | `text, voice, mp3` | word marks | Async edge-tts call: saves the mp3 and collects WordBoundary times. | `sing_voice.py:303 edge_line` |
| `edge_line` :293 | `text, voice` | (audio, marks) | Says a whole line once (cached). | `sing_voice.py:387 edge_clips` |
| `word_spans` :312 | `marks, n, total_s` | spans or None | Word times from edge marks. | `sing_voice.py:389 edge_clips`, `tests/test_basic.py:165 test_word_spans_from_marks`, `tests/test_basic.py:166 test_word_spans_from_marks` |
| `split_by_silence` :324 | `x, n, wts=None` | spans | No word times: cut at the longest quiet gaps. | `sing_voice.py:393 edge_clips`, `tests/test_basic.py:155 test_split_by_silence_three_words` |
| `rms_norm` :356 | `x, target=TARGET_RMS` | audio | Every word clip to -20 dBFS RMS. | `sing_voice.py:430 render_sung`, `tests/test_basic.py:146 test_rms_norm_equal_loudness` |
| `line_words` :371 | `line` | [(wid, word), | Score line -> [(wid, word), ...] in singing order (a repeat fa*4 = 4 wids). | `sing_voice.py:384 edge_clips`, `tests/expr_fixture.py:55 tamil_cached`, `tests/test_tamil.py:187 test_world_borders_match_aksharas` |
| `edge_clips` :380 | `score, voice` | (clips, all audio) | Each line = one edge utterance, cut into word clips. | `sing_voice.py:418 render_sung` |
| `_fade` :400 | `n` | array | Raised-cosine fade curve. | `sing_voice.py:144 hold_vowel`, `sing_voice.py:482 render_sung`, `sing_voice.py:486 render_sung` |
| `render_sung` :405 | `score, engine, voice, shift=0.0, depth=1.0, shifter='auto'` | mono audio | Old renderer: clips -> equal loudness -> stretch + pitch to the score -> crossfades. | `fit_template.py:484 main`, `sing_voice.py:537 main`, `tests/test_basic.py:87 test_empty_score_no_crash` |

### 4.15 `fit_template.py` (15 functions, 490 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `T` :36 | `id, name, bpm, scale, pats, dyn, pref, end_drag, rep, mood, speed, profile=None` | template dict | Helper to write one built-in template. | `fit_template.py:86 main`, `fit_template.py:89 main`, `fit_template.py:92 main`, `fit_template.py:95 main` (+7 more) |
| `to_json` :121 | `tpls, moods` | dict | Builds the templates.json structure from Python lists (manual helper). | **no caller found** (AST scan + grep) |
| `load_templates` :132 | `path=TEMPLATES_JSON` | (templates, moods, source) | Reads templates.json; falls back to the built-in list with a WARN. | `fit_template.py:173 main`, `tests/test_basic.py:192 test_templates_json_same_as_builtin`, `tests/test_basic.py:199 test_templates_json_fallback`, `tests/test_basic.py:202 test_templates_json_fallback` (+1 more) |
| `parse_pat` :160 | `p` | dict | Reads a pattern like 'xxxx\|xxxXX' (slots, pause, favourite holds). | `fit_template.py:148 load_templates`, `fit_template.py:190 line_cost`, `fit_template.py:198 fit_line` |
| `tokens` :177 | `line` | list of word dicts | Words with punctuation and syllable count. | `fit_template.py:285 fit_song`, `fit_template.py:308 song_features`, `fit_template.py:345 score_template` |
| `line_cost` :189 | `M, tpl, k_in_stanza` | number | How badly a line fits the template patterns. | `fit_template.py:345 score_template` |
| `fit_line` :196 | `words, tpl, k, dyn, closed, final` | (markup, plan line, reasons) | Fits one line into a pattern: adds drags / repeats / pauses / loud-soft. | `fit_template.py:290 fit_song` |
| `fit_song` :277 | `text, tpl` | (marked, plan, report, stanzas) | fit_line for every line. | `fit_template.py:463 main` |
| `_in` :300 | `w, group` | True / False | Word in a mood list (also plural -s). | `fit_template.py:322 song_features` |
| `song_features` :304 | `text` | dict | Numbers about the lyrics: syllables per line, repeats, sound words, mood hits, energy. | `fit_template.py:371 choose`, `tests/test_basic.py:211 test_song_features_hook`, `tests/test_basic.py:214 test_song_features_hook` |
| `score_template` :340 | `t, F, stanzas` | dict | Weighted score of one template for these lyrics. | `fit_template.py:372 choose` |
| `reason` :356 | `r, F` | text | One-line reason why a template fits. | `fit_template.py:446 main`, `fit_template.py:459 main`, `tests/test_basic.py:224 test_auto_pick_and_override` |
| `choose` :368 | `text, name` | (template, ranking, features) | auto = best score, else the named template. | `fit_template.py:444 main`, `tests/test_basic.py:220 test_auto_pick_and_override`, `tests/test_basic.py:221 test_auto_pick_and_override`, `tests/test_basic.py:222 test_auto_pick_and_override` |
| `pitch_hint` :377 | `punct, last, closed` | 'up' / 'fall' / 'mid' | ? rises, last word of a closed line falls. | `fit_template.py:270 fit_line`, `fit_template.py:403 markup_to_plan` |
| `markup_to_plan` :382 | `path` | plan dict | Edited marked_X.txt -> plan JSON. | `fit_template.py:436 main` |

### 4.16 `export.py` (9 functions, 121 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_vlq` :10 | `n` | bytes | MIDI variable-length number. | `export.py:21 _meta`, `export.py:51 write_midi` |
| `_meta` :20 | `kind, data` | bytes | MIDI meta event. | `export.py:39 midi_events`, `export.py:48 write_midi`, `export.py:53 write_midi` |
| `velocity` :24 | `vol_db` | 40..120 | vol_db -30..-3 -> MIDI velocity. | `export.py:40 midi_events` |
| `midi_events` :29 | `score, bpm, octave` | sorted events | Note-on/off + lyric events for every syllable. | `export.py:50 write_midi` |
| `write_midi` :45 | `path, score, bpm, octave=0, name='LyricSmith melody'` | path | Writes a format-0 MIDI file with tempo, track name, notes and lyrics. | `export.py:121 main`, `lyricsmith/main.py:119 main`, `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` (+1 more) |
| `clean_text` :60 | `text` | text | Line text without markup. | `export.py:76 write_lrc` |
| `stamp` :66 | `s` | '[mm:ss.xx]' | LRC time stamp. | `export.py:76 write_lrc` |
| `write_lrc` :71 | `path, score, title=''` | path | Writes an .lrc lyric file, one line per sung line. | `export.py:121 main`, `lyricsmith/main.py:120 main`, `tests/test_basic.py:235 test_midi_and_lrc`, `tests/test_tamil.py:171 test_midi_romanized_lrc_tamil` |
| `read_midi_notes` :82 | `path` | (tpb, notes) | Tiny MIDI reader, used by the tests. | `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` |

### 4.17 `eval_voice.py` (2 functions, 85 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :20 | `path` | (audio, sr) | Reads 8/16/24/32-bit WAV. | `eval_voice.py:35 evaluate` |
| `evaluate` :34 | `path, score_path, octave` | dict of numbers | Pitch error (cents), voiced %, peak, true peak, LUFS of a wav vs its score. | `eval_voice.py:75 main` |

### 4.18 `config.py` (1 functions, 43 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_env` :15 | `path=None` | list of key names | Loads .env into environment variables (never prints values). | `config.py:41 main`, `sing_voice.py:268 pick_voice` |

### 4.19 `tools/check_golden.py` (2 functions, 80 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `run` :20 | `workdir` | (score, hashes) | Runs sing_world.py with the golden args (tamil_one, Pallavi, octave 0, seed 1, --backing, --onset-fix off) in a temp folder; returns the score and SHA-256 of wav/mid/lrc/delivery.txt. | `tools/check_golden.py:60 main` |
| `diff` :36 | `a, b, path='', out=None` | list of 'path: golden -> new' | Field-by-field compare of two JSON values. | `tools/check_golden.py:46 diff`, `tools/check_golden.py:51 diff`, `tools/check_golden.py:72 main` |

### 4.20 `tools/debug_onsets.py` (3 functions, 174 lines)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `plan_both` :25 | `line, octave` | {False: (P, midi), True: (P, midi)} with a fresh rng/expr pe | -> {False: (P, midi), True: (P, midi)} with a fresh rng/expr per run (same seed). | `tools/debug_onsets.py:68 main` |
| `scoop_start` :41 | `sc, c0, c1` | - | A scoop always starts at its note's c0 (expression.pitch_parts); None = no scoop. | `tools/debug_onsets.py:87 main`, `tools/debug_onsets.py:88 main`, `tools/debug_onsets.py:139 main` |
| `main` :46 | `-` | prints table + out/debug_onsets/*.png | Onset diagnosis CLI (--words, --lyrics, --out, --octave): per syllable consonant/core spans, OFF vowel delay after the beat + scoop, ON lead + scoop. | `tools/debug_onsets.py:174 main` |

### 4.21 `sing_world.py` (0 functions, 41 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).
### 4.22 `text_frontend/tamil.py` (0 functions, 4 lines)

No functions of its own: a **thin re-export wrapper** (see the list at the top of this chapter).

### 4.23 Tests

Each test file has a tiny runner at the bottom: it calls every function whose name starts with `test_`, prints PASS / FAIL / SKIP and "N/M passed". No pytest. Details in chapter 12.

## 5. Data formats

### 5.1 score.json (schema 2)

A score is a list of lines. Each line has a list of syllables. Written by `sing_world.py`, `delivery.py`, `sing_voice.py`, `fit_template.py --sing` (all through `delivery.build_score`) and by `make_song.py` (its own `annotate`, no word ids, no schema key).

Line keys:

| Key | Type | Meaning |
|---|---|---|
| `id` | int | Line index in the parsed lyrics (0-based) |
| `role` | str | `male_solo`, `males_group`, `female_solo`, `females_group` (stored only; one voice sings all) |
| `text` | str | Raw line with markup |
| `syllables` | list | One dict per sung syllable (repeats are separate entries) |
| `schema` | int | `2` (delivery `SCHEMA`). Missing = old file (v1). Old files still export. |

Syllable keys:

| Key | Type | Meaning |
|---|---|---|
| `t` | str | Syllable text. `~` = melisma tail (make_song only) |
| `note` | int | MIDI note. Tonic 62 = D4 |
| `start_s` | float | Absolute start time in seconds |
| `dur_s` | float | Slot length in seconds |
| `vol_db` | float | Loudness, -30 to -3 dB |
| `style` | str | `normal`, `hold`, `chant`, `shout` (info only) |
| `gate` | float | Part of the slot that sounds (0.75 function words, 0.8 chant) |
| `glide_from` | int | Previous note: slide into this note (portamento) |
| `bend_start_st`, `bend_end_st` | float | Scoop / fall in semitones (make_song only) |
| `vib_cents`, `vib_delay` | int, float | Vibrato depth (35 or 45 cents) and start (fraction of the note) |
| `shape` | str | `swell` or `fade` |
| `breath` | float | Breathiness (whisper lines 0.5) |
| `detune_cents` | float | Small random pitch offset (delivery -6..+6) |
| `tricks` | list | Labels such as `drag x1`, `portamento` (info) |
| `speed` | int | Speed level 1-4 |
| `word`, `wid`, `sidx`, `nsy` | str, int | Word text, word id, syllable index, syllables in word. **Needed** by sing_world and sing_voice |
| `wiggled` | bool | True when the random wiggle moved the note |
| `length` | str | Tamil only: `kuril` or `nedil` |
| `coda` | str/null | Tamil only: consonant(s) after the vowel, e.g. `ம்` |
| `coda_type` | str/null | Tamil only: `sonorant`, `stop` or null |
| `weight` | str | Tamil only: `heavy` or `light` |
| `rom` | str | Tamil only: romanized syllable, used as MIDI lyric and as WORLD alignment hint |

Real example: last syllable of `tests/data/tamil_one.txt`, rendered on 2026-12-07:

```
{"t": "ணம்", "note": 62, "style": "hold", "word": "பயணம்", "wid": 3, "sidx": 2,
 "nsy": 3, "length": "kuril", "coda": "ம்", "coda_type": "sonorant",
 "weight": "heavy", "rom": "ṇam", "speed": 4, "vib_cents": 45, "vib_delay": 0.35,
 "shape": "fade", "detune_cents": 2.7, "dur_s": 0.938, "vol_db": -14.0,
 "tricks": ["drag x4 -> level 4", "fade_out"], "start_s": 2.624}
```

Line keys of the same file: `{"id": 0, "role": "male_solo", "text": "வாழ்க்கை ஒரு பயணம்", "schema": 2}`.

Extra keys when the score comes from the template engine (`--template`): line keys `section` (label), `section_id`, `tpl_line` (template line index); syllable keys `slot` (`long` / `short`) and `stress` (true on a stressed slot). `delivery{tag}.txt` is empty in that case (the fit report is printed instead).

### 5.2 Lyrics markup language

**Debug only.** The project rule is that the code decides the delivery, not hand markup (chapter 1). Markup is for testing one effect, or for checking what `fit_template.py` decided (`marked{tag}.txt` is written in this language). Read by `delivery.parse_line`. Times at bpm 80 (1 beat = 0.75 s). Speed levels: 1 = 0.25 beat, 2 = 0.5, 3 = 0.75, 4 = 1.25 beat.

| Write | Example | Effect |
|---|---|---|
| `word~` | `Hold me~ tonight` | Drag: last syllable goes to level 3 (slow) |
| `word~~` (or more) | `love~~` | Drag x2+: level 4 (hold), style hold, vibrato if >= 0.55 s, swell |
| `looove`, `heyyy` | `I looove you` | Same as a drag (extra letters, max 4); sung as "love" |
| `word*N` | `fa*4` | N fast copies (level 1), style chant, volume rises. N = 1..12 |
| `word^` | `no^` | +4 dB on that word |
| `word_` | `quiet_` | -4 dB. A `_` inside a word (`rock_n_roll`) is kept as text |
| `\|` | `I wait \| for you` | Phrase break, 0.4 beat rest |
| `word...` | `and then...` | Phrase break 0.9 beat; line counts as open |
| `.` or `...` alone | `wait ... go` | Long pause 0.9 beat |
| `,` `;` `:` | `rain, rain` | Phrase break 0.35 beat |
| `?` at line end | `are you there?` | Melody ends 2 scale steps higher |
| `!` on a word | `run!` | Auto rule: that word loud (+4 dB) |
| `[slow]` | `[slow] the night is long` | Every syllable one speed level longer |
| `[fast]` | `[fast] go go go` | Every syllable one speed level shorter |
| `[loud]` | `[loud] stand up` | Line base +5 dB |
| `[soft]` | `[soft] sleep now` | Line base -5 dB |
| `[whisper]` | `[whisper] goodnight` | Line base -8 dB, breath 0.5 (WORLD: airier, breath -22 dB) |
| blank line | | New stanza: +1 beat rest |
| `Male:` `Females :` `Male Part` | `Males : hey hey` | Role label (needs `:` or `Part`) |

Note: README.md still says `[slow]` = "x1.5 longer" and `[fast]` = "x0.7 shorter". The code (`delivery.speed_level`) now moves one speed level. The `SPEED` constant with 1.5 / 0.7 is unused.

Tamil: a drag on a Tamil word goes to the syllable chosen by `tamil.hold_index` (section 6).

Template lyrics: blocks start with a tag line `[pallavi]`, `[charanam]`, `[hook]`, `[bridge]` (also `[chorus]` = pallavi, `[verse]` = charanam, with an optional number like `[charanam 2]`). The markup above still works inside the blocks.

### 5.3 templates.json (old delivery templates)

`{"_help", "moods": {group: "space separated words"}, "templates": [...]}`. 8 mood groups: calm, love, sad, happy, power, prayer, story, street. 10 templates: lullaby, ballad, sad_slow, pop_bounce, power_chorus, hook_chant, kuthu, rap_burst, folk_story, prayer.

Each template: `id`, `name`, `bpm`, `scale`, `patterns` (3 strings: `x` = syllable slot, `X` = favourite hold slot, `|` = pause), `dynamics` per stanza (soft / normal / loud), `extra_pref`, `end_drag`, `allow_repeat`, `mood` (words), `speed` (slow / normal / fast), `profile` {`syl` [lo, hi], `repeat`, `mood` group, `energy` 0..1}. A broken or missing file prints WARN and uses the built-in list in `fit_template.py`.

Note: these are the **old** delivery templates of `fit_template.py`. They are not the same as the template engine's `*.template.json` (5.4).

Auto pick (`--template auto`): each template gets a score = `-1.0 x syl miss - 0.3 x pattern cost + 2.0 x mood share + 1.0 x repeat match + 1.0 x energy match` (`fit_template.WEIGHTS`). The highest score wins. The printed reason line looks like: `lullaby: 7 syl/line fits 6-9 range, 3 calm words, no repeats, low energy (0.10 vs 0.1)`.

### 5.3b plan JSON (`plan{tag}.json`, `plan_from_markup{tag}.json`)

Written by `fit_template.py` (`fit_song`) and by `fit_template.py --markup-to-plan FILE` (`markup_to_plan`). **No renderer reads it yet** (O6): it is a readable record of the delivery decisions.

```
{"song": {"template": "lullaby", "speed": "slow", "bpm": 66, "scale": "pentatonic",
          "lang": "en", "stanzas": 2, "reason": "lullaby: 7 syl/line fits ..."},
 "lines": [{"id": 1, "stanza": 1, "text": "...", "pattern": "xxxxxxxxXX", "slots": 10,
            "syllables": 8, "extras": 2, "surplus": 0, "tags": ["soft"],
            "words": [{"w": "sleep", "punct": "", "dur": 2, "repeat": 1, "vol": -4,
                       "pitch": "mid", "pause_after": 0.0}, ...]}]}
```

| Key | Meaning |
|---|---|
| `song.template`, `song.speed` | Template id and its speed (slow / normal / fast). `custom` + `normal` from `--markup-to-plan` |
| `song.bpm`, `song.scale`, `song.reason` | Tempo, scale, why this template (not in `--markup-to-plan` output) |
| `song.lang`, `song.stanzas` | Always `en` today; number of stanzas |
| `lines[].id`, `stanza`, `text` | Line number (1-based), stanza (1-based), text without markup |
| `pattern`, `slots`, `syllables`, `extras`, `surplus` | Chosen pattern, its slot count, sung syllables, spare slots, missing slots (fit_template only) |
| `tags` | Line tags such as `soft`, `loud` |
| `words[].w`, `punct` | Word and its punctuation |
| `words[].dur` | 1 + number of drags (`~`) |
| `words[].repeat` | Repeat count (`*N`) |
| `words[].vol` | dB offset: soft -4, normal 0, loud +4 (`VOL`); `^` / `_` add +-4 in markup_to_plan |
| `words[].pitch` | `up` (on `?`), `fall` (last word of a closed line), else `mid` |
| `words[].pause_after` | Beats of rest: 0.4 after `\|`, 0.35 after `, ; :`, else 0 |

### 5.4 template.json (template engine, schema v1)

Full spec: `docs/template_schema.md`. Validator: `lyricsmith/template_engine/schema.py` (`validate`). Made by `analyze`, read by `fit`.

A template is the **abstract skeleton** of a reference song: tempo, meter, bar grid, sections, syllable rhythm, stress, energy and the **shape** of the pitch contour. It never holds note values, absolute pitch, lyrics or audio. `validate()` rejects any key named `note notes midi pitch_hz f0 lyrics text words audio`, anywhere in the file.

Units: **bar** = bar index (inside a section, from 0). **cell** = one grid step; `grid.subdiv` cells per beat (2 = 8ths, 3 = triplets, 4 = 16ths); `cells_per_bar = beats_per_bar x subdiv`. **pos** = cell inside a bar. **len** = length in cells.

| Top-level key | Meaning |
|---|---|
| `schema`, `version` | `"lyricsmith.template"`, `1` |
| `source` | `name`, `sha1_16` (hash of the WAV), `duration_s`, `comment` |
| `tempo_bpm` | median beat spacing -> bpm (30..300) |
| `beats_per_bar` | 4 or 3 |
| `time_signature` | `"4/4"`, `"12/8"` (4 beats on a triplet grid, subdiv 3), `"6/8"` (3 beats), `"3/4"` accepted. **12/8 must have beats_per_bar 4 + subdiv 3** |
| `grid` | `subdiv`, `cells_per_bar` |
| `bars_total` | bars in the song |
| `sections` | list in time order (below) |
| `groups` | optional: ONE canonical slot pattern per repeat group (below) |
| `analysis` | tools, `downbeat_phase`, `meter_scores`, `subdiv_error`, `repeat_threshold`, `voiced_bars` (`v` / `.` per bar), `sections_from` (`auto` or `override: FILE`), `similarity` (n x n), `similarity_len_ok`, `energy_scale_db`, `warnings` |

| Section key | Meaning |
|---|---|
| `id`, `label` | 0.. in time order; `intro pallavi charanam bridge interlude outro` |
| `group` | repeat group (same number = same music) |
| `start_bar`, `bars`, `start_s`, `dur_s` | position + length |
| `energy` (0..1), `rms_db` | mean mix dB over the section's voiced bars, scaled 5th..95th percentile; sung sections >= 0.1 |
| `uses_group` | sung sections: the group whose canonical pattern fit sings |
| `vocal`, `vocal_frac` | sung section?; share of bars with voice |
| `syl_per_bar`, `density` | syllable onsets per bar / per second |
| `rhythm` | per bar `{bar, voiced, slots: [{pos, len, type: short/long/rest, stress}]}` |
| `lines` | sung phrases: `{start, end, slots, contour, range_st, rhyme}` |
| `rhyme_slots` | `{bar, pos}` where a line ends before a rest |

Slot `type`: `long` = the note lasts >= 1 beat (**L**), `short` = less (**S**), `rest` (only in `rhythm`) = >= 1 beat of silence. `stress` = strong onset (top 35 % in the section, or a fairly strong onset on beat 1). Line `contour` = pitch SHAPE: `up down flat hold arch dip`; `range_st` = range in semitones (p90 - p10, 0.5 steps, 0..12).

Group (canonical pattern): `{group, sections, bars, rhythm, lines}`. Built by `analyze.canonical_pattern()` - see chapter 10.

Real example (top of `templates/fa_fa_fa.template.json`, tracked in git):

```
"schema": "lyricsmith.template", "version": 1,
"source": {"name": "fa_fa_fa", "sha1_16": "30df7add98f58a49", "duration_s": 176.24,
           "comment": "abstract skeleton only: no notes, no lyrics, no audio"},
"tempo_bpm": 129.2, "beats_per_bar": 4, "time_signature": "12/8",
"grid": {"subdiv": 3, "cells_per_bar": 12}, "bars_total": 95,
"sections": [{"id": 0, "label": "intro", "group": 0, "start_bar": 0, "bars": 5,
              "start_s": 0.0, "dur_s": 8.52, "energy": 0.0, "rms_db": -19.7,
              "vocal": false, "vocal_frac": 0.8, ...
```

Version rule: adding an optional key = still v1. Renaming / removing a key or changing a meaning = v2.

### 5.5 Sections override json (`analyze --sections-override FILE`)

Your section map by ear replaces the automatic section guesser. Example file: `docs/sections_override.example.json` (the same content is in `my_sections.json`).

```
{"comment": "...",
 "sections": [
   {"start": "0:00",   "label": "intro"},
   {"start": "0:08.5", "label": "pallavi",  "group": 1},
   {"start": "0:23.6", "label": "charanam", "group": 2},
   {"start": "0:52.0", "label": "pallavi",  "group": 1},
   {"start": "1:09.0", "label": "charanam", "group": 3},
   {"start_bar": 45,   "label": "charanam", "group": 3},
   ...
   {"start": "2:46.8", "label": "outro"}]}
```

- `start_bar` (int), or `start` = seconds or `"m:ss.s"` (snapped to the nearest bar start).
- `label` must be one of `intro pallavi charanam bridge interlude outro`.
- `group` is optional: same number = same music; missing = automatic grouping. Override groups always win.
- If the first start is not bar 0, an intro is added. Everything else (rhythm, lines, contour, energy) is still measured.

### 5.6 expression.json (defaults)

File: `expression.json` next to `expression.py` (flag `--expr-config PATH`). Missing file or keys = built-in defaults (`expression.DEFAULTS`, same values; test `test_repo_config_matches_defaults`). Every number is clamped to `expression.LIMITS` and each `*_min <= *_max`; fixes are printed as `WARN expression: ...`. Set `"on": false` to switch one rule off.

| Block | Key = default | Allowed range (LIMITS) |
|---|---|---|
| `scoop` | on true, cents_min 30, cents_max 80, ms_min 60, ms_max 120 | cents 0-80, ms 20-120 |
| `drift` | on true, min_note_ms 300, cents_min 5, cents_max 15 | min_note_ms 300-2000, cents 0-15 |
| `jitter` | on true, cents_min 2, cents_max 5, lowpass_hz 25 | cents 0-5, lowpass 5-60 Hz |
| `vibrato` | on true, min_note_ms 400, start_frac 0.4, rate_min 5.0, rate_max 6.0, depth_cents 30, ramp_frac 0.35 | min_note_ms 400-3000, start_frac 0.4-0.9, rate 5-6 Hz, depth 0-30, ramp 0.05-0.6 |
| `glide` | on true, ms_min 40, ms_max 80 | 40-80 ms |
| `release` | on true, fall_cents_min 20, fall_cents_max 40, fall_ms 150, fade_ms 100, fade_db -12 | fall 0-40 c, fall_ms 50-300, fade_ms 20-100, fade_db -30..0 |
| `breath` | on true, min_gap_s 0.12, max_len_s 0.25, level_db -28, sample null | gap 0.05-2.0 s, len 0.05-0.4 s, level -40..-15 dB |
| `dynamics` | on true, start_db -3, peak_db 2, end_db -1.5 | each -3..3 dB |
| `humanize` | on true, ms_min 10, ms_max 25 | 0-25 ms |
| `gamaka` | step_st 2, width_frac 0.3 (used only with `--gamaka`) | step 0.5-3 st, width 0.1-0.6 |
| top level | phrase_gap_s 0.1 | - |

`breath.sample` = path to a .wav breath (relative to expression.json); `null` = filtered noise (`vocal_renderer.breath_noise`).

### 5.7 MIDI lyric format (`export.write_midi`)

Format 0, one track, 480 ticks per beat, tempo from `--bpm`, track name "LyricSmith melody". For each syllable: a lyric meta event (type 0x05; skipped for `~`), note-on at `start_s`, note-off at `start_s + dur_s x gate`. Lyric text = `rom` for Tamil (romanized, e.g. `ṇam`), else `t`. Note = score note + 12 x octave, clamped 0-127. Velocity = 40 + 80 x (vol_db + 30) / 27, so -30 dB -> 40 and -3 dB -> 120.

### 5.8 LRC format (`export.write_lrc`)

```
[ti:tamil_one.txt]
[re:LyricSmith]
[00:00.00]வாழ்க்கை ஒரு பயணம்
```

One `[mm:ss.xx]` line per sung line, at its first syllable. Markup removed (`export.clean_text`). Tamil stays in Tamil script.

### 5.9 Other outputs

- `delivery{tag}.txt`: per line `LINE n`, `INPUT :`, `OUTPUT:` (markup after rules) and `- reason` lines.
- `delivery{tag}.json` (delivery.py only): per line and per word decisions.
- `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt` (fit_template). No renderer reads the plan JSON (PROJECT_SCAN O6).
- Template engine: `templates/NAME.template.json` + `NAME.report.txt` (analyze), `<out>.fit.txt` (fit CLI; with `sing_world --template` the fit report is printed).
- Golden check: nothing in the project (runs in a temp folder).
- `tools/debug_onsets.py`: `out/debug_onsets/WORD.png` + a printed table.

## 6. Tamil front-end

![Tamil front-end](img/tamil.png)

File: `lyricsmith/tamil_prosody.py` (stdlib only; moved from `text_frontend/tamil.py` on refactor day 1, the old path is a shim). Version 0, made on 2026-12-06 in 7 commits.

### 6.1 Splitting rules (`split_aksharas`)

- Text is normalized first: Unicode NFC, ZWJ/ZWNJ removed, one space (`normalize`).
- Letters are read as units (`_units`): **V** = a vowel-bearing unit (an independent vowel like அ, or a consonant with a vowel sign like மா, or a consonant with the inherent "a" like த), **C** = a mei (consonant with pulli, like ம்) or ஃ, **X** = anything else.
- Each V starts a new syllable.
- A C after a vowel joins the syllable before it as its **coda** (அம்மா -> அம் | மா).
- C units before the first vowel of a word join forward as onset (ஸ்ரீ stays one syllable).
- Other characters (digits, Latin) are glued to the current syllable (TODO_TAMIL #9).

### 6.2 Tags (`tag`)

| Tag | Values | Rule |
|---|---|---|
| `length` | kuril / nedil | kuril = அ இ உ எ ஒ (and the inherent a). nedil = ஆ ஈ ஊ ஏ ஐ ஓ ஔ |
| `coda` | text or None | The mei(s) after the vowel |
| `coda_type` | sonorant / stop / None | sonorant = ம ன ண ங ஞ ந ல ள ழ ர ய வ. stop = க ச ட த ப ற. A multi-mei coda is "stop" if any stop is in it. Grantha (ஷ ஸ ஜ ஹ) and ஃ = None |
| `weight` | heavy / light | heavy = nedil or any coda. light = open kuril |
| `romanized` | text | ISO-15919-style, letter by letter (no sandhi, க is always k) |

### 6.3 Hold rules (`holdable`, `hold_index`)

- **heavy_coda_hold** (config `tamil_prosody.HEAVY_CODA_HOLD = True`; CLI `--heavy-coda-hold` / `--no-heavy-coda-hold` in delivery.py and sing_world.py).
- A syllable is **holdable** if it is nedil, or (only when heavy_coda_hold is on) a kuril with a sonorant coda.
- A word's drag goes to: the last syllable if holdable; else, if the last syllable is a stop-coda kuril, the nearest earlier nedil; else (open kuril) the nearest earlier holdable syllable; none -> no hold, kept short. Same word only.
- Non-holdable Tamil syllables stay at speed level 2 or less and never get hold style, vibrato or swell.
- In sing_world, a held Tamil syllable's coda uses at most the last 15 % of the note (`TAMIL_HOLD_CODA = 0.15`). English is unchanged.
- The report explains moves, e.g. "Tamil: ணம் is kuril, no holdable syllable -> kept short".
- Template engine: `fit.wants_long` uses `holdable`, so a nedil (or kuril + sonorant coda when heavy_coda_hold is on) asks for a long slot (chapter 10).
- Expression `--gamaka`: only held nedil notes get the gamaka (chapter 8).

### 6.4 Examples (real output of the Tamil front-end, run 2026-12-07)

| Word | Split | Tags per syllable (length, coda_type, weight) | Romanized | Hold on / off |
|---|---|---|---|---|
| அம்மா | அம் \| மா | அம்: kuril, sonorant, heavy. மா: nedil, -, heavy | ammā | மா / மா |
| தமிழ் | த \| மிழ் | த: kuril, -, light. மிழ்: kuril, sonorant, heavy | tamiḻ | மிழ் / none |
| பாட்டு | பாட் \| டு | பாட்: nedil, stop, heavy. டு: kuril, -, light | pāṭṭu | பாட் / பாட் |
| கண் | கண் | கண்: kuril, sonorant, heavy | kaṇ | கண் / none |
| உள்ளம் | உள் \| ளம் | உள்: kuril, sonorant, heavy. ளம்: kuril, sonorant, heavy | uḷḷam | ளம் / none |

"Hold on / off" = which syllable `hold_index` picks with heavy_coda_hold on / off. In பாட்டு the final டு is an open kuril, so the hold moves back to the nedil பாட்.

### 6.5 Tamil end-to-end check (2026-12-07)

`tests/data/tamil_one.txt` (வாழ்க்கை ஒரு பயணம்) with `ta-IN-PallaviNeural --octave 0`: 7 notes, clip 6.06 s. Range warning printed: "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (issue O4). With `--no-heavy-coda-hold` the report says ணம் "no holdable syllable -> kept short".

### 6.6 Writing Tamil lyrics files on Windows

Write and save Tamil lyrics files in **PyCharm** (UTF-8). Do not paste Tamil text into PowerShell 5 (for example with `echo` or `Set-Content`): PowerShell 5 breaks Tamil paste, and `Set-Content` uses the ANSI code page by default. Scripts read files as UTF-8 (BOM-safe). For ad-hoc `python -c` that prints Tamil, set `$env:PYTHONIOENCODING = "utf-8"` first.

## 7. Voice and audio

![Render, chain and master](img/audio.png)

All functions below are in `lyricsmith/vocal_renderer.py` and `lyricsmith/audio_mixer.py` (moved from `sing_world.py`; the old names still work through `sing_world.py`).

### 7.1 edge-tts word timing

`vocal_renderer.tts_line` sends one whole line (score words joined, markup removed) to edge-tts with `boundary="WordBoundary"`. The stream gives audio chunks and one event per word with offset and duration (100 ns units, divided by 1e7 = seconds). Audio is saved as `cache/<key>.mp3`, marks as `cache/<key>.json`, key = sha1("voice|text")[:16]. If edge-tts fails, Windows SAPI is used (no word times, warning). Default voice: `en-US-GuyNeural`.

Word borders: if the mark count equals the score word count, edge times are used (`align_words`); else words are spread by letter count (warning). Each word may run 30 ms into the next gap. Touching borders move to the quietest frame within +-30 ms (`snap_spans`).

### 7.2 WORLD resynthesis

- Analysis (`analyse`): `harvest` (f0 60-400 Hz, 5 ms frames) -> `stonemask` -> `cheaptrick` (spectral envelope sp) -> `d4c` (aperiodicity ap). Cached as `cache/<key>_world.npz`.
- **Kept** from speech: the spectral envelope (the vowel and consonant sounds = the words) and the aperiodicity (noise parts), and the real speed of consonants.
- **Replaced**: f0 (the speaking melody is thrown away), vowel length (time map), loudness, voicing inside vowel cores.
- Synthesis (`synth_line`): `pw.synthesize(f0, sp, ap, 44100, 5.0)`, one call per line, so a line is legato.

### 7.3 Vowel-core stretch

- Features per frame (`features`): low-band energy, vowel strength (300-3500 Hz minus a low-band penalty), spectral flux, flatness.
- Syllable split (`split_syllables`): find vowel peaks (`find_nuclei`), cut between them so consonants go to the syllable that spells them (`cut_between`); fallback cut in the lowest valley.
- Vowel core (`vowel_core`): grow from the peak while within 7 dB (`CORE_DROP_DB`), flux < 6, flatness < 0.5, min 15 ms.
- Time map (`map_syllable`): output frames = dur_s x gate x 200. Consonants keep speed x1.0 (may shrink to x0.3, never more than x1.3 = `CONS_CAP`). The core fills the rest. Long holds: 85 % of the time walks through the first 70 % of the core, the end plays the closing sound late. Small envelope drift keeps long vowels alive.
- With `--onset-fix on` (default) the onset consonant is **not** time-mapped at all: it is copied frame by frame (chapter 9). `map_syllable` then maps only the vowel part.

### 7.4 Pitch, vibrato, glide

- `note_midi`: note + 12 x octave + detune; scoop and fall bends.
- `transition`: pitch moves in the last 60 ms before the next vowel core (on the consonant), at least 40 ms. With `glide_from` (a jump of 3+ semitones): 80 ms slide, may go into the first third of the next vowel. Cosine shape (`bridge`).
- `add_vibrato`: only on cores with `vib_cents`; starts at `vib_delay` x duration, 0.2 s fade-in, depth grows 60 % -> 100 %, rate 5.5 Hz +- 0.3 random per note, 20 ms fade-out.
- Global drift: random, smoothed, about 1.5 cents.
- Extra: edge air (more breath at note edges), shimmer (+-0.35 dB at 3-6 Hz on notes >= 0.3 s), breath noise before lines after a gap >= 0.3 s (level -28 dB below the voice peak, whisper -22 dB).
- With `--expression on` (default) the old `add_vibrato` and the old +-1.5 cent global drift are **not** used: `pitch_curve_expr` + `expression.pitch_parts` replace them (chapter 8). Score `vib_cents` and `glide_from` at word starts are then ignored.

### 7.5 Vocal chain (`vocal_chain`), in order

| Step | Setting |
|---|---|
| High-pass | 80 Hz, 2nd-order Butterworth |
| Peaking EQ | +2 dB at 3 kHz, Q 1 |
| De-esser | 6-8 kHz band, threshold -30 dB, max cut 6 dB, attack 1 ms, release 40 ms |
| Compressor | threshold -18 dB, ratio 3:1, attack 5 ms, release 80 ms (1 ms blocks) |
| Normalize | peak 0.9 |
| Plate reverb | Freeverb style: pre-delay 20 ms, high-pass 200 Hz into reverb, 8 combs (feedback 0.84, damp 0.3), 4 all-passes, right channel +23 samples, about 1.2 s decay, 15 % wet |

### 7.6 Backing (only with `--backing`)

`audio_mixer.backing_audio`: one chord per bar (4 beats) chosen by `pick_chords` (triad that covers the most sung time, pop progression bonus, last bar = home chord). Pad (3 notes), bass on beats 1 and 3, drums: ballad = kick 1, snare 3, hat each beat; pop = kicks 1+3, snares 2+4, 8th hats; none = no drums.
With `--template` on a non-4/4 template (e.g. 12/8), main warns: "--backing plays straight 4/4 bars".

### 7.7 Mix and master (`master`)

1. Backing gain so backing loudness = voice loudness - 3 dB.
2. Gain to **-14.0 LUFS** (BS.1770-4: K-weighting, 400 ms blocks, 75 % overlap, -70 LUFS absolute gate, -10 LU relative gate).
3. `limit`: lookahead 5 ms limiter on the **true peak** (4x oversampled), ceiling **-1.0 dBTP**, up to 4 passes + final trim.
4. Loudness checked again and topped up (up to 3 passes, within 0.1 LU).
5. Output: 24-bit stereo 44.1 kHz WAV (`write_wav24`), MP3 320 kbit/s via ffmpeg (`write_mp3`), MIDI and LRC.

## 8. Expression rules

File: `expression.py` (303 lines) + `expression.json`. Used by `vocal_renderer.pitch_curve_expr`, `plan_line` / `plan_line_fix` and `render_world`. Committed in `c5428e8` (2026-12-07, "expression phase A").

- **Switch:** `--expression on` (default) / `off`. Off = none of this runs and the old random draws stay the same, so the WAV is **byte-identical** to the old output (checked: tamil_listen5 sha 5B00F8E0... before and after, PROJECT_SCAN section 10).
- **Settings:** `--expr-config PATH` (default `expression.json`); values in section 5.6.
- **Random numbers:** own stream `np.random.default_rng([seed, 0xE5])`, so the same `--seed` gives the same WAV.
- **Phrase:** a run of notes in a line. A new phrase starts after a time gap >= 0.1 s (`phrase_gap_s`; that is where `|` or `...` put a pause).
- **Where it lives:** scoop, release and gamaka go into the note before the bridges; drift, jitter and vibrato are added on top. With the onset fix on, all of them start at the **vowel onset** (not at the consonant).

| # | Rule | What it does | Values (default, allowed) | Flag / key |
|---|---|---|---|---|
| 1 | Scoop | Word-start notes start below the note and rise to it with a cosine. Not on a repeated note, not inside a word (the glide does that). | -30..-80 cents, over 60-120 ms (cents 0-80, ms 20-120) | `scoop` |
| 2 | Drift | Notes longer than 300 ms get a smoothed random walk, 0 at the note edges. | peak 5-15 cents (0-15) | `drift` |
| 3 | Jitter | Whole line: noise low-passed at 25 Hz. | peak 2-5 cents (0-5) | `jitter` |
| 4 | Late vibrato | Notes > 400 ms: starts at 40 % of the note, rate 5-6 Hz, depth 0 -> 30 cents over 35 % of the note, 20 ms tail fade. Replaces `add_vibrato`. | depth 0-30 c, rate 5-6 Hz, start 0.4-0.9 | `vibrato` |
| 5 | Glide | Inside a word: 40-80 ms cosine slide, ends up to half a glide inside the next vowel core. New word: pitch moves only on the consonant gap (max 60 ms), never in the core. Consonants and rests hold the previous note. | 40-80 ms | `glide` |
| 6 | Release | Phrase-end note falls over the last 150 ms of its core; the last 100 ms fade to -12 dB. | fall 20-40 c (0-40), fall 150 ms (50-300), fade 100 ms (20-100), -12 dB (-30..0) | `release` |
| 7 | Breath | Before each phrase inside a line after a gap >= 0.12 s: length gap - 40 ms (max 250 ms), -28 dB below the voice peak, ends 20 ms before the phrase. `breath.sample` wav if set, else noise. Line breaths (`add_breaths`) as before. | gap >= 0.12 s, max 0.25 s (0.05-0.4), -28 dB (-40..-15) | `breath` |
| 8 | Dynamics | Per phrase: -3 dB at the start -> +2 dB in the middle -> -1.5 dB at the end (sin^2 halves). | each -3..+3 dB | `dynamics` |
| 9 | Humanize | Each note start moves +-10..25 ms (random sign). Joined notes: the border moves; shift <= 30 % of the notes; line end kept; no overlap. Render only: score, MIDI and LRC keep the score times. | 10-25 ms (0-25) | `humanize` |
| 10 | Gamaka v0 | Held nedil notes (`style` hold + `length` nedil): one +2 semitone raised-cosine up-and-back, centred, 30 % of the core. | step 2 st (0.5-3), width 0.3 (0.1-0.6) | `--gamaka` flag + `gamaka` block |

`--gamaka` without `--expression on` prints "WARN --gamaka ignored: needs --expression on".

Measured A/B (PROJECT_SCAN section 10, out\ab_expr, tamil_listen5, PallaviNeural, `--octave -1`, bpm 80, seed 1): with expression on: scoops 13, drifts 33, vibratos 16, glides 18, releases 5, breaths 4, phrases 5, shifted notes 33; -14.0 LUFS, -1.0 dBTP; the same command twice gives the same sha. `--gamaka`: 2 held nedil notes got it. Judged by ear only (no metric yet).

## 9. Onset fix

![Onset fix](img/onset.png)

Code: `lyricsmith/vocal_renderer.py` (`onset_consonant` :374, `map_syllable_fix` :394, `consonant_leads` :403, `smooth_cuts` :423, `cons_glide` :443, `plan_line_fix` :648). Commit `89bf2ae` (2026-12-07). WORLD path only; the mix chain is untouched.

### 9.1 Why word starts sounded bad before

Diagnosis with `tools/debug_onsets.py` on `tests/data/tamil_listen5.txt` (5 words, 11 syllables, 80 bpm), from PROJECT_SCAN changelog:

- The onset consonant was played **on** the beat, so the vowel started **63 ms late** on average (up to **120 ms** on மா, மி). Real singers start the consonant before the beat (old issue O7).
- The scoop and the pitch move landed 30-60 ms after the beat, **inside the consonant**.
- The consonant time scale was 1.00 at 80 bpm (not squashed there).
- `edge_air` added +0.10 aperiodicity on consonants (more noise at the word start).

### 9.2 What the fix does (`--onset-fix on`, default)

| Step (function) | Rule | Number |
|---|---|---|
| Consonant protect (`onset_consonant`) | Find the onset consonant: frames from the syllable start that are unvoiced/noisy, or voiced murmur (m n l r y v zh) more than 7 dB below the vowel peak. A syllable whose romanized text starts with a vowel has none. | min 30 ms (`CONS_MIN` 6 frames), max 120 ms (`CONS_MAX` 24 frames), `MURMUR_DB` 7 |
| 1:1 copy (`map_syllable_fix`) | Consonant frames are copied unchanged: no time scale, no interpolation, own aperiodicity and voicing. Only the vowel part goes through `map_syllable`. | - |
| Pre-beat lead (`consonant_leads`) | The consonant is placed **before** the note start, so the vowel starts on the beat. The lead uses the rest before the note first, then at most half of the previous note (which gets shorter). A line never starts before 0 s. | lead <= consonant length, **<= 120 ms** |
| Voiced-consonant glide into the note (`cons_glide`) | On a voiced onset consonant the f0 is a cosine path from the previous note into the new one, arriving at the vowel onset (owner choice "glide into note"). | - |
| Vowel-start scoop (`plan_line_fix`) | Expression "cores" start at the vowel onset, so the scoop, vibrato, drift and bridges anchor there, not at the consonant. | - |
| Crossfades (`smooth_cuts`) | 10 ms crossfade of log-spectrum and aperiodicity at every cut where the source frame jumps. | `XF` = 2 frames each side (2 x 5 ms) |
| Edge air (`edge_air`) | Extra breathiness only from the vowel onset, not on the consonant. | - |

`--onset-fix off` (or `render_world(..., onset_fix=False)`) keeps the old path, byte-identical. The golden check runs with `--onset-fix off` and still prints SAME.

### 9.3 Result

A/B `out\ab_onset\on.wav` / `off.wav` (PROJECT_SCAN): voiced 99 % both, -14 LUFS; eval_voice pitch error median 7.6 cents (on) vs 6.3 cents (off). The number is a little worse because `eval_voice` measures from the beat and the scoop now starts there. Judge by ear. Tests: `tests/test_onset.py`, 11/11 pass (chapter 12).

Debug a word: `.venv311\Scripts\python.exe tools\debug_onsets.py --words மா,மி` -> table + `out\debug_onsets\WORD.png`.

## 10. Template engine

![Template engine](img/template.png)

Package: `lyricsmith/template_engine/` (`analyze.py`, `fit.py`, `schema.py`). Commits `68152b7`, `84eb6c7`, `762e672` (2026-12-07). Schema: `docs/template_schema.md` and section 5.4.

### 10.1 Copyright rule: skeleton only

- A template keeps only the **skeleton**: tempo, meter, bar grid, sections, syllable slots (short / long / rest + stress), contour **shapes**, ranges in semitones, energy.
- It **never** stores note values, absolute pitch, lyrics or audio. `schema.validate()` refuses keys named `note notes midi pitch_hz f0 lyrics text words audio` anywhere in the file, and `fit` refuses an invalid template.
- Contours are relative to the phrase median (`analyze.contour`); `fit` writes a **new** melody from shape + range + scale + seed. There are no notes to copy (test `test_fit_has_no_reference_notes_path`).
- Reference songs live in `refs/` (**private**, git-ignored); Demucs stems live in `cache/stems/` (git-ignored). Never commit them.
- `templates/fa_fa_fa.template.json` is tracked in git (abstract, no notes / lyrics); its `.report.txt` is git-ignored.

**Copyright note for the whole project (also for PLAN v4):**

- Learn **statistics** from songs (how often a syllable is held, where pauses fall, slot lengths). Never copy a melody, and never store a song's notes or lyrics as a pattern.
- Use **legal audio only**: your own recordings, songs you own or have the right to analyse, or datasets whose licence allows it. Check and write down every dataset licence before use.
- **No voice cloning without permission.** A singer's voice is only used as a target voice with that person's written OK.
- No scraping of copyrighted lyrics or audio. Reference audio, stems and pattern files made from them stay private (git-ignored).

### 10.2 analyze: reference WAV -> template.json

Run in `.venv311` with `requirements-template.txt` installed (torch CPU, demucs, librosa, torchcrepe).

| Step | What happens | Function |
|---|---|---|
| 1. Vocal split | Demucs `htdemucs` on CPU -> vocals + accompaniment; stems cached in `cache/stems/<sha16>/` (first run about 3-5 min per 3-min song). `--no-demucs` = analyse the mix. | `split_vocals` |
| 2. Beat grid | librosa beat tracking (`--bpm-hint`), then 4 vs 3 beats per bar and the downbeat phase from low-band onset accents + chord change per beat. | `beats_and_bars` |
| 3. Grid | 2 / 3 / 4 cells per beat by quantize error vs chance (`--subdiv auto`). 4 beats on a triplet grid = **12/8**. | `pick_subdiv`, `cell_grid` |
| 4. Pitch | torchcrepe tiny (viterbi), fallback pyin (`--pitch`). | `pitch_track` |
| 5. Voice gate | A frame is sung when crepe confidence > 0.6 AND the stem is within 30 dB of its loud level. A bar is voiced when its sung share >= 0.5 x the median share AND its level >= loud bar level - 12 dB; 3-bar median. Unvoiced bars in sung sections become full-bar rests (removes Demucs bleed). | `bar_voicing` |
| 6. Sections | Chroma + MFCC per bar -> self-similarity -> novelty peaks + vocal on/off; split above 16 bars. Or `--sections-override FILE`. | `bar_features`, `ssm`, `novelty`, `segment`, `load_override` |
| 7. Repeat groups | Pair score = mean bar similarity at the best shift -2..+2 bars, best of both directions (symmetric); length ratio outside 0.6-1.67 = 0. Average-linkage merge while the mean >= threshold (`--repeat-threshold`, default max(0.85, 85th percentile)). The full matrix is printed. | `seg_similarity`, `sim_matrix`, `group_segments` |
| 8. Labels | Instrumental: intro / interlude / outro. Sung: pallavi = most repeated group; singletons <= 8 bars = bridge; others charanam. **Guesses** - check by ear. | `label_segments` |
| 9. Syllable slots | Vocal onsets quantized to cells; a note lasts until the next onset or until the gate closes; `long` = >= 1 beat; rests >= 1 beat; stress = top 35 % onset strength (or strong on beat 1). | `vocal_events`, `notes_on_grid`, `bar_rests` |
| 10. Lines | Cut at rests or after about 2 bars / 16 slots. | `split_lines` |
| 11. Contour shapes | Per line: `up down flat hold arch dip` + range in semitones (relative). | `contour` |
| 12. Canonical pattern | ONE slot pattern per repeat group (10.3). | `canonical_pattern` |
| 13. Energy | Mean mix dB over voiced bars, scaled 5th..95th percentile; sung sections >= 0.1. | `analyze` |
| 14. Write | Validate, write template.json + report (tempo, meter, section table, similarity matrix, group patterns, notes). | `validate`, `make_report` |

Measured (PROJECT_SCAN): `refs\fa_fa_fa.wav` (176 s): tempo 129.2, 4 beats per bar, triplet grid -> **12/8**, 95 bars, 6.16 syllables per bar; with the voice gate 12 sections (bars 0, 39, 89-94 rest, new 6-bar outro). Analyze takes about 60 s with cached stems.

### 10.3 Canonical pattern per repeat group

Repeats of a group (e.g. every pallavi) should sing the **same** rhythm. `canonical_pattern()` aligns the repeats bar by bar (bar k of every repeat). Per bar:

- slot count = the **median** count of the repeats;
- positions = the most voted cells (votes on neighbour cells only break ties, then the earlier cell);
- len = median, cut at the next slot; stress = **majority**;
- line breaks = strict majority of the repeats; lines > 16 slots are cut at the best-voted break, lines < 3 slots join the line before;
- contour = the most common shape over the repeats, range = median.

Stored as `template.groups[]`; each sung section points to it with `uses_group`. `fit` sings the group lines, so every repeat is identical (fa_fa_fa with the override: pallavi x4 identical slots + notes). The report has a "GROUP PATTERNS" block and "uses group N canonical".

### 10.4 fit: template + lyrics -> score.json

| Rule | Detail |
|---|---|
| Blocks -> sections | `[pallavi] [charanam] [hook] [bridge]` blocks map to sections by label; a repeat group reuses its block; lyric line k -> template line k (looped when there are more lyric lines, with a warning). A missing label -> sung on charanam / pallavi sections (warning). |
| Syllables | From `delivery.build_score` per block (markup, auto rules, Tamil tags). |
| DP (syllables -> slots) | `align`: a syllables on b slots (one side is 1), max 4. A long syllable on a short slot costs 1.0, or **3.0** when the slot is shorter than **0.25 s** (`MIN_LONG_S`). |
| Nedil -> long slot | `wants_long` = Tamil `holdable` (nedil, or kuril + sonorant coda when heavy_coda_hold is on). |
| Merge | A long syllable on a slot < 0.25 s takes the next slot too; the kuril that loses its slot moves into the rest after the line (up to **2 cells**, `MAX_REST_SLOTS`, 0.6 cost each) or shares a slot when there is no rest. Otherwise the template rhythm is kept. |
| Warnings | "line N: 14 syllables, slot fits 10-12" (outside +-20 %, `TOL`); "N long syllable(s) still on short slots (...): no room to merge"; "section looped xN"; "not sung (no matching template section left)". A repeated block warns once. |
| Melody | NEW, from contour + range + scale + seed (`line_degrees`, `snap`); same group + line = same tune; long syllables and line ends on chord tones, last note home; then `squeeze_notes`. |
| Tempo | `round(tempo_bpm)` or `--bpm`. Volume from section energy + stress. |
| Layout | `--layout compact` (default): sung sections until every lyric block is used, instrumental = 1 bar rest. `full`: the whole template timeline. |

Measured (PROJECT_SCAN): fit + render of `tests\data\tamil_template.txt` (2 sections, expression on): 23 syllables, render 2.7 s, eval_voice pitch error median 4.2 cents, voiced 100 % (voice-only render).

### 10.5 Commands

```
.venv311\Scripts\python.exe -m lyricsmith.template_engine.analyze refs\fa_fa_fa.wav -o templates\fa_fa_fa.template.json --sections-override my_sections.json
.venv311\Scripts\python.exe -m lyricsmith.template_engine.fit --template templates\fa_fa_fa.template.json --lyrics songs\ta_amma.txt -o score_amma.json
.venv311\Scripts\python.exe sing_world.py --lyrics songs\ta_amma.txt --template templates\fa_fa_fa.template.json --voice ta-IN-PallaviNeural --octave 0 --tag _amma
```

`-m` needs the project folder as the current folder (or on PYTHONPATH).

## 11. How to run

### 11.1 Setup from zero (Windows, PowerShell, no admin)

```
py -3.11 -m venv .venv311
.venv311\Scripts\python.exe -m pip install -r requirements.txt
.venv311\Scripts\python.exe -m pip install -r requirements-template.txt   (only for template analyze)
winget install Gyan.FFmpeg          (optional, for MP3; open a NEW terminal after)
ffmpeg -version
```

Python 3.11 is needed because `pyworld` has no Python 3.14 Windows wheel. edge-tts needs internet the first time a line is sung; after that `cache/` is used. The old `.venv` (Python 3.14) runs the non-WORLD scripts (make_song, delivery, fit_template, template fit).

For this guide only (not used by the project): reportlab 5.1.3, matplotlib 3.11.2, uharfbuzz 0.57.0, pymupdf 2.2 (`docs/requirements-docs.txt`).

**Windows notes:** outputs go to the **current folder**: run from `out\` with `..\script.py` so the project root stays clean. Write Tamil lyrics files in **PyCharm** - PowerShell 5 breaks Tamil paste. PowerShell 5.1 has no `&&`: use `cmdA; if ($?) { cmdB }`.

### 11.1b Which venv runs what (checked 2026-12-08)

| Script | .venv311 (Python 3.11) | .venv (Python 3.14) |
|---|---|---|
| `sing_world.py`, `python -m lyricsmith.main` | **yes - BEST VOICE** | no (needs pyworld) |
| `sing_voice.py` | yes, WORLD shifter (better) | yes, phase vocoder fallback |
| `fit_template.py` (+ `--sing`) | yes (WORLD shifter) | yes (vocoder) |
| `delivery.py`, `make_song.py`, `export.py` | yes | yes |
| `python -m lyricsmith.template_engine.fit` | yes | yes |
| `python -m lyricsmith.template_engine.analyze` | yes (needs `requirements-template.txt`) | no |
| `eval_voice.py`, `tools/check_golden.py`, `tools/debug_onsets.py` | yes | no |
| `docs/build_guide.py` (this PDF) | yes | no |

The delivery path in both venvs (run from `out\`):

```
..\.venv311\Scripts\python.exe ..\fit_template.py --list
..\.venv311\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --template auto --tag _f1
..\.venv311\Scripts\python.exe ..\sing_voice.py --lyrics marked_f1.txt --auto off --bpm 66 --scale pentatonic --tag _f1
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics marked_f1.txt --auto off --bpm 66 --scale pentatonic --tag _f1
..\.venv311\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --sing --tag _f2
..\.venv311\Scripts\python.exe ..\fit_template.py --markup-to-plan marked_f1.txt
..\.venv\Scripts\python.exe ..\fit_template.py --lyrics ..\sing.txt --sing --shifter vocoder --tag _f3
..\.venv\Scripts\python.exe ..\delivery.py --lyrics ..\sing.txt --bpm 80 --tag _s1
..\.venv\Scripts\python.exe ..\make_song.py --lyrics ..\japan.txt --bpm 90 --tag _x
```

Use the `--bpm` and `--scale` that `fit_template.py` prints in its "sing it:" line (above: the `lullaby` template picked for sing.txt = 66 bpm, pentatonic). All lines above were run on 2026-12-08 and finished with exit code 0.

### 11.2 sing_world.py / python -m lyricsmith.main (best renderer, .venv311 only)

Both commands take the same flags (`lyricsmith/main.py:28`).

| Flag | Default | Meaning | Example |
|---|---|---|---|
| `--lyrics PATH` | sing.txt | Lyrics file | `--lyrics ..\sing.txt` |
| `--bpm N` | 80 (with `--template`: template tempo) | Tempo; with `--template` it overrides the template tempo | `--bpm 70` |
| `--scale` | minor | minor / major / pentatonic | `--scale major` |
| `--seed N` | 1 | Random seed (wiggle, detune, drift, vibrato, breath, expression) | `--seed 7` |
| `--tag STR` | "" | Output name suffix | `--tag _w1` |
| `--auto on/off` | on | Auto rules | `--auto off` |
| `--voice NAME` | en-US-GuyNeural | edge-tts voice; `list` or `list:en-US` prints voices | `--voice ta-IN-PallaviNeural` |
| `--backing` | off | Add chords, bass, drums | `--backing` |
| `--beat` | ballad | pop / ballad / none | `--beat pop` |
| `--formant X` | 0.0 | -0.15..0.15, darker / brighter (clipped) | `--formant 0.05` |
| `--octave N` | -1 | Octave shift of the score (-1 = male range) | `--octave 0` |
| `--wiggle X` | 0.2 | Chance a note moves one scale step (0 = off) | `--wiggle 0` |
| `--split-test "w1 w2"` | - | Print syllable splits, no song | `--split-test "moonlight little"` |
| `--dump-syllables` | - | Print syllable rows, no audio | `--dump-syllables` |
| `--heavy-coda-hold` / `--no-heavy-coda-hold` | on | Tamil kuril + sonorant coda may hold | `--no-heavy-coda-hold` |
| `--expression on/off` | on | Expression phase A rules (chapter 8); off = old output exactly | `--expression off` |
| `--gamaka` | off | Gamaka on held nedil notes (needs expression on) | `--gamaka` |
| `--expr-config PATH` | expression.json | Expression settings file | `--expr-config my_expr.json` |
| `--onset-fix on/off` | on | Onset fix (chapter 9); off = old output exactly | `--onset-fix off` |
| `--template PATH` | - | Fit the lyrics into a template.json (chapter 10) | `--template templates\fa_fa_fa.template.json` |
| `--layout` | compact | With `--template`: compact / full | `--layout full` |

Writes `sing_world{tag}.wav/.mp3/.mid/.lrc`, `score{tag}.json`, `delivery{tag}.txt`. Prints sung range, expression counts, render time, sample peak, true peak, LUFS, warnings.

### 11.3 Template engine commands

| Command | Flags |
|---|---|
| `python -m lyricsmith.template_engine.analyze WAV` | `-o/--out PATH` (required), `--report PATH`, `--bpm-hint F`, `--no-demucs`, `--pitch crepe/pyin`, `--subdiv auto/2/3/4`, `--repeat-threshold F`, `--sections-override FILE` |
| `python -m lyricsmith.template_engine.fit` | `--template PATH` (required), `--lyrics PATH` (required), `-o/--out` (score.json), `--seed 1`, `--scale`, `--layout compact/full`, `--auto on/off`, `--bpm N`, `--report PATH` (default `<out>.fit.txt`) |

### 11.4 Other scripts

| Script | Flags | Writes |
|---|---|---|
| `make_song.py` | `--lyrics` (lyrics.txt) `--bpm` (90) `--scale` `--seed` `--plain` (all tricks off) `--off a,b` (tricks off) `--tag` `--beat` (pop) `--no-backing` `--stems` | `score{tag}.json`, `preview{tag}.wav` (+ stems) |
| `delivery.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--backing` `--beat` `--wiggle` `--dump-syllables` `--heavy-coda-hold/--no-heavy-coda-hold` | `score`, `delivery.txt/.json`, `preview.wav` |
| `sing_voice.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--engine edge/sapi/espeak` `--voice` `--shift N` `--depth X` `--backing` `--beat` `--list-voices` `--shifter auto/vocoder/world` `--wiggle` | `sing{tag}.wav`, `score`, `delivery.txt` |
| `fit_template.py` | `--lyrics` `--template auto/<id>` `--list` `--markup-to-plan FILE` `--bpm` `--scale` `--seed` `--tag` `--sing` `--engine` `--voice` `--shift` `--depth` `--backing` `--beat` `--shifter` | `plan`, `marked`, `fit` (+ `sing` with `--sing`) |
| `export.py` | `score` (positional) `--bpm` (80) `--octave` (0) | `.mid` + `.lrc` next to the json |
| `eval_voice.py` | `wav score` (positional) `--octave` (-1) `--frames a,b` `--voice` | prints one result line |
| `config.py` | none | prints which keys are set (never values) |
| `tools/check_golden.py` | `--make` (rewrite golden; only on purpose) | prints SAME / DIFFERENT |
| `tools/debug_onsets.py` | `--words W1,W2` `--lyrics FILE` `--out DIR` (out\debug_onsets) `--octave N` (-1) | table + PNGs |

### 11.5 Examples

One English line:

```
cd out
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\sing.txt --bpm 80 --tag _w1
..\.venv311\Scripts\python.exe ..\eval_voice.py sing_world_w1.wav score_w1.json
```

One Tamil line:

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_one.txt --voice ta-IN-PallaviNeural --octave 0 --tag _ta1
```

A/B test of the Tamil hold rule (on vs off):

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --heavy-coda-hold --tag _on
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --no-heavy-coda-hold --tag _off
```

See the syllables without audio: `... sing_world.py --lyrics ..\tests\data\tamil_one.txt --dump-syllables`.

Play: `(New-Object Media.SoundPlayer "$PWD\sing_world_w1.wav").PlaySync()` or `start sing_world_w1.wav`.

Expression and onset fix A/B (both are on by default):

```
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --tag _on
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --expression off --onset-fix off --tag _old
..\.venv311\Scripts\python.exe ..\sing_world.py --lyrics ..\tests\data\tamil_listen5.txt --voice ta-IN-PallaviNeural --octave 0 --gamaka --tag _gam
```

Own lyrics into a template (see 10.5).

## 12. Tests

Run each file with `.venv311\Scripts\python.exe tests\<file>.py` and the golden check with `.venv311\Scripts\python.exe tools\check_golden.py`.

**Result on 2026-12-08 (this guide, HEAD 528b9d8), run from a scratch folder:**

| File | Tests | .venv311 (3.11) | .venv (3.14): passed / of those SKIP (no pyworld) |
|---|---|---|---|
| `tests/test_basic.py` | 30 | 30/30 passed | 30/30, 4 SKIP |
| `tests/test_tamil.py` | 16 | 16/16 passed | 16/16, 1 SKIP |
| `tests/test_expression.py` | 18 | 18/18 passed | 18/18, 4 SKIP |
| `tests/test_template.py` | 21 | 21/21 passed | 21/21, 2 SKIP |
| `tests/test_onset.py` | 11 | 11/11 passed | 11/11, 11 SKIP |
| **Total** | **96** | **96/96 passed**, no SKIP | **96/96, 22 SKIP** (74 really run, 0 fail) |
| `tools/check_golden.py` | - | **SAME** | not run (needs pyworld) |

A SKIP counts as "passed" in the tiny runner. So in .venv, read the SKIP count too.

### 12.1 Golden check

`tools/check_golden.py` runs `sing_world.py` on `tests/data/tamil_one.txt` (ta-IN-PallaviNeural, `--octave 0`, `--seed 1`, `--backing`, `--onset-fix off`) in a temp folder. It compares `score.json` field by field with `golden/score.json` and the SHA-256 of the wav, mid, lrc and delivery.txt with `golden/hashes.json`. Output: **SAME** or **DIFFERENT** (+ the first 10 differences). `--make` rewrites `golden/` - only when a change of output is intended. It needs the edge-tts clip in `cache/`. Run it after every refactor step. Git tag `v1-working` = the pipeline before refactor day 1.

### 12.2 test_basic.py (30)

| Test | Checks |
|---|---|
| `test_parse_lines_and_stanzas` | Lines and stanza numbers from blank lines |
| `test_label_regex` | Role labels need `:` or `Part` |
| `test_syllables` | English syllable splits (moon\|light, lit\|tle ...) |
| `test_bom_file` | UTF-8 BOM file reads correctly |
| `test_closed_rule` | Open / closed line rule |
| `test_empty_lyrics_clean_exit` | Empty lyrics exit cleanly |
| `test_empty_score_no_crash` | Renderers return silence for an empty score |
| `test_tamil_line_no_crash` | Tamil line through make_song and the sine voice |
| `test_score_fields` | sing.txt: 12 lines, required keys, volume range, start times in order |
| `test_wiggle_flag` | wiggle 0 = no wiggled notes, wiggle 1 = some |
| `test_stanza_gap` | Extra rest between stanzas |
| `test_markup_underscore_and_soft` | `_` soft vs inner `_` kept |
| `test_rms_norm_equal_loudness` | Word clips get equal RMS |
| `test_split_by_silence_three_words` | Cut at quiet gaps |
| `test_word_spans_from_marks` | Word spans from edge marks |
| `test_pick_voice_single` | One voice per song, .env fallback |
| `test_templates_json_same_as_builtin` | templates.json equals built-in list |
| `test_templates_json_fallback` | Broken json -> built-in list + WARN |
| `test_song_features_hook` | Song features of hook.txt |
| `test_auto_pick_and_override` | Auto template pick and `--template` override |
| `test_midi_and_lrc` | MIDI notes/velocity and LRC lines |
| `test_speed_levels` | Only the 4 speed lengths are used |
| `test_pitch_window` | Melody within centre +-4 semitones |
| `test_hold_vowel_len` | Vowel loop makes the clip long enough |
| `test_stretch_cap` | Stretch never more than 3x |
| `test_world_shift` | WORLD pitch shift hits the target |
| `test_render_short_line_sine` | Sine render of one line |
| `test_lufs_ebu_sine` | 1 kHz -23 dBFS sine reads -23.0 LUFS |
| `test_true_peak_limiter` | Limiter keeps true peak at -1 dBTP |
| `test_render_short_line_world` | One real line through WORLD (needs cache) |

### 12.3 test_tamil.py (16)

| Test | Checks |
|---|---|
| `test_gold_splits_and_tags` | 15 hand-checked words: split + length + coda_type + weight + romanized |
| `test_vowel_and_coda_fields` | Vowel and coda fields of tags |
| `test_normalize_keeps_markup` | Normalize keeps `~ *N ^ _ \| [tags]` |
| `test_hold_index_rules` | Hold index for nedil / stop coda / open kuril / on-off |
| `test_dataset_has_20_lines` | tamil_lines.txt has 20 lyric lines |
| `test_no_open_kuril_stretched` | Open kuril never stretched |
| `test_stop_coda_kuril_never_holds` | Stop-coda kuril never holds |
| `test_sonorant_kuril_holds_only_when_on` | heavy_coda_hold on vs off |
| `test_thamizh_line_end` | தமிழ் at a line end |
| `test_paattu_hold_moves_to_nedil` | பாட்டு: hold moves to பாட் |
| `test_score_fields_schema` | schema 2 keys on Tamil notes |
| `test_mixed_and_english_lines` | Mixed line `love அம்மா`; English lines get no Tamil keys |
| `test_old_score_still_exports` | Old v1 score exports MIDI |
| `test_midi_romanized_lrc_tamil` | MIDI lyric = rom, LRC = Tamil script |
| `test_dump_syllables_text` | `--dump-syllables` text rows |
| `test_world_borders_match_aksharas` | WORLD gives one segment per akshara (needs cache) |

### 12.4 test_expression.py (18)

| Test | Checks |
|---|---|
| `test_config_defaults_when_missing` | Missing expression.json -> defaults |
| `test_config_clamps_out_of_range` | Values outside LIMITS are clamped |
| `test_repo_config_matches_defaults` | expression.json = built-in defaults |
| `test_scoop_limits` | Scoop depth and length inside limits |
| `test_drift_limits` | Drift inside limits |
| `test_jitter_limits` | Jitter inside limits |
| `test_vibrato_late_and_limited` | Vibrato starts late, depth limited |
| `test_release_only_phrase_end` | Release only on phrase-end notes |
| `test_gamaka_only_with_flag_on_held_nedil` | Gamaka only with `--gamaka`, only on held nedil |
| `test_glide_inside_word_not_at_word_start` | Glide inside a word, not at a word start |
| `test_dynamics_and_fade_limits` | Phrase dynamics and fade inside limits |
| `test_humanize_limits_and_order` | Shifts inside limits, notes stay in order |
| `test_breath_marks_and_fallback` | Breath marks; noise fallback without a sample |
| `test_breath_marks_from_markup_pause` | `\|` / `...` pause gives a phrase breath |
| `test_same_seed_same_curves` | Same seed = same curves |
| `test_expression_off_pitch_is_old` | Off = old pitch curve (golden json) |
| `test_expression_off_render_is_old` | Off = old render (sha) |
| `test_expression_on_render_differs_and_repeats` | On differs from off and repeats exactly |

### 12.5 test_template.py (21)

No audio, no network, no real song: a tiny **synthetic** template.

| Test | Checks |
|---|---|
| `test_schema_tiny_template_valid` | The synthetic template is valid |
| `test_schema_rejects_bad_values` | Bad values are reported |
| `test_schema_forbids_notes_and_lyrics` | note / lyrics keys are refused |
| `test_schema_wrong_version` | Wrong version is refused |
| `test_fit_two_sections_tamil` | Two Tamil sections fit |
| `test_fit_nedil_gets_long_kuril_short` | Nedil on long slots, kuril on short |
| `test_fit_deterministic_and_seeded` | Same seed = same score; new seed = new melody |
| `test_fit_too_long_line_warns` | Too many syllables -> warning |
| `test_fit_full_layout_reuses_pallavi_block` | `--layout full` reuses the pallavi block |
| `test_fit_has_no_reference_notes_path` | fit works from shapes only (no notes in the template) |
| `test_dp_merges_and_splits` | DP merges and splits slots |
| `test_nedil_merges_slot_and_kuril_moves_into_rest` | Nedil takes the next slot, kuril moves into the rest |
| `test_nedil_merges_even_without_rest` | Merge without a rest |
| `test_rhythm_kept_when_nothing_to_fix` | Equal counts, open kurils: one syllable per slot |
| `test_schema_12_8` | 12/8 rule (4 beats + subdiv 3) |
| `test_sections_override_loader` | Override file loader (adds intro) |
| `test_bar_voicing_marks_silent_bars_rest` | Silent bars become rests |
| `test_two_repeats_of_a_group_sing_identical_slots` | Repeats of a group sing identical slots |
| `test_schema_uses_group_must_exist` | `uses_group` must exist |
| `test_canonical_pattern_median_and_majority` | Median slot count, majority stress |
| `test_main_cli_template_flag_dump` | `sing_world.py --template ... --dump-syllables` (no TTS) |

### 12.6 test_onset.py (11)

| Test | Checks |
|---|---|
| `test_unvoiced_onset_found` | Unvoiced onset consonant found |
| `test_nasal_murmur_counted` | Nasal murmur counts as consonant |
| `test_short_consonant_gets_minimum_but_not_past_core` | Min 30 ms, never into the vowel core |
| `test_consonant_cap_120ms` | Max 120 ms |
| `test_vowel_start_has_no_consonant` | Vowel-initial syllable: no consonant |
| `test_consonant_frames_copied_exactly` | 1:1 copy of consonant frames |
| `test_leads_rules` | Lead rules (rest first, half of the previous note, >= 0 s) |
| `test_smooth_cuts_only_at_jumps` | Crossfade only at source jumps |
| `test_cons_glide_arrives_at_vowel` | Glide reaches the note at vowel onset |
| `test_onset_off_render_is_old` | Off = old render |
| `test_onset_on_render_differs_and_repeats` | On differs and repeats exactly |

## 13. Numbers

### 13.1 Measured for the previous guide (2026-12-07, `eval_voice.py`, before expression / onset fix)

| Render | Notes | Pitch error (median) | Offset-removed | Voiced | Sample peak | True peak | Loudness | Render time | Length |
|---|---|---|---|---|---|---|---|---|---|
| English: "A little cat with eyes so bright," Guy, bpm 80, octave -1 | 7 | 3.8 cents | 3.4 cents | 96 % | -1.0 dBFS | -1.0 dBTP | -14.0 LUFS | 1.0 s (script), 3.4 s wall | 5.88 s |
| Tamil: tamil_one.txt, Pallavi, octave 0, hold on | 7 | 1.3 cents | 1.1 cents | 100 % | -4.1 dBFS | -4.1 dBTP | -14.0 LUFS | 1.1 s (script), 3.4 s wall | 6.06 s |
| Tamil, `--no-heavy-coda-hold` | 7 | 1.2 cents | 1.9 cents | 100 % | -4.0 dBFS | -4.0 dBTP | -14.0 LUFS | 3.3 s wall | unknown |

Render time printed by the script; both lines were already in `cache/` (so no download). "Wall" = whole command incl. Python start. MP3 files were written (ffmpeg works now).

### 13.2 From project files (not re-run)

| Number | Value | Source |
|---|---|---|
| sing.txt full song (99 notes) pitch error | 2.1 cents, voiced 99 %, -1.0 dBTP, -14.0 LUFS | PROJECT_SCAN section 10 (2026-12-05) |
| japan.txt | 1.5 cents / 99 % | FIX_REPORT / VOICE_NOTES |
| Old renderer sing_voice (edge) | 1735 cents error, 393 offset-removed, 87 % voiced | VOICE_NOTES (2026-12-04, old meter) |
| sing.txt render time from cache | 10.7 s for a 56 s song | PROJECT_SCAN (2026-12-05) |
| sing_voice note error after one-voice fix | median 1.76 -> 0.38 semitones | PROJECT_SCAN changelog (2026-12-06) |
| Tamil held ணம் coda share | 32 % -> 15 % after the cap | PROJECT_SCAN section 10 |
| Listener clarity (7 of 10 understand lyrics) | **unknown** - no listener results in the repo | - |
| Render time of a fresh (uncached) line | **unknown** - not measured | - |
| Expression on, tamil_listen5 | scoops 13, drifts 33, vibratos 16, glides 18, releases 5, breaths 4; -14.0 LUFS, -1.0 dBTP | PROJECT_SCAN section 10 |
| Onset fix A/B (on / off) | pitch error 7.6 / 6.3 cents, voiced 99 % / 99 %, -14 LUFS | PROJECT_SCAN changelog (89bf2ae) |
| Vowel delay after the beat before the onset fix | mean 63 ms, max 120 ms | PROJECT_SCAN changelog (debug_onsets) |
| Template analyze fa_fa_fa | 129.2 bpm, 12/8, 95 bars, 12 sections, 6.16 syl/bar, ~60 s with cached stems | PROJECT_SCAN changelog |
| Template fit + render tamil_template.txt | 23 syllables, 2.7 s render, 4.2 cents, voiced 100 % | PROJECT_SCAN changelog |
| Demucs CPU first run | about 3-5 min per 3-min song | requirements-template.txt |

Not re-measured for this guide: a fresh `eval_voice` run with expression + onset fix on the guide's two reference lines (**unknown**).

## 14. Git history

Branch: `main`. HEAD: `528b9d8`. 37 commits in total. Tag `v1-working` (on `8a5f981`). Working tree before this guide v2.0: clean. Git root is the parent folder.

Last commits, grouped (newest group first):

**Guide v1 (2026-12-07)**

- `528b9d8` "8:02_12/07/26": guide .md/.pdf, build_guide.py, flowcharts (docs only, no code change)

**Onset fix (2026-12-07)**

- `89bf2ae` onset fix: consonant protect, pre-beat lead, vowel-start scoop, crossfades

**Template engine v0 (2026-12-07)**

- `762e672` canonical pattern per repeat group, energy on voiced bars, similarity matrix
- `84eb6c7` fixes: voice gate, nedil merge, 12/8, sections override
- `68152b7` analyze reference WAV -> abstract template, fit lyrics into it
- `1c2c8f4` gitignore: refs, stems, template reports

**Refactor day 1 (2026-12-07)**

- `c2ab230` docs: refactor day 1 in PROJECT_SCAN + CLAUDE.md
- `d77aca2` lyricsmith/main.py runs the pipeline; sing_world.py is a thin wrapper
- `4302c4a` move WORLD vocal rendering to lyricsmith/vocal_renderer.py
- `72a924d` move backing, vocal chain, loudness and writers to lyricsmith/audio_mixer.py
- `040b113` move scale/note/speed-level helpers to lyricsmith/melody_generator.py
- `fcee28f` move stanza/line-end rules to lyricsmith/song_structure.py
- `5ae9aaa` move lyrics parsing to lyricsmith/lyrics_parser.py
- `58bb62e` move text_frontend/tamil.py -> lyricsmith/tamil_prosody.py (old path re-exports)
- `4ec4ace` lyricsmith package skeleton + template_engine stub
- `0d77557` golden reference run + tools/check_golden.py

**Expression phase A (2026-12-07)**

- `8a5f981` docs: CLAUDE.md file map, flags, test count (tag `v1-working`)
- `35a3f38` docs: expression phase A in PROJECT_SCAN + CLAUDE.md
- `c5428e8` expression.py + expression.json, --expression, --gamaka, --expr-config, test_expression (18)
- `8134ab6` baseline before expression phase A (guide docs, songs/, mine.txt)

**Tamil front-end v0 (2026-12-06)**

- `0f701a2` step 7: TODO_TAMIL.md, PROJECT_SCAN, CLAUDE.md (previous guide was built here)
- `7d6115a` step 6: held Tamil coda capped to last 15 %
- `2934aa6` step 5: tests/test_tamil.py + tests/data
- `815125a` step 4: `--dump-syllables`, `--heavy-coda-hold`
- `e831f22` step 3: hold rules, schema 2 keys, rom for MIDI + WORLD alignment
- `0c645ad` step 2: parser hook (Tamil words -> aksharas)
- `81686f9` step 1: text_frontend/tamil.py

**One voice + templates + speed levels (2026-12-06)**

- `9eeac1d` baseline: one-voice, templates, speed levels (pre-Tamil)

**Fix round 2026-12-05 (end)**

- `205a25e` "8:54_12/05/26"
- `4a4a2a1` final: fix report, voice notes, how-it-works, CLAUDE.md
- `3aa2266` phase 4: repo hygiene (untrack outputs/zips/.idea, pinned requirements, README, tests)

Older (not in the last 30): `a17db5f` phase 3, `e9007d5` phase 2, `3437714` phase 1, `554b605` phase 0, `4336c29`, `bce7c0d`. The "phase 0-4" in those messages is the fix-round plan, not the PLAN v4 phases of chapter 16.

## 15. Known issues and open items

### 15.1 Main issues now

| Issue | What we know | Source |
|---|---|---|
| **Drag choice feels wrong** | Which syllable is dragged, held or sung fast is still chosen by hand-written rules (`delivery.auto_decide`, `fit_template.fit_line` priorities: last word, emotion words, longest content word, favourite `X` slots). It often drags the wrong word. Fix = PLAN v4 phases 1-3 (learn it from song patterns). | owner report (2026-12-08) |
| **Voice not yet attractive** | Words are clear-ish, but the sound is not pleasant to listen to yet (milestone M4 fails now). Fix = PLAN v4 phase 7 (real singing model). | owner report (2026-12-08) |
| Robotic base voice | Still a speaking TTS voice re-pitched by WORLD: speech timbre, no singer's formant (O1). Expression + onset fix help the movement, not the timbre. | PROJECT_SCAN 11 O1 |
| Fast-tempo consonant spill | **Not measured in the repo.** The onset fix leads consonants before the beat using the rest, then up to half of the previous note; at 80 bpm the consonant time scale was 1.00. At fast tempos the consonant (max 120 ms) may take a large part of a short previous note. Owner-reported; check with `tools/debug_onsets.py` at a fast bpm. | owner report; `consonant_leads` |
| Auto section labels are guesses | pallavi = most repeated group, singletons <= 8 bars = bridge; downbeat phase, 4/4 vs 12/8 vs 6/8, voiced-bar thresholds tuned on one song. Fix with `--sections-override`. | PROJECT_SCAN 11 O16 |
| htdemucs weights licence | **Not verified** in the repo which licence covers the weights. Trained by Meta on MUSDB18-HQ (non-commercial research licence) + internal data. Treat as non-commercial until checked. Weights and stems are never shipped. | requirements-template.txt |
| 400 Hz range warning (female voice) | `check_range` warns when the sung range leaves 75-400 Hz (`F0_LO`, `F0_HI`). Fine for male voices; with a female voice at `--octave 0` it warns too early, e.g. "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (Pallavi). Warning only. Fix idea: range per voice gender. | PROJECT_SCAN 11 O4 |

### 15.2 TODO_TAMIL.md (all 14 items, none decided yet)

| # | Case | Example | What v0 does today |
|---|---|---|---|
| 1 | ஐ / ஔ as diphthongs: one long vowel or a glide? | ஐந்து, ஔவை | nedil, one syllable, may hold |
| 2 | ai shortened when not word-initial | மாலை, கை | nedil (not shortened) |
| 3 | Word-final half-length u after a stop | பாட்டு, காற்று, அன்பு | normal open kuril: never stretched, hold moves back |
| 4 | Coda type of grantha meis and ஃ | புஷ்பம், எஃகு | coda_type None: heavy but never holds |
| 5 | Multi-mei coda type | வாழ்க், மலர்ந் | "stop" if any stop is in it |
| 6 | Open-kuril fallback: nearest earlier heavy vs stop-coda kuril | லக்ஷ்மி, விளக்கு | nearest earlier holdable (never a stop-coda kuril) |
| 7 | Moving the hold across words | தமிழ் என் மொழி | same word only: kept short |
| 8 | Other word-initial clusters | ப்ரியா, ஸ்டார் | every mei before the first vowel attaches forward |
| 9 | Digits / Latin / stray signs inside a Tamil word | 2கண், loveஅம்மா | glued to the current syllable |
| 10 | Tamil function / emotion / sound word lists | என், ஒரு, அன்பு | English lists only |
| 11 | Edge WordBoundary marks for Tamil | all | tamil_one.txt matched; other lines not checked |
| 12 | Short (not held) kuril + long coda | ணம் with hold off: 76 % of the note is coda | not capped. Should short notes get a cap too? |
| 13 | Romanizer: no sandhi / voicing | பயணம் -> payaṇam | letter by letter, MIDI + alignment only |
| 14 | Female voice range warning (O4) | ta-IN-PallaviNeural --octave 0 | warning only |

### 15.3 TODO / FIXME in code

A search for TODO, FIXME, XXX and HACK in the .py files found only template pattern strings ("xxxx") in `fit_template.py` and references to TODO_TAMIL.md in `lyricsmith/tamil_prosody.py`. No open code TODOs.

### 15.4 Other open problems (PROJECT_SCAN section 11)

| Id | Problem |
|---|---|
| O2 | Syllable cuts are acoustic + spelling, not phonemes |
| O3 | "Note life" (drift, shimmer, edge air, expression) not measurable; judged by ear |
| O5 | Word count mismatch TTS vs score -> words spread by letter count (numbers, abbreviations) |
| O6 | plan JSON of `fit_template.py` is never rendered; `fit_template --sing` uses the old sing_voice renderer |
| O7 | Onset consonants on the beat - **fixed** by the onset fix (chapter 9) |
| O8 | Roles stored but one voice sings all; "shout"/"chant" style unused |
| O9 | make_song.py scores cannot be sung by sing_world (no word ids) |
| O10 | edge-tts is an unofficial client and may stop working; SAPI fallback has no word times |
| O12 | No edit loop: cannot load an edited score.json into sing_world |
| O13 | Tanglish words read by an English voice; no Tamil word lists for auto rules |
| O14 | Old git commits still contain wav/zip (needs a history rewrite) |
| O15 | `.env.example` contents not verified (read blocked) - **unknown** |
| K11 | A last line with no words means no line gets the "final line" rules |
| P2 | `config.load_env()` is called only by `sing_voice.pick_voice`; sing_world does not use `.env` |
| Template | Legato / melisma = one slot; a nedil stays on a short slot only when the line has no room to merge (warning); `--backing` plays straight 4/4 bars on 12/8 templates |
| Docs | README `[slow]`/`[fast]` text is out of date (section 5.2). PROJECT_SCAN O16 says templates are not committed; git now tracks `templates/fa_fa_fa.template.json` |

## 16. Roadmap: PLAN v4

PLAN v4 is the owner's plan (**plan only** unless ticked). A box is ticked only when the repo has proof. Goal of the plan: the code learns from real song patterns which syllables are fast, normal, slow or hold (chapter 1, core rule).

### 16.1 Phases

**Phase 0 - Decisions**

- [x] Python version: 3.11 for heavy / ML work (`.venv311`, pyworld, torch CPU); 3.14 `.venv` only for light scripts. Proof: both venvs exist, `requirements.txt`.
- [ ] GPU: GTX 1650 4 GB is in the PC (PROJECT_SCAN), but no CUDA torch is installed and no decision is written down.
- [ ] Data source for patterns (which songs / files, which licence): not decided in the repo.

**Phase 1 - UltraStar / KAR pattern extractor** (**planned**)

- [ ] Read UltraStar `.txt` and karaoke `.kar` (MIDI with lyrics) files that you may legally use.
- [ ] Turn each sung syllable into a row: length in beats, held or not, position in line, pause after.

**Phase 2 - SQLite pattern database** (**planned**)

- [ ] One SQLite file (Python's built-in `sqlite3`, no new library) in `patterns/` (folder exists, empty).
- [ ] Tables for songs (source + licence), lines and syllables. Statistics only, no melodies.

**Phase 3 - Features + learned speed model + nearest pattern match** (**planned**)

- [ ] Features per syllable: stress, vowel length, word type, position, punctuation, line length.
- [ ] A small learned model picks speed level 1-4, replacing `delivery.auto_decide` behind a new flag (old flags stay).
- [ ] Nearest-pattern match: find the stored line most like the new line and copy its speed shape.
- Today instead: hand rules (`auto_decide`) + 10 hand-made templates (`templates.json`).

**Phase 4 - mp3 analysis in .venv311**

- [x] Demucs vocal split (`template_engine/analyze.py`, CPU, `cache/stems/`).
- [x] pYIN pitch: `analyze --pitch pyin` (default is torchcrepe; pyin is also the fallback).
- [ ] Forced alignment with the **known lyrics** (which syllable is sung when): not in the code. analyze finds onsets only, without lyrics.
- [ ] mp3 input: analyze reads files with soundfile; only WAV is used and tested so far.

**Phase 5 - Optional LLM meaning features** (**planned**)

- [ ] Ask an LLM which words carry the meaning or emotion, as extra features for phase 3. Key only from an environment variable. Optional: the pipeline must work without it.

**Phase 6 - Tamil**

- [x] Tamil front-end v0: aksharas, kuril / nedil, coda, hold rules (`lyricsmith/tamil_prosody.py`, 16 tests).
- [x] ta-IN edge voices work (`--voice ta-IN-PallaviNeural`).
- [ ] 14 open grammar cases (TODO_TAMIL.md, 15.2).
- [ ] Tanglish helper, Tamil word lists for auto rules (O13).
- [ ] Native speaker approval (milestone M6).

**Phase 7 - Better singing voice** (**planned**)

- [ ] Try DiffSinger or ACE-Step (separate venv, check model + weights licence, check it fits a 4 GB GPU or CPU).
- [ ] Keep the WORLD renderer as the fallback.

### 16.2 Milestones M1-M9

Status as given by the owner (2026-12-08), with a note where the repo says something different.

| # | Milestone | Status | Note from the repo |
|---|---|---|---|
| M1 | Runs on my PC | **Done** | 96/96 tests pass in .venv311, golden SAME (chapter 12) |
| M2 | Words clear: 3 of 4 listeners understand every word | Open | No listener results in the repo yet |
| M3 | Delivery matches intent, speeds learned from patterns | Open | Speeds come from rules today (PLAN v4 phases 1-3) |
| M4 | Attractive sound: average rating 7/10 on 10 songs | Open - **fails now** | No ratings stored in the repo |
| M5 | Learned speed model beats hand rules on my rating | Open | No learned model yet (phase 3) |
| M6 | Tamil and Tanglish sung right (native speaker approves) | Not started | Tamil v0 exists; no approval yet |
| M7 | Edit loop works (manual markup, debug only) | **Done** | Edit `marked_X.txt`, then sing it with `--auto off` (2.1). Loading an edited `score.json` (`--score`) is **not** in the code (O12) |
| M8 | Clean project: CLAUDE.md, README, requirements, tests pass, old outputs moved to `old/` | Partly done | Docs, requirements and tests exist; there is no `old/` folder yet and old `marked_*`, `fit_*`, `plan_*`, `delivery_*` outputs still sit in the project root (git-ignored) |
| M9 | One command: lyrics in, good mp3 out (a friend makes a song alone) | Far | `sing_world.py` already writes an mp3 in one command, but the sound is not "good" yet (M4) |

## 17. Next steps

In PLAN v4 order. Nothing here is started in the repo.

1. **Phase 0:** write down the decisions: data source + its licence, GPU yes / no, Python 3.11 for ML.
2. **Phase 1:** a small UltraStar `.txt` reader first (plain text, easy), with a test on one legal file.
3. **Phase 2:** store the rows in `patterns/patterns.sqlite` (git-ignored if it holds data from other people's songs).
4. **Phase 3:** count how often each syllable type is held. Compare the counts with `auto_decide`, then try a learned model behind a new flag.
5. **Listener tests** for M2 and M4: write the scores into a file in the repo.
6. **M8 clean-up:** move old outputs into `old/` (outputs only, no code).

## 18. Glossary

| Word | Simple meaning |
|---|---|
| akshara | One Tamil written syllable unit, e.g. அம், மா. LyricSmith sings one note per akshara. |
| uyir | A Tamil vowel letter (அ, ஆ ...). |
| mei | A Tamil consonant with pulli (ம், க்): no vowel. |
| uyirmei | A consonant + vowel letter, e.g. மா = ம் + ஆ. |
| kuril | Short Tamil vowel: அ இ உ எ ஒ. |
| nedil | Long Tamil vowel: ஆ ஈ ஊ ஏ ஐ ஓ ஔ. |
| coda | Consonant(s) after the vowel in a syllable (the ம் in அம்). |
| sonorant / stop | Coda that can ring (ம ன ண ...) / coda that closes the sound (க ட ப ...). |
| WORLD vocoder | A tool that splits a voice into pitch (f0), spectral envelope (vowel colour) and aperiodicity (noise), and rebuilds it. `pyworld` is its Python version. |
| F0 | Fundamental frequency = the pitch of the voice in Hz. |
| cents | 1/100 of a semitone. Below about 5 cents is hard to hear. |
| LUFS | Loudness unit (BS.1770). Streaming services aim near -14 LUFS. |
| dBTP | Decibels true peak: the real peak between samples. -1 dBTP is a safe ceiling. |
| vibrato | A regular small pitch wobble on a long note (here 5.5 Hz, 35-45 cents). |
| glide | A smooth slide from one note to the next (portamento, `glide_from`). |
| MIDI | A file of notes (number, start, length, loudness), here with lyrics. |
| LRC | A lyric file with time stamps `[mm:ss.xx]` for karaoke-style display. |
| TTS | Text to speech. Here edge-tts (Microsoft online voices) or Windows SAPI. |
| SVS | Singing voice synthesis: a model that sings from notes + lyrics (e.g. DiffSinger). Not used yet. |
| RVC | Retrieval-based Voice Conversion: changes one voice into another. Not used yet. |
| template | The abstract skeleton of a reference song (template.json): tempo, bars, sections, slots, contour shapes, energy. No notes, no lyrics. |
| slot | One place for a syllable in the template rhythm: position + length in cells, short / long, stress. |
| canonical pattern | The ONE slot pattern of a repeat group (median slot count, most voted positions, majority stress), so every repeat sings the same rhythm. |
| repeat group | Sections that sound alike (same music), e.g. every pallavi. Found by bar similarity or set by `--sections-override`. |
| contour | The shape of a phrase's pitch: up, down, flat, hold, arch, dip (+ range in semitones). Not the notes. |
| 12/8 | A meter with 4 beats per bar, each beat split in 3 (triplet feel): 12 cells per bar. |
| onset | The consonant(s) before the vowel in a syllable (the m in "ma"). The onset fix plays it before the beat. |
| crossfade | A short overlap where one sound fades out while the next fades in; here 10 ms at every WORLD cut. |
| Demucs | Meta's music source separation model (`htdemucs`): splits a song into vocals and accompaniment. Code MIT; weights licence not verified. |
| CREPE | A neural pitch tracker; `torchcrepe` is its PyTorch version (MIT, weights bundled). Used by analyze. |
| DiffSinger / ACE-Step | Open singing-voice models (sing from notes + lyrics). PLAN v4 phase 7; not in the repo; licence to be checked. |
| UltraStar / KAR | Karaoke file formats with notes + syllable timing (UltraStar `.txt`, `.kar` = MIDI with lyrics). PLAN v4 phase 1 reads them. |
| pYIN | A classic pitch tracker (librosa). `analyze --pitch pyin`. |
| forced alignment | Finding exactly when each known lyric syllable is sung in a recording. PLAN v4 phase 4; not in the code. |
| gamaka | A Carnatic pitch ornament; here v0: one up-and-back step on a held nedil note (`--gamaka`). |
| golden check | A saved reference run; after a code change the new output must be the SAME. |

## 19. Change log of this guide

| Date | Version | Changes |
|---|---|---|
| 2026-12-08 | 2.0 | Purpose + core rule (code decides speeds, markup = debug only). New 1.1 Current state. New 2.1 Delivery path + flowchart (`img/delivery.png`). File map marks old / unused files and the old `Documentation/` PDFs. New 5.3b plan JSON + auto-pick formula. Markup marked debug only. New 11.1b venv table + delivery-path commands. Tests re-run in both venvs (12). Copyright note for the whole project (10.1). Owner-reported problems added (15.1). Chapter 16 is now PLAN v4 (phases 0-7 as checklists) + milestones M1-M9; old Phase A-D table and Seed-VC next steps removed. Cover shows the guide version. Git info updated to `528b9d8`. |
| 2026-12-07 | 1.x | Guide at `89bf2ae`: expression, onset fix, template engine, refactor day 1 (previous build = `LyricSmith_Guide_prev.pdf`). |
