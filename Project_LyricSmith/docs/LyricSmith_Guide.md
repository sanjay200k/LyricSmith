# LyricSmith - Guide

# Part 1 - For everyone

This part is for the owner, friends and partners. Chapters 1-10 use plain English; a computer word is explained the first time it appears, and chapter 14 (Glossary) has them all. Each chapter starts with a blue "In short" box. Lines marked **For developers** give the exact flag, default, file and function.

Guide version 3.10, 2026-12-23. This version fixes the docs builder and some wrong numbers (chapter 3, last row); no song sounds different. Owner-facing explainer: `docs\HOW_IT_WORKS.md` / `docs\HOW_IT_WORKS.pdf` (how every step works, the timing rules with a worked example, honest results). Every number comes from a result file on this PC (`docs\guide_numbers.json` lists them). A number that was never measured says "not measured". A listening test that nobody has rated yet says "ratings pending". Nothing is guessed. Things that are not finished are marked **experimental** or **in progress**, never "done".

## 1. One-page summary

> In short: LyricSmith turns the words of a song into a sung vocal. It is a working test system: English works well, Tamil works with the plain voice, and Tamil with a singer's voice still has unclear words.

1. You give it **lyrics** (a text file): Tamil, English or Tanglish.
2. It **plans** every syllable (fast, normal, slow or hold), a new tune and the pauses. The code decides; you do not mark anything by hand.
3. A free **computer voice** (edge-tts) says each line, one voice for the whole song.
4. **WORLD** bends that speech onto the notes and stretches the vowels (the "robot" voice).
5. Optionally **Seed-VC** re-creates the vocal in a singer's voice colour (SVC). It needs the graphics card.
6. A **voice gate** checks every piece of the converted voice, and **focus clarity** makes the important words crisp.
7. The program mixes and saves `out\<tag>\sing_world<tag>.wav` (plus mp3, mid, lrc). If anything fails, you still get a song.
8. **Status:** final Tamil pack: {{ratings.final_ta.status}} (partial; mostly 1 out of 5); the English pack is not built yet (the PC ran low on memory). Pattern transfer with the demo pattern: no improvement by the owner's ear ({{ear.pattern_xfer.date}}). Tamil clarity with SVC is **not solved**.

![Lyrics to song](img/flow.png)

## 2. How it works now

