# LyricSmith - Complete Project Guide

Source of this guide: the code, files and git history at commit `0f701a2` (branch `main`), plus commands run on 2026-12-07. If something could not be checked, it says **unknown**.

## 1. What LyricSmith is

LyricSmith turns written lyrics into a sung voice. It is a Python project. It uses rules, templates and a text-to-speech (TTS) voice. It does not use a trained AI singing model yet.

**What goes in:** a plain text file with lyrics. English, Tamil script, or a mix. You can add small marks to the text, like `love~~` (hold this word) or `fa*4` (repeat fast).

**What comes out:** a sung vocal as a WAV file (24-bit stereo, 44.1 kHz), an MP3 (if ffmpeg is installed), a MIDI file with the melody and lyrics, an LRC lyric file, a `score.json` with every note, and a text report that explains every decision.

**How, in one breath:** the program reads the lyrics, cuts words into syllables, decides where to pause, slow down, hold or get louder, and writes a melody. Then a Microsoft neural voice (edge-tts) speaks each line. The WORLD vocoder takes that speech apart, throws away the speaking pitch, stretches only the vowels, and puts the new melody in. A vocal chain (EQ, de-esser, compressor, reverb) and a master stage (loudness -14 LUFS, peak limit -1 dBTP) finish the sound.

**Why it exists:** to sing Tamil and English songs from text, with clear words, on a normal Windows PC, without a singing dataset or GPU. Tamil support is new (version 0, 2026-12-06): Tamil words are split into aksharas (Tamil syllables) and only long or heavy syllables are allowed to hold a long note.

**Who it is for:** the owner, who is learning. Every step is a rule you can read in the code.

## 2. How it works - big picture

![Full pipeline](img/pipeline.png)

| Stage | What happens | File and function |
|---|---|---|
| 1. Read lyrics | Open the text file (BOM-safe), stop cleanly if empty | `make_song.py` `read_lyrics` |
| 2. Parse | Lines, stanzas (blank line), role labels (`Male:`), Tamil text normalized | `make_song.py` `parse`, `line_info`; `text_frontend/tamil.py` `normalize` |
| 3. Markup | Read `~ *N ^ _ \| ... [slow] [fast] [soft] [loud] [whisper]` | `delivery.py` `parse_line` |
| 4. Open / closed line | Does the line sound finished? | `make_song.py` `is_closed` |
| 5. Auto rules | Drag line ends, slow key words, repeat runs, loud on `!`, rise on `?` | `delivery.py` `auto_decide` |
| 6. Syllables | English: spelling rules. Tamil: aksharas + tags | `make_song.py` `syllables`; `tamil.py` `split_aksharas`, `tag` |
| 7. Tamil hold rules | Which syllable may hold a long note | `tamil.py` `holdable`, `hold_index` (called in `delivery.build_score`) |
| 8. Melody rules | Arch per phrase, landing note, wiggle, squeeze to +-4 semitones | `delivery.py` `build_score`, `squeeze_notes` |
| 9. Timing + volume + tricks | 4 speed levels, dB per syllable, vibrato, swell, fade, glide | `delivery.py` `speed_level`, `build_score` |
| 10. score.json | One entry per syllable (schema 2) | `sing_world.py` main writes `score{tag}.json` |
| 11. TTS | edge-tts says each whole line + word times (cached) | `sing_world.py` `tts_line`, `_edge` |
| 12. WORLD analysis | f0 + spectral envelope + aperiodicity | `sing_world.py` `analyse` |
| 13. Word and syllable split | Word borders, vowel peaks, vowel cores | `align_words`, `snap_spans`, `split_syllables`, `vowel_core` |
| 14. Time map + new pitch | Only vowel cores stretch; new pitch from the score | `map_syllable`, `pitch_curve`, `add_vibrato` |
| 15. WORLD synthesis | One synthesis per line | `synth_line`, `render_line`, `render_world` |
| 16. Breaths | Breath noise before lines after a gap | `add_breaths`, `breath_noise` |
| 17. Vocal chain | HP, EQ, de-ess, compressor, plate reverb | `vocal_chain` |
| 18. Backing (optional) | Pad chords, bass, drums | `make_song.py` `backing_audio`, `pick_chords` |
| 19. Master | Balance, -14 LUFS, true-peak limit -1 dBTP | `sing_world.py` `master`, `limit`, `lufs` |
| 20. Write files | WAV, MP3, MIDI, LRC | `write_wav24`, `write_mp3`; `export.py` `write_midi`, `write_lrc` |

There are also two older renderers. `make_song.py` makes a sine "robot" preview. `sing_voice.py` cuts TTS speech into words and bends them with a phase vocoder (or WORLD). `sing_world.py` is the best renderer.

## 3. Folder and file map

### 3.1 Tree (no venvs, no `out/`, no `cache/` contents)

```
Project_LyricSmith/              (git root is the PARENT folder)
  make_song.py         parser, syllables, sine voice, backing, helpers
  delivery.py          markup + auto rules -> score + report
  sing_world.py        BEST renderer: TTS -> WORLD -> chain -> master
  sing_voice.py        OLD renderer: TTS words + phase vocoder
  fit_template.py      templates, auto pick, fit lyrics, markup -> plan
  export.py            score -> .mid + .lrc
  eval_voice.py        measure a wav against its score
  config.py            tiny .env loader
  text_frontend/
    __init__.py        package marker
    tamil.py           Tamil front-end v0
  tests/
    test_basic.py      30 tests
    test_tamil.py      16 tests
    data/
      tamil_lines.txt    20 Tamil test lines (21 lines in file)
      tamil_listen5.txt  5 lines for a listener test
      tamil_one.txt      1 line: வாழ்க்கை ஒரு பயணம்
  templates.json       10 templates + 8 mood word lists
  sing.txt cat.txt hook.txt japan.txt lyrics.txt soft.txt angry.txt   sample lyrics
  mine.txt             sample lyrics (untracked, not in git)
  requirements.txt     pinned packages for .venv311
  README.md  CLAUDE.md  PROJECT_SCAN.txt  TODO_TAMIL.md
  HOW_IT_WORKS.txt  VOICE_NOTES.txt  FIX_REPORT.txt
  .gitignore  .env.example  .claude/settings.json
  Documentation/       LyricSmith_Easy_Guide.pdf, LyricSmith_Project_Scan.pdf (older PDFs)
  docs/                PROJECT_SCAN_2026-12-04_old.txt, THIS guide + build_guide.py
  cache/               edge-tts mp3 + word times + WORLD npz (196 files, 247 MB, git-ignored)
  out/                 renders (135 files, 188 MB, git-ignored)
  patterns/ reference_song/ voices/ files/ files3/   empty folders
  old outputs in root  score*.json, preview*.wav, sing_*.wav, plan_*.json, marked_*.txt,
                       fit_*.txt, delivery_*.*, files.zip, "files (1).zip", files3.zip (git-ignored)
```

### 3.2 Every file: purpose, who calls it, what it calls

| File | Purpose | Called by | Calls / imports |
|---|---|---|---|
| `make_song.py` (570 lines) | Shared parser + syllables + sine preview + backing. Also its own CLI (v2 sine song). | delivery, sing_world, sing_voice, fit_template, tests | `text_frontend.tamil`, numpy |
| `delivery.py` (428) | Markup + auto rules -> score + report. The main score builder. Own CLI writes a sine preview. | sing_world, sing_voice, fit_template, tests | make_song, tamil, numpy |
| `sing_world.py` (933) | Best renderer: edge-tts line -> WORLD -> new pitch/timing -> vocal chain -> master -> WAV/MP3/MIDI/LRC. | user (CLI), eval_voice, sing_voice (WORLD shifter), tests | make_song, delivery, export, tamil, pyworld, scipy, edge-tts, soundfile, ffmpeg |
| `sing_voice.py` (543) | Old renderer: one voice, edge line cut into words, phase vocoder or WORLD per clip. | user (CLI), fit_template `--sing`, tests | make_song, delivery, config, sing_world (optional), edge-tts, SAPI, espeak |
| `fit_template.py` (508) | 10 delivery templates, auto pick by song features, writes marked lyrics + plan JSON. | user (CLI), tests | make_song, delivery, sing_voice, templates.json |
| `export.py` (121) | Score -> MIDI (lyrics + notes) and LRC. | sing_world, user (CLI), tests | stdlib only |
| `eval_voice.py` (85) | Measures a WAV against its score: pitch error, voiced %, peak, true peak, LUFS, frame report. | user (CLI) | sing_world, pyworld, scipy |
| `config.py` (43) | Loads `.env` into environment variables. | sing_voice `pick_voice` | stdlib |
| `text_frontend/tamil.py` (158) | Tamil normalize, akshara split, tags, romanizer, hold rules. | make_song, delivery, sing_world, tests | stdlib (re, unicodedata) |
| `text_frontend/__init__.py` (1) | Package marker. | - | - |
| `tests/test_basic.py` (333) | 30 plain-assert tests. | user | make_song, delivery, export, sing_world, sing_voice, fit_template |
| `tests/test_tamil.py` (211) | 16 Tamil tests. | user | make_song, delivery, export, tamil, sing_world |
| `templates.json` | Editable templates + moods (data). | fit_template `load_templates` | - |
| `requirements.txt` | Pinned packages + license notes. | pip | - |
| `PROJECT_SCAN.txt` | Full reference ("single source of truth"). Some line numbers in it are older than the code. | people | - |
| `TODO_TAMIL.md` | 14 Tamil cases not guessed in v0. | people | - |
| `HOW_IT_WORKS.txt`, `VOICE_NOTES.txt`, `FIX_REPORT.txt` | Explanations, results, the 2026-12-05 fix round. | people | - |
| `README.md`, `CLAUDE.md` | Setup + run; context for Claude sessions. | people | - |
| `.env.example`, `.env` | Key names / secrets. Not opened for this guide (blocked by `.claude/settings.json` deny rule). Contents **unknown**. | config.py | - |
| Sample lyrics `*.txt` | sing.txt = main test poem (12 lines, 3 stanzas). soft.txt and angry.txt have a UTF-8 BOM. lyrics.txt has Male/Males labels + Tanglish. | user | - |

## 4. File-by-file deep dive

Every function found by a Python `ast` scan of each file (216 definitions in total, 9 code files + 2 test files). There are **no classes** in the project. "Called from" lists real call sites as `file:line function`. "main" means the `if __name__ == "__main__"` block. A function is marked **DEAD CODE** when no call was found anywhere (checked again with grep).

Dead code found:

- `fit_template.py:120 to_json` - never called. PROJECT_SCAN says it is a manual helper to regenerate templates.json.
- `text_frontend/tamil.py:155 dump_word` - never called (delivery `dump_syllables` is used instead).
- Constant `delivery.py:30 SPEED` - never read (comment says "kept for reference").

### 4.1 `make_song.py` (23 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `utf8_console` :37 | `-` | nothing | Sets the console to UTF-8 so Tamil text prints without a crash. | `delivery.py:400 main`, `fit_template.py:448 main`, `make_song.py:546 main`, `sing_voice.py:522 main` (+2 more) |
| `read_lyrics` :46 | `path` | list of parsed lines | Opens the lyrics file (BOM-safe) and parses it. Stops with a clear message if the file is missing or empty. | `delivery.py:401 main`, `fit_template.py:459 main`, `make_song.py:551 main`, `sing_voice.py:525 main` (+3 more) |
| `require_notes` :57 | `score, path=''` | nothing (may exit) | Stops the program if the score has no syllables at all. | `delivery.py:404 main`, `make_song.py:552 main`, `sing_voice.py:527 main`, `sing_world.py:905 main` |
| `end_punct` :62 | `text` | punctuation string | Finds the punctuation at the end of a line, ignoring markup. | `make_song.py:194 annotate` |
| `is_closed` :69 | `punct, k, final=False` | True / False | Shared rule: does the line sound finished? Final line, . ! ? = closed; ... , ; = open; no punctuation alternates. | `delivery.py:229 build_score`, `fit_template.py:307 fit_song`, `fit_template.py:411 markup_to_plan`, `make_song.py:194 annotate` (+3 more) |
| `line_gap` :81 | `closed, stanza_end, beat` | seconds | Rest after a line: 0.9 beat if closed, 0.5 if open, +1 beat at a stanza end. | `delivery.py:357 build_score`, `make_song.py:209 annotate`, `make_song.py:359 annotate` |
| `line_info` :86 | `lines, i` | (role, text, stanza, k, last_in_stanza) | Reads one parsed line, also works with old 2-item lines. | `delivery.py:223 build_score`, `make_song.py:186 annotate` |
| `parse` :97 | `text` | list of (role, text, stanza, k) | Splits lyrics into lines, finds role labels (Male:, Females Part), counts stanzas, normalizes Tamil lines. | `make_song.py:51 read_lyrics`, `tests/test_basic.py:29 _score`, `tests/test_basic.py:34 test_parse_lines_and_stanzas`, `tests/test_basic.py:40 test_label_regex` (+3 more) |
| `_onset_ok` :126 | `c` | True / False | Can this consonant group start an English syllable? | `make_song.py:147 syllables` |
| `syllables` :130 | `word` | list of syllables | Splits a word into syllables. Tamil words go to tamil.split_aksharas; English uses vowel groups + onset rules. | `delivery.py:183 auto_decide`, `delivery.py:263 build_score`, `fit_template.py:203 tokens`, `make_song.py:199 annotate` (+5 more) |
| `build_line` :155 | `line` | (phrases, end marks) | Splits a line into phrases at , ; : . ! ? | `make_song.py:187 annotate` |
| `midi_hz` :170 | `m` | Hz | MIDI note number to frequency (A4 = 69 = 440 Hz). | `make_song.py:392 voice_audio`, `make_song.py:501 backing_audio`, `make_song.py:502 backing_audio`, `sing_world.py:569 synth_line` (+1 more) |
| `annotate` :175 | `lines, bpm, seed=1, scale='minor', off=frozenset()` | score list | v2 score builder for the sine preview: melody, rhythm and 15 singer tricks. Its score has no word ids, so WORLD cannot sing it. | `make_song.py:551 main`, `tests/test_basic.py:102 test_tamil_line_no_crash` |
| `voice_audio` :365 | `score, sr=SR` | mono audio array | Robot sine voice: plays each syllable as a tone with glide, scoop, fall, vibrato, swell/fade, breath noise. | `delivery.py:421 main`, `make_song.py:556 main`, `tests/test_basic.py:84 test_empty_score_no_crash`, `tests/test_basic.py:104 test_tamil_line_no_crash` (+1 more) |
| `pick_chords` :415 | `score, bpm, scale` | (chords, triads, bar, key) | One chord per bar: the triad that best covers the sung notes in that bar. | `make_song.py:494 backing_audio`, `tests/test_basic.py:85 test_empty_score_no_crash` |
| `_add` :453 | `audio, sig, start_s, sr, gain` | nothing | Adds a sound into the audio buffer at a time with a gain. | `make_song.py:501 backing_audio`, `make_song.py:503 backing_audio`, `make_song.py:504 backing_audio`, `make_song.py:510 backing_audio` (+6 more) |
| `_pad` :460 | `freq, dur, sr` | audio | Soft chord pad tone. | `make_song.py:501 backing_audio` |
| `_bass` :468 | `freq, dur, sr` | audio | Bass note tone. | `make_song.py:503 backing_audio`, `make_song.py:504 backing_audio` |
| `_kick` :475 | `sr` | audio | Synth kick drum. | `make_song.py:507 backing_audio` |
| `_snare` :481 | `sr, rng` | audio | Synth snare (noise + 190 Hz tone). | `make_song.py:507 backing_audio` |
| `_hat` :487 | `sr, rng` | audio | Synth hi-hat (short noise). | `make_song.py:507 backing_audio` |
| `backing_audio` :492 | `score, bpm, scale, length, beat_style='pop', sr=SR` | (audio, chord names) | Builds the backing track: pad chords, bass on beats 1 and 3, drums (pop / ballad / none). | `delivery.py:424 main`, `fit_template.py:504 main`, `make_song.py:560 main`, `sing_voice.py:539 main` (+1 more) |
| `write_wav` :526 | `path, audio, sr=SR` | nothing (writes file) | Writes 16-bit mono WAV, peak 0.8. | `delivery.py:427 main`, `fit_template.py:507 main`, `make_song.py:564 main`, `make_song.py:565 main` (+2 more) |