> In short: one command reads the lyrics, decides the delivery, makes a WORLD vocal, optionally converts it with Seed-VC in a second Python setup, checks the voice, adds clarity on key words, levels and mixes it, and writes files to `out\<tag>\`. This chapter shows every stage, the file and function that does it, and the flag that controls it.

### 2.1 The whole flow in one picture

![How a song is made now](img/svc.png)

With the default `--renderer world` the song stops after the WORLD vocal (box 5) and goes straight to the mix. `--renderer svc` adds boxes 6-12.

### 2.2 Stage table

| # | Stage | Input | What happens | Output | File : function | Flag | Default |
|---|---|---|---|---|---|---|---|
| 1 | Lyrics | `.txt` (UTF-8) | read lines, labels, markup, stanzas | parsed lines | `lyricsmith/lyrics_parser.py` : `read_lyrics`, `parse` | `--lyrics` | `sing.txt` |
| 2 | Language detect | lines | Tamil script, Tanglish (>= 15 % common Tamil words, at least 2) or neither; fills the preset values you did not type | flags | `lyricsmith/tamil_preset.py` : `detect`, `resolve` | `--tamil-preset auto/on/off` | auto |
| 3 | One TTS voice | voice name | one edge-tts voice for the whole song; Tamil script with a non-Tamil voice -> `ta-IN-PallaviNeural`; edge-tts tried 3 times per line before the Windows voice | voice | `tamil_preset.tamil_voice`, `vocal_renderer.tts_line` | `--voice` | `en-US-GuyNeural` |
| 4 | Delivery plan | lines | speed level per syllable (fast / normal / slow / hold) by rules, notes, loudness, pauses | `score<tag>.json` | `delivery.build_score` (or `template_engine.fit`) | `--speed-source`, `--template` | rules |
| 5 | WORLD pitch + time | TTS line + score | WORLD analysis, consonant copied 1:1 before the beat, vowel stretched, new pitch | dry vocal | `vocal_renderer.render_world` | `--onset-fix` | on |
| 5b | or raw source | TTS line | the TTS is only time-warped (WSOLA, speech pitch kept); Seed-VC converts it; one WORLD pass sets the melody | Seed-VC input | `lyricsmith/svc_source.py` | `--svc-source world/raw`, `--svc-raw-register` | world / on |
| 6 | Expression light | dry vocal plan | scoop, drift and late vibrato on held vowels only | pitch curve | `expression.py`, `tools/expr_light_held.json` | `--expression on/off/light` | on (Tamil preset: light) |
| 7 | Geminate fix | Tamil syllables | sonorant geminate (ம்ம ல்ல) consonant 1.75x longer; stop geminate (ப்ப த்த) keeps the TTS closure, never squeezed | dry vocal | `vocal_renderer.plan_geminates` | `--geminate-fix` | off (Tamil preset: on) |
| 8 | Seed-VC | dry vocal, reference voice | singing voice conversion, chunk by chunk, in `.venv_svs` | converted vocal | `workers/svc_worker.py` : `run_seedvc_lib` | `--renderer svc`, `--svc-quality` | world / balanced |
| 9 | Voice gate | each converted chunk | voice match and pitch checked; a bad chunk is converted again (new seed, fewer steps, other precision, smaller pieces), else the pitch-moved WORLD vocal fills it | gated vocal | `svc_worker.gate_pieces` | `--voice-gate v2/v1` | v2 |
| 10 | Joins + level step | chunks | one 40 ms crossfade at the quietest point; each chunk keeps its loudness relative to the WORLD vocal | joined vocal | `svc_worker.assemble`, `renderers/svc.py` : `level_match` | `--svc-level-match` | on |
| 11 | Focus clarity | joined vocal, WORLD vocal | importance map per word; key words get a crisp WORLD consonant start, soft words stay pure Seed-VC | clear vocal | `lyricsmith/importance.py`, `clarity.focus_mix` | `--focus`, `--focus-strength`, `--onset-search` | off (Tamil preset: on, 0.7) / v2 |
| 12 | Pause gate + peak | clear vocal | silence where the WORLD vocal is silent >= 150 ms; peak 0.9 | final vocal | `renderers/svc.py` : `pause_gate` | - | always |
| 13 | Mix and master | vocal (+ backing) | EQ, de-esser, compressor, reverb, -14 LUFS, true peak -1 dBTP | stereo mix | `lyricsmith/audio_mixer.py` : `vocal_chain`, `master` | `--backing` | off |
| 14 | Files | mix + score | 24-bit wav, mp3, MIDI, LRC, score, delivery report, `render.json` | `out\<tag>\sing_world<tag>.wav` | `lyricsmith/main.py` : `main` | `--tag`, `--out-dir` | `out\<tag>\` |

**For developers.** `sing_world.py` is a thin wrapper around `lyricsmith/main.py:main`. With `--tag _ta1` the files are `out\ta1\sing_world_ta1.wav` and so on: the folder drops the underscore, the file names keep the tag as typed.

### 2.3 Language detect and the Tamil preset

**Detection** (`tamil_preset.detect`): any Tamil letter means Tamil. Otherwise the lyrics count as Tanglish when at least 2 words, and at least 15 % of all words, are in a list of about 100 common Tamil words in Latin letters (`TANGLISH`, e.g. `nee naan kadhal nenje uyire mazhai`).

**What the preset fills** (`tamil_preset.PRESET`; only options you did not type):

| Option | Tamil preset | Without the preset | Why |
|---|---|---|---|
| `--octave` | 0 | -1 | the ta-IN voices are female: their own range |
| `--expression` | light | on | scoop / drift / vibrato on held vowels only; short Tamil syllables stay plain |
| `--bpm` | 80 | 80 (template: its own) | room for every akshara |
| `--stretch-cap` | 2 | off | a line sung more than 2x longer than spoken -> slower TTS instead of long vowels |
| `--svc-pitch-match` | on | on | - |
| `--onset-blend` | 0.4 | 0 | crisper word starts after SVC |
| `--clarity-mix` | 0.15 | 0 | articulation above 2 kHz |
| `--geminate-fix` | on | off | ம்ம ல்ல longer, ப்ப த்த closure kept |
| `--focus` | on (strength 0.7) | off | clarity only on key words |
| `--voice` | `ta-IN-PallaviNeural` when the voice cannot read Tamil script | as typed | an English voice gets no Tamil audio from edge-tts |

A flag you type always wins (argparse defaults are `None`, so "typed" can be detected). `--tamil-preset on` forces the preset, `off` disables it. The run prints `Tamil preset: ...` with what it filled. The golden check passes `--tamil-preset off --onset-fix off --out-dir .`, so it always tests the old path.

### 2.4 Tamil front-end

![Tamil front-end](img/tamil.png)

File: `lyricsmith/tamil_prosody.py` (stdlib only; moved from `text_frontend/tamil.py` on refactor day 1, the old path is a shim). Version 0, made on 2026-12-06 in 7 commits.

#### Splitting rules (`split_aksharas`)

- Text is normalized first: Unicode NFC, ZWJ/ZWNJ removed, one space (`normalize`).
- Letters are read as units (`_units`): **V** = a vowel-bearing unit (an independent vowel like அ, or a consonant with a vowel sign like மா, or a consonant with the inherent "a" like த), **C** = a mei (consonant with pulli, like ம்) or ஃ, **X** = anything else.
- Each V starts a new syllable.
- A C after a vowel joins the syllable before it as its **coda** (அம்மா -> அம் | மா).
- C units before the first vowel of a word join forward as onset (ஸ்ரீ stays one syllable).
- Other characters (digits, Latin) are glued to the current syllable (TODO_TAMIL #9).

#### Tags (`tag`)

| Tag | Values | Rule |
|---|---|---|
| `length` | kuril / nedil | kuril = அ இ உ எ ஒ (and the inherent a). nedil = ஆ ஈ ஊ ஏ ஐ ஓ ஔ |
| `coda` | text or None | The mei(s) after the vowel |
| `coda_type` | sonorant / stop / None | sonorant = ம ன ண ங ஞ ந ல ள ழ ர ய வ. stop = க ச ட த ப ற. A multi-mei coda is "stop" if any stop is in it. Grantha (ஷ ஸ ஜ ஹ) and ஃ = None |
| `weight` | heavy / light | heavy = nedil or any coda. light = open kuril |
| `romanized` | text | ISO-15919-style, letter by letter (no sandhi, க is always k) |

#### Hold rules (`holdable`, `hold_index`)

- **heavy_coda_hold** (config `tamil_prosody.HEAVY_CODA_HOLD = True`; CLI `--heavy-coda-hold` / `--no-heavy-coda-hold` in delivery.py and sing_world.py).
- A syllable is **holdable** if it is nedil, or (only when heavy_coda_hold is on) a kuril with a sonorant coda.
- A word's drag goes to: the last syllable if holdable; else, if the last syllable is a stop-coda kuril, the nearest earlier nedil; else (open kuril) the nearest earlier holdable syllable; none -> no hold, kept short. Same word only.
- Non-holdable Tamil syllables stay at speed level 2 or less and never get hold style, vibrato or swell.
- In sing_world, a held Tamil syllable's coda uses at most the last 15 % of the note (`TAMIL_HOLD_CODA = 0.15`). English is unchanged.
- The report explains moves, e.g. "Tamil: ணம் is kuril, no holdable syllable -> kept short".
- Template engine: `fit.wants_long` uses `holdable`, so a nedil (or kuril + sonorant coda when heavy_coda_hold is on) asks for a long slot (section 15.9).
- Expression `--gamaka`: only held nedil notes get the gamaka (section 2.8).

#### Examples (real output of the Tamil front-end, run 2026-12-07)

| Word | Split | Tags per syllable (length, coda_type, weight) | Romanized | Hold on / off |
|---|---|---|---|---|
| அம்மா | அம் \| மா | அம்: kuril, sonorant, heavy. மா: nedil, -, heavy | ammā | மா / மா |
| தமிழ் | த \| மிழ் | த: kuril, -, light. மிழ்: kuril, sonorant, heavy | tamiḻ | மிழ் / none |
| பாட்டு | பாட் \| டு | பாட்: nedil, stop, heavy. டு: kuril, -, light | pāṭṭu | பாட் / பாட் |
| கண் | கண் | கண்: kuril, sonorant, heavy | kaṇ | கண் / none |
| உள்ளம் | உள் \| ளம் | உள்: kuril, sonorant, heavy. ளம்: kuril, sonorant, heavy | uḷḷam | ளம் / none |

"Hold on / off" = which syllable `hold_index` picks with heavy_coda_hold on / off. In பாட்டு the final டு is an open kuril, so the hold moves back to the nedil பாட்.

#### Tamil end-to-end check (2026-12-07)

`tests/data/tamil_one.txt` (வாழ்க்கை ஒரு பயணம்) with `ta-IN-PallaviNeural --octave 0`: 7 notes, clip 6.06 s. Range warning printed: "sung range 285-403 Hz is outside 75-400 Hz; try --octave -1" (issue O4). With `--no-heavy-coda-hold` the report says ணம் "no holdable syllable -> kept short".

#### Writing Tamil lyrics files on Windows

Write and save Tamil lyrics files in **PyCharm** (UTF-8). Do not paste Tamil text into PowerShell 5 (for example with `echo` or `Set-Content`): PowerShell 5 breaks Tamil paste, and `Set-Content` uses the ANSI code page by default. Scripts read files as UTF-8 (BOM-safe). For ad-hoc `python -c` that prints Tamil, set `$env:PYTHONIOENCODING = "utf-8"` first.

### 2.5 Delivery plan (fast, normal, slow, hold)

**Speed levels** (`lyricsmith/melody_generator.py`): `LEVELS = {1: fast 0.5, 2: normal 1.0, 3: slow 1.5, 4: hold 2.5}` beat units, multiplied by `BEAT_UNIT = 0.5`, so fast / normal / slow / hold = **0.25 / 0.5 / 0.75 / 1.25 beats**. `speed_level(w, is_func, final_syl, tags)` picks the level: function words fast, key words slow, the last syllable of a line held, drag markup `~` x1 -> slow, x2+ -> hold, `[slow]` / `[fast]` one level up / down. The melody is squeezed into the median +-4 semitones (`squeeze_notes`, `PITCH_WINDOW`).

**Rules vs learned** (`--speed-source`): `rules` (default) = `speed_level`; `learned` = k-NN from `patterns.db` with the rule as fallback (section 15.7); repeats (`word*N`) and `[slow]/[fast]` tags always stay rules.

**templates.json** (old delivery path, `fit_template.py`): 10 templates (`lullaby`, `ballad`, `sad_slow`, `pop_bounce`, `power_chorus`, `hook_chant`, `kuthu`, `rap_burst`, `folk_story`, `prayer`) + 8 mood word lists. **Auto pick:** `song_features` (syllables per line mean + spread, stanzas, repeated lines / words, sound words, `!` `?`, line-end punctuation, mood hits, repeat 0..1, energy 0..1) -> `score_template` with `WEIGHTS = dict(syl=1.0, pattern=0.3, mood=2.0, repeat=1.0, energy=1.0)` -> top 3 + a one-line reason in `fit<tag>.txt`. `--template ID` overrides.

**Template engine** (`--template X.template.json`): skeleton of a reference song (tempo, sections, slots, contour shapes; never notes or lyrics); DP fits syllables into slots; nedil takes long slots. Details: section 15.9.

**Stretch caps.**

| Where | Cap | What happens past it |
|---|---|---|
| `sing_voice.py` (old renderer) | `MAX_STRETCH = 3.0` per clip; `MAX_SHIFT = 4.0` st | longer = `hold_vowel` loops the 30-70 % middle |
| `sing_world` WORLD path, English | `--stretch-cap` off (default) | vowel core stretched as needed (onset fix keeps consonants 1:1) |
| `sing_world` WORLD path, Tamil preset | `--stretch-cap 2` | line sung > 2x longer than spoken -> edge-tts rate -10 .. -50 % (`tts_for_line`, cache key `_r-20` etc.) |

### 2.6 The WORLD voice

![Render, chain and master](img/audio.png)

All functions below are in `lyricsmith/vocal_renderer.py` and `lyricsmith/audio_mixer.py` (moved from `sing_world.py`; the old names still work through `sing_world.py`).

#### edge-tts word timing

`vocal_renderer.tts_line` sends one whole line (score words joined, markup removed) to edge-tts with `boundary="WordBoundary"`. The stream gives audio chunks and one event per word with offset and duration (100 ns units, divided by 1e7 = seconds). Audio is saved as `cache/<key>.mp3`, marks as `cache/<key>.json`, key = sha1("voice|text")[:16]. edge-tts is tried 3 times per line (`EDGE_TRIES`); if it still fails, Windows SAPI is used (another voice, no word times, a loud warning; the line is listed in `render.json` `tts_fallback_lines`). Default voice: `en-US-GuyNeural`.

Word borders: if the mark count equals the score word count, edge times are used (`align_words`); else words are spread by letter count (warning). Each word may run 30 ms into the next gap. Touching borders move to the quietest frame within +-30 ms (`snap_spans`).

#### WORLD resynthesis

- Analysis (`analyse`): `harvest` (f0 60-400 Hz, 5 ms frames) -> `stonemask` -> `cheaptrick` (spectral envelope sp) -> `d4c` (aperiodicity ap). Cached as `cache/<key>_world.npz`.
- **Kept** from speech: the spectral envelope (the vowel and consonant sounds = the words) and the aperiodicity (noise parts), and the real speed of consonants.
- **Replaced**: f0 (the speaking melody is thrown away), vowel length (time map), loudness, voicing inside vowel cores.
- Synthesis (`synth_line`): `pw.synthesize(f0, sp, ap, 44100, 5.0)`, one call per line, so a line is legato.

#### Vowel-core stretch

- Features per frame (`features`): low-band energy, vowel strength (300-3500 Hz minus a low-band penalty), spectral flux, flatness.
- Syllable split (`split_syllables`): find vowel peaks (`find_nuclei`), cut between them so consonants go to the syllable that spells them (`cut_between`); fallback cut in the lowest valley.
- Vowel core (`vowel_core`): grow from the peak while within 7 dB (`CORE_DROP_DB`), flux < 6, flatness < 0.5, min 15 ms.
- Time map (`map_syllable`): output frames = dur_s x gate x 200. Consonants keep speed x1.0 (may shrink to x0.3, never more than x1.3 = `CONS_CAP`). The core fills the rest. Long holds: 85 % of the time walks through the first 70 % of the core, the end plays the closing sound late. Small envelope drift keeps long vowels alive.
- With `--onset-fix on` (default) the onset consonant is **not** time-mapped at all: it is copied frame by frame (section 2.7). `map_syllable` then maps only the vowel part.

#### Pitch, vibrato, glide

- `note_midi`: note + 12 x octave + detune; scoop and fall bends.
- `transition`: pitch moves in the last 60 ms before the next vowel core (on the consonant), at least 40 ms. With `glide_from` (a jump of 3+ semitones): 80 ms slide, may go into the first third of the next vowel. Cosine shape (`bridge`).
- `add_vibrato`: only on cores with `vib_cents`; starts at `vib_delay` x duration, 0.2 s fade-in, depth grows 60 % -> 100 %, rate 5.5 Hz +- 0.3 random per note, 20 ms fade-out.
- Global drift: random, smoothed, about 1.5 cents.
- Extra: edge air (more breath at note edges), shimmer (+-0.35 dB at 3-6 Hz on notes >= 0.3 s), breath noise before lines after a gap >= 0.3 s (level -28 dB below the voice peak, whisper -22 dB).
- With `--expression on` (default) the old `add_vibrato` and the old +-1.5 cent global drift are **not** used: `pitch_curve_expr` + `expression.pitch_parts` replace them (section 2.8). Score `vib_cents` and `glide_from` at word starts are then ignored.

#### Vocal chain (`vocal_chain`), in order

| Step | Setting |
|---|---|
| High-pass | 80 Hz, 2nd-order Butterworth |
| Peaking EQ | +2 dB at 3 kHz, Q 1 |
| De-esser | 6-8 kHz band, threshold -30 dB, max cut 6 dB, attack 1 ms, release 40 ms |
| Compressor | threshold -18 dB, ratio 3:1, attack 5 ms, release 80 ms (1 ms blocks) |
| Normalize | peak 0.9 |
| Plate reverb | Freeverb style: pre-delay 20 ms, high-pass 200 Hz into reverb, 8 combs (feedback 0.84, damp 0.3), 4 all-passes, right channel +23 samples, about 1.2 s decay, 15 % wet |

#### Backing (only with `--backing`)

`audio_mixer.backing_audio`: one chord per bar (4 beats) chosen by `pick_chords` (triad that covers the most sung time, pop progression bonus, last bar = home chord). Pad (3 notes), bass on beats 1 and 3, drums: ballad = kick 1, snare 3, hat each beat; pop = kicks 1+3, snares 2+4, 8th hats; none = no drums.
With `--template` on a non-4/4 template (e.g. 12/8), main warns: "--backing plays straight 4/4 bars".

#### Mix and master (`master`)

1. Backing gain so backing loudness = voice loudness - 3 dB.
2. Gain to **-14.0 LUFS** (BS.1770-4: K-weighting, 400 ms blocks, 75 % overlap, -70 LUFS absolute gate, -10 LU relative gate).
3. `limit`: lookahead 5 ms limiter on the **true peak** (4x oversampled), ceiling **-1.0 dBTP**, up to 4 passes + final trim.
4. Loudness checked again and topped up (up to 3 passes, within 0.1 LU).
5. Output: 24-bit stereo 44.1 kHz WAV (`write_wav24`), MP3 320 kbit/s via ffmpeg (`write_mp3`), MIDI and LRC.

### 2.7 Onset fix and geminate fix

**Onset fix** (`--onset-fix on`, default):

![Onset fix](img/onset.png)

Code: `lyricsmith/vocal_renderer.py` (`onset_consonant`, `map_syllable_fix`, `consonant_leads`, `smooth_cuts`, `cons_glide`, `plan_line_fix`). Commit `89bf2ae` (2026-12-07). WORLD path only; the mix chain is untouched.

#### Why word starts sounded bad before

Diagnosis with `tools/debug_onsets.py` on `tests/data/tamil_listen5.txt` (5 words, 11 syllables, 80 bpm), from PROJECT_SCAN changelog:

- The onset consonant was played **on** the beat, so the vowel started **63 ms late** on average (up to **120 ms** on மா, மி). Real singers start the consonant before the beat (old issue O7).
- The scoop and the pitch move landed 30-60 ms after the beat, **inside the consonant**.
- The consonant time scale was 1.00 at 80 bpm (not squashed there).
- `edge_air` added +0.10 aperiodicity on consonants (more noise at the word start).

#### What the fix does (`--onset-fix on`, default)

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

#### Result

A/B `out\ab_onset\on.wav` / `off.wav` (PROJECT_SCAN): voiced 99 % both, -14 LUFS; eval_voice pitch error median 7.6 cents (on) vs 6.3 cents (off). The number is a little worse because `eval_voice` measures from the beat and the scoop now starts there. Judge by ear. Tests: `tests/test_onset.py`, 11/11 pass (section 15.3).

Debug a word: `.venv311\Scripts\python.exe tools\debug_onsets.py --words மா,மி` -> table + one PNG per word in `out\debug_onsets\`.

#### Geminate fix (`--geminate-fix on`, Tamil preset)

Tamil doubles consonants (geminates): பாட்டு, அம்மா, சிரிப்பு. Spoken, a stop geminate has a short silent closure and then a burst; a sonorant geminate is simply a longer ம or ல.

| Case | What the fix does | Number |
|---|---|---|
| Sonorant geminate (ம்ம ல்ல ன்ன) | the coda of syllable i and the onset of syllable i+1 are both made longer | x1.75 (`GEM_SON_SCALE`) |
| Stop geminate / cluster (ப்ப த்த ட்க) | the TTS closure (coda) is never squeezed, held at most 20 ms longer; the release burst is copied 1:1 by the onset fix | <= 20 ms (`GEM_STOP_HOLD` 4 frames) |

The first version inserted 60-120 ms of silence for a stop closure. It sounded like a word break, so it was removed on 2026-12-10 (`docs\DECISIONS.md`). Needs `--onset-fix on`. Debug one word: `.venv311\Scripts\python.exe tools\debug_onsets.py --words சிரிப்பு`.

### 2.8 Expression and expression light

File: `expression.py` (303 lines) + `expression.json`. Used by `vocal_renderer.pitch_curve_expr`, `plan_line` / `plan_line_fix` and `render_world`. Committed in `c5428e8` (2026-12-07, "expression phase A").

- **Switch:** `--expression on` (default) / `off`. Off = none of this runs and the old random draws stay the same, so the WAV is **byte-identical** to the old output (checked: tamil_listen5 sha 5B00F8E0... before and after, PROJECT_SCAN section 10).
- **Settings:** `--expr-config PATH` (default `expression.json`); values in section 15.4.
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

**Expression light** (`--expression light`, Tamil preset): the same engine with `tools/expr_light_held.json`. Scoop, drift and vibrato act only on held vowels; short syllables and consonants keep the plain note, so short Tamil syllables are not smeared.

### 2.9 Seed-VC renderer

| Renderer | What | Status |
|---|---|---|
| `world` | `render_world` unchanged; golden check stays SAME | works |
| `svc` | `SvcRenderer`: WORLD vocal -> `job.json` -> Seed-VC (DiT f0-conditioned 44 kHz) -> join -> onset blend / clarity mix -> pause gate | works, test only |
| `svs` | singing model from notes (DiffSinger idea) | placeholder: WARN + WORLD vocal |

**Presets** (`lyricsmith/svc_settings.py`, stdlib only so `.venv_svs` can import it): `fast` = 15 steps, cfg 0.9, 2 lines/chunk; `balanced` (default) = 25, 0.9, 2; `best` = 30, 0.9, 1. `--svc-steps / --svc-cfg / --svc-chunk-lines` override single values. Old default (before v3.2) = 15 / 0.7 / 1.

**Seed and cache.** `seed_all(seed + chunk start sample)` before every chunk: the same input gives the same take whatever the grouping. The cache key (version 3) is in section 2.13. Cached takes live in `out\cache\svc\<2>\<key>.wav`.

**Clarity check + retry** (worker, whisper-small on CPU). Per lyric line: English WER > 0.25 -> retry; Tamil (no `--svc-asr-max`): the dry WORLD line is transcribed too, `loss = min(err, 1) - min(base, 1)`, retry when loss > 0.20; skipped when the WORLD line itself has CER > 0.85 (garbage baseline). The retry converts that line alone with the next preset's steps (25 -> 30; at 30: same steps, seed + 7919), spliced in with an equal-power crossfade, **kept only if its error drops**. Total retry time is capped by `--svc-retry-budget-s` (180 s). Example of why: run `tamilC` spent {{run.tamilC.retry_s}} s on {{run.tamilC.retries}} retries before the budget existed.

**Pitch match** (`pitch_gap.plan_match`, default on). Song centre = median MIDI of the score after `--octave`; reference centre from `NAME_info.json` (or autocorrelation of the wav).

1. |gap| <= 4 st (`TOL_ST`): no shift.
2. Else the nearest whole octave, if it lands within 4 st **or** `--backing` is on (an octave keeps the key of the chords).
3. Else whole semitones (no backing only) + a warning that the voice stays in the reference range.
4. The shift goes into the job `semitone` (Seed-VC f0 condition); the content still comes from the unshifted WORLD vocal. **No shift back after SVC**: it could only land within 4 st when the octave already does, and a second WORLD pitch pass adds artefacts.

An explicit `--svc-semitone` turns pitch match off. `--auto-pitch` (older) applies `suggest_semitone` (rounded gap, +-12; whole octaves with backing).

**Source voice** (`--source-voice auto`, opt-in): `pick_source` chooses the TTS gender by the reference centre (below MIDI 60 = male: `ta-IN-ValluvarNeural` / `en-US-GuyNeural`; else `ta-IN-PallaviNeural` / `en-US-JennyNeural`) and octave 0 or -1, whichever is nearest. Typed `--voice` / `--octave` win.

**Consonant onset detection + blend** (`lyricsmith/clarity.py`). For every word start (syllable `sidx` 0) in the score, search -80 .. +40 ms around the planned time (with `--onset-search v2`, the default, the search starts after the previous word's vowel when that vowel is still sounding); the vowel onset is the first frame with energy >= half the local peak and zero-crossing rate < 0.08; the consonant span reaches 20-40 ms back to the first noisy frame (fallback: 30 ms at the word start). `onset_blend(svc, world, spans, amount)` crossfades the level-matched WORLD consonant into the SVC vocal with 6 ms raised-cosine edges. Applied after `fit_length`, before `pause_gate`. Detection is by signal, not from the WORLD plan (the renderer does not keep the plan).

**Clarity mix** (`clarity_mix`): the WORLD vocal through a 4th-order Butterworth high-pass at 2 kHz (`sosfiltfilt`, zero phase), level-matched, mixed under the SVC vocal at 0..0.3. 0 = input returned unchanged. The extra result is saved as `out\svc_work\<tag>\svc_clarity.wav`.

**Pause gate**: where the WORLD vocal is below -45 dB for >= 150 ms, the SVC vocal is silenced too.

**Precision (fp32 / fp16).** `fast` and `balanced` run in fp32 by default, `best` in fp16 (`svc_settings.FP16_DEFAULT`). On the GTX 1650, 8 Tamil lines at 25 steps took {{run.fp16_off.convert_s}} s in fp32 and {{run.fp16_on.convert_s}} s in fp16, peak VRAM {{run.fp16_off.peak_vram_mb}} vs {{run.fp16_on.peak_vram_mb}} MB, with the same word distance. `--svc-fp16 on/off` overrides.

**Onset search v2** (`--onset-search v2`, default). Word starts for the onset blend and focus clarity are searched from -80 ms. Version 1 often found the previous word's vowel instead; version 2 skips a vowel that is still sounding at the start of the window. See chapter 3 for the numbers.

**Raw source** (`--svc-source raw`, **experimental**). Seed-VC gets the raw TTS, only time-warped (WSOLA, speech pitch kept), instead of the WORLD vocal; after Seed-VC one WORLD pass sets the melody. With `--svc-raw-register on` (default) Seed-VC converts in the target singer's range (its shift includes the pitch-match semitones). The default stays `world` until the ratings decide.

### 2.10 Voice gate, joins and the level step

One song must be one voice. The worker checks every converted chunk (`svc_worker.gate_pieces`, `--voice-gate v2`):

| Check | Fails when | Constant |
|---|---|---|
| voice match (CAMPPlus speaker similarity) | below the song median - 0.15, or below 0.30 | `GATE_SPK_DROP`, `GATE_SPK_MIN` |
| pitch vs the planned pitch | median f0 more than 5 semitones off | `GATE_F0_ST` |
| pitch vs the reference singer (v2) | more than an octave from the singer's median f0 | `GATE_REF_ST` |
| whole song (v2) | song median voice match below 0.50 -> loud warning, `voice_ok: false` in `render.json` | `GATE_SONG_SPK` |

A failing chunk is converted again in this order (`GATE_LADDER`): new seed, fewer steps, the other precision, smaller pieces. If all fail, that chunk uses the WORLD vocal moved by the pitch-match semitones, with a warning. It **never** falls back to the raw TTS voice (that was the "girl voice" bug, chapter 3). Clarity retakes (the whisper retry) must pass the same gate. Every chunk prints one line: `voice gate: chunk k ... seed ... steps ... spk ... f0 ... (expected ...) -> ok / FAIL`.

**Joins.** Chunks overlap; they are joined with one 40 ms equal-power crossfade at the quietest point of the overlap (`JOIN_XF_S`), the later take level-matched to the earlier one (at most 6 dB, chained along the song).

**Level step** (`--svc-level-match on`, `renderers/svc.py:level_match`). Seed-VC sets each chunk's loudness on its own. The level step gives each chunk the same level relative to its WORLD source, at most 6 dB, with 40 ms ramps.

**Clarity blends use the pitch-moved WORLD vocal.** Every blend and fallback takes the WORLD vocal moved by the pitch-match semitones (`voice_gate.py`), so a blend never adds a second, higher voice.

### 2.11 Focus clarity

Each word gets an importance score from 0 to 1, and focus clarity uses it. **Key** words (about 30 %) get a crisp consonant start taken from the clear WORLD voice; **normal** words get the mild blend; **soft** words stay pure Seed-VC: natural, a little smeared.

The importance map rules (`lyricsmith/importance.py`; print them with `--dump-importance`):

| Rule | Points |
|---|---|
| Content word | 0.45 (a filler word starts at 0.05; lists `TA_LOW` / `EN_LOW`) |
| Line end | +0.2 |
| Line start | +0.05 |
| Chorus line | +0.1 |
| Rhyme at the line end | +0.1 |
| Heavy first syllable | +0.05 |
| Held note | +0.05 |
| `^` on the word | always 1.0 |

The top 30 % of the non-filler words are **key**. Filler words, and words with a score of 0.2 or less, are **soft**; the rest are **normal**.

**Focus mask** (`clarity.focus_mix`, `--focus on`, s = `--focus-strength`):

- **Key word:** the WORLD consonant start is blended in at 0.6 + 0.4·s over 60 + 30·s ms, with 15-25 ms smooth ramps and the level matched to Seed-VC. The first syllable's vowel gets 0.35 + 0.15·s of the WORLD voice. Syllables after a Tamil cluster or geminate get their own crisp start.
- **Normal word:** the plain `--onset-blend` / `--clarity-mix` values.
- **Soft word:** pure Seed-VC.
- **Held vowel:** never touched after 150 ms.
- **Lost burst:** if a word still loses its consonant burst, its blend goes up by 0.25, at most 2 times (auto-repair).

A real singer does not sing every word equally clearly either: small words can be soft and quick, the words that carry the meaning are crisp.

### 2.12 Folders, the three Python setups and the graphics card

![Folder map](img/folders.png)

| Folder | What is in it |
|---|---|
| `Project_LyricSmith` | The main folder. Run every command from here |
| `songs\` | Your lyrics files (`ta_amma.txt`, `my_song.txt`, ...) |
| `tests\data\` | Test lyrics: `en_50.txt`, `tanglish_50.txt`, `ta_40.txt`, `tamil_one.txt` |
| `input_voice_data\` | Raw recordings you drop in. Private, git-ignored |
| `voices\` | Prepared voices: `NAME_ref.wav`, `NAME_candidates\`, `NAME_info.json` |
| `out\<tag>\` | Finished songs: `.wav`, `.mp3`, `.lrc`, `.mid`, `score<tag>.json`, `delivery<tag>.txt` |
| `out\eval\` | Measurements: sweep reports, Tamil compares |
| `out\cache\svc\` | Converted SVC pieces for reuse |
| `out\svc_work\<tag>\` | SVC job files: `job.json`, `result.json`, `dry_world.wav` |
| `out\sweep\`, `out\bench\` | Settings tests and speed tests |
| `cache\` | Talking-voice clips (so the internet is needed only once per line) |
| `docs\` | This guide, `DECISIONS.md`, `build_guide.py` |
| `tools\`, `workers\` | Helper scripts; the SVC worker |

**The three Python setups (venvs)** - a venv is a separate Python folder with its own packages:

| Venv | Python | Runs |
|---|---|---|
| `.venv311` | 3.11 | **Everything you type**: sing_world, prepare_voice, doctor, golden check, sweep prep/gate/report, this guide |
| `.venv_svs` | 3.11 + torch (CUDA) | Only the SVC worker, eval_svc, sweep run, bench, spk_pick (started for you by `--renderer svc`) |
| `.venv` | 3.14 | Old light scripts (make_song, delivery, fit_template) and the tests |

**Graphics card limits (GTX 1650, 4 GB VRAM).** Seed-VC peaks at about 2.2-2.4 GB here ({{run.fp16_off.peak_vram_mb}} MB in fp32 on 8 Tamil lines). Whisper for the clarity retry runs on the CPU so it never competes for VRAM. Out of memory -> fewer steps -> shorter chunks -> CPU (slow). Other programs that use the graphics card (browsers, Discord, games) make "out of memory" more likely.

### 2.13 The SVC contract, the server and the cache

**`job.json` -> `result.json`.** The main side (`.venv311`) never imports torch. `renderers/svc.py` (`SvcRenderer.render_array`) writes `out\svc_work\<tag>\dry_world.wav` + `job.json`, then runs `workers/svc_worker.py` in `.venv_svs` (one-shot, or through the server queue `out\svc_work\server\queue`).

| `job.json` key | Meaning |
|---|---|
| `task`, `engine`, `in_wav`, `out_wav`, `ref_wav`, `result_json` | what to do, files |
| `steps`, `cfg_rate`, `chunk_lines`, `length_adjust` (1.0), `setting` | Seed-VC settings (`svc_settings.resolve_svc`) |
| `chunks`, `score_chunks`, `lines` | sample ranges (grouped by `chunk_lines`), one range per lyric line, line texts |
| `semitone`, `f0_condition` (true), `auto_f0_adjust` (false), `sr_hint` | pitch shift from pitch match / `--svc-semitone` |
| `seed` | base seed (1234); each chunk uses seed + its start sample |
| `fp16`, `cache` | precision; chunk cache on / off |
| `asr_retry`, `asr_max`, `asr_device`, `retry_budget_s` | whisper clarity check + retry |
| `gate`, `gate_v` | voice gate on; version (2 = register check, gated retakes, chained joins) |
| `client`, `code_hash` | client-side fix flags (in the cache key); hash of the worker code |

| `result.json` key | Meaning |
|---|---|
| `ok`, `warnings`, `model`, `device` | success, notes, model name, GPU |
| `load_s`, `convert_s`, `retry_s`, `seconds`, `audio_s` | timing (model load only on a cold worker) |
| `peak_vram_mb`, `peak_vram_reserved_mb`, `fp16` | GPU use |
| `chunks`, `joins`, `gate`, `fallback_chunks`, `voice_ok`, `ref_f0` | per chunk: time, steps, cache; join gains; gate stats (spk, f0, expected f0, seed, steps); chunks filled by WORLD; whole-song voice check |
| `asr`, `retries` | clarity check per line |
| `cache`, `code` | cache counts; code hash at job start |

`render.json` (next to them, written by the client) records every flag the render really used, the TTS voice, `tts_fallback_lines`, the gate and join reports and `level_match_report`. The A/B packs read it.

**Server.** `--svc-server start` launches `svc_worker.py --serve` (exits 30 min after the last job); state in `out\svc_work\server\alive.json`; `--svc-server auto` uses it when alive. The server stores the hash of its code; when the worker code on disk changes, the next job restarts it ("server restarted: code changed"), so results never come from old code. Stop it: `.venv_svs\Scripts\python.exe workers\svc_worker.py --stop`.

**Cache** (`out\cache\svc`, `CACHE_VERSION = 3`). A converted chunk is reused only when everything that makes it is the same. The key (`svc_worker.cache_key`) is a sha256 over: the chunk's source samples, the reference voice **audio** (decoded, not file bytes), steps, cfg, length, semitone, f0 flags, the chunk seed, GPU or CPU, fp16, engine, model, the worker code hash, the client fix flags and the preset name. Only full-quality takes are stored (no out-of-memory step cut, split or CPU). `--no-cache` always converts. Known limit: the code hash covers the worker, Seed-VC's `inference.py` and `svc_settings.py`; client-side files (`renderers/svc.py`, `clarity.py`, `svc_source.py`) are not in it, but they act after the cached conversion or change its input samples, which are in the key.

### 2.14 Fallback chain

![Fallback chain](img/fallback.png)

1. Setup missing (no `.venv_svs`, no Seed-VC, no reference voice) -> `WARN --renderer svc: ...; using the WORLD vocal`.
2. Server not alive -> one-shot worker (loads the models, about {{run.final_ta_F.load_s}} s in the last run).
3. Out of memory on a chunk -> fewer steps (half, minimum 5) -> split at the quietest point -> CPU.
4. Voice gate fails -> retry ladder -> pitch-moved WORLD vocal for that chunk (section 2.10).
5. Worker error, no output, or a silent result -> the whole WORLD vocal + WARN.
6. Clarity check error -> warning, the line is kept; never a failed render.
7. `--renderer svs` -> placeholder: WARN + WORLD vocal.

### 2.15 Memory notes

- The PC has one 4 GB graphics card and limited RAM. A Seed-VC render keeps the models (about 2-2.7 GB of VRAM, plus RAM for torch) loaded; an A/B pack renders 6 columns in a row and runs for about an hour.
- Claude Code (the AI assistant that runs long jobs for the owner) **stops a background run when Windows runs low on memory**. On 2026-12-10 this stopped the final pack build twice; the English pack was never finished.
- Before a render or a pack: close Brave, Discord, games and other large programs. A run you start yourself in PowerShell is not stopped by Claude Code.
- The SVC server keeps the models in memory for 30 minutes after the last job. Stop it when you are done: `.venv_svs\Scripts\python.exe workers\svc_worker.py --stop`.

## 3. What changed

> In short: every change from v3.0 to now. Each row says what was wrong, why, what was done, the switch for it, its default, what it achieved and its status. "Tested" = unit tests + measured on real audio; "experimental" = works but not chosen as a default by ear yet.

| Version (commit) | Problem | Cause | Fix | Flag | Default | Result | Status |
|---|---|---|---|---|---|---|---|
| v3.0 (`29dad8c`) | WORLD voice sounds robotic | WORLD keeps the TTS voice colour | Seed-VC singing voice conversion in `.venv_svs`, worker server, crossfade join, pause gate; eval + sweep tools | `--renderer svc`, `--voice-name`, `--svc-server` | world | singer's voice colour; English voice match {{en.s25_c0.9_k2.spk}} | done, tested |
| v3.1 (`92e9e18`) | guide had no real results | - | real sweep results, problems, FAQ; builder checks | - | - | - | done |
| v3.2 (`b5a8ef5`) | no clear SVC default | many settings | presets fast / balanced / best; default balanced = 25 steps, cfg 0.9, 2 lines per chunk | `--svc-quality` | balanced | English WER {{en.s25_c0.9_k2.err}} at about half the time of rank 1 | done, tested |
| v3.2 (`38788b3`) | some lines unclear after SVC | one take per line | whisper check per line, one retry with more steps, kept only if clearer; seed; voice quality report; speaker pick | `--no-asr-retry`, `--svc-seed`, `--svc-asr-max` | check on, seed 1234 | never worse than the first take | done, tested |
| v3.2 (`c763c8a`) | slow repeated renders | every line converted again | chunk cache, fp16 switch, speed bench, test lyric set, pattern DB + learned speed model (code), doctor | `--no-cache`, `--svc-fp16`, `--speed-source` | cache on, rules | learned speed model: fixture only | done (speed model: **experimental**, no real data) |
| v3.3 (`1e2ab73`, `cf5f3fb`, `edcbfcd`) | Tamil words unclear with SVC | song far above the reference voice; blurred consonants | pitch match, consonant onset blend, clarity mix, Tamil preset, stretch cap, `out\<tag>\`, retry budget | `--svc-pitch-match`, `--onset-blend`, `--clarity-mix`, `--tamil-preset`, `--stretch-cap`, `--out-dir`, `--svc-retry-budget-s` | on / 0.4 / 0.15 Tamil | helps a little by ear; whisper-medium loss {{cmp.tamilC_medium.loss}} on `tamilC` | done, tested; Tamil clarity **not solved** |
| v3.4 (`8027bfd`) | guide outdated | - | complete guide, numbers from files | - | - | - | done |
| v3.5 (`e52ee8e`, `06e66ce`) | no blind listening test | - | listening pack, ablation pack (7 named stages) | `ab_pack.py`, `--ablation` | - | {{ratings.abl_ta.status}} (Tamil ablation) | done |
| v3.5 (`fa03b04`) | Tamil doubled consonants blurred | WORLD squeezes closures | geminate fix: sonorant x1.75, stop closure kept; the silent closure insertion was dropped (it sounded like a word break) | `--geminate-fix` | off (Tamil preset on) | - | tested; by ear: ratings pending |
| v3.5 (`173d15e`) | clarity everywhere sounds unnatural; no way to see where words lose shape | - | stage diagnosis (no ASR), importance map, focus clarity, raw source, expression light, fp32 default for fast / balanced, Tamil voice auto-pick | `--focus`, `--focus-strength`, `--svc-source`, `--expression light`, `--dump-importance`, `--svc-fp16` | focus off (Tamil on 0.7), world, fp32 | fp32 {{run.fp16_off.convert_s}} s vs fp16 {{run.fp16_on.convert_s}} s, same quality | tested; focus and raw source **experimental** |
| v3.5 (`14493d8`) | two voices in one song ("girl + boy") | clarity blend mixed the unshifted, octave-higher TTS vocal; raw source forgot the pitch-match shift | blends + fallbacks use the pitch-moved WORLD vocal; voice gate + retry ladder; never raw TTS; 40 ms joins; cache key v2 (code hash + client flags); server restarts on code change; `--force-fresh` | `ab_pack.py --force-fresh` | gate on | raw-source column pitch error {{p0.focus_ta.I.f0err}} st -> {{p0.focus_ta2.I.f0err}} st | done, tested |
| v3.6 (`b4ab492`) | columns sound the same; still a "girl voice" | not known | read-only diagnosis tool | `tools\diag_voice.py` | - | causes found (below) | done |
| v3.6 (`fda8ec4`) | word starts found 80 ms early | onset search started in the previous vowel | onset search v2 | `--onset-search v2/v1` | v2 | Tamil {{p0.focus_ta.onset_edge.v1}} -> {{p0.focus_ta.onset_edge.v2}} of {{p0.focus_ta.onset_words}} words at the window edge; English {{p0.focus_en.onset_edge.v1}} -> {{p0.focus_en.onset_edge.v2}} of {{p0.focus_en.onset_words}} | tested |
| v3.6 (`a73398d`) | a wrong-register chunk could pass; retakes not checked | gate checked only relative match | voice gate v2: register check vs the reference singer, gated retakes, chained join gains, whole-song warning, code hash at job start, cache key v3 (+ preset name) | `--voice-gate v2/v1` | v2 | {{vc.rows}} voice rows of the final Tamil pack, {{vc.suspect}} suspect | tested |
| v3.6 (`ddbd2ae`) | raw source = another person's voice; chunk loudness drifts | Seed-VC converted in the TTS register; Seed-VC levels chunks itself | raw source converts in the target register; per-chunk level match | `--svc-raw-register`, `--svc-level-match` | on / on | raw-source voice match {{p0.focus_ta2.I.spk}} -> {{final.final_ta.C.spk_sim}} (normal path {{final.final_ta.B.spk_sim}}) | tested |
| v3.6 (`02c9be2`) | needed one fair test of the flows | - | final flow pack A-G, robotic + voice_ok ratings, hidden metrics | `ab_pack.py --final-set`, `--strict-dups` | - | Tamil built; English **not built** (low memory) | in progress |
| v3.6 (`a05666f`) | test voice is poor; no way to check a recording | - | recording check PASS / FAIL | `tools\check_recording.py` | - | test2: {{rec.test2.result}} | tested |
| v3.7 (`e16ac7e` + this guide) | docs out of date; two `--help` texts wrong | help text not updated with the code | `--geminate-fix` and `--tamil-preset` help corrected; guide rebuilt from the code (flag, tool, test and file tables generated) | - | - | - | done |
| v3.8 (`f75afff`) | small words rushed (English) or a flat grid (Tamil) | rules give English small words level 1 (0.25 beat) with gate 0.75; a Tamil kuril gets at most 0.5 beat | delivery pattern pass: small-word floor, minimum word ms, small word + next word as one unit | `--small-word-floor`, `--min-word-ms`, `--group-small`, `ab_pack.py --pattern-set` | off / 0 / off | pack not built | experimental |
| v3.9 (docs, 2026-12-11) | the whole system was not explained in one place; the final Tamil ratings were still in Downloads | - | `docs\HOW_IT_WORKS.md` + `.pdf` (owner explainer); the owner's partial final Tamil ratings copied into the pack; owner-ear notes file; diag numbers restored | - | - | final Tamil {{ratings.final_ta.status}}, mostly 1 out of 5; pattern transfer: no gain by ear | done |
| v3.8 (pattern transfer, section 15.12) | timing comes from guess rules, not real singing | no source of human timing per syllable | pattern transfer: a hand pattern, UltraStar or KAR file, or audio + known lyrics -> pattern json; fit new lyrics onto its slots; lyric shape helper | `--pattern`, `--pattern-pitch`, `--pattern-loose`, `tools\extract_pattern.py`, `tools\show_pattern.py`, `tools\lyric_shape.py`, `ab_pack.py --transfer-set` | none (off) / off / off | demo fit score {{px.px1.mean_score}} / 100 on 8 Tamil lines, line time within {{px.px1.max_time_err_pct}} % of the pattern; listening {{ratings.pattern_xfer.status}} | experimental |
| v3.10 (docs + data, 2026-12-23) | some reported numbers were wrong; the docs build could stop, hang or lose saved numbers; Tamil in the PDFs could not be searched | WER / CER cap not used everywhere; diagnosis used the wrong song as the plan; builder bugs | one error cap for all means, ranks and losses (raw values kept); pitch error against each column's own score; safe code wrapping, ratings reader and snapshot; searchable Tamil | `eval_svc.py --recompute` | - | tamilC loss {{cmp.tamilC_small.loss_raw}} -> {{cmp.tamilC_small.loss}}; pattern_xfer D pitch error about 12 -> {{p0.pattern_xfer.D.f0err}} st | done, tested |

**What the v3.6 diagnosis found** (`tools\diag_voice.py`; before = pack `focus_ta`, after the one-voice fix = `focus_ta2`):

1. **The "girl voice" was the raw-source column.** Before: it sang {{p0.focus_ta.I.f0}} Hz, {{p0.focus_ta.I.f0err}} semitones above the melody (the other columns {{p0.focus_ta.B.f0}} Hz). After the one-voice fix the pitch was right ({{p0.focus_ta2.I.f0err}} st off), but the voice match was only {{p0.focus_ta2.I.spk}} against {{p0.focus_ta2.B.spk}}: Seed-VC changed the voice in the high TTS range and WORLD moved it down afterwards. Right notes, another person's sound. Fixed by `--svc-raw-register on`.
2. **Columns sounded the same because they nearly were.** The clarity columns share one Seed-VC take. After the one-voice fix, focus 0.7 vs 1.0 differed by {{p0.focus_ta2.diff.H-J}} % and focus vs no clarity by {{p0.focus_ta2.diff.G-H}} % (before: {{p0.focus_ta.diff.H-J}} % and {{p0.focus_ta.diff.G-H}} %). Not the cache, not a stale server.
3. **Word starts in the wrong place** (onset search, above).
4. **Chunk loudness drift**: converted minus source level per chunk {{p0.focus_ta2.B.level_offsets}} dB.

Not causes: the TTS voice (one voice per song, no Windows-voice lines), the server (none running, one code version), the cache (packs built with `--no-cache`).

## 4. What was upgraded

> In short: before v3.0 LyricSmith had one robotic voice and no way to measure it. Now it has a singer's voice option, a safety net for every failure, a voice check on every piece, clarity tools that work for Tamil, blind listening tests and generated documentation.

| Area | Before (v2) | Now (v3.7) |
|---|---|---|
| Voice | WORLD only: the TTS voice colour (robotic) | Seed-VC singing voice conversion; WORLD stays the default and the fallback |
| Speed (8 Tamil lines, 25 steps, GTX 1650) | not measured (no SVC) | fp32 {{run.fp16_off.convert_s}} s (default for fast / balanced); fp16 {{run.fp16_on.convert_s}} s; chunk cache; server keeps models loaded |
| VRAM | - | peak {{run.fp16_off.peak_vram_mb}} MB fp32 of 4096 MB; whisper on the CPU |
| Voice consistency | no check; two voices in one song happened | voice gate per chunk (voice match + pitch + register), retry ladder, never raw TTS, pitch-moved blends, 40 ms chained joins, level step; {{vc.rows}} rows checked, {{vc.suspect}} suspect |
| Clarity tools | none | Tamil preset, consonant onset blend, clarity mix, geminate fix, importance map, focus clarity, onset search v2 |
| Measuring | by ear only | whisper WER / CER (English; Tamil only as a difference), voice match (CAMPPlus), pitch kept (RMVPE), word distance without ASR (MFCC-DTW, bursts, voiced/unvoiced flips), stage diagnosis S0-S4, `diag_voice`, `voice_check` |
| Evaluation method | owner listens to one file | blind A/B packs: same lines, seed, voice and speed; hidden column order per line; ratings saved as `ab.csv`; hidden metrics in `ab_metrics.csv` |
| Safety | - | WORLD fallback for every failure; server restarts on code change; cache key holds the code hash and every flag; `--force-fresh`; golden check SAME |
| Recording | no check | `check_recording.py`: PASS / FAIL with plain fixes |
| Tests | {{tests.v1}} tests (git tag `v1-working`) | {{tests.total}} tests in {{tests.files}} files, both venvs (chapter 15) |
| Docs | one scan file | this guide; flag, tool, test and code-file tables generated from the code at build time |

## 5. Why Tamil is hard

> In short: the voice model learned mostly other languages, Tamil has sounds that are easy to smear, our automatic checker cannot hear Tamil singing, so your ear is the judge. Even real singers do not make every word equally clear.

- **The voice model hears Tamil badly.** Seed-VC first turns the vocal into "content" (what is said) with a speech encoder, then rebuilds it in the singer's colour. That encoder learned mostly from other languages. Tamil sounds like ழ, ள, ண, ற and short vowels may be rare in its training, so they come back blurred. This is the main open problem.
- **Tamil doubles consonants.** பாட்டு, அம்மா: the closure or the longer consonant is short and quiet, and stretching or converting a voice easily squeezes it (geminate fix, section 2.7).
- **Short syllables.** Tamil packs many short syllables; any slide or wobble on them smears the word (expression light, section 2.8).
- **The automatic checker is blind to Tamil singing.** Whisper reads plain Tamil speech with letter error {{cmp.tts_vs_worldB_medium.err_a}} (whisper-medium), but the clear WORLD Tamil song with {{cmp.tts_vs_worldB_medium.err_b}}. A Tamil singing score from whisper therefore says little; only a before/after on the same lines means something. The word-distance metric (MFCC-DTW) works without a speech recogniser, but "closer to the speech words" is not the same as "nicer singing".
- **The ear is the final judge.** A native listener decides. The packs exist for that (chapter 9).
- **Real singers blur words too.** A singer does not make every word equally clear: small words are soft and quick, the meaning words are crisp. Focus clarity copies that idea instead of forcing every word to be sharp.

## 6. Results

> In short: honest results from the files on this PC. Tamil: the final pack is built, measured and partly rated ({{ratings.final_ta.status}}, mostly 1 out of 5). English final pack: not measured. The only real ratings so far are from the Tamil ablation pack. What works best by ear is not proven yet.

### 6.1 Final Tamil flow pack (`out\ab\final_ta`)

8 lines of `tests\data\ta_40.txt`, voice `ta-IN-PallaviNeural`, reference voice `test2`, seed 1, same speed in every column, hidden order per line. The variants by name, with the hidden metrics (`out\ab\final_ta\key.json`; mean over the 8 lines; word DTW and bursts vs the plain TTS words):

{{table:final_ta_named}}

Ratings (`out\ab\final_ta\ab.csv`): {{ratings.final_ta.status}}.

{{table:ratings_final_ta}}

What the metrics say (not the answer, only what changed):

- **D vs E is a near tie.** F had to be built from one of them, by the word metric: {{final.final_ta.f_why}}. So F = **{{final.final_ta.f_pick}}** + light expression. (The pick averages over every word; the table above averages the 8 line means, so its numbers differ a little. Both put D ahead of E.)
- **Voice match drops when Seed-VC gets the raw TTS**: B {{final.final_ta.B.spk_sim}}, C {{final.final_ta.C.spk_sim}}, D {{final.final_ta.D.spk_sim}}, F {{final.final_ta.F.spk_sim}} (E {{final.final_ta.E.spk_sim}}, G {{final.final_ta.G.spk_sim}}). All columns passed the voice gate.
- **One voice everywhere.** The voice check found {{vc.suspect}} suspect rows in {{vc.rows}} ({{vc.lines}} line rows, {{vc.chunks}} chunk rows; `out\diag\voice_consistency.csv`).
- **One near-duplicate pair.** Of {{pack.final_ta.pairs}} column pairs, {{pack.final_ta.under1}} differs by less than 1 %: line 7, E and G ({{pack.final_ta.7.E-G}} % difference, `out\diag\pack_columns.csv`). E is G + focus clarity, and line 7 has no key word, so focus changed nothing there.
- **Level above full scale: resolved.** B and E have {{peak.final_ta_B.clarity_full}} and {{peak.final_ta_E.clarity_full}} samples at full scale in the saved debug file `svc_clarity.wav`. That file is clipped only when it is written as 24-bit; the song itself keeps the floating-point signal and scales it to peak 0.9 (`svc_final.wav` peak {{peak.final_ta_B.final}}; final song peak {{peak.final_ta_B.output}} for B, {{peak.final_ta_E.output}} for E). No tool measures the clipped debug file.

### 6.2 Final English flow pack

**Not measured.** The build was stopped twice by Claude Code when the PC ran low on memory (section 2.15). Ratings: {{ratings.final_en.status}}.

### 6.3 Where a Tamil word loses its shape (stage diagnosis)

Every line saved after every stage and compared word by word with the TTS (no speech recogniser). Current code, pack `final_ta` (`out\diag\final_ta\summary.txt`):

{{table:stages_final_ta}}

The same table for the older pack `focus_ta` (before the v3.6 fixes; S4 differs):

{{table:stages_focus_ta}}

How to read it:

- The biggest step is the WORLD stage. Part of it is the vocoder itself (S0w), part is the change from speech to singing (longer vowels, a new pitch), which every singing renderer must make.
- Seed-VC adds less on top. Part of what it adds is the new voice colour, which is its job.
- **Small sample:** only {{diag.final_ta.S0w.burst_words}} of the {{diag.final_ta.S0w.words}} words have a clear consonant burst in the TTS, so the burst column is weak evidence.

### 6.4 Tamil ablation pack: the only real ratings so far

`out\ab\abl_ta` (8 lines, columns named, not blind): {{ratings.abl_ta.status}}. Scale 1-5, 5 = best. "natural" = sounds human; "clear" = you hear every word.

{{table:ratings_abl_ta}}

What it says: the plain TTS speech is the clearest ({{ratings.abl_ta.A_tts.clear}}) but was rated least natural as singing ({{ratings.abl_ta.A_tts.natural}}). The SVC column was rated the most natural ({{ratings.abl_ta.G_svc.natural}}) and as clear as WORLD + light expression ({{ratings.abl_ta.G_svc.clear}} vs {{ratings.abl_ta.F_light.clear}}). Stretching with the speech pitch (D) was the least clear ({{ratings.abl_ta.D_speechf0.clear}}). Each mean is over 5-8 ratings by one listener: a direction, not proof.

### 6.5 Earlier measurements

**The three measures.**

- **Voice match** (`spk_sim`): a computer "voice fingerprint" compares the song with the singer's sample. 1.0 = the same voice. The real singer against themself scores {{en.ceiling.spk}} here, so that is the practical top.
- **Clear words**: a speech-to-text program writes down what it hears. **WER** (word error rate) for English, **CER** (character error rate) for Tamil. 0 = perfect, lower is better.
- **Melody kept**: the share of moments still on the right note (within half a semitone). Higher is better.

**English settings test (sweep).** {{en.settings}} settings on the English test song (4 lines, 23 words, 19.1 s). One wrong word = 0.043 WER. Close match = WER at most 0.18 and voice match at least 0.65: {{en.close_pass}} of {{en.settings}} pass.

{{table:sweep_en_svc}}

How to read it: the default (`s25_c0.9_k2`, rank {{en.s25_c0.9_k2.rank}}) is as clear as the voice before conversion and much closer to the singer, at about half the time of rank 1. A difference of one word (0.043) is not proof: the same setting can differ by a few words between runs.

**Tamil settings test.** The best English settings, tried on a 4-line Tamil song (14.6 s). Here CER is untrusted in absolute terms (chapter 11). In one row (`s30_c0.7_k1`) whisper repeated itself on one line. Each line counts at most 1.0 (= all wrong), so the row now shows {{ta.s30_c0.7_k1.err}}; without this cap it would be {{ta.s30_c0.7_k1.err_raw}}.

{{table:sweep_ta_svc}}

**Tamil before / after (same 8 lines, same checker).** The question is: does SVC make the words worse than the WORLD voice? Lower is better. "Loss" = after minus before (positive = SVC worse).

| Comparison | Checker | Before | After | Loss |
|---|---|---|---|---|
| plain Tamil speech (TTS) vs WORLD song `tamilB` | whisper-small | {{cmp.tts_vs_worldB_small.err_a}} | {{cmp.tts_vs_worldB_small.err_b}} | {{cmp.tts_vs_worldB_small.loss}} |
| plain Tamil speech (TTS) vs WORLD song `tamilB` | whisper-medium | {{cmp.tts_vs_worldB_medium.err_a}} | {{cmp.tts_vs_worldB_medium.err_b}} | {{cmp.tts_vs_worldB_medium.loss}} |
| WORLD vs SVC, song `tamilC` | whisper-medium | {{cmp.tamilC_medium.err_a}} | {{cmp.tamilC_medium.err_b}} | {{cmp.tamilC_medium.loss}} |
| WORLD vs SVC, song `tamilC` | whisper-small | {{cmp.tamilC_small.err_a}} | {{cmp.tamilC_small.err_b}} | {{cmp.tamilC_small.loss}} |

What it says:

- Even the clear WORLD song scores about 0.5-0.6. A good Tamil singing score with this checker would be close to the WORLD score, not close to 0.
- With whisper-medium, SVC made the `tamilC` lines worse (+{{cmp.tamilC_medium.loss}}). This matches what the ear hears.
- The whisper-small `tamilC` row is weak evidence: the checker looped on a "before" line. With the cap of 1.0 per line the loss is {{cmp.tamilC_small.loss}}; without it the table would say {{cmp.tamilC_small.loss_raw}}, a false "SVC is much clearer".
- The later run `tamilD` (pitch match one octave down, 15 steps) has a mean per-line loss of {{run.tamilD.asr_mean_loss}} in the worker's own check (whisper-small). By ear the words were still unclear. **Tamil SVC clarity is not solved.**

**Speed test** (English test song, 19.11 s of audio, setting cfg 0.9 with 2 lines per piece; graphics card GTX 1650). RTF = convert seconds divided by song seconds; lower = faster.

{{table:bench}}

What it says: on this graphics card **fp32 was much faster than fp16** (fp32 = full precision numbers, fp16 = half precision). For 15 steps: {{bench.fp32_s15_c0.9_k2.convert_s}} s against {{bench.fp16_s15_c0.9_k2.convert_s}} s. Since v3.5 fp32 is the default for `fast` and `balanced` (a second run on 8 Tamil lines: section 2.9). The fp32 run with 25 steps of this benchmark was not finished, so it is "not measured". Memory use stays near 2.4 GB of 4 GB either way.

### 6.6 What works best, and what is not proven

- **Works:** English with SVC (voice much closer to the singer, words as clear as before). Tamil with WORLD and the Tamil preset (clear by ear). One voice per song (voice gate). The fallback (a song is always written).
- **Best guess, not proven:** for Tamil SVC, the ablation ratings favour the SVC voice for naturalness. Which final flow (B-G) is best is **not decided**: the partial ratings are mostly 1 out of 5 in every column.
- **Not proven:** that focus clarity, the raw source or the geminate fix make Tamil words clearer by ear (ratings pending). English final pack: not measured.

## 7. How to run

> In short: copy-paste commands for PowerShell, run from the project folder. Every command below was checked with `--help` or a dry run (chapter 15) unless it says "not run".

### 7.1 Start

Open PowerShell and go to the project folder. The path has spaces, so keep the quotes:

```
cd "F:\AI automation\LyricSmith\LyricSmith\MainFIle\LyricSmith\Project_LyricSmith"
```

Check the setup (OK / WARN / FIX lines; each FIX shows the command that fixes it):

```
.venv311\Scripts\python.exe tools\doctor.py
```

Check that the program still makes the same old song (must print `SAME`):

```
.venv311\Scripts\python.exe tools\check_golden.py
```

### 7.2 English song

WORLD voice (works without a graphics card):

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --tag _en1
```