### 4.2 `delivery.py` (10 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `speed_level` :40 | `w, is_func, final_syl, tags` | 1..4 | Picks the speed level of a syllable: repeat/small word 1, normal 2, slow word 3, drag x2+ 4. [slow]/[fast] move one level. | `delivery.py:305 build_score` |
| `squeeze_notes` :55 | `score, scale` | centre note or None | Squeezes the melody into centre +-4 semitones and snaps to the scale (keeps the shape). | `delivery.py:363 build_score` |
| `note_name` :82 | `m` | text like 'D4' | MIDI number to note name. | `delivery.py:96 level_summary` |
| `level_summary` :87 | `score` | text | Counts syllables per speed level and the pitch range, for printing. | `delivery.py:420 main`, `fit_template.py:500 main`, `sing_voice.py:535 main` |
| `parse_line` :101 | `line` | (tags, words) | Reads markup: [tags], ~ drag, *N repeat, ^ loud, _ soft, \| pause, ... long pause, looove drag. | `delivery.py:224 build_score`, `fit_template.py:409 markup_to_plan`, `tests/test_basic.py:135 test_markup_underscore_and_soft` |
| `auto_decide` :146 | `words, closed, final` | nothing (edits words) | Auto rules: repeat runs, sound words, key word slow, emotion drag, ! loud, line-end drag, ? rise. Manual markup wins. | `delivery.py:231 build_score` |
| `show` :194 | `words, tags` | text | Writes the words back as markup (for the report OUTPUT line). | `delivery.py:359 build_score` |
| `build_score` :206 | `lines, bpm, seed, scale, auto, song_speed=None, wiggle=0.2, heavy_coda_hold=None` | (score, report) | MAIN score builder: phrases, syllables, Tamil tags + hold rules, melody arch, speed levels, volume, tricks, start times. | `delivery.py:402 main`, `fit_template.py:496 main`, `sing_voice.py:526 main`, `sing_world.py:903 main` (+2 more) |
| `dump_syllables` :367 | `score` | text | One row per syllable: text \| length \| coda_type \| weight \| romanized \| level (+HOLD). | `delivery.py:406 main`, `sing_world.py:907 main`, `tests/test_tamil.py:176 test_dump_syllables_text` |
| `add_tamil_flags` :379 | `ap` | nothing | Adds --dump-syllables and --heavy-coda-hold / --no-heavy-coda-hold to a CLI parser. | `delivery.py:398 main`, `sing_world.py:891 main` |