Play it: `start out\en1\sing_world_en1.wav`. With a singer's voice (SVC; needs `.venv_svs`, the graphics card and a reference voice, chapter 8):

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name test2 --svc-server start --tag _en1svc
```

### 7.3 Tamil song, step by step

**Step 1: the lyrics file.** Best in PyCharm: right-click `songs` -> New -> File -> `tamil_song.txt`, type the Tamil lines (one sung line per line, a blank line between verses), check that the bottom-right corner says **UTF-8**, save. The project already has `songs\tamil_song.txt` and `songs\ta_amma.txt`.

In PowerShell 5, typing or pasting Tamil into the console can turn it into `???`. PowerShell can safely write or copy files as UTF-8:

```
Set-Content -Path songs\tanglish_test.txt -Value "nee en uyire", "kadhal mazhai" -Encoding UTF8
Get-Content songs\ta_amma.txt -Encoding UTF8 | Set-Content songs\ta_copy.txt -Encoding UTF8
```

**Step 2: check the syllables** (no sound, a few seconds):

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --dump-syllables
```

**Step 3: sing it** (recommended today: WORLD + Tamil preset):

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --voice ta-IN-PallaviNeural --tag _ta1
```

The program prints `Tamil preset: ...` with the values it filled (section 2.3).

**Step 4: play it:** `start out\ta1\sing_world_ta1.wav`

**Optional: SVC on the same song** (smoother singing; Tamil words are less clear today):

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name test2 --svc-server start --tag _ta1svc
```