### 4.3 `sing_world.py` (67 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `warn` :40 | `msg` | nothing | Prints a WARN line and remembers it for the end summary. | `sing_world.py:94 tts_line`, `sing_world.py:126 align_words`, `sing_world.py:130 align_words`, `sing_world.py:639 check_range` (+2 more) |
| `_key` :46 | `text, voice` | 16-char hash | Cache key = sha1('voice\|text')[:16]. | `sing_world.py:85 tts_line`, `sing_world.py:520 plan_line`, `sing_world.py:647 split_test`, `tests/test_basic.py:316 test_render_short_line_world` (+1 more) |
| `_edge` :50 | `text, voice, mp3` | word marks | Async edge-tts call: saves the mp3 and collects WordBoundary times. | `sing_world.py:90 tts_line` |
| `_sapi` :64 | `text, wav` | nothing (writes wav) | Fallback: Windows SAPI voice via PowerShell (values in env vars). No word times. | `sing_world.py:96 tts_line` |
| `to_sr` :74 | `x, sr0` | audio | Resamples audio to 44.1 kHz. | `sing_world.py:98 tts_line`, `sing_world.py:105 tts_line` |
| `tts_line` :81 | `text, voice` | (audio, marks or None) | Says one whole line with edge-tts (cached in cache/); falls back to SAPI. | `sing_world.py:519 plan_line`, `sing_world.py:646 split_test` |
| `list_voices` :108 | `prefix=''` | nothing (prints) | Lists edge-tts voices whose name starts with a prefix. | `sing_world.py:895 main` |
| `_norm` :118 | `w` | text | Lower-case word without punctuation, for matching. | `sing_world.py:125 align_words`, `sing_world.py:132 align_words` |
| `align_words` :122 | `marks, words, total_s` | list of (start_s, end_s) | Matches edge word times to score words; if counts differ, spreads words by letter count (warning). | `sing_world.py:522 plan_line`, `sing_world.py:649 split_test` |
| `snap_spans` :142 | `spans, en, win_s=0.03` | list of spans | Moves touching word borders to the quietest frame within +-30 ms. | `sing_world.py:522 plan_line`, `sing_world.py:649 split_test` |
| `analyse` :163 | `x, key` | (f0, sp, ap) | WORLD analysis (harvest, stonemask, cheaptrick, d4c), cached as _world.npz. | `sing_world.py:520 plan_line`, `sing_world.py:647 split_test` |
| `kbin` :177 | `nb, hz` | bin index | Frequency in Hz to spectrum bin index. | `sing_world.py:183 band_db`, `sing_world.py:193 vowel_like`, `sing_world.py:207 spectral_flux`, `sing_world.py:215 flatness` |
| `band_db` :182 | `sp, lo, hi` | dB per frame | Energy of a frequency band in dB. | `sing_world.py:188 frame_energy`, `sing_world.py:200 vowel_strength` |
| `frame_energy` :186 | `sp` | dB per frame | Energy under 3 kHz, smoothed (vowels high, s/f low). | `sing_world.py:221 features` |
| `vowel_like` :191 | `f0, ap, thr=0.5` | bool per frame | Voiced and periodic below 3 kHz = vowel-like frame. | `sing_world.py:220 features`, `sing_world.py:564 synth_line` |
| `vowel_strength` :197 | `sp, voiced` | dB per frame | 300-3500 Hz energy minus a penalty when the low band dominates (m n l lower). | `sing_world.py:221 features` |
| `spectral_flux` :205 | `sp` | dB per frame | How fast the spectrum changes (big at sound borders). | `sing_world.py:221 features` |
| `flatness` :213 | `sp` | 0..1 per frame | Spectral flatness 300-4000 Hz (0 tonal, 1 noisy). | `sing_world.py:222 features` |
| `features` :219 | `f0, sp, ap` | dict en, vs, fx, fl | All frame features for one line. | `sing_voice.py:175 world_shift_stretch`, `sing_world.py:521 plan_line`, `sing_world.py:648 split_test` |
| `find_nuclei` :226 | `vs, a, b, n` | frame list | Finds up to n vowel peaks at least 40 ms apart with a 2 dB dip between. | `sing_world.py:300 syllable_cuts` |
| `has_coda` :241 | `txt` | True / False | Does the spelled syllable end in a consonant? | `sing_world.py:262 cut_in_valley` |
| `has_onset` :245 | `txt` | True / False | Does the spelled syllable start with a consonant? | `sing_world.py:262 cut_in_valley` |
| `cut_in_valley` :249 | `lo, hi, left, right, F` | frame | Fallback cut point inside the low vowel-strength valley. | `sing_world.py:311 syllable_cuts` |
| `cut_between` :272 | `p, q, left, right, F` | frame | Cut between two vowel peaks: consonants go to the syllable that spells them. | `sing_world.py:302 syllable_cuts` |
| `syllable_cuts` :295 | `a, b, texts, F` | (cuts, peaks) | Cut frames for all syllables of a word. | `sing_world.py:342 split_syllables` |
| `vowel_core` :315 | `s0, s1, F, peak=None` | (core start, core end) | Steady vowel part: grows from the peak while within 7 dB, low flux, low flatness. | `sing_voice.py:176 world_shift_stretch`, `sing_world.py:276 cut_between`, `sing_world.py:277 cut_between`, `sing_world.py:346 split_syllables` |
| `split_syllables` :339 | `a, b, texts, F` | list of (onset, core0, core1, coda) | Word frames -> per-syllable onset/core/coda frames. | `sing_world.py:532 plan_line`, `sing_world.py:652 split_test` |
| `drift_walk` :351 | `n, amp, rng` | array | Slow random walk so a held vowel does not sound frozen. | `sing_world.py:377 map_syllable` |
| `map_syllable` :359 | `seg, T, rng=None, coda_frac=None` | (source frame map, out counts) | Time map: consonants keep speed (x0.3..1.3), only the vowel core stretches; Tamil held coda <= 15 %. | `sing_voice.py:178 world_shift_stretch`, `sing_world.py:536 plan_line` |
| `interp_frames` :383 | `m, src` | array | Linear interpolation of frames at fractional positions. | `sing_voice.py:180 world_shift_stretch`, `sing_voice.py:181 world_shift_stretch`, `sing_world.py:473 warp_formant`, `sing_world.py:556 synth_line` (+1 more) |
| `smooth` :393 | `x, n` | array | Moving-average smoothing. | `sing_world.py:202 vowel_strength`, `sing_world.py:355 drift_walk`, `sing_world.py:461 pitch_curve`, `sing_world.py:463 pitch_curve` (+2 more) |
| `note_midi` :400 | `e, n, octave` | MIDI curve | Pitch over one note core: note + octave + detune + scoop + fall. | `sing_world.py:455 pitch_curve` |
| `bridge` :411 | `base, a, b` | nothing (edits array) | Cosine pitch slide between two notes. | `sing_world.py:459 pitch_curve` |
| `transition` :418 | `c_prev, c_next, glide` | (a, b) frames | Where the pitch moves between two vowel cores (on the consonant). | `sing_world.py:457 pitch_curve` |
| `add_vibrato` :436 | `base, syls, offs, cores, rng` | nothing (edits array) | Vibrato on vowel cores: 5.5 Hz +-0.3, depth grows 60 % -> 100 %. | `sing_world.py:462 pitch_curve` |
| `pitch_curve` :451 | `syls, offs, cores, N, octave, rng` | MIDI per frame | The whole new pitch line for a sung line: notes, transitions, vibrato, drift. | `sing_world.py:568 synth_line` |
| `warp_formant` :469 | `sp, alpha` | sp | Shifts the spectral envelope (--formant) for a darker/brighter colour. | `sing_world.py:563 synth_line` |
| `shimmer` :476 | `n, rng, db=0.35` | gain array | Slow small loudness wobble (3-6 Hz, +-0.35 dB). | `sing_world.py:498 syllable_gain` |
| `edge_air` :485 | `n` | array | Extra breathiness at note start (30 ms) and end (50 ms). | `sing_world.py:540 plan_line` |
| `syllable_gain` :491 | `e, n, rng` | gain array | Per-frame loudness of a syllable: vol_db, swell, fade, shimmer. | `sing_world.py:539 plan_line` |
| `line_words` :502 | `line` | list of (word, syllables) | Score words of a line in order. | `sing_world.py:517 plan_line`, `tests/test_tamil.py:187 test_world_borders_match_aksharas` |
| `plan_line` :515 | `line, voice, octave, rng` | plan dict | Everything WORLD needs for one line: TTS, analysis, word borders, syllable split, time map, gains. | `sing_world.py:579 render_line`, `sing_world.py:664 frame_report`, `tests/test_tamil.py:190 test_world_borders_match_aksharas` |
| `synth_line` :550 | `P, octave, formant, rng` | (audio, start_s, breath) | New sp/ap by the time map + new pitch + voicing -> pw.synthesize, one call per line. | `sing_world.py:579 render_line` |
| `render_line` :577 | `line, voice, octave, formant, rng` | (audio, start_s, breath) | plan_line + synth_line for one line. | `sing_world.py:618 render_world`, `tests/test_basic.py:319 test_render_short_line_world` |
| `breath_noise` :582 | `rng, dur` | audio | Inhale-like noise burst. | `sing_world.py:603 add_breaths` |
| `add_breaths` :597 | `out, marks, rng` | nothing (edits audio) | Puts a breath before lines that follow a gap of 0.3 s or more. | `sing_world.py:626 render_world` |
| `render_world` :608 | `score, voice=VOICE, octave=-1, formant=0.0, seed=1` | dry mono audio | Renders every line and places it at its start time; peak 0.9. | `sing_world.py:916 main`, `tests/test_basic.py:90 test_empty_score_no_crash` |
| `check_range` :631 | `score, octave` | nothing (may warn) | Warns if sung notes leave 75-400 Hz (issue O4). | `sing_world.py:914 main` |
| `split_test` :643 | `words, voice` | nothing (prints) | --split-test: shows how words said alone are split. | `sing_world.py:897 main` |
| `frame_report` :658 | `score, voice, octave, names, seed=1` | rows | Source vs output onset/core/coda frame counts (used by eval_voice --frames). | `eval_voice.py:83 main` |
| `peaking` :674 | `f0, gain_db, q=1.0` | filter (b, a) | Peaking EQ filter design. | `sing_world.py:588 breath_noise`, `sing_world.py:763 vocal_chain` |
| `env_follow` :681 | `x_db, att_ms, rel_ms, step_ms=1.0` | array | Attack/release smoothing for a dB curve. | `sing_world.py:703 deess`, `sing_world.py:713 compress` |
| `block_db` :692 | `x, blk` | (dB per block, n) | Level per 1 ms block. | `sing_world.py:702 deess`, `sing_world.py:712 compress` |
| `deess` :698 | `x, thr_db=-30, max_cut_db=6` | audio | De-esser: cuts 6-8 kHz up to 6 dB above -30 dB. | `sing_world.py:765 vocal_chain` |
| `compress` :710 | `x, thr_db=-18, ratio=3.0, att=5, rel=80` | audio | Compressor: -18 dB threshold, 3:1, 5 ms attack, 80 ms release. | `sing_world.py:766 vocal_chain` |
| `_comb` :719 | `x, D, fb, damp` | audio | Freeverb comb filter. | `sing_world.py:753 plate_reverb` |
| `_allpass` :732 | `x, D, g=0.5` | audio | Freeverb all-pass filter. | `sing_world.py:755 plate_reverb` |
| `plate_reverb` :747 | `x, fb=0.84, damp=0.3, spread=23, predelay_ms=20` | (left, right) | Plate-style reverb, ~1.2 s decay, 20 ms pre-delay. | `sing_world.py:768 vocal_chain` |
| `vocal_chain` :760 | `x, wet=0.15` | stereo audio | HP 80 Hz -> EQ +2 dB at 3 kHz -> de-ess -> compressor -> peak 0.9 -> reverb 15 % wet. | `sing_world.py:917 main` |
| `k_weighting` :775 | `sr` | (shelf, hp) filters | BS.1770 K-weighting filters for any sample rate. | `sing_world.py:793 lufs` |
| `lufs` :789 | `st, sr=SR` | LUFS number | Integrated loudness (BS.1770-4, gated). | `eval_voice.py:38 evaluate`, `sing_world.py:842 master`, `sing_world.py:844 master`, `sing_world.py:847 master` (+2 more) |
| `true_peak_track` :810 | `st, os_=4` | array | Per-sample true peak with 4x oversampling. | `sing_world.py:818 true_peak_db`, `sing_world.py:826 limit`, `sing_world.py:831 limit` |
| `true_peak_db` :817 | `st` | dBTP | Highest true peak. | `eval_voice.py:37 evaluate`, `sing_world.py:929 main`, `tests/test_basic.py:308 test_true_peak_limiter` |
| `limit` :821 | `st, ceil_db=-1.0, look_ms=5` | audio | Lookahead true-peak limiter, ceiling -1 dBTP. | `sing_world.py:846 master`, `tests/test_basic.py:307 test_true_peak_limiter` |
| `master` :837 | `voice_st, back=None, target=-14.0` | audio | Balances backing (voice -3 dB), sets -14 LUFS, limits, re-checks loudness. | `sing_world.py:922 main` |
| `write_wav24` :854 | `path, st` | nothing (writes file) | 24-bit stereo 44.1 kHz WAV. | `sing_world.py:924 main` |
| `write_mp3` :863 | `wav` | mp3 path or None | 320 kbit/s MP3 via ffmpeg, only if ffmpeg is on PATH. | `sing_world.py:925 main` |

### 4.4 `sing_voice.py` (25 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :48 | `path` | audio | Reads a WAV file and resamples to 22050 Hz. | `sing_voice.py:237 synth_all`, `sing_voice.py:243 synth_all` |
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
| `list_voices` :209 | `-` | nothing (prints) | Lists Windows SAPI voices. | `sing_voice.py:524 main` |
| `synth_all` :216 | `words, engine, voice, workdir` | dict word -> clip | Old per-word TTS with sapi / espeak / edge. | `sing_voice.py:426 render_sung` |
| `pick_voice` :263 | `engine, voice` | voice name | The one voice for the song: --voice, else EDGE_VOICE from .env, else Jenny. | `sing_voice.py:413 render_sung`, `tests/test_basic.py:172 test_pick_voice_single`, `tests/test_basic.py:176 test_pick_voice_single`, `tests/test_basic.py:181 test_pick_voice_single` |
| `_key` :273 | `text, voice` | 16-char hash | Cache key (same as sing_world). | `sing_voice.py:297 edge_line` |
| `_edge` :277 | `text, voice, mp3` | word marks | Async edge-tts call with WordBoundary. | `sing_voice.py:303 edge_line` |
| `edge_line` :293 | `text, voice` | (audio, marks) | Says a whole line once (cached). | `sing_voice.py:387 edge_clips` |
| `word_spans` :312 | `marks, n, total_s` | spans or None | Word times from edge marks. | `sing_voice.py:389 edge_clips`, `tests/test_basic.py:165 test_word_spans_from_marks`, `tests/test_basic.py:166 test_word_spans_from_marks` |
| `split_by_silence` :324 | `x, n, wts=None` | spans | No word times: cut at the longest quiet gaps. | `sing_voice.py:393 edge_clips`, `tests/test_basic.py:155 test_split_by_silence_three_words` |
| `rms_norm` :356 | `x, target=TARGET_RMS` | audio | Every word clip to -20 dBFS RMS. | `sing_voice.py:430 render_sung`, `tests/test_basic.py:146 test_rms_norm_equal_loudness` |
| `line_words` :371 | `line` | list of (wid, word) | Score words of a line in singing order. | `sing_voice.py:384 edge_clips` |
| `edge_clips` :380 | `score, voice` | (clips, all audio) | Each line = one edge utterance, cut into word clips. | `sing_voice.py:418 render_sung` |
| `_fade` :400 | `n` | array | Raised-cosine fade curve. | `sing_voice.py:144 hold_vowel`, `sing_voice.py:482 render_sung`, `sing_voice.py:486 render_sung` |
| `render_sung` :405 | `score, engine, voice, shift=0.0, depth=1.0, shifter='auto'` | mono audio | Old renderer: clips -> equal loudness -> stretch + pitch to the score -> crossfades. | `fit_template.py:502 main`, `sing_voice.py:537 main`, `tests/test_basic.py:87 test_empty_score_no_crash` |

### 4.5 `fit_template.py` (16 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `T` :35 | `id, name, bpm, scale, pats, dyn, pref, end_drag, rep, mood, speed, profile=None` | template dict | Helper to write one built-in template. | `fit_template.py:85 main`, `fit_template.py:88 main`, `fit_template.py:91 main`, `fit_template.py:94 main` (+7 more) |
| `to_json` :120 | `tpls, moods` | dict | Builds the templates.json structure from Python lists (manual helper). | **DEAD CODE**: no caller in code (PROJECT_SCAN calls it a manual helper to regenerate templates.json) |
| `load_templates` :131 | `path=TEMPLATES_JSON` | (templates, moods, source) | Reads templates.json; falls back to the built-in list with a WARN. | `fit_template.py:172 main`, `tests/test_basic.py:192 test_templates_json_same_as_builtin`, `tests/test_basic.py:199 test_templates_json_fallback`, `tests/test_basic.py:202 test_templates_json_fallback` (+1 more) |
| `parse_pat` :159 | `p` | dict | Reads a pattern like 'xxxx\|xxxXX' (slots, pause, favourite holds). | `fit_template.py:147 load_templates`, `fit_template.py:208 line_cost`, `fit_template.py:216 fit_line` |
| `split_stanzas` :176 | `text` | list of stanzas | Splits lyrics at blank lines, drops role labels. | `fit_template.py:296 fit_song`, `fit_template.py:324 song_features`, `fit_template.py:388 choose`, `fit_template.py:403 markup_to_plan` |
| `tokens` :195 | `line` | list of word dicts | Words with punctuation and syllable count. | `fit_template.py:303 fit_song`, `fit_template.py:326 song_features`, `fit_template.py:363 score_template` |
| `line_cost` :207 | `M, tpl, k_in_stanza` | number | How badly a line fits the template patterns. | `fit_template.py:363 score_template` |
| `fit_line` :214 | `words, tpl, k, dyn, closed, final` | (markup, plan line, reasons) | Fits one line into a pattern: adds drags / repeats / pauses / loud-soft. | `fit_template.py:308 fit_song` |
| `fit_song` :295 | `text, tpl` | (marked, plan, report, stanzas) | fit_line for every line. | `fit_template.py:481 main` |
| `_in` :318 | `w, group` | True / False | Word in a mood list (also plural -s). | `fit_template.py:340 song_features` |
| `song_features` :322 | `text` | dict | Numbers about the lyrics: syllables per line, repeats, sound words, mood hits, energy. | `fit_template.py:389 choose`, `tests/test_basic.py:211 test_song_features_hook`, `tests/test_basic.py:214 test_song_features_hook` |
| `score_template` :358 | `t, F, stanzas` | dict | Weighted score of one template for these lyrics. | `fit_template.py:390 choose` |
| `reason` :374 | `r, F` | text | One-line reason why a template fits. | `fit_template.py:464 main`, `fit_template.py:477 main`, `tests/test_basic.py:224 test_auto_pick_and_override` |
| `choose` :386 | `text, name` | (template, ranking, features) | auto = best score, else the named template. | `fit_template.py:462 main`, `tests/test_basic.py:220 test_auto_pick_and_override`, `tests/test_basic.py:221 test_auto_pick_and_override`, `tests/test_basic.py:222 test_auto_pick_and_override` |
| `pitch_hint` :395 | `punct, last, closed` | 'up' / 'fall' / 'mid' | ? rises, last word of a closed line falls. | `fit_template.py:288 fit_line`, `fit_template.py:421 markup_to_plan` |
| `markup_to_plan` :400 | `path` | plan dict | Edited marked_X.txt -> plan JSON. | `fit_template.py:454 main` |

### 4.6 `export.py` (9 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `_vlq` :10 | `n` | bytes | MIDI variable-length number. | `export.py:21 _meta`, `export.py:51 write_midi` |
| `_meta` :20 | `kind, data` | bytes | MIDI meta event. | `export.py:39 midi_events`, `export.py:48 write_midi`, `export.py:53 write_midi` |
| `velocity` :24 | `vol_db` | 40..120 | vol_db -30..-3 -> MIDI velocity. | `export.py:40 midi_events` |
| `midi_events` :29 | `score, bpm, octave` | sorted events | Note-on/off + lyric events for every syllable. | `export.py:50 write_midi` |
| `write_midi` :45 | `path, score, bpm, octave=0, name='LyricSmith melody'` | path | Writes a format-0 MIDI file with tempo, track name, notes and lyrics. | `export.py:121 main`, `sing_world.py:926 main`, `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` (+1 more) |
| `clean_text` :60 | `text` | text | Line text without markup. | `export.py:76 write_lrc` |
| `stamp` :66 | `s` | '[mm:ss.xx]' | LRC time stamp. | `export.py:76 write_lrc` |
| `write_lrc` :71 | `path, score, title=''` | path | Writes an .lrc lyric file, one line per sung line. | `export.py:121 main`, `sing_world.py:927 main`, `tests/test_basic.py:235 test_midi_and_lrc`, `tests/test_tamil.py:171 test_midi_romanized_lrc_tamil` |
| `read_midi_notes` :82 | `path` | (tpb, notes) | Tiny MIDI reader, used by the tests. | `tests/test_basic.py:231 test_midi_and_lrc`, `tests/test_tamil.py:161 test_old_score_still_exports` |