Use a new `--tag` for every try, so old and new files never mix.

### 7.4 Tanglish song

Tanglish (Tamil in English letters) also turns the Tamil preset on. An Indian-English voice reads it better:

```
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\tanglish_50.txt --voice en-IN-PrabhatNeural --tag _tg1
```

### 7.5 Quality: fast, balanced, best

| Preset | Steps | cfg | Lines per chunk | Precision | Use |
|---|---|---|---|---|---|
| `fast` | 15 | 0.9 | 2 | fp32 | quick test |
| `balanced` (default) | 25 | 0.9 | 2 | fp32 | normal |
| `best` | 30 | 0.9 | 1 | fp16 | final take (slowest) |

```
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name test2 --svc-quality fast --tag _q_fast
.venv311\Scripts\python.exe sing_world.py --lyrics sing.txt --renderer svc --voice-name test2 --svc-quality best --tag _q_best
```

### 7.6 Every setting in plain words

| Setting | What it does | When to change it | Safe value |
|---|---|---|---|
| `--svc-quality fast/balanced/best` | How carefully SVC works. fast = 15 refining passes, balanced = 25, best = 30 and one line at a time | `fast` for a quick test, `best` for a final take | `balanced` (default) |
| `--svc-seed N` | The "dice" of SVC. Same seed = same result every run | Change it to hear another take of the same song | 1234 (default) |
| `--octave N` | Moves the whole tune up or down by octaves (12 piano keys) | -1 = male range, 0 = female range | English -1 (default), Tamil 0 (preset) |
| `--svc-semitone N` | Moves only the SVC voice by N semitones (one piano key each). Turns automatic pitch match off | Only if you know the exact shift you want | leave unset |
| `--svc-pitch-match on/off` | Moves the song into the reference voice's range before SVC: first by whole octaves, semitones only without backing | Off only to compare | on (default) |
| `--source-voice auto/off` | Picks a male or female talking voice (and octave) closest to your reference voice | Try `auto` when your voice and the default voice are far apart | off (default) |
| `--onset-blend 0..1` | Mixes the clear start of each word (the consonant) from the WORLD voice into the SVC voice | Higher if word starts sound blurred; lower if you hear doubled consonants | Tamil 0.4, English 0 |
| `--clarity-mix 0..0.3` | Mixes a thin, bright copy of the WORLD voice under the SVC voice, for crisper words | Higher if words are dull; lower if the voice sounds "doubled" | Tamil 0.15, English 0 |
| `--tamil-preset auto/on/off` | For Tamil or Tanglish lyrics: octave 0, expression light, 80 bpm, stretch cap 2, onset blend 0.4, clarity mix 0.15, geminate fix on, focus on (0.7), a ta-IN voice for Tamil script. Settings you type always win | `off` only to compare with the old sound | auto (default) |
| `--stretch-cap N` | If a line is sung more than N times longer than it is spoken, the talking voice speaks slower instead of stretching vowels a lot | Tamil preset uses 2; 0 = off | off (English), 2 (Tamil) |
| `--speed-source rules/learned/auto` | Who decides fast / normal / slow / hold: fixed rules or the learned model | Keep `rules`: the learned model has no real data yet | rules (default) |
| `--no-cache` | SVC normally reuses lines it already converted (same audio + same settings). This switch always converts again | Only when testing speed | cache on (default) |
| `--svc-retry-budget-s N` | After SVC, a speech checker listens to each line; an unclear line is converted once more. This caps the extra time in seconds | 0 = no retries (faster) | 180 (default) |
| `--no-asr-retry` | Turns the clarity check and retry off | When you are in a hurry | check on (default) |
| `--out-dir PATH` | Where all files go | Rarely; `.` = the current folder (old behaviour) | `out\<tag>\` (default) |
| `--tag NAME` | Name of the run: the folder and the file names | Always: use a new tag for every try | e.g. `_ta1`, `_ta2` |
| `--voice NAME` | The talking voice | `ta-IN-PallaviNeural` for Tamil | en-US-GuyNeural (default) |
| `--bpm N` | Tempo, beats per minute | Slower = clearer words | 80 (default) |
| `--expression on/off/light` | Human touches: slides, drift, late vibrato, breaths; light = only on held vowels | Off when words must be as clear as possible | on (English), light (Tamil preset) |
| `--backing` | Adds chords, bass and drums | When you want a full demo | off (default) |

Newer switches (all with the Seed-VC renderer; the old value always gives the old sound):

| Setting | What it does | Default |
|---|---|---|
| `--focus on/off`, `--focus-strength 0..1` | crisp word starts only on key words | off; Tamil preset on, 0.7 |
| `--svc-source world/raw` | what Seed-VC converts: the WORLD vocal, or the raw TTS (**experimental**) | world |
| `--geminate-fix on/off` | Tamil doubled consonants (section 2.7) | off; Tamil preset on |
| `--onset-search v2/v1` | where word starts are looked for | v2 |
| `--voice-gate v2/v1` | the voice check per chunk | v2 |
| `--svc-raw-register on/off` | raw source converts in the singer's range | on |
| `--svc-level-match on/off` | each chunk keeps its loudness | on |
| `--svc-fp16 on/off` | half precision on the graphics card | off for fast / balanced, on for best |
| `--dump-importance` | prints key / normal / soft per word | off |

Note: the Tamil preset uses `--expression light`, not off (the table above lists the general values).

### 7.7 Reading the output

| Printed line (start of it) | What it means | Action |
|---|---|---|
| `Tamil preset: ...` | Tamil or Tanglish lyrics found; the preset settings were filled in | none |
| `sung range 120-300 Hz (octave -1)` | The lowest and highest pitch the voice sings | none |
| `WARN sung range ... is outside 75-400 Hz; try --octave ...` | The tune is too high or low for the talking voice | Try the octave it suggests. With a female voice at octave 0 this warns early; listen first |
| `svc pitch gap: song centre MIDI ..., reference voice centre ... (-X st)` | How far the song sits from your reference voice, in semitones (st) | Big gaps (more than 5 st) strain the voice; pitch match fixes most |
| `svc pitch match: ... (voice centre ...)` | The shift chosen automatically (octave first) | none |
| `WARNING ... no reference voice` (boxed, at the start) | `--renderer svc` without `--voice-name` or `--svc-ref` | Stop (Ctrl+C) and add `--voice-name me` |
| `chunk 1: 0.00-4.10 s, 25 steps, 41.2 s (RTF 10.0), cuda, peak VRAM 2390 MB` | One SVC piece: time range, passes, seconds taken, **RTF** (seconds of work per second of song), **VRAM** (graphics card memory used) | VRAM near 4000 MB = danger of "out of memory" |
| `chunk 2: ... from cache` | This line was converted before with the same settings; reused | none |
| `ASR check: 4 lines, 1 retried, 1 kept` | The speech checker heard one unclear line; converting again helped, so the new take is kept | none |
| `ASR line 3: ... -> retry 30 steps: err ...` | A retry of one line, with its error before and after | none |
| `Seed-VC: load 104.6 s, 4 chunks in ... s` | Model load time (only the first run of a server) and total convert time | none |
| `... out of memory -> 12 steps` / `-> shorter chunks` / `-> CPU (slow)` | The graphics card ran out of memory; the program tries smaller jobs | Close browsers, Discord and games |
| `WARN --renderer svc ...; using the WORLD vocal` | SVC did not work; you got the WORLD voice | Run `tools\doctor.py` |
| `fallbacks/warnings:` (at the end) | Summary of everything that went wrong | Read it |
| `render time ... sample peak ... true peak ... LUFS` | Loudness check of the final file (aim: -14 LUFS, true peak at most -1 dBTP) | none |
| `listen: start "...\out\<tag>\sing_world<tag>.wav"` | The exact command to play the new song | Copy it |

(The numbers in the example lines show the format only. Real numbers are in chapter 6.)

| Printed line (start of it) | What it means | Action |
|---|---|---|
| `TTS voice for the whole song: ...` | the one edge-tts voice used | none |
| `voice gate: chunk k ... -> ok` / `-> FAIL` | the voice check of one converted chunk | FAIL is followed by a retry; read the summary line |
| `voice gate: N chunk(s) checked (speaker median ...), ... fallback` | summary; fallback = chunks filled by the WORLD vocal | many fallbacks: try another reference voice |
| `SVC level match: chunk gains ...` | the level step per chunk | none |
| `SVC focus clarity (strength ...)` | how many key / normal / soft words | none |
| `server restarted: code changed` | the server's code was old; a fresh one was started | none |

### 7.8 Your own voice

After recording and preparing your voice (chapter 8), use `--voice-name me`. Not run: `voices\me_ref.wav` does not exist yet.

```
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name me --tag _mine1
```

This needs `voices\me_ref.wav`, which `prepare_voice.py` makes. It does not exist yet (status: in progress).

### 7.9 A/B listening packs

A pack renders the same lines in several versions (columns) and writes a page you can rate.

```
.venv311\Scripts\python.exe tools\ab_pack.py --final-set --force-fresh --lyrics tests\data\ta_40.txt --lines 8 --voice-name test2 --tag final_ta --voice ta-IN-PallaviNeural
.venv311\Scripts\python.exe tools\ab_pack.py --final-set --force-fresh --lyrics tests\data\en_50.txt --lines 7 --voice-name test2 --tag final_en --voice en-US-GuyNeural --octave -1
```

- `--final-set`: the 7 flow columns A-G (chapter 6), blind order, ratings natural / clear_important / clear_all / robotic / voice_ok.
- `--force-fresh`: renders every column again without the cache (use after a code change).
- `--reuse`: keeps columns that are already rendered (`out\svc_work\<tag>_<column>\svc_final.wav`) and renders only the missing ones. After an interrupted run: `--reuse --no-cache` (the extra flag goes to every render).
- `--strict-dups`: stops with exit code 2 if two columns are identical.
- Other packs: `--focus-set` (focus columns), `--ablation` (named stages, not blind).

A pack takes about an hour and a lot of memory: close large programs first (section 2.15).

**Open the page and save the ratings.** In PowerShell, from the project folder:

```
start out\ab\final_ta\index.html
```

(Type it exactly like this. `start ""` with empty quotes is the cmd.exe form and fails in PowerShell.) Rate every line, press **Save ratings**: the browser downloads `ab.csv` to your Downloads folder. Copy it into the pack folder:

```
Copy-Item $HOME\Downloads\ab.csv out\ab\final_ta\ab.csv
```

If the browser named it `ab (1).csv`, use that name in the quotes: `Copy-Item "$HOME\Downloads\ab (1).csv" out\ab\final_ta\ab.csv`.

### 7.10 Diagnosis tools

```
.venv311\Scripts\python.exe tools\diag_stages.py --lang ta --base final_ta_B --extra D=final_ta_D
.venv311\Scripts\python.exe tools\diag_voice.py --packs focus_ta focus_en focus_ta2 final_ta pattern_xfer --spk
.venv311\Scripts\python.exe tools\voice_check.py --pack final_ta --spk
.venv311\Scripts\python.exe tools\debug_onsets.py --words சிரிப்பு
```

| Tool | Answers | Writes |
|---|---|---|
| `diag_stages.py` | at which stage does a word lose its shape? | `out\diag\<lang>\report.csv`, `summary.txt` |
| `diag_voice.py` | two voices? columns the same? cache, server, chunk levels? | `out\diag\voice_consistency.csv`, `pack_columns.csv`, `phase0_report.txt` |
| `voice_check.py` | which line has the wrong voice? | printed table |
| `debug_onsets.py` | how is one word's start rendered? | one PNG per word in `out\debug_onsets\` |

`--spk` starts a `.venv_svs` process for the voice match (more memory). Stop the SVC server first if a render just finished.

### 7.11 Check a recording

Not run here: `me_tamil.wav` is your own take (chapter 8).

```
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_tamil.wav
```

PASS / FAIL with plain fixes (chapter 8). Exit code 2 = FAIL.

### 7.12 Playing results

| What | PowerShell |
|---|---|
| a song | `start out\ta1\sing_world_ta1.wav` |
| a pack page | `start out\ab\final_ta\index.html` |
| a log while a run writes it | `Get-Content out\ab\final_ta2.log -Tail 20 -Wait` (the file must exist: start the run first) |

## 8. Recording guide

> In short: record three clean takes of your own voice in a quiet room, check each one with `check_recording.py`, then prepare the Tamil take as voice `me`. Only your own voice (or a singer who agreed in writing) may be used.

**Three takes** (one file each):

1. `me_tamil.wav`: 30-60 s of a Tamil song you know, in your normal singing range.
2. `me_english.wav`: 30-60 s of an English song.
3. `me_vowels.wav`: sustained vowels "aa ee oo ai" on 3-4 comfortable notes, 3-4 s each, low to high.

**How to record:**

- Quiet room: fan, AC and TV off, window closed. A small room with curtains, a bed or a sofa (soft things stop echo).
- Phone or headset microphone about 30 cm away. If the check says "too noisy", move closer (10-20 cm), so your voice is louder than the room.
- No music in the room or bleeding from the headphones. No echo or reverb effect.
- Loudest note well below the top of the meter: peak below -6 dBFS. Clipping (distortion) gets copied by the voice model.
- Save as `input_voice_data\me_tamil.wav` and so on (wav, mp3, m4a or flac).

**Check each take** (not run: these files do not exist until you record them):

```
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_tamil.wav
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_english.wav
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\me_vowels.wav
```

| Check | PASS when | Fix when it fails |
|---|---|---|
| peak | below -6 dBFS | sing softer or move the mic back |
| clipped frames | 0 % (also finds a clipped take that was turned down later) | record again, lower input level |
| quiet room | background noise at or below -60 dBFS, and the voice at least 25 dB above it | turn off fans, close windows, soft room, move closer |
| length | 30-60 s of singing after the silent ends are cut | sing a verse and the chorus |
| sample rate | warning only: 44100 or 48000 Hz | set the recorder to 44.1 or 48 kHz |
| echo | warning only: an echo tail over 150 ms means a bare room | curtains, bed, sofa |

**The test voice fails.** `test2` (cut from a song file, licence unknown, test only): {{rec.test2.result}}. Failed checks: {{rec.test2.failed}}. Singing {{rec.test2.voice_length_s}} s, noise floor {{rec.test2.noise_floor_dbfs}} dBFS, SNR {{rec.test2.snr_db}} dB. Its source file was clipped ({{rec.test2.source_clip_pct}} % of frames, peak +{{rec.test2.source_peak_dbfs}} dBFS) before it was turned down.

**Prepare and use the Tamil take** (not run: needs your recording first):

```
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\me_tamil.wav --name me
.venv311\Scripts\python.exe sing_world.py --lyrics songs\tamil_song.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name me --tag _mine1
```

If there is music behind your voice, add `--demucs` to `prepare_voice.py` (separates the voice first; slow, CPU).

**Read the report of `prepare_voice.py`.** It writes `voices\me_ref.wav` (the chosen 10-30 s piece), three candidates in `voices\me_candidates\` and `voices\me_info.json`:

| Report line | What it means | Good |
|---|---|---|
| clipping | share of the recording that hit full volume (distortion) | at most 1 % |
| length | seconds of singing after trimming silence | 20-60 s |
| SNR | how much louder your voice is than the background noise | at least 25 dB |
| voice share | how much of the time someone is singing | at least 50 % |
| music detected / clean vocal | whether there is music behind the voice | clean vocal |
| speaker pick | which candidate sounds most like the other two (it becomes `me_ref.wav`) | most similar candidate |
| confidence | high / medium / low overall | high |

`prepare_voice.py` only warns (its limits are looser); `check_recording.py` is the stricter PASS / FAIL check to run first.

## 9. How to judge by ear

> In short: open the pack page, listen to every version of a line, give each a score, press Save ratings, copy `ab.csv` into the pack folder and tell the developer. The column order is hidden and changes per line, so you judge by ear only.

**The rating columns of the final pack:**

| Column | Question | Scale |
|---|---|---|
| natural | does it sound like a human singing? | 1 = not at all, 5 = fully human |
| clear_important | can you hear the **bold** key words? | 1 = no, 5 = every one |
| clear_all | can you hear every word? | 1 = no, 5 = every one |
| robotic | does it sound like a machine? | 1 = not robotic, 5 = very robotic (**higher is worse**) |
| voice_ok | is it one singer, the target voice, with no voice change inside the line? | yes / no |
| notes | anything else (a wrong word, a click, a second voice) | free text |

Older packs use fewer columns: the ablation pack `natural` + `clear`, the focus packs `natural` + `clear_important` + `clear_all`, the first listening pack `clear` + `voice`.

**How to rate well:**

- Use headphones, the same volume for every column (the pack already levels them to -23 LUFS).
- Listen to all versions of a line before scoring it. Compare within the line, not with your memory of other lines.
- One column is the plain TTS speech (the reference). It is a different voice on purpose: rate it too.
- Do not guess which column is which; the order is random per line (`key.json` holds the answer, do not open it before rating).
- You do not have to rate every line; an empty cell is simply not counted.

**How to send the results:** press **Save ratings**, then copy the file (section 7.9):

```
Copy-Item $HOME\Downloads\ab.csv out\ab\final_ta\ab.csv
```

Then tell the developer "ratings saved for final_ta". The guide build reads `ab.csv`, joins it with `key.json` and writes the means per variant into `docs\guide_numbers.json` (chapter 6).

## 10. Problems and fixes

> In short: real problems hit on this PC, each with its cause and fix.

| Problem you see | Why | Fix |
|---|---|---|
| Two voices in one song (a "girl" line in a "boy" song) | before v3.5 / v3.6: the clarity blend mixed in the unshifted TTS voice, and `--svc-source raw` converted in the TTS range | fixed (chapter 3). Check a render: `.venv311\Scripts\python.exe tools\voice_check.py --tag final_ta_B --spk`. `voice_ok: false` in `render.json` = the whole song is far from the reference voice |
| Words unclear (Tamil with SVC) | the voice model hears Tamil badly (chapter 5) | use the WORLD Tamil preset for clear words; try `--focus on` (Tamil preset default); a clean own-voice reference (chapter 8) |
| Robotic sound | the WORLD voice keeps the TTS voice colour | `--renderer svc` with a reference voice; expression on (English) or light (Tamil) |
| Nothing changes between columns | many columns share one Seed-VC take; clarity flags only change consonant starts | normal. To see how much columns differ: `.venv311\Scripts\python.exe tools\diag_voice.py --packs final_ta`. After a code change use `--force-fresh` |
| Old results after a code change (stale server or cache) | a server or cache from before the change | the server restarts itself when the worker code changed ("server restarted: code changed"); the cache key holds the code hash and every flag. To be sure: `ab_pack.py ... --force-fresh`, or `--no-cache`, or stop the server: `.venv_svs\Scripts\python.exe workers\svc_worker.py --stop` |
| A long run stopped; the message says the system ran low on memory | Claude Code stops background runs when Windows runs low on RAM | close Brave, Discord, games and other large programs, then start the run again. For a pack: `--reuse --no-cache` keeps the finished columns. A run you start yourself in PowerShell is not stopped by Claude Code |
| "CUDA out of memory" | other programs use the graphics card | close browsers, Discord and games; the worker also tries fewer steps, shorter chunks, then the CPU by itself |
| `unrecognized arguments: songs\x.txt` | the lyrics file was typed without `--lyrics` | `--lyrics songs\x.txt` (without it the program uses `sing.txt`) |
| "lyrics file not found" / "No such file" | wrong folder or a typo | run from the project folder (section 7.1); type the path exactly, e.g. `songs\tamil_song.txt` |
| `???` in the terminal or in the lyrics | Tamil typed or pasted into PowerShell 5, or printed by a console that cannot show it | write Tamil files in PyCharm (UTF-8) or copy with `Set-Content -Encoding UTF8` (section 7.3); before your own `python -c` commands run `$env:PYTHONIOENCODING="utf-8"` |
| crash `0xC0000374` | an English voice was asked to read Tamil script: edge-tts gives no audio, the Windows voice fallback feeds WORLD bad input | use `--voice ta-IN-PallaviNeural` (the Tamil preset now switches the voice by itself) |
| `start ""` error in PowerShell | `start "" file` is the cmd.exe form | in PowerShell: `start out\ab\final_ta\index.html` (no empty quotes) |
| `Get-Content : Cannot find path ... .log` | the log file does not exist yet: the run has not started writing | start the run first, wait a few seconds, then `Get-Content out\ab\final_ta2.log -Tail 20 -Wait` |
| Level clipping worry ("samples at full scale") | the debug file `svc_clarity.wav` is clipped when written as 24-bit | resolved: the song keeps the floating-point signal and is scaled to peak 0.9 (chapter 6) |
| `py` runs but packages are missing | `py` is the Windows launcher, not the project's Python | always `.venv311\Scripts\python.exe` (and `.venv_svs\Scripts\python.exe` only where the guide says) |
| Strange errors right after pasting | printed lines (`wrote ...`, `SAME`) were pasted back as commands | paste only command lines, one at a time |
| `--renderer svc` but you hear the robot voice | no reference voice: the WORLD vocal was used | add `--voice-name test2` (or `me`); the boxed WARNING at the start says so |
| Golden check prints `DIFFERENT` | a code change altered the old WORLD path | do not commit; tell the developer (section 15.3) |
| A long run stopped halfway, no memory message | Windows went to sleep | Settings -> Power: never sleep while plugged in during long runs |

# Part 2 - Reference

Status, plans, rules, words, and the full reference generated from the code.

## 11. Status and known limits

> In short: what is solved, what is not, honestly. Tamil clarity with SVC is the biggest open problem; the final flow pack is waiting for ratings.

### 11.1 Solved

| Item | Evidence |
|---|---|
| Lyrics to a sung song with one command, tune and timing exact | SVC keeps {{en.s25_c0.9_k2.pitch}} % (English) and {{ta.s25_c0.9_k2.pitch}} % (Tamil) of moments on the right note |
| English with SVC | voice match {{en.s25_c0.9_k2.spk}} (talking voice {{en.world.spk}}), WER {{en.s25_c0.9_k2.err}} (before conversion {{en.world.err}}) |
| Tamil with WORLD + preset | clear by ear (owner); Tamil grammar for syllables and holds |
| One voice per song | voice gate; {{vc.suspect}} suspect rows of {{vc.rows}} (final Tamil pack), {{vc.all_suspect}} of {{vc.all_rows}} over the packs {{vc.packs}} |
| A song is always written | fallback chain (section 2.14) |
| No stale results | server code-hash restart, cache key v3, `--force-fresh` |
| Faster SVC on the GTX 1650 | fp32 default: {{run.fp16_off.convert_s}} s vs {{run.fp16_on.convert_s}} s |

### 11.2 Not solved / in progress

| Item | Status |
|---|---|
| Clear Tamil words with SVC | **not solved**; by ear many words are unclear; whisper-medium error {{cmp.tamilC_medium.err_a}} before and {{cmp.tamilC_medium.err_b}} after SVC on the same 8 lines |
| Which flow is best (final pack B-G) | **not decided**: Tamil {{ratings.final_ta.status}}, mostly 1 out of 5 in every column; English pack **not measured** |
| Focus clarity, raw source, geminate fix by ear | **experimental**, ratings pending |
| Own clean voice reference | **in progress**: recording guide ready (chapter 8); test2 fails the check |
| Learned speed model | **experimental**: code done, only a 3-song test fixture, no real data; default `rules` |
| `--renderer svs`, `--svc-engine soulx` | placeholders |
| Voice match | about {{en.s25_c0.9_k2.pct}} of the real singer's own score in English, {{ta.s25_c0.9_k2.pct}} in Tamil (zero-shot) |
| `spk_sim` | biased toward SVC (Seed-VC uses the same voice encoder) |
| Tamil measuring | whisper cannot judge Tamil singing; only before/after differences and the ear count |
| Publishing songs | not allowed: Seed-VC training data licence not stated; test2 licence unknown |
| Old git commits still contain audio files | needs a history rewrite (not done) |
| 14 open Tamil grammar cases | `TODO_TAMIL.md` |
| Tamil timing without a pattern | **open**: the rules still give a flat grid (a kuril gets at most 0.5 beat). Pattern transfer (section 15.12) was built for it. With the synthetic demo pattern the owner heard **no improvement** ({{ear.pattern_xfer.date}}); blind ratings: {{ratings.pattern_xfer.status}}. Next: a hand pattern from a real song section |
| Pattern transfer from audio (source B) | **experimental**: no aligner model installed; energy + pitch onsets snapped to the known syllable count. Tested on synthetic tones only; quality on real Tamil singing **not measured** |

### 11.3 Short answers

**Tamil words are unclear with SVC: why, and what next?** Three reasons we know of. First, the SVC model was not made for Tamil: its training data is not documented, and Tamil consonants such as ழ, ள, ண, ற may be rare in it. Second, it copies the voice from one short clip ("zero-shot"), and the test clip is not Tamil singing. Third, our measuring tool reads Tamil singing badly, so we cannot tune by numbers. What we tried (v3.3): pitch match, consonant blend, clarity mix, Tamil preset. They help a little, but not enough by ear. Next (chapter 12): a clean Tamil singing reference of your own voice, then training SVC on 10-30 minutes of one voice. Until then, use the WORLD Tamil preset.

**Why does it sound robotic?** The WORLD voice starts as speech. WORLD changes the pitch and the length, but keeps the talking "colour" of the voice. Effects do not change that colour. SVC does; that is why the SVC voice sounds like a singer.

**Why is SVC slow?** It runs a big AI model 15-30 times per piece of the song on a small graphics card. See the speed table in chapter 6. Loading the model took {{run.tamilC.load_s}} s and {{run.tamilD.load_s}} s in two of our runs; `--svc-server start` keeps it loaded for 30 minutes after the last job.

**Can I publish songs?** Not yet. The SVC model's training-data licence is not stated, so it is test-only. The test voice "test2" may never be published. For anything shared you need your own voice (or a singer's written OK), and the model licence must be checked first. Selling songs is not decided yet.

**Does it copy songs?** No. A template keeps only the skeleton of a reference song (tempo, sections, rhythm slots). A pattern (section 15.12) keeps the timing of each syllable; for checking it also keeps the reference syllables and notes, but only in the private, git-ignored `patterns\` folder. Songs use their own melody unless you turn on `--pattern-pitch` (test only), and new lyrics must have new words and a new meaning.

**Do I need a graphics card?** Only for SVC. The WORLD voice (and the recommended Tamil path) runs on any Windows PC with Python 3.11 and internet for the first run of each line.

## 12. Roadmap

> In short: ranked by expected impact. The first step needs only you and a microphone. Training a model needs your approval first; no download or training starts without it. No published Tamil evidence was found for any of the model options.

| # | Item | What | Why | Needs | Status |
|---|---|---|---|---|---|
| 1 | Own clean voice | record 3 takes (chapter 8), pass `check_recording.py`, `prepare_voice --name me`, render the test set with `--voice-name me`, rate by ear | the reference voice sets the colour and the articulation; test2 is short, noisy, clipped at the source and not Tamil | one recording session | in progress |
| 2 | Rate the final packs | rate `out\ab\final_ta`; build and rate `out\ab\final_en` | decides the default flow (`--svc-source`, focus) | about one hour of listening; enough free memory for the English pack | ratings pending |
| 3 | Seed-VC fine-tune on your own voice | train the model we already use a little more on 10-30 min of your consenting voice | zero-shot copies from one clip; fine-tuning usually improves match and articulation | **owner approval**; no new framework; VRAM on 4 GB not documented | not started |
| 4 | Other voice models | RVC v2, so-vits-svc, FreeSVC (table below) | Seed-VC may be weak on Tamil consonants | research done; **no install without approval** (downloads > 500 MB need OK) | research only |
| 5 | Real pattern data for the speed model | your own UltraStar / KAR files -> `extract_patterns.py` -> compare with the rules | drag / hold choices by rules often pick the wrong word | licence check of the files | code done, no data |

**Model options** (research only, nothing installed):

| Option | Licence | GTX 1650 4 GB | Training time | Data | Tamil evidence | Risk |
|---|---|---|---|---|---|---|
| Seed-VC fine-tune (recommended) | GPL-3.0 code; weights' training data licence not stated | not documented; likely with batch 1-2 | the README shows about 100 steps in about 2 min on a T4; slower here | 1-30 min of one voice | none found | low setup (already installed); output licence still unclear |
| RVC v2 (+ ContentVec / RMVPE) | MIT | tight: a guide lists 8 GB as the minimum for training; batch 2-4 may fit | not measured | 10-30 min | none found | new venv and downloads |
| so-vits-svc 4.1 | AGPL-3.0; many shared voice models are non-commercial | 4 GB stated as the minimum by a fork; others say 10 GB or more | not measured | 30 min or more | none found | strong copyleft |
| FreeSVC (multilingual) | code MIT; weights CC BY-NC-SA (non-commercial) | not documented | pretrained, zero-shot | none | multilingual by design, no Tamil test found | non-commercial weights |

Recommendation: fine-tune Seed-VC on the owner's own voice once the recordings pass the check. It needs no new framework and fits the whole pipeline. **It needs the owner's OK before any training run.**

## 13. Safety and rules

> In short: SVC output is for private tests. Never publish the test voice, never clone a voice without permission, keep keys and audio out of git, and ask before big downloads or training.

- **Seed-VC** (the SVC model): code licence GPL-3.0; the singing model's **training data licence is not stated**. So everything made with SVC is **test only** until that is checked.
- **Voice "test2"**: cut from a song file with an unknown licence. **Test only. Never publish anything made with it.**
- **No cloning without permission.** Use your own voice, or a singer who agreed in writing.
- **Your lyrics**: should be your own, or ones you may use.
- **Pattern data** (`patterns.db`): karaoke files are usually copyrighted. Keep the database private.
- **Keys** (for example an API key) live only in `.env` and are never committed to git. Audio, voices, `out\` and models are git-ignored too.
- **Approvals.** Ask the owner before a download over 500 MB, a new model, or a long training run. Research is fine without asking; installing is not.
- **Git.** Never commit audio (wav / mp3), `voices\`, `input_voice_data\`, `external\`, `out\`, `.env` or model files. Nothing is pushed without the owner's OK.
- **Golden.** Every change keeps `tools\check_golden.py` at `SAME`; every new behaviour sits behind a flag whose old value gives the old output.
- **One change at a time** when comparing by ear: same lyrics, seed, voice and speed in every column.

## 14. Glossary

> In short: every term used in this guide, one line each. The first table is the core list.

| Word | Simple meaning |
|---|---|
| WORLD | A vocoder (below): splits a voice into pitch, voice colour (spectral envelope) and noise, and rebuilds it. LyricSmith uses it (`pyworld`) to put TTS speech onto notes and stretch vowels. |
| vocoder | A program that takes a voice apart into parts (pitch, colour, noise) and puts it back together, so one part can be changed. |
| SVC | Singing voice conversion: turns a sung vocal into another voice, keeping melody and timing. Here Seed-VC (`--renderer svc`). |
| Seed-VC | The open voice conversion model we use (code GPL-3.0; weights' training data licence not stated: test only). Its singing model follows our pitch (f0-conditioned). Runs in `.venv_svs`. |
| TTS | Text to speech: a computer voice that reads text. Here edge-tts (Microsoft online voices); Windows SAPI only as a fallback. |
| f0 | Fundamental frequency = the pitch of the voice in Hz (times per second the voice vibrates). |
| semitone (st) | One piano key step. 12 semitones = one octave. |
| CER | Character error rate: wrong + missing + extra letters, divided by the letters in the line (Tamil, no spaces). 0 = perfect. Capped at 1.0 per line in our means. |
| WER | Word error rate: the same per word (English). 0 = perfect. |
| spk_sim | Speaker similarity ("voice match"): cosine of two CAMPPlus voice fingerprints, 1.0 = the same voice. Biased toward SVC (same encoder). |
| geminate | A doubled consonant in Tamil (ப்ப in சிரிப்பு, ம்ம in அம்மா). |
| onset | The consonant(s) at the start of a syllable or word, before the vowel (the m in "ma"). |
| formant | A peak in the voice colour that makes a vowel sound like "a" or "i". `--formant` shifts them slightly. |
| chunk | A piece of the vocal converted in one go: 1 or 2 lyric lines (`--svc-chunk-lines`). Short chunks fit in 4 GB VRAM. |
| cache | Saved results that are reused when the input is exactly the same (`out\cache\svc` for converted chunks, `cache\` for TTS lines). |
| preset | A named group of settings: `fast`, `balanced`, `best` (Seed-VC), or the Tamil preset (section 2.3). |
| DTW | Dynamic time warping: lines up two sounds of different speed before comparing them. "Word DTW" = how far a sung word is from the spoken word (lower = closer). |
| MFCC | Mel-frequency cepstral coefficients: 13 numbers per 10 ms that describe the sound colour, the usual input for comparing speech. |
| burst | The short noise when a stop consonant (p, t, k) opens. "Burst kept" = the sung word still has it. |
| clipping | Distortion when a sound is too loud for the file or the microphone: the top of the wave is cut off flat. |

| Word | Simple meaning |
|---|---|
| SVS | Singing voice synthesis: a model that sings straight from notes + lyrics (e.g. DiffSinger). `--renderer svs` is a placeholder. |
| edge-tts | A free client for Microsoft's online neural text-to-speech voices (`en-US-GuyNeural`, `ta-IN-PallaviNeural` ...). Gives word timings. Unofficial; needs internet the first time. |
| RTF | Real-time factor: seconds of work per second of audio. RTF 10 = a 4 s line takes 40 s. |
| VRAM | Memory on the graphics card (GTX 1650: 4 GB). SVC uses about 2.4 GB. |
| octave | Double (up) or half (down) the frequency: the same note, higher or lower. `--octave -1` = one octave down. |
| cfg | Classifier-free guidance rate (`--svc-cfg`, 0..1): how strongly Seed-VC follows its conditioning (reference voice + content). Default 0.9. |
| steps | Diffusion steps (`--svc-steps`): how many refining passes Seed-VC makes. More = slower, often cleaner. Default 25. |
| seed | The start value of the random numbers. Same seed = same result (`--svc-seed 1234`). |
| golden test | `tools/check_golden.py`: renders a saved reference song again and must print SAME (byte-identical), proving a code change did not change the old output. |
| clarity_loss | SVC error minus WORLD error on the same line with the same whisper model. Positive = SVC made the words worse. |
| fp16 / fp32 | Half / full precision numbers on the GPU. On the GTX 1650 fp32 was faster in our benchmark. |
| Tanglish | Tamil written in English letters ("nee en uyire"). |

| Word | Simple meaning |
|---|---|
| hold / drag | Singing one syllable for a long time. |
| melisma | Many notes on one syllable. |
| pause / rest | A short silence in the song. |
| phrase | A group of words sung in one breath. |
| scoop | Sliding up into a note from just below. |
| tempo / bpm | How fast the song goes: beats per minute. |
| voice colour (timbre) | What makes two voices on the same note sound different. |
| clear words | How many words a computer hears right (0-1). |
| melody kept | How much of the tune is still on the right note (0-1). |
| graphics card (GPU) | The part of the PC that runs AI models fast. Ours: GTX 1650, 4 GB. |
| licence | The rules for how you may use something. |
| akshara | One Tamil written syllable unit, e.g. அம், மா. LyricSmith sings one note per akshara. |
| uyir | A Tamil vowel letter (அ, ஆ ...). |
| mei | A Tamil consonant with pulli (ம், க்): no vowel. |
| uyirmei | A consonant + vowel letter, e.g. மா = ம் + ஆ. |
| kuril | Short Tamil vowel: அ இ உ எ ஒ. |
| nedil | Long Tamil vowel: ஆ ஈ ஊ ஏ ஐ ஓ ஔ. |
| coda | Consonant(s) after the vowel in a syllable (the ம் in அம்). |
| sonorant / stop | Coda that can ring (ம ன ண ...) / coda that closes the sound (க ட ப ...). |
| cents | 1/100 of a semitone. Below about 5 cents is hard to hear. |
| LUFS | Loudness unit (BS.1770). Streaming services aim near -14 LUFS. |
| dBTP | Decibels true peak: the real peak between samples. -1 dBTP is a safe ceiling. |
| vibrato | A regular small pitch wobble on a long note (here 5.5 Hz, 35-45 cents). |
| glide | A smooth slide from one note to the next (portamento, `glide_from`). |
| MIDI | A file of notes (number, start, length, loudness), here with lyrics. |
| LRC | A lyric file with time stamps `[mm:ss.xx]` for karaoke-style display. |
| RVC | Retrieval-based Voice Conversion: another SVC tool. Not used. |
| reference voice | A 10-30 s recording of the target voice. SVC makes the vocal sound like it. Made by `prepare_voice.py` (`voices/NAME_ref.wav`). |
| zero-shot | The model copies a voice from one short example, without training on it. Fast to try, but the match is not exact. |
| fine-tune | Train a model a bit more on one voice (10-30 min of audio) so it matches better. Planned. |
| timbre / spectral envelope | The colour of a voice (what makes two people on the same note sound different). WORLD keeps the TTS's timbre. |
| OOM | Out of memory: the model does not fit in VRAM. The worker then tries fewer steps, shorter chunks, then CPU. |
| CUDA | NVIDIA's GPU toolkit. torch "+cu121" = built for CUDA 12.1. |
| venv | A separate Python folder with its own packages. LyricSmith uses three (section 2.12). |
| pause gate | Silences the SVC vocal where the WORLD vocal has a planned pause (>= 150 ms). |
| equal-power crossfade | A crossfade with sin/cos curves, so the loudness does not dip in the middle. Used to join SVC line chunks. |
| template | The abstract skeleton of a reference song (template.json): tempo, bars, sections, slots, contour shapes, energy. No notes, no lyrics. |
| slot | One place for a syllable in the template rhythm: position + length in cells, short / long, stress. |
| canonical pattern | The ONE slot pattern of a repeat group (median slot count, most voted positions, majority stress), so every repeat sings the same rhythm. |
| repeat group | Sections that sound alike (same music), e.g. every pallavi. Found by bar similarity or set by `--sections-override`. |
| contour | The shape of a phrase's pitch: up, down, flat, hold, arch, dip (+ range in semitones). Not the notes. |
| 12/8 | A meter with 4 beats per bar, each beat split in 3 (triplet feel): 12 cells per bar. |
| crossfade | A short overlap where one sound fades out while the next fades in; here 10 ms at every WORLD cut. |
| Demucs | Meta's music source separation model (`htdemucs`): splits a song into vocals and accompaniment. Code MIT; weights licence not verified. |
| CREPE | A neural pitch tracker; `torchcrepe` is its PyTorch version (MIT, weights bundled). Used by analyze. |
| DiffSinger / ACE-Step | Open singing-voice models (sing from notes + lyrics). PLAN v4 phase 7; not in the repo; licence to be checked. |
| UltraStar / KAR | Karaoke file formats with notes + syllable timing (UltraStar `.txt`, `.kar` = MIDI with lyrics). PLAN v4 phase 1 reads them. |
| pYIN | A classic pitch tracker (librosa). `analyze --pitch pyin`. |
| forced alignment | Finding exactly when each known lyric syllable is sung in a recording. PLAN v4 phase 4; not in the code. |
| gamaka | A Carnatic pitch ornament; here v0: one up-and-back step on a held nedil note (`--gamaka`). |
| whisper-small | OpenAI's speech-to-text model (Apache-2.0), used by eval_svc to transcribe each line. Weak on Tamil and singing. |
| CAMPPlus | A speaker-embedding network (Apache-2.0). Seed-VC uses it to steer the voice; eval_svc uses it for `spk_sim`. |
| RMVPE | A robust pitch tracker (MIT) used by Seed-VC and by eval_svc for "pitch kept". |
| length adjust | Seed-VC time-stretch factor. Always 1.0 here, so our timing is kept. Job key `length_adjust`. |
| sweep | Running the same job with every setting of a grid and ranking the results (`tools/sweep_svc.py`). |
| ceiling (speaker) | `spk_sim` of another piece of the real singer vs the reference ({{en.ceiling.spk}} for test2 candidate 2): the most an SVC output can be expected to reach. |

## 15. Appendix

> In short: the full reference, generated from the code at build time where possible: every flag of `sing_world.py`, every tool, every test, the data formats, the measuring tools, the decision log and every code file with its functions.

### 15.1 Every flag of sing_world.py

Generated from `sing_world.py --help` (help texts) and the `add_argument` calls in `lyricsmith/main.py` and `delivery.py` (defaults). "unset" = the value is decided at run time (preset, quality or other flags); the help text says how. `docs\check_guide.py` fails if this table and `--help` differ.

{{table:flags}}

### 15.2 Every tool

Generated from each tool's docstring and `--help` usage line. Venv: where it must run.

{{table:tools}}

### 15.3 Tests and the golden check

Generated: test functions per file, and the result of the last run of `docs\check_guide.py --tests` in both venvs (`out\docs\test_results.json`).

{{table:tests}}

**Golden check meaning.** `check_golden.py` renders `tests\data\tamil_one.txt` (ta-IN-PallaviNeural, octave 0, seed 1, `--backing`, `--onset-fix off`, `--tamil-preset off`, `--out-dir .`) in a temp folder and compares `score.json` field by field plus the SHA-256 of wav / mid / lrc / delivery with `golden\`. SAME = the old WORLD path is byte-identical. Scope: the WORLD path only; SVC, expression-on and onset-fix-on have their own tests. `--make` rewrites the golden files: only when an output change is intended and approved.

Run one file:

```
.venv311\Scripts\python.exe tests\test_basic.py
```

Run every check of this guide (flags, commands, references, tests in both venvs, golden):

```
.venv311\Scripts\python.exe docs\check_guide.py --tests
```

**How to add a test.** Tests are plain functions `test_*` in `tests\test_<area>.py`; the file's `__main__` block runs every `test_*` and prints `PASS name` and `N/N passed`. Use synthetic audio (numpy sines / noise) and fakes for Seed-VC (`test_svc_voice.py` shows the mocked worker). Make it run in both `.venv311` and `.venv` (skip cleanly when pyworld is missing).

### 15.4 Data formats

#### score.json (schema 2)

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

#### Lyrics markup language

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
| blank line | (an empty line between verses) | New stanza: +1 beat rest |
| `Male:` `Females :` `Male Part` | `Males : hey hey` | Role label (needs `:` or `Part`) |

`[slow]` / `[fast]` move every syllable one speed level (`delivery.speed_level`); the old `SPEED` constant (1.5 / 0.7) is unused.

Tamil: a drag on a Tamil word goes to the syllable chosen by `tamil.hold_index` (section 2.4).

Template lyrics: blocks start with a tag line `[pallavi]`, `[charanam]`, `[hook]`, `[bridge]` (also `[chorus]` = pallavi, `[verse]` = charanam, with an optional number like `[charanam 2]`). The markup above still works inside the blocks.

#### templates.json (old delivery templates)

`{"_help", "moods": {group: "space separated words"}, "templates": [...]}`. 8 mood groups: calm, love, sad, happy, power, prayer, story, street. 10 templates: lullaby, ballad, sad_slow, pop_bounce, power_chorus, hook_chant, kuthu, rap_burst, folk_story, prayer.

Each template: `id`, `name`, `bpm`, `scale`, `patterns` (3 strings: `x` = syllable slot, `X` = favourite hold slot, `|` = pause), `dynamics` per stanza (soft / normal / loud), `extra_pref`, `end_drag`, `allow_repeat`, `mood` (words), `speed` (slow / normal / fast), `profile` {`syl` [lo, hi], `repeat`, `mood` group, `energy` 0..1}. A broken or missing file prints WARN and uses the built-in list in `fit_template.py`.

Note: these are the **old** delivery templates of `fit_template.py`. They are not the same as the template engine's `*.template.json` (section 15.4).

Auto pick (`--template auto`): each template gets a score = `-1.0 x syl miss - 0.3 x pattern cost + 2.0 x mood share + 1.0 x repeat match + 1.0 x energy match` (`fit_template.WEIGHTS`). The highest score wins. The printed reason line looks like: `lullaby: 7 syl/line fits 6-9 range, 3 calm words, no repeats, low energy (0.10 vs 0.1)`.

#### plan JSON (`plan{tag}.json`, `plan_from_markup{tag}.json`)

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

#### template.json (template engine, schema v1)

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

Group (canonical pattern): `{group, sections, bars, rhythm, lines}`. Built by `analyze.canonical_pattern()` - see section 15.9.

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

#### Sections override json (`analyze --sections-override FILE`)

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

#### expression.json (defaults)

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

#### MIDI lyric format (`export.write_midi`)

Format 0, one track, 480 ticks per beat, tempo from `--bpm`, track name "LyricSmith melody". For each syllable: a lyric meta event (type 0x05; skipped for `~`), note-on at `start_s`, note-off at `start_s + dur_s x gate`. Lyric text = `rom` for Tamil (romanized, e.g. `ṇam`), else `t`. Note = score note + 12 x octave, clamped 0-127. Velocity = 40 + 80 x (vol_db + 30) / 27, so -30 dB -> 40 and -3 dB -> 120.

#### LRC format (`export.write_lrc`)

```
[ti:tamil_one.txt]
[re:LyricSmith]
[00:00.00]வாழ்க்கை ஒரு பயணம்
```

One `[mm:ss.xx]` line per sung line, at its first syllable. Markup removed (`export.clean_text`). Tamil stays in Tamil script.

#### Other outputs

- `delivery{tag}.txt`: per line `LINE n`, `INPUT :`, `OUTPUT:` (markup after rules) and `- reason` lines.
- `delivery{tag}.json` (delivery.py only): per line and per word decisions.
- `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt` (fit_template). No renderer reads the plan JSON (PROJECT_SCAN O6).
- Template engine: `templates/NAME.template.json` + `NAME.report.txt` (analyze), `<out>.fit.txt` (fit CLI; with `sing_world --template` the fit report is printed).
- Golden check: nothing in the project (runs in a temp folder).
- `tools/debug_onsets.py`: one PNG per word in `out/debug_onsets/` + a printed table.

### 15.5 Evaluation tools

**Metrics.**

| Metric | How | Caveat |
|---|---|---|
| `spk_sim` | CAMPPlus embedding cosine, reference vs file (loud frames only) | Seed-VC steers with the same encoder: biased in SVC's favour. Ceiling = another piece of the same singer ({{en.ceiling.spk}}) |
| WER (en) / CER (ta) | whisper transcript per lyric line (chunks from `job.json`) vs the score text with markup stripped; own Levenshtein; Tamil NFC, no spaces | per-line error **capped at 1.0** (`ERR_CAP`) in means, ranks and loss, everywhere (one whisper loop scored CER 7.3). `err_raw` / `*_raw` = without the cap. Sweep = lines weighted by length; compare and worker = plain mean of the lines. Old files: `eval_svc.py --recompute` (no models) |
| pitch | RMVPE f0 of SVC vs WORLD on frames voiced in both: median difference (st) and % within 0.5 st | WORLD row = base |

**`--compare A B --score S`**: A and B are wavs cut by the score's line times, or folders of `01.wav 02.wav ...`. Prints both error rates and `clarity_loss = B - A` per line and the mean -> `out\eval\compare_<tag>.json`. `tools/tts_lines.py` makes raw TTS lines (the ASR ceiling).

**whisper-small vs medium.** small = the worker's retry check (CPU, fast); medium = Tamil evaluation only (about 1.5 GB, about 3x slower on CPU, download approved). Measured on `tamil.txt` (8 lines), mean CER:

| Audio | whisper-small | whisper-medium |
|---|---|---|
| raw TTS speech | {{cmp.tts_vs_worldB_small.err_a}} | {{cmp.tts_vs_worldB_medium.err_a}} |
| WORLD song `tamilB` (clear by ear) | {{cmp.tts_vs_worldB_small.err_b}} | {{cmp.tts_vs_worldB_medium.err_b}} |
| WORLD `tamilC` -> SVC `tamilC` | {{cmp.tamilC_small.err_a}} -> {{cmp.tamilC_small.err_b}} (loss {{cmp.tamilC_small.loss}}; uncapped {{cmp.tamilC_small.err_a_raw}} -> {{cmp.tamilC_small.err_b_raw}}) | {{cmp.tamilC_medium.err_a}} -> {{cmp.tamilC_medium.err_b}} (loss {{cmp.tamilC_medium.loss}}) |

**Why absolute Tamil scores are untrusted:** a Tamil song that native ears find clear scores CER 0.5-0.6, while plain speech scores 0.1-0.2. Whisper fails on Tamil singing in general, not only on our voice. So for Tamil the worker and the guide use the **difference** to the WORLD line on the same lines with the same model, and the final judge is a native listener.

**Commands** (stop the SVC server first to free VRAM):

```
.venv_svs\Scripts\python.exe workers\svc_worker.py --stop
```

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag full --job out\svc_work\en_svc\job.json --score out\full\score_en_svc.json --extra voices\test2_candidates\2.wav
```

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --compare out\svc_work\tamilC\dry_world.wav out\svc_work\tamilC\svc_out.wav --score scoretamilC.json --lang ta --asr-model medium --tag tamilC_medium
```

### 15.6 Sweep and speed tools

**Sweep steps** (three venvs). Not run in this form: the sweep that exists on this PC is `en_svc` (`out\sweep\en_svc`); `en_50` is the planned bigger set:

```
.venv311\Scripts\python.exe tools\sweep_svc.py prep --song tests\data\en_50.txt
```

```
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song en_50 --seeds 1,2,3
```

```
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song en_50
```

Then score every setting (not run: needs the `en_50` sweep above):

```
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag sweep_en_50 --sweep out\sweep\en_50 --score out\full\score_en_50.json
```

```
.venv311\Scripts\python.exe tools\sweep_svc.py report --song en_50
```

- `prep` renders with `--svc-job-only` (dry vocal + `job.json`, no conversion), `--out-dir out\full --tamil-preset off --svc-pitch-match off` (same input as the v3.2 sweeps), prints the run command + a time estimate. Voice by language: `en-US-GuyNeural` -1, `en-IN-PrabhatNeural` -1 for Tanglish, `ta-IN-PallaviNeural` 0.
- `run` default set = the 3 presets + the old default; `--only` any grid name `sNN_cX_kK`; `--seeds 1,2,3` -> `<setting>_seedN`. Resumes (done settings are skipped).
- `report` ranks by gated WER/CER, then speaker, then time; close match = WER <= 0.18 and speaker >= 0.65; with seeds: mean ± SD.
- Test set: `tests\data\en_50.txt` (50 words), `tanglish_50.txt` (50), `ta_40.txt` (40). **Seed sweeps on this set: not measured** (no `out\eval\sweep_en_50.md` on disk).

**Speed benchmark:**

```
.venv_svs\Scripts\python.exe tools\bench_svc.py --song en_svc --score out\full\score_en_svc.json
```

It writes `out\bench\<song>\<setting>\result.json` per cell and `out\eval\speed.md` at the end. The last run stopped after 5 of 6 cells, so `speed.md` was never written. The table in chapter 6 is built from the 5 `result.json` files. Note: the first cell includes the model load ({{bench.fp16_s15_c0.9_k2.load_s}} s); `convert_s` excludes it.

**Cache keys:** section 2.13. **Seeds:** default 1234 (`--svc-seed`); sweeps set the job seed per run.

### 15.7 Pattern DB and learned speed model

- **`tools/extract_patterns.py`** (stdlib): UltraStar `.txt` (`#BPM`, `#GAP`, `: * F R G` notes, `-` line breaks, `~` melisma joined) and Standard MIDI / `.kar` (tempo, notes, lyric FF05 / text FF01 events, KAR `/` `\` new line; melody = the channel matching most lyric ticks). Per syllable: duration in beats, pitch, beat position, line / word position, line end, punctuation, language. Label = speed level from the duration **relative to the song's median** syllable: < 0.7 fast, < 1.25 normal, < 2.0 slow, else hold (tempo and file units do not matter). -> SQLite `songs` + `syllables`. Local files only; the db is git-ignored.
- **`lyricsmith/features.py`**: `syllable_features` -> 8 features (`n_syl`, `vowel_long`, `pos`, `line_end`, `punct`, `lang`, `last_syl`, `func`), weighted `vector`, `rule_level` baseline.
- **`lyricsmith/speed_model.py`**: `SpeedModel` k-NN, k = 7, ties -> rule. `choose(rules|learned|auto)`: auto uses learned only with >= 500 syllables in the db. `evaluate` = leave-one-song-out.
- **Hook:** `delivery.build_score(speed_model=None)` right after `speed_level`; flags `--speed-source`, `--patterns-db` (delivery + sing_world).
- **Status:** fixture only (`tests\data\patterns\fixture_a/b.txt`): model 0.98 vs rules 0.74 on 42 syllables. **This is NOT a real result.** No real `patterns.db` exists; real accuracy is not measured. PLAN v4 milestones M3 / M5 stay open.

To build it, put your own UltraStar / MIDI / KAR files in a folder `patterns_in` (not run: the folder does not exist yet):

```
.venv311\Scripts\python.exe tools\extract_patterns.py --in patterns_in --db patterns.db
```

### 15.8 doctor.py checks

```
.venv311\Scripts\python.exe tools\doctor.py
```

Checks: `.venv311` (numpy, scipy, pyworld, edge_tts, soundfile); `.venv` (numpy); `.venv_svs` (torch, transformers, soundfile, librosa); torch + CUDA; free VRAM (SVC needs about 2600 MB); ffmpeg; Seed-VC SVC model, CAMPPlus, RMVPE and whisper-small in `external\seed-vc\checkpoints`; Seed-VC weights licence (always WARN: not stated); free disk (want >= 10 GB); `.env` key **names** only (never values): `SVS_PYTHON`, `SEEDVC_DIR`, `SVC_REF_WAV`; SVC server state. `--skip-env`, `--skip-gpu`.

**Result on 2026-12-10:**

```text
16 checks: 14 OK, 2 WARN, 0 FIX
WARN  Seed-VC weights licence: not stated by the authors: TEST USE ONLY, do not publish outputs
WARN  reference voice: SVC_REF_WAV not set; voices found: test1, test2
OK    free VRAM: 3296 MB of 4095 MB (SVC needs about 2600 MB)
```