### 4.7 `eval_voice.py` (2 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `read_wav` :20 | `path` | (audio, sr) | Reads 8/16/24/32-bit WAV. | `eval_voice.py:35 evaluate` |
| `evaluate` :34 | `path, score_path, octave` | dict of numbers | Pitch error (cents), voiced %, peak, true peak, LUFS of a wav vs its score. | `eval_voice.py:75 main` |

### 4.8 `config.py` (1 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `load_env` :15 | `path=None` | list of key names | Loads .env into environment variables (never prints values). | `config.py:41 main`, `sing_voice.py:268 pick_voice` |

### 4.9 `text_frontend/tamil.py` (10 functions)

| Function (line) | Inputs | Output | What it does | Called from |
|---|---|---|---|---|
| `has_tamil` :37 | `s` | True / False | Does the text contain Tamil letters (U+0B80-0BFF)? | `delivery.py:264 build_score`, `make_song.py:102 parse`, `make_song.py:133 syllables` |
| `normalize` :41 | `text` | text | NFC, removes ZWJ/ZWNJ, one space. Markup untouched. | `make_song.py:103 parse`, `tests/test_tamil.py:79 test_normalize_keeps_markup`, `tests/test_tamil.py:81 test_normalize_keeps_markup` |
| `_units` :49 | `word` | list of units | Splits a word into letter units: V (vowel-bearing), C (mei or ஃ), X (other). | `text_frontend/tamil.py:75 split_aksharas`, `text_frontend/tamil.py:89 romanize`, `text_frontend/tamil.py:104 tag` |
| `split_aksharas` :71 | `word` | list of syllables | Each vowel unit starts a syllable; a mei joins the syllable before (coda). | `make_song.py:134 syllables`, `tests/test_tamil.py:191 test_world_borders_match_aksharas`, `text_frontend/tamil.py:124 syllables_tagged` |
| `romanize` :87 | `s` | text | Letter-by-letter ISO-15919-style romanizer. | `sing_world.py:652 split_test`, `text_frontend/tamil.py:120 tag` |
| `tag` :99 | `syl` | dict | Tags a syllable: vowel, kuril/nedil, coda, coda_type, weight, romanized. | `delivery.py:264 build_score`, `tests/test_tamil.py:71 test_vowel_and_coda_fields`, `tests/test_tamil.py:73 test_vowel_and_coda_fields`, `tests/test_tamil.py:74 test_vowel_and_coda_fields` (+1 more) |
| `syllables_tagged` :123 | `word` | list of dicts | split_aksharas + tag. | `tests/test_tamil.py:65 test_gold_splits_and_tags`, `tests/test_tamil.py:85 test_hold_index_rules`, `text_frontend/tamil.py:158 dump_word` |
| `holdable` :127 | `t, heavy_coda_hold=None` | True / False | May this syllable hold? nedil yes; kuril + sonorant coda only if heavy_coda_hold. | `delivery.py:306 build_score`, `text_frontend/tamil.py:143 hold_index`, `text_frontend/tamil.py:148 hold_index` |
| `hold_index` :136 | `tags, heavy_coda_hold=None` | index or None | Which syllable of a word takes the drag (same word only). | `delivery.py:267 build_score`, `tests/test_tamil.py:86 test_hold_index_rules`, `tests/test_tamil.py:87 test_hold_index_rules`, `tests/test_tamil.py:88 test_hold_index_rules` (+3 more) |
| `dump_word` :155 | `word` | list of rows | Debug rows for one word. | **DEAD CODE**: no caller in code or tests (delivery.dump_syllables is used instead) |

### 4.10 Tests (`tests/test_basic.py`, `tests/test_tamil.py`)

Each file has a tiny runner at the bottom: it calls every function whose name starts with `test_`, prints PASS / FAIL and "N/M passed". Helpers: `_tmp` (temp file), `_score` (lyrics -> score), `_read`, `_syl`, `_file_score`, `_stretched`. Details in section 9.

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

### 5.2 Lyrics markup language

Read by `delivery.parse_line`. Times at bpm 80 (1 beat = 0.75 s). Speed levels: 1 = 0.25 beat, 2 = 0.5, 3 = 0.75, 4 = 1.25 beat.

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

### 5.3 templates.json

`{"_help", "moods": {group: "space separated words"}, "templates": [...]}`. 8 mood groups: calm, love, sad, happy, power, prayer, story, street. 10 templates: lullaby, ballad, sad_slow, pop_bounce, power_chorus, hook_chant, kuthu, rap_burst, folk_story, prayer.

Each template: `id`, `name`, `bpm`, `scale`, `patterns` (3 strings: `x` = syllable slot, `X` = favourite hold slot, `|` = pause), `dynamics` per stanza (soft / normal / loud), `extra_pref`, `end_drag`, `allow_repeat`, `mood` (words), `speed` (slow / normal / fast), `profile` {`syl` [lo, hi], `repeat`, `mood` group, `energy` 0..1}. A broken or missing file prints WARN and uses the built-in list in `fit_template.py`.

### 5.4 MIDI lyric format (`export.write_midi`)

Format 0, one track, 480 ticks per beat, tempo from `--bpm`, track name "LyricSmith melody". For each syllable: a lyric meta event (type 0x05; skipped for `~`), note-on at `start_s`, note-off at `start_s + dur_s x gate`. Lyric text = `rom` for Tamil (romanized, e.g. `ṇam`), else `t`. Note = score note + 12 x octave, clamped 0-127. Velocity = 40 + 80 x (vol_db + 30) / 27, so -30 dB -> 40 and -3 dB -> 120.

### 5.5 LRC format (`export.write_lrc`)

```
[ti:tamil_one.txt]
[re:LyricSmith]
[00:00.00]வாழ்க்கை ஒரு பயணம்
```

One `[mm:ss.xx]` line per sung line, at its first syllable. Markup removed (`export.clean_text`). Tamil stays in Tamil script.

### 5.6 Other outputs

- `delivery{tag}.txt`: per line `LINE n`, `INPUT :`, `OUTPUT:` (markup after rules) and `- reason` lines.
- `delivery{tag}.json` (delivery.py only): per line and per word decisions.
- `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt` (fit_template). No renderer reads the plan JSON (PROJECT_SCAN O6).

## 6. Tamil front-end

![Tamil front-end](img/tamil.png)

File: `text_frontend/tamil.py` (stdlib only). Version 0, made on 2026-12-06 in 7 commits.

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

- **heavy_coda_hold** (config `tamil.HEAVY_CODA_HOLD = True`; CLI `--heavy-coda-hold` / `--no-heavy-coda-hold` in delivery.py and sing_world.py).
- A syllable is **holdable** if it is nedil, or (only when heavy_coda_hold is on) a kuril with a sonorant coda.
- A word's drag goes to: the last syllable if holdable; else, if the last syllable is a stop-coda kuril, the nearest earlier nedil; else (open kuril) the nearest earlier holdable syllable; none -> no hold, kept short. Same word only.
- Non-holdable Tamil syllables stay at speed level 2 or less and never get hold style, vibrato or swell.
- In sing_world, a held Tamil syllable's coda uses at most the last 15 % of the note (`TAMIL_HOLD_CODA = 0.15`). English is unchanged.
- The report explains moves, e.g. "Tamil: ணம் is kuril, no holdable syllable -> kept short".

### 6.4 Examples (real output of `tamil.py`, run 2026-12-07)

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

## 7. Voice and audio

![Render, chain and master](img/audio.png)

### 7.1 edge-tts word timing

`sing_world.tts_line` sends one whole line (score words joined, markup removed) to edge-tts with `boundary="WordBoundary"`. The stream gives audio chunks and one event per word with offset and duration (100 ns units, divided by 1e7 = seconds). Audio is saved as `cache/<key>.mp3`, marks as `cache/<key>.json`, key = sha1("voice|text")[:16]. If edge-tts fails, Windows SAPI is used (no word times, warning). Default voice: `en-US-GuyNeural`.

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

### 7.4 Pitch, vibrato, glide

- `note_midi`: note + 12 x octave + detune; scoop and fall bends.
- `transition`: pitch moves in the last 60 ms before the next vowel core (on the consonant), at least 40 ms. With `glide_from` (a jump of 3+ semitones): 80 ms slide, may go into the first third of the next vowel. Cosine shape (`bridge`).
- `add_vibrato`: only on cores with `vib_cents`; starts at `vib_delay` x duration, 0.2 s fade-in, depth grows 60 % -> 100 %, rate 5.5 Hz +- 0.3 random per note, 20 ms fade-out.
- Global drift: random, smoothed, about 1.5 cents.
- Extra: edge air (more breath at note edges), shimmer (+-0.35 dB at 3-6 Hz on notes >= 0.3 s), breath noise before lines after a gap >= 0.3 s (level -28 dB below the voice peak, whisper -22 dB).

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

`make_song.backing_audio`: one chord per bar (4 beats) chosen by `pick_chords` (triad that covers the most sung time, pop progression bonus, last bar = home chord). Pad (3 notes), bass on beats 1 and 3, drums: ballad = kick 1, snare 3, hat each beat; pop = kicks 1+3, snares 2+4, 8th hats; none = no drums.

### 7.7 Mix and master (`master`)

1. Backing gain so backing loudness = voice loudness - 3 dB.
2. Gain to **-14.0 LUFS** (BS.1770-4: K-weighting, 400 ms blocks, 75 % overlap, -70 LUFS absolute gate, -10 LU relative gate).
3. `limit`: lookahead 5 ms limiter on the **true peak** (4x oversampled), ceiling **-1.0 dBTP**, up to 4 passes + final trim.
4. Loudness checked again and topped up (up to 3 passes, within 0.1 LU).
5. Output: 24-bit stereo 44.1 kHz WAV (`write_wav24`), MP3 320 kbit/s via ffmpeg (`write_mp3`), MIDI and LRC.

## 8. How to run

### 8.1 Setup from zero (Windows, PowerShell, no admin)

```
py -3.11 -m venv .venv311
.venv311\Scripts\python.exe -m pip install -r requirements.txt
winget install Gyan.FFmpeg          (optional, for MP3; open a NEW terminal after)
ffmpeg -version
```

Python 3.11 is needed because `pyworld` has no Python 3.14 Windows wheel. edge-tts needs internet the first time a line is sung; after that `cache/` is used.

Checked on this PC (2026-12-07): Python 3.11.9, numpy 2.4.6, scipy 1.17.1, pyworld 0.3.5, edge-tts 7.4.2, soundfile 0.14.0, ffmpeg 9.1 (gyan.dev build, on PATH). MIDI library: none - `export.py` writes MIDI bytes itself. Old `.venv` (Python 3.14) runs the non-WORLD scripts.

For this guide only (not used by the project): reportlab 5.1.3, matplotlib 3.11.2, uharfbuzz 0.57.0, pymupdf 2.2 (all have Python 3.14 Windows wheels; checked with `pip download`). See `docs/requirements-docs.txt`.