### 15.9 Template engine

![Template engine](img/template.png)

Package: `lyricsmith/template_engine/` (`analyze.py`, `fit.py`, `schema.py`). Commits `68152b7`, `84eb6c7`, `762e672` (2026-12-07). Schema: `docs/template_schema.md` and section 15.4.

#### Copyright rule: skeleton only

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

#### analyze: reference WAV -> template.json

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
| 12. Canonical pattern | ONE slot pattern per repeat group (section 15.9). | `canonical_pattern` |
| 13. Energy | Mean mix dB over voiced bars, scaled 5th..95th percentile; sung sections >= 0.1. | `analyze` |
| 14. Write | Validate, write template.json + report (tempo, meter, section table, similarity matrix, group patterns, notes). | `validate`, `make_report` |

Measured (PROJECT_SCAN): `refs\fa_fa_fa.wav` (176 s): tempo 129.2, 4 beats per bar, triplet grid -> **12/8**, 95 bars, 6.16 syllables per bar; with the voice gate 12 sections (bars 0, 39, 89-94 rest, new 6-bar outro). Analyze takes about 60 s with cached stems.

#### Canonical pattern per repeat group

Repeats of a group (e.g. every pallavi) should sing the **same** rhythm. `canonical_pattern()` aligns the repeats bar by bar (bar k of every repeat). Per bar:

- slot count = the **median** count of the repeats;
- positions = the most voted cells (votes on neighbour cells only break ties, then the earlier cell);
- len = median, cut at the next slot; stress = **majority**;
- line breaks = strict majority of the repeats; lines > 16 slots are cut at the best-voted break, lines < 3 slots join the line before;
- contour = the most common shape over the repeats, range = median.

Stored as `template.groups[]`; each sung section points to it with `uses_group`. `fit` sings the group lines, so every repeat is identical (fa_fa_fa with the override: pallavi x4 identical slots + notes). The report has a "GROUP PATTERNS" block and "uses group N canonical".

#### fit: template + lyrics -> score.json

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

#### Commands

**Run from:** `Project_LyricSmith` · **venv:** `.venv311` · **expect:** analyze and fit end with `wrote` + the output paths; sing_world ends with `render time ... s | sample peak ...` and `wrote ...`

```
.venv311\Scripts\python.exe -m lyricsmith.template_engine.analyze refs\fa_fa_fa.wav -o templates\fa_fa_fa.template.json --sections-override my_sections.json
.venv311\Scripts\python.exe -m lyricsmith.template_engine.fit --template templates\fa_fa_fa.template.json --lyrics songs\ta_amma.txt -o score_amma.json
.venv311\Scripts\python.exe sing_world.py --lyrics songs\ta_amma.txt --template templates\fa_fa_fa.template.json --voice ta-IN-PallaviNeural --octave 0 --tag _amma
```