Tip: outputs go to the **current folder**. Run from `out\` with `..\script.py` so the project root stays clean.

### 8.2 sing_world.py (best renderer)

| Flag | Default | Meaning |
|---|---|---|
| `--lyrics PATH` | sing.txt | Lyrics file |
| `--bpm N` | 80 | Tempo |
| `--scale` | minor | minor / major / pentatonic |
| `--seed N` | 1 | Random seed (wiggle, detune, drift, vibrato rate, breath) |
| `--tag STR` | "" | Output name suffix, e.g. `_w1` |
| `--auto on/off` | on | Auto rules |
| `--voice NAME` | en-US-GuyNeural | edge-tts voice; `list` or `list:en-US` prints voices |
| `--backing` | off | Add chords, bass, drums |
| `--beat` | ballad | pop / ballad / none |
| `--formant X` | 0.0 | -0.15..0.15, darker / brighter |
| `--octave N` | -1 | Octave shift of the score (-1 = male range) |
| `--wiggle X` | 0.2 | Chance a note moves one scale step (0 = off) |
| `--split-test "w1 w2"` | - | Print syllable splits, no song |
| `--dump-syllables` | - | Print syllable rows, no audio |
| `--heavy-coda-hold` / `--no-heavy-coda-hold` | on | Tamil kuril + sonorant coda may hold |

Writes `sing_world{tag}.wav/.mp3/.mid/.lrc`, `score{tag}.json`, `delivery{tag}.txt`.

### 8.3 Other scripts

| Script | Flags | Writes |
|---|---|---|
| `make_song.py` | `--lyrics` (lyrics.txt) `--bpm` (90) `--scale` `--seed` `--plain` (all tricks off) `--off a,b` (tricks off) `--tag` `--beat` (pop) `--no-backing` `--stems` | `score{tag}.json`, `preview{tag}.wav` (+ stems) |
| `delivery.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--backing` `--beat` `--wiggle` `--dump-syllables` `--heavy-coda-hold/--no-heavy-coda-hold` | `score`, `delivery.txt/.json`, `preview.wav` |
| `sing_voice.py` | `--lyrics` `--bpm` `--scale` `--seed` `--tag` `--auto` `--engine edge/sapi/espeak` `--voice` `--shift N` `--depth X` `--backing` `--beat` `--list-voices` `--shifter auto/vocoder/world` `--wiggle` | `sing{tag}.wav`, `score`, `delivery.txt` |
| `fit_template.py` | `--lyrics` `--template auto/<id>` `--list` `--markup-to-plan FILE` `--bpm` `--scale` `--seed` `--tag` `--sing` `--engine` `--voice` `--shift` `--depth` `--backing` `--beat` `--shifter` | `plan`, `marked`, `fit` (+ `sing` with `--sing`) |
| `export.py` | `score` (positional) `--bpm` (80) `--octave` (0) | `.mid` + `.lrc` next to the json |
| `eval_voice.py` | `wav score` (positional) `--octave` (-1) `--frames a,b` `--voice` | prints one result line |
| `config.py` | none | prints which keys are set (never values) |

### 8.4 Examples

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

## 9. Tests

Run: `.venv311\Scripts\python.exe tests\test_basic.py` and `.venv311\Scripts\python.exe tests\test_tamil.py`.

**Result on 2026-12-07: test_basic 30/30 passed (3.6 s), test_tamil 16/16 passed (2.4 s). No SKIP lines** (the WORLD tests ran because pyworld is installed and the lines are in `cache/`).

### 9.1 test_basic.py (30)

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

### 9.2 test_tamil.py (16)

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

## 10. Numbers

### 10.1 Measured now (2026-12-07, `eval_voice.py`, renders in a scratch folder)

| Render | Notes | Pitch error (median) | Offset-removed | Voiced | Sample peak | True peak | Loudness | Render time | Length |
|---|---|---|---|---|---|---|---|---|---|
| English: "A little cat with eyes so bright," Guy, bpm 80, octave -1 | 7 | 3.8 cents | 3.4 cents | 96 % | -1.0 dBFS | -1.0 dBTP | -14.0 LUFS | 1.0 s (script), 3.4 s wall | 5.88 s |
| Tamil: tamil_one.txt, Pallavi, octave 0, hold on | 7 | 1.3 cents | 1.1 cents | 100 % | -4.1 dBFS | -4.1 dBTP | -14.0 LUFS | 1.1 s (script), 3.4 s wall | 6.06 s |
| Tamil, `--no-heavy-coda-hold` | 7 | 1.2 cents | 1.9 cents | 100 % | -4.0 dBFS | -4.0 dBTP | -14.0 LUFS | 3.3 s wall | unknown |

Render time printed by the script; both lines were already in `cache/` (so no download). "Wall" = whole command incl. Python start. MP3 files were written (ffmpeg works now).

### 10.2 From project files (not re-run)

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

## 11. Git history

Branch: `main`. HEAD: `0f701a2`. 17 commits in total. Working tree: only `mine.txt` untracked. Git root is the parent folder.

Last 17 commits (all of them), grouped:

**Early snapshots**

- `bce7c0d` 2026-12-03 "10:52_12/03/26"
- `4336c29` 2026-12-04 "12:4/26"

**Fix round 2026-12-05 (phases 0-4)**

- `554b605` phase 0: baseline (sing_world, eval_voice, notes before fixes)
- `3437714` phase 1: voice quality (vowel core, syllable split, pitch on consonants, breath, wiggle, voice list)
- `e9007d5` phase 2: audio + export (BS.1770 LUFS, true-peak limiter, mp3 320k, .mid/.lrc export)
- `a17db5f` phase 3: text/robustness (utf-8-sig, Tamil words, empty lyrics, label rule, stanzas, ...)
- `3aa2266` phase 4: repo hygiene (untrack outputs/zips/.idea, pinned requirements, README, tests)
- `4a4a2a1` final: fix report, updated voice notes, how-it-works and CLAUDE.md
- `205a25e` "8:54_12/05/26"

**One voice + templates + speed levels (2026-12-06)**

- `9eeac1d` baseline: one-voice, templates, speed levels (pre-Tamil)

**Tamil front-end v0 (2026-12-06)**

- `81686f9` step 1: text_frontend/tamil.py
- `0c645ad` step 2: parser hook (Tamil words -> aksharas)
- `e831f22` step 3: hold rules, schema 2 keys, rom for MIDI + WORLD alignment
- `815125a` step 4: `--dump-syllables`, `--heavy-coda-hold`
- `2934aa6` step 5: tests/test_tamil.py + tests/data
- `7d6115a` step 6: held Tamil coda capped to last 15 %
- `0f701a2` step 7: TODO_TAMIL.md, PROJECT_SCAN, CLAUDE.md

Note: the "phase 0-4" in commit messages is the fix-round plan, not the product phases of section 13.

## 12. Known issues and open items

### 12.1 Issue O4 - range warning

`sing_world.check_range` warns when the sung range leaves 75-400 Hz (`F0_LO`, `F0_HI`). This suits male voices. For female voices with `--octave 0` it warns too early. Seen today: "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" on the Tamil Pallavi render. Proposed fix in PROJECT_SCAN: range per voice gender (the edge voice list has Gender). Warning only; the render still works.

### 12.2 TODO_TAMIL.md (all 14 items, none decided yet)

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

### 12.3 TODO / FIXME in code

None. A search for TODO, FIXME, XXX and HACK in all .py files found only template pattern strings ("xxxx") in `fit_template.py:101-113` and two references to TODO_TAMIL.md in `text_frontend/tamil.py:4` and `:102`.

### 12.4 Other open problems (from PROJECT_SCAN section 11, status checked today where possible)

| Id | Problem |
|---|---|
| O1 | Still a speaking voice re-pitched: speech timbre, no singer's formant |
| O2 | Syllable cuts are acoustic + spelling, not phonemes |
| O3 | "Note life" (drift, shimmer, edge air) not measurable; judged by ear |
| O5 | Word count mismatch TTS vs score -> words spread by letter count (numbers, abbreviations) |
| O6 | plan JSON is never rendered; `fit_template --sing` uses the old sing_voice renderer |
| O7 | Onset consonants start on the beat (real singers start them earlier) |
| O8 | Roles stored but one voice sings all; "shout"/"chant" style unused |
| O9 | make_song.py scores cannot be sung by sing_world (no word ids) |
| O10 | edge-tts is an unofficial client and may stop working; SAPI fallback has no word times |
| O11 | MP3 path: PROJECT_SCAN says never run. **Now works**: MP3 files were written on 2026-12-07 |
| O12 | No edit loop: cannot load an edited score.json into sing_world |
| O13 | Tanglish words read by an English voice; no Tamil word lists |
| O14 | Old git commits still contain wav/zip (needs a history rewrite) |
| K11 | A last line with no words means no line gets the "final line" rules |
| P2 | PROJECT_SCAN says config.py is not imported. **Now**: `sing_voice.pick_voice` calls `config.load_env()`. sing_world does not |
| Docs | README `[slow]`/`[fast]` text is out of date (section 5.2). PROJECT_SCAN line numbers are older than the code |

## 13. Status vs plan

The phase plan below (0 quality gate ... 6 launch) is **not written anywhere in the repo**. Status is judged only from code, tests and git.

| Phase | Status | Proof |
|---|---|---|
| 0. Quality gate | **Partial** | `eval_voice.py` measures pitch error, voiced %, true peak, LUFS (2.1 cents, 99 %, -14 LUFS on sing.txt). 46 automated tests pass. No listener scores in the repo, and no written pass/fail gate. |
| 1. Tamil front-end | **Done (v0), open items** | `text_frontend/tamil.py`, commits `81686f9`..`0f701a2`, 16 Tamil tests pass. 14 grammar items still open in TODO_TAMIL.md; no Tamil word lists for auto rules. |
| 2. Stretch + melody | **Done (rule-based)** | Vowel-core stretch (`map_syllable`, `vowel_core`), melody arch + squeeze (`delivery.build_score`, `squeeze_notes`), 4 speed levels. No learned melody. |
| 3. Voice (methods 1/2/3) | **Partial** | What "methods 1/2/3" mean is **unknown** (not in repo). Existing: sine voice, TTS + phase vocoder (`sing_voice.py`), TTS + WORLD (`sing_world.py`). DiffSinger / RVC: roadmap only, no code. |
| 4. Data + fine-tune | **Not started** | No dataset or training code. GTSinger only in the roadmap (license check needed). |
| 5. Combine + app | **Not started** | Command-line scripts only. No UI or app code. |
| 6. Launch | **Not started** | No packaging, hosting or release files. |

## 14. Gaps to MVP and next steps

**MVP:** one Tamil sentence -> a 15-30 s sung clip, and 7 of 10 listeners say the lyrics are clear.

What exists: Tamil text is sung end-to-end (tamil_one.txt, 6 s, pitch error 1.3 cents). A 5-line listener file exists (`tests/data/tamil_listen5.txt`).

Gaps:

- No clip of 15-30 s has been checked in this guide (tamil_one is 6 s). Length of a tamil_listen5 render: **unknown**.
- No listener test results exist (**unknown** clarity).
- Female voice range warning (O4) on every Tamil Pallavi render.
- 14 Tamil grammar items undecided; Tamil word lists missing; edge word marks checked only for one Tamil line.
- Voice still sounds like speech re-pitched (O1).

Next 10 actions, smallest first:

1. Render `tests/data/tamil_listen5.txt` with Pallavi, `--octave 0`, hold on and off; note the clip length (target 15-30 s).
2. Run `--dump-syllables` on all 20 lines of `tamil_lines.txt` and check for "marks for N words" warnings (TODO_TAMIL #11).
3. Fix O4: choose the range check by voice gender (warning only, small change + test).
4. Run the listener test: 10 Tamil listeners, A/B on/off, write the scores into a file in the repo.
5. Ask a native speaker to decide TODO_TAMIL rows 1-14; write the decisions in the file.
6. Code the decided rules with one test per row.
7. Add small Tamil function / emotion / sound word lists for the auto rules (TODO_TAMIL #10).
8. Decide and code the short-note coda cap (TODO_TAMIL #12).
9. Edit loop: `--score score.json` in sing_world so a hand-fixed score can be re-sung (roadmap 3, O12).
10. Singer sound: onset consonants before the beat (O7) and a small singer's formant boost (O1); A/B with listeners.

## 15. Glossary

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