`-m` needs the project folder as the current folder (or on PYTHONPATH).

### 15.10 Decision log

Every recorded decision with its date and reason. From v3.2 on the source is `docs\DECISIONS.md` (generated below); the older ones are listed first.

**Older decisions (before v3.2)**

| Date | Decision | Why |
|---|---|---|
| 2026-12-05 | WORLD vocoder renderer as the best voice | keeps formants while changing pitch and length; no GPU, no dataset |
| by 2026-12-05 | edge-tts as the base voice | free neural voices incl. Tamil, word timings; risk: unofficial client, needs internet |
| 2026-12-06 | One voice per song | per-word voices sounded like many people (note error 1.76 -> 0.38 st) |
| 2026-12-06 | 4 speed levels | small fixed set, easy to learn later |
| by 2026-12-06 | Python 3.11 venv for WORLD / ML | pyworld has no 3.14 Windows wheel |
| 2026-12-07 | Templates keep only a song's skeleton | copyright: never copy melodies or words |
| 2026-12-07 | Golden check after every refactor step | proves a code move changed no output |
| 2026-12-08 | Seed-VC (f0-conditioned) for the singing timbre | the robotic sound is the TTS timbre; Seed-VC keeps our melody and timing, zero-shot |
| 2026-12-08 | Separate `.venv_svs`; torch 2.4.1 | heavy packages must not touch `.venv311`; 2.4.0 needs a missing DLL |
| 2026-12-08 | WORLD stays the default and the fallback | a song is always written |
| 2026-12-08 | Voice test2 local test only; commercial use undecided | licence unknown; Seed-VC training data licence not stated |
| 2026-12-09 | Sweep ranks gated WER/CER, then speaker, then time; length_adjust 1.0 | clarity first; 1.0 keeps our timing |
| 2026-12-09 | Guide in English only; no hosted LLM (Groq) in the pipeline | owner decisions |

{{table:decisions}}

### 15.11 Every code file

{{section:files:15.11}}

### 15.12 Pattern transfer

> In short: give LyricSmith the timing of a real sung line (by hand, from a karaoke file, or from a recording), and it sings your NEW words with that human timing instead of the flat rule grid. Status: **experimental**. Owner's ear ({{ear.pattern_xfer.date}}): "{{ear.pattern_xfer.text}}" with the synthetic demo pattern. Blind ratings: {{ratings.pattern_xfer.status}}. Plain-English walk-through: `docs\HOW_IT_WORKS.md`, section 3.

**Why.** The final Tamil ratings were mostly 1 out of 5. The rules are the cause:
- A Tamil kuril gets at most level 2, which is 0.5 beat (`delivery.build_score`, `BEAT_UNIT` 0.5), so most Tamil syllables get the same length.
- English small words get level 1 (0.25 beat) with gate 0.75, so they are rushed.

A pattern brings real per-syllable lengths, holds, pauses and stress.

**What it is.** A pattern file (`patterns\NAME.json`, schema `docs\pattern_schema.md`) is a slot map. Each slot is one sung syllable, with:
- its length in ms and beats, and a level 1-4
- hold, stress, loudness, pause after, Tamil vowel length
- an optional note

**Where a pattern comes from (three sources):**
- **C, hand file.** Type the rhythm yourself (below). No model needed.
- **A, UltraStar `.txt` or `.kar` / `.mid`.** Exact timing from the file. Uses the parsers of `tools\extract_patterns.py`.
- **B, a recording plus its known lyrics.**
  - Your aligner choice on 2026-12-11: no download. No aligner model is installed, so this source finds energy and pitch onsets and snaps them to the known syllable count.
  - `--separate` runs Demucs, which is installed with its weights cached.
  - Every line gets a confidence score; lines below 0.5 are flagged.
  - Tested on synthetic tones only.

**How to make a hand pattern.** One text line per sung line. Each syllable is `text:N`, where N is:
- 1, 2, 3 or 4 for a level: 0.25, 0.5, 0.75 or 1.25 beat
- a number of ms
- a number of beats, written like `1.5b`

Marks after N, in this order:
- `^` stress
- `!` hold
- `@64` a note (only used with `--pattern-pitch on`)

Other marks:
- A leading `-` keeps the syllable in the same word as the one before.
- `|` is a short pause (150 ms), `~` a breath (300 ms), `.` the end of the line.
- Header lines: `#bpm 84`, `#lang ta`, `#gap_ms 700` (the gap between lines).

```text
#bpm 84
#lang ta
na:1 naa:3! | na:1 -na:1 naa:2 -na:2 ~ naa:2^ -nam:4 .
```

**How to run it** (the demo patterns are synthetic, made up for testing, not from any song):

```
.venv311\Scripts\python.exe tools\extract_pattern.py --hand patterns\demo_ta.pat -o patterns\demo_ta.json
.venv311\Scripts\python.exe tools\show_pattern.py patterns\demo_ta.json
.venv311\Scripts\python.exe tools\lyric_shape.py patterns\demo.json
.venv311\Scripts\python.exe tools\lyric_shape.py patterns\demo_ta.json --check tests\data\test_ta8.txt
.venv311\Scripts\python.exe fit_template.py --lyrics tests\data\test_ta8.txt --pattern patterns\demo_ta.json --tag _px1 --sing
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\test_ta8.txt --pattern patterns\demo_ta.json --tag _px1
```

- `show_pattern.py` prints a table and a bar timeline.
- `lyric_shape.py` prints what new lyrics must match: the syllable count, where the holds are (they need a long vowel), the stress spots and the rhyme position. `--check` gives PASS / FAIL per line, with reasons.
- `fit_template.py --pattern` writes `score_px1.json` and `fit_report_px1.txt` / `.json` in the current folder. With `--sing` it renders with `sing_world.py`, not the old `sing_voice.py`.

From a real reference (not run: put your own file in `reference_song\` first; patterns from real songs stay private):

```
.venv311\Scripts\python.exe tools\extract_pattern.py --ultrastar reference_song\my_ref.txt -o patterns\my_ref.json
.venv311\Scripts\python.exe tools\extract_pattern.py --audio reference_song\my_ref.wav --lyrics reference_song\my_ref_lyrics.txt -o patterns\my_ref.json
```

**How the fit works** (`lyricsmith/pattern_fit.py`). Lyric line k uses pattern line k; the pattern repeats when the lyrics are longer.
- **Same syllable count:** one syllable per slot. Neighbouring slot lengths may then swap so that a long vowel gets the hold.
- **One or two syllables more or fewer:** a small search splits one slot into two or merges two slots into one, at the cheapest place. A split part is never shorter than 90 ms.
- **More than two off:** the line is refused and keeps the rule timing. `--pattern-loose` stretches it over the pattern line instead.
- **Where syllables go:**
  - Nedil or held Tamil syllables, and English long vowels, go onto holds. Kuril and closed syllables stay off them.
  - Small words get short slots.
  - Key words (importance map) prefer stressed or held slots.
- **Word floor:** every word gets at least `--min-word-ms` (when 0: ta 160 / en 130). The time comes from the longest other syllables in the same line.
- **Result:**
  - The line keeps the pattern's length (tests check within 2 %).
  - The output is a normal `score.json`, so WORLD, Seed-VC, clarity and the master work unchanged.
  - The fit report gives each line a score 0-100, plus each syllable -> slot, the moves made and why.
  - Demo: mean fit score {{px.px1.mean_score}} on 8 Tamil lines, {{px.px1.refused}} refused, line time within {{px.px1.max_time_err_pct}} %.

**Flags** (all new; without `--pattern` the output is byte-identical, and the golden check prints SAME):
- `--pattern FILE` (default none). The pattern's bpm is used unless `--bpm` is given.
- `--pattern-pitch on|off` (default off: our own melody).
- `--pattern-loose`.

**Listening test.**

```
.venv311\Scripts\python.exe tools\ab_pack.py --transfer-set --force-fresh --strict-dups --voice-name test2 --tag pattern_xfer
.venv311\Scripts\python.exe tools\diag_voice.py --packs focus_ta focus_en focus_ta2 final_ta pattern_xfer --spk
```

The pack has 4 Tamil lines (columns A, B, C) and 4 English lines (columns D, E, F):
- A / D: the current default.
- B / E: `--pattern`, with our own melody.
- C / F: B + `--pattern-pitch on` (demo pattern only).

Rating:
- The columns are blind. You rate natural, clear_all, rhythm_ok, robotic and voice_ok.
- Hidden `ab_metrics.csv`, per column: syllable length spread (B {{xfer.B.syl_dur_std_ms|nm}} ms vs A {{xfer.A.syl_dur_std_ms|nm}} ms), small words under 180 ms (E {{xfer.E.small_under_180_pct|nm}} % vs D {{xfer.D.small_under_180_pct|nm}} %), holds on nedil (B {{xfer.B.holds_on_nedil|nm}} vs A {{xfer.A.holds_on_nedil|nm}}).
- Ratings: {{ratings.pattern_xfer.status}}. Owner's ear ({{ear.pattern_xfer.date}}): {{ear.pattern_xfer.text}}.
- `diag_voice.py` rewrites `out\diag\phase0_numbers.json`, `voice_consistency.csv` and `pack_columns.csv` with ONLY the packs you name. Always name every pack (as above). On 2026-12-11 a run with only `pattern_xfer` emptied the numbers of the other packs until it was re-run.

**Status 2026-12-23 (v3.10; ratings unchanged since 2026-12-11).**
- The pattern changed the timing: Tamil syllable length spread {{xfer.A.syl_dur_std_ms}} ms (A) -> {{xfer.B.syl_dur_std_ms}} ms (B).
- The English demo pattern made small words shorter: {{xfer.D.small_under_180_pct}} % (D) -> {{xfer.E.small_under_180_pct}} % (E) under 180 ms.
- English columns D-F: pitch error {{p0.pattern_xfer.D.f0err}} / {{p0.pattern_xfer.E.f0err}} / {{p0.pattern_xfer.F.f0err}} st against their own score. The songs were right: guide v3.9 showed about 12-14 st here because `diag_voice.py` compared every column with column B, which is the Tamil song in this pack. Since v3.10 each column is compared with its own score, moved by its own `--octave` and pitch match.
- The demo pattern is synthetic, so this does not show that pattern transfer is useless. Next: a hand pattern (source C) of 4 lines from a real song section you own, in a new blind pack.

**Copyright rule.**
- Learn timing and shape only. A pattern from a real song stays in `patterns\`, and its audio in `reference_song\`. Both are git-ignored and private.
- `--pattern-pitch` is off by default, so no reference melody goes into a song meant for publishing.
- New lyrics must differ in words and meaning.
- Everything made from a real song's pattern is for testing only.
