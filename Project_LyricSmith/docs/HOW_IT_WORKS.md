# How LyricSmith works

Written 2026-12-11 for the owner, numbers corrected 2026-12-23. Read time: about 25 minutes. Every number has a small **Source** note: a file on this PC, `docs\guide_numbers.json`, or a command run on 2026-12-11. A listening test nobody has rated says **ratings pending**. Something never measured says **not measured**. Nothing is guessed. The full reference is the guide (`docs\LyricSmith_Guide.pdf`, v3.10).

## 1. One-page summary

> In one line: LyricSmith turns song lyrics into a sung vocal; English works, Tamil words are still unclear and the timing is flat.

### 1.1 What it does, in 5 lines

1. You give it a lyrics text file (Tamil, English or Tanglish).
2. Rules split the words into syllables and give each syllable a length and a note.
3. A free computer voice (edge-tts) speaks each line.
4. WORLD bends that speech onto the notes; optionally Seed-VC turns it into a singer's voice.
5. The program cleans, levels and saves the song as a `.wav` file in `out\<tag>\`.

### 1.2 What works today and what does not

| Works today | Does not work yet |
|---|---|
| Lyrics -> a sung `.wav`, every time (a fallback always gives a song) | Clear Tamil words after Seed-VC |
| English with Seed-VC: words as clear as before, voice much closer to the singer | Tamil timing: almost every syllable gets the same length (a flat grid) |
| Tamil with the plain WORLD voice: clear by ear (owner) | Pattern transfer with the demo pattern: no audible gain (owner's ear, 11 Dec) |
| One voice per song (voice gate) | Final Tamil pack: every column below 2.3 out of 5 (32 of 56 rows rated) |
| Blind A/B listening packs, generated docs, automatic tests | A real singing base voice (we start from a speaking voice) |

Source: English numbers `guide_numbers.json` `en.s25_c0.9_k2.*`; Tamil timing section 3.6; owner ratings section 6.

### 1.3 The one biggest problem

**A Tamil song made by LyricSmith does not sound like singing yet: the words lose their shape and every syllable gets almost the same length.**

## 2. Big picture flow

> In one line: eleven steps turn a text file into a song; the first six decide WHAT to sing, the last five make the SOUND.

```mermaid
flowchart LR
  A[lyrics .txt] --> B[syllables] --> C[pattern / template] --> D[timing levels]
  D --> E[melody notes] --> F[TTS speech] --> G[WORLD pitch + time]
  G --> H[Seed-VC singer voice] --> I[clarity fix] --> J[mix / master] --> K[wav]
```

| # | Box | What it does | Input -> output | File : function | Flags |
|---|---|---|---|---|---|
| 1 | Lyrics | Reads the text, labels like `[pallavi]`, markup like `love~~` | `.txt` -> lines | `lyricsmith/lyrics_parser.py` : `read_lyrics`, `parse` | `--lyrics` |
| 2 | Syllables | Splits each word into syllables; Tamil into aksharas with tags | words -> syllables | `lyrics_parser.syllables`, `tamil_prosody.split_aksharas`, `tag` | `--heavy-coda-hold` |
| 3 | Pattern / template | Optional: takes the timing from a pattern or a song template instead of the rules | pattern json -> slots | `lyricsmith/pattern_fit.py` : `apply`; `template_engine/fit.py` | `--pattern`, `--template` |
| 4 | Timing levels | Gives each syllable a level: fast, normal, slow or hold | syllables -> lengths in seconds | `delivery.build_score`, `melody_generator.speed_level` | `--bpm`, `--speed-source`, `--small-word-floor` |
| 5 | Melody notes | A new tune in a scale, squeezed into +-4 semitones | syllables -> MIDI notes | `delivery.build_score`, `melody_generator.squeeze_notes` | `--scale`, `--seed`, `--octave` |
| 6 | TTS speech | edge-tts speaks each whole line once, with word times | text -> speech audio | `vocal_renderer.tts_line` | `--voice` |
| 7 | WORLD | Moves the pitch onto the notes, stretches the vowels, copies consonants 1:1 | speech + score -> dry vocal | `vocal_renderer.render_world` | `--onset-fix`, `--geminate-fix`, `--expression` |
| 8 | Seed-VC | Re-creates the vocal in the singer's voice colour (second Python setup, graphics card) | dry vocal + reference voice -> converted vocal | `renderers/svc.py`, `workers/svc_worker.py` | `--renderer svc`, `--voice-name`, `--svc-quality` |
| 9 | Clarity fix | Voice gate per chunk, level step, crisp WORLD consonants on key words | converted vocal -> clear vocal | `svc_worker.gate_pieces`, `clarity.focus_mix` | `--voice-gate`, `--focus`, `--focus-strength` |
| 10 | Mix / master | EQ, de-esser, compressor, reverb, loudness -14 LUFS, true peak -1 dBTP | vocal -> stereo mix | `audio_mixer.vocal_chain`, `master` | `--backing` |
| 11 | Files | Writes wav, mp3, MIDI, LRC, score and `render.json` | mix -> `out\<tag>\` | `lyricsmith/main.py` : `main` | `--tag`, `--out-dir` |

With the default `--renderer world`, steps 8 and 9 are skipped. The Tamil preset (`--tamil-preset auto`, on for Tamil text) fills good Tamil values for any flag you did not type.

## 3. The timing pattern, step by step

> In one line: each syllable gets one of only four lengths, chosen by a few simple rules; for Tamil almost every syllable ends up "normal".

This is the most important chapter: timing is where a song starts to sound sung or spoken.

### 3.1 How a line is split into syllables

**Tamil.** The unit is the **akshara**: one vowel sound with its consonants. A dead consonant (with a pulli, like ல்) at the end joins the syllable before it as its **coda**. Each akshara is **kuril** (short vowel: அ இ உ எ ஒ) or **nedil** (long vowel: ஆ ஈ ஊ ஏ ஐ ஓ ஔ). Heavy = nedil or any coda; light = open kuril.

Real output of `tamil_prosody.split_aksharas` + `tag`, line 2 of `tests\data\ta_40.txt`:

| word | syllables (akshara) | length | coda type | weight | romanized |
|---|---|---|---|---|---|
| கடல் | க \| டல் | kuril, kuril | -, sonorant | light, heavy | kaṭal |
| அலை | அ \| லை | kuril, nedil | -, - | light, heavy | alai |
| கரையில் | க \| ரை \| யில் | kuril, nedil, kuril | -, -, sonorant | light, heavy, heavy | karaiyil |
| பாடுது | பா \| டு \| து | nedil, kuril, kuril | -, -, - | heavy, light, light | pāṭutu |

**English.** `lyrics_parser.syllables` splits by vowel groups; consonants that cannot start a syllable move back. Small words (FUNC) are a fixed list: a an the of in on at to so and but or for with by as is are it its.

| word | syllables | small word (FUNC)? |
|---|---|---|
| Coffee | cof \| fee | no |
| steam | steam | no |
| is | is | yes |
| curling | cur \| ling | no |
| on | on | yes |
| the | the | yes |
| sill | sill | no |

Source: `split_demo.py` run 2026-12-11 (scratch script calling the real functions).

### 3.2 Template and slot

- A **template** is the skeleton of a song: tempo, sections, and slots. It never holds notes or lyrics.
- A **slot** is one place for one sung syllable, with a length (short, long, rest).
- Old path (`fit_template.py`): 10 built-in templates; the code scores the lyrics (syllables per line, repeats, mood words) and picks the best, with a reason.
- New path (`--template X.template.json`): a template made from a reference song by `template_engine.analyze`; syllables are fitted into its slots by dynamic programming. Nedil syllables ask for long slots.
- Without a template or pattern (the default), the rules in 3.3 and 3.4 decide every length.

### 3.3 The four speed levels

A **beat** is one tick of the tempo. At the default **bpm** (beats per minute) of 80, one beat = 60 / 80 = 0.75 s. `LEVELS` (in `lyricsmith/melody_generator.py`) times `BEAT_UNIT` 0.5 gives:

| Level | Name | Beats | ms at bpm 80 |
|---|---|---|---|
| 1 | fast | 0.25 | 187.5 |
| 2 | normal | 0.5 | 375 |
| 3 | slow | 0.75 | 562.5 |
| 4 | hold | 1.25 | 937.5 |

A small word also gets a **gate** of 0.75: only 75 % of its time is sung, the rest is silence. So a fast small word is sung for 187.5 x 0.75 = about 141 ms.

### 3.4 The rules that choose a level today

First `delivery.auto_decide` marks each word, then `melody_generator.speed_level` and `delivery.build_score` turn the marks into a level.

| # | Rule (plain words) | Result | Where |
|---|---|---|---|
| 1 | A word written 3+ times in a row (fa fa fa) | repeat, level 1 fast | `auto_decide`, `speed_level` |
| 2 | Small word (FUNC list) with no drag | level 1 fast, gate 0.75 | `build_score`, `speed_level` |
| 3 | The longest content word of the line, if 5+ letters | key word -> slow (level 3) | `auto_decide` |
| 4 | A word with 3+ syllables | long word -> slow (level 3) | `auto_decide` |
| 5 | Emotion word or sound word (lists in `lyrics_parser`) | drag x1 | `auto_decide` |
| 6 | Last word of a line | drag x1 (open line), x2 (closed line), x4 (song end) | `auto_decide` |
| 7 | Written `~` after a word | drag x1 (or more for `~~`) | `lyrics_parser.parse_line` |
| 8 | Drag on the hold syllable | x1 -> level 3, x2 or more -> level 4 | `speed_level` |
| 9 | `[slow]` / `[fast]` at the line start | one level up / down | `speed_level` |
| 10 | Everything else | level 2 normal | `speed_level` |
| 11 | **Tamil:** a kuril that is not holdable | never above level 2 | `build_score` (`tamil.holdable`) |
| 12 | **Tamil:** the drag goes to a holdable syllable of the same word (nedil, or kuril + sonorant coda); none -> kept short | hold moves or is dropped | `tamil_prosody.hold_index` |

### 3.5 Worked example (real code, not typed by hand)

Run: `delivery.build_score` on `tests\data\ta_40.txt` and `tests\data\en_50.txt`, bpm 80, seed 1, auto rules on. "ms" = slot length; in brackets the sung part after the gate. Source: `worked_example.py` run 2026-12-11.

**Tamil line 1: காலை வெயில் மெல்ல வருது**

| syllable | word | length | rule that fired | level | beats | ms |
|---|---|---|---|---|---|---|
| கா | காலை | nedil | default -> normal | 2 normal | 0.50 | 375 |
| லை | காலை | nedil | default -> normal | 2 normal | 0.50 | 375 |
| வெ | வெயில் | kuril | key word -> slow; kuril not holdable -> capped | 2 normal | 0.50 | 375 |
| யில் | வெயில் | kuril | key word -> slow | 3 slow | 0.75 | 562 |
| மெல் | மெல்ல | kuril | default -> normal | 2 normal | 0.50 | 375 |
| ல | மெல்ல | kuril | default -> normal | 2 normal | 0.50 | 375 |
| வ | வருது | kuril | long word -> slow; kuril not holdable -> capped | 2 normal | 0.50 | 375 |
| ரு | வருது | kuril | long word -> slow; kuril not holdable -> capped | 2 normal | 0.50 | 375 |
| து | வருது | kuril | long word -> slow; kuril not holdable -> capped | 2 normal | 0.50 | 375 |

Delivery report: "வருது: end of line -> drag x1; Tamil: து is kuril, no holdable syllable -> kept short". The line-end drag was dropped.

**Tamil line 2: கடல் அலை கரையில் பாடுது~**

| syllable | word | length | rule that fired | level | beats | ms |
|---|---|---|---|---|---|---|
| க | கடல் | kuril | default -> normal | 2 normal | 0.50 | 375 |
| டல் | கடல் | kuril | default -> normal | 2 normal | 0.50 | 375 |
| அ | அலை | kuril | default -> normal | 2 normal | 0.50 | 375 |
| லை | அலை | nedil | default -> normal | 2 normal | 0.50 | 375 |
| க | கரையில் | kuril | key word -> slow; kuril not holdable -> capped | 2 normal | 0.50 | 375 |
| ரை | கரையில் | nedil | key word -> slow | 3 slow | 0.75 | 562 |
| யில் | கரையில் | kuril | key word -> slow | 3 slow | 0.75 | 562 |
| பா | பாடுது | nedil | written ~ drag x1 (moved to the nedil) | 3 slow | 0.75 | 562 |
| டு | பாடுது | kuril | default; kuril not holdable | 2 normal | 0.50 | 375 |
| து | பாடுது | kuril | default; kuril not holdable | 2 normal | 0.50 | 375 |

**English line 1: Morning light is climbing up the hill**

| syllable | word | rule that fired | level | beats | ms (sung) |
|---|---|---|---|---|---|
| mor | Morning | default -> normal | 2 normal | 0.50 | 375 |
| ning | Morning | default -> normal | 2 normal | 0.50 | 375 |
| light | light | emotion word: drag x1 | 3 slow | 0.75 | 562 |
| is | is | small word (FUNC) -> fast, gate 0.75 | 1 fast | 0.25 | 188 (141) |
| clim | climbing | key word -> slow | 3 slow | 0.75 | 562 |
| bing | climbing | key word -> slow | 3 slow | 0.75 | 562 |
| up | up | default -> normal | 2 normal | 0.50 | 375 |
| the | the | small word (FUNC) -> fast, gate 0.75 | 1 fast | 0.25 | 188 (141) |
| hill | hill | end of line: drag x1 | 3 slow | 0.75 | 562 |

**English line 2: Coffee steam is curling on the sill~**

| syllable | word | rule that fired | level | beats | ms (sung) |
|---|---|---|---|---|---|
| cof | Coffee | default -> normal | 2 normal | 0.50 | 375 |
| fee | Coffee | default -> normal | 2 normal | 0.50 | 375 |
| steam | steam | default -> normal | 2 normal | 0.50 | 375 |
| is | is | small word (FUNC) -> fast, gate 0.75 | 1 fast | 0.25 | 188 (141) |
| cur | curling | key word -> slow | 3 slow | 0.75 | 562 |
| ling | curling | key word -> slow | 3 slow | 0.75 | 562 |
| on | on | small word (FUNC) -> fast, gate 0.75 | 1 fast | 0.25 | 188 (141) |
| the | the | small word (FUNC) -> fast, gate 0.75 | 1 fast | 0.25 | 188 (141) |
| sill | sill | written ~ drag x1 | 3 slow | 0.75 | 562 |

### 3.6 Why Tamil sounds flat (measured)

| Lyrics file (bpm 80, rules) | Syllables | fast (0.25 beat) | normal (0.5 beat) | slow (0.75 beat) | hold (1.25 beat) |
|---|---|---|---|---|---|
| `ta_40.txt` (Tamil) | 91 | 0 (0 %) | 72 (79.1 %) | 19 (20.9 %) | 0 (0 %) |
| `en_50.txt` (English) | 63 | 13 (20.6 %) | 26 (41.3 %) | 24 (38.1 %) | 0 (0 %) |

- 67 of the 91 Tamil syllables are kuril; 59 of those 67 stay at level 2 or below (rule 11).
- Tamil small words are as long as normal words: small / normal median ratio **1.0** (no short-long contrast). English: 0.376.
- So 4 of every 5 Tamil syllables are exactly 375 ms. Real singing mixes short and long syllables.

Source: `worked_example.py` run 2026-12-11 (level counts); `out\diag\pattern_ta_40_rules.json` and `pattern_en_50_rules.json` (ratios, `tools\diag_pattern.py`).

### 3.7 Why English small words sound rushed (measured)

| English `en_50.txt`, 21 small words | Median sung ms | Under 180 ms | Small / normal ratio |
|---|---|---|---|
| rules (default) | 141 | 61.9 % | 0.376 |
| `--small-word-floor on` + `--min-word-ms auto` (B) | 375 | 0 % | 1.0 |

- 141 ms is too short to sing a vowel. The next word's consonant can take up to half of it (onset fix).
- The small-word floor raises a small word from level 1 to level 2 and removes the gate. It fixed the "too short" number. It also removed the contrast (ratio 1.0), so English can go flat too.
- By ear: **not rated** (the small-word pack `--pattern-set` was never built).

Source: `out\diag\pattern_en_50_rules.json`, `pattern_en_50_B.json` (`tools\diag_pattern.py`).

### 3.8 Pattern transfer

**What it is.** Instead of the rules, take the length of every syllable from a real sung line (a **pattern**) and sing NEW words with that timing. Built on 2026-12-11 (`lyricsmith/pattern_fit.py`).

**The pattern file** (`patterns\NAME.json`, schema `pattern/1`, `docs\pattern_schema.md`): a list of lines, each a list of slots. One slot = one sung syllable: ms, beats, level 1-4, hold, stress, loudness, pause after, Tamil vowel length, optional note.

**Three sources** (`tools\extract_pattern.py`):

| Source | Input | How exact | Status |
|---|---|---|---|
| C, hand | a text file you type | exact (what you type) | works, tested |
| A, karaoke | UltraStar `.txt`, `.kar`, `.mid` | exact timing from the file | works, tested on test files |
| B, audio | a recording + its known lyrics | guess from energy and pitch onsets, no aligner model | tested on synthetic tones only |

**Hand pattern syntax (source C).** One text line per sung line. Each syllable is `text:N`. N = level 1-4, or ms, or beats like `1.5b`. Marks after N: `^` stress, `!` hold, `@64` note. A leading `-` = same word as before. `|` short pause, `~` breath, `.` line end. Header: `#bpm`, `#lang`, `#gap_ms`.

```text
#bpm 84
#lang ta
na:1 naa:3! | na:1 -na:1 naa:2 -na:2 ~ naa:2^ -nam:4 .
```

**How new lyrics are fitted** (`pattern_fit.fit_line`):

- Same syllable count: one syllable per slot; long vowels swap onto holds.
- 1 or 2 syllables more or fewer: one slot is split or two are merged (never below 90 ms).
- More than 2 off: the line is refused and keeps the rule timing.
- Every word gets at least the word floor (ta 160 ms, en 130 ms). The line keeps the pattern's total length.

| Flag | Default | What it does |
|---|---|---|
| `--pattern FILE` | none | use the pattern's timing |
| `--pattern-pitch on` | off | also sing the pattern's notes (test only, never publish) |
| `--pattern-loose` | off | stretch a line that is more than 2 syllables off, instead of refusing it |

### 3.9 Honest result of pattern transfer

**By the owner's ear (11 Dec 2026): Tamil A/B/C "still same, no improvement".** The blind ratings in `out\ab\pattern_xfer\ab.csv`: **ratings pending** (0 of 24 rows filled).

What the pack measured (hidden metrics, `out\ab\pattern_xfer\key.json` + `out\diag\phase0_numbers.json`):

| Column | What | Syllable length spread (std ms) | Small words under 180 ms | Fit score | Voice match |
|---|---|---|---|---|---|
| A | Tamil, rules | 146 | - (0 small words) | - | 0.67 |
| B | Tamil, demo pattern | 221 | - | 88 / 100 | 0.70 |
| C | B + pattern notes | 221 | - | 88 / 100 | 0.68 |
| D | English, rules | 181 | 77.8 % | - | 0.65 |
| E | English, demo pattern | 203 | 100 % | 96 / 100 | 0.69 |
| F | E + pattern notes | 203 | 100 % | 96 / 100 | 0.67 |

- The pattern did change the timing: Tamil spread 146 -> 221 ms. The columns differ as audio (`pack_columns.csv`).
- The English demo pattern made small words SHORTER (77.8 % -> 100 % under 180 ms). So the demo pattern is not a good English example.
- English columns D-F sing the right notes: pitch error {{p0.pattern_xfer.D.f0err}} / {{p0.pattern_xfer.E.f0err}} / {{p0.pattern_xfer.F.f0err}} semitones. An earlier version of this page said about 12. That was a bug in the diagnosis tool: it compared the English columns with the notes of the Tamil song.

This does **not** prove pattern transfer is useless. The demo pattern is synthetic (hand-made, not from a real song). Possible reasons, each **not proven**:

1. The synthetic pattern is too close to the old grid (its slots are mostly levels 1-4, the same four lengths).
2. Seed-VC blurs the words, so a timing change is hidden behind the bigger clarity problem.
3. The melody still comes from the rules, so the line still has the same tune shape.
4. Only 4 lines per language: too little to hear a difference.

## 4. The voice chain, explained

> In one line: a speaking voice is bent into notes (WORLD), then re-coloured into a singer (Seed-VC), then checked and cleaned.

### 4.1 TTS: the speaking voice

- **TTS** (text-to-speech) = a computer voice that reads text. We use **edge-tts** (free, needs the internet once per line; clips are cached in `cache\`).
- One voice for the whole song. Each line is spoken once, whole, so the words connect naturally. Word start and end times come with the audio.
- Tamil voice: `ta-IN-PallaviNeural` (female) is picked when the voice cannot read Tamil script. English default: `en-US-GuyNeural`.
- If edge-tts fails 3 times, Windows SAPI is used (another voice; a loud warning; listed in `render.json`).

### 4.2 WORLD: pitch and time

- A **vocoder** splits a voice into parts (pitch, voice colour, breath noise) and builds it again. **WORLD** is the vocoder we use.
- It CHANGES: the pitch (onto the notes) and the timing (vowels stretched; with `--onset-fix on` the consonant is copied 1:1 before the beat).
- It DAMAGES: word shape. Speech stretched 2-3x and moved to new notes loses some of its consonants and vowel colour. It also keeps the TTS voice colour, which sounds robotic.

Stage diagnosis: each word compared with the plain TTS word (lower word DTW = closer; 31 words, pack `final_ta`):

| Stage | What was added | Word DTW | Bursts kept |
|---|---|---|---|
| S0w | WORLD vocoder only (no changes) | 2.728 | 100 % |
| S1 | + stretch + new pitch | 4.176 | 20 % |
| S2 | + expression | 4.174 | 40 % |
| S3 | + Seed-VC | 5.468 | 60 % |
| S4 | + onset blend + clarity mix | 5.451 | 60 % |

- The WORLD steps (S0w + S1) add the most distance (0 -> 4.18). Seed-VC adds about 1.3 more.
- Only 5 of the 31 words have a clear burst in the TTS, so the burst column is weak evidence.

Source: `guide_numbers.json` `diag.final_ta.*` (from `out\diag\final_ta\stage_means.json`, `tools\diag_stages.py`).

### 4.3 Seed-VC: the singer's voice

- **SVC** (singing voice conversion) keeps WHAT is sung (words, notes) and changes WHO sings it. **Seed-VC** is the open model we use, given a 10-30 s sample of the target voice (`voices\NAME_ref.wav`).
- Why more natural: it rebuilds the voice colour like a real singer's (English voice match 0.402 -> 0.736; the real singer against themself scores 0.939).
- Why less clear for Tamil: it first turns the audio into "content" with a speech encoder that learned mostly other languages. Tamil sounds come back blurred (whisper-medium letter error {{cmp.tamilC_medium.err_a}} before, {{cmp.tamilC_medium.err_b}} after Seed-VC, same 8 lines).
- How it runs: torch lives only in `.venv_svs`. The main program writes `out\svc_work\<tag>\job.json` + `dry_world.wav`; `workers\svc_worker.py` converts and writes `result.json`. A server can keep the models loaded (`--svc-server start`).
- Precision: **fp32** is the default for fast / balanced (8 Tamil lines: fp32 115.5 s vs fp16 379.4 s, same quality). Peak **VRAM** 2251 MB of the GTX 1650's 4096 MB.

Source: `guide_numbers.json` `en.*`, `cmp.tamilC_medium.*`, `run.fp16_off.*`, `run.fp16_on.*`.

### 4.4 Voice gate: one voice per song

- The **"girl voice" bug** (2026-12-10): some songs had two voices. A clarity blend mixed in the TTS vocal that was one octave higher, and the raw-source column forgot the pitch shift.
- Fix: every blend and fallback uses the WORLD vocal moved by the same pitch shift (`lyricsmith/voice_gate.py`). It never falls back to the raw TTS.
- The worker checks every chunk: voice match (CAMPPlus), pitch vs the plan, pitch vs the singer. A bad chunk is redone (new seed, fewer steps, other precision, smaller pieces); if all fail, the shifted WORLD vocal fills it.
- Result: 0 suspect rows in 72 voice rows of the final Tamil pack (`out\diag\voice_consistency.csv`, re-run 2026-12-11).

### 4.5 Focus clarity

- `lyricsmith/importance.py` gives every word a score 0-1: content word, line end, line start, chorus, rhyme, heavy syllable, held note.
- **key** = top 30 % of the content words: a crisp consonant start is copied from the WORLD vocal.
- **normal**: a mild blend. **soft** (filler words): pure Seed-VC.
- Tamil preset: focus on, strength 0.7. Print the map with `--dump-importance`. By ear: not proven (ratings pending).

### 4.6 Level match and master

- **Level match** (`--svc-level-match on`): Seed-VC sets each chunk's loudness on its own; each chunk is put back to the same level relative to its WORLD source (at most 6 dB).
- **Master** (`audio_mixer.master`): loudness **-14 LUFS** (a common streaming level), then a true-peak limiter at **-1 dBTP** so no sample clips after conversion to mp3.

## 5. How quality is checked

> In one line: computer metrics show WHERE something changed; only the owner's ear decides if it is better.

### 5.1 Metrics in plain words

| Metric | What it measures | Good = | Tool |
|---|---|---|---|
| Word DTW | how far a sung word's sound shape is from the spoken TTS word (MFCC + DTW) | lower | `lyricsmith/word_metrics.py`, `tools\diag_stages.py` |
| Bursts kept | share of words whose consonant "pop" (p, t, k) survives | higher | same |
| Speaker similarity | voice fingerprint (CAMPPlus) vs the singer's sample, 1.0 = same voice | higher | `tools\diag_voice.py --spk`, `tools\eval_svc.py` |
| f0 error | how far the sung pitch is from the planned note, in semitones | lower | `tools\diag_voice.py` |
| Level jump | loudness step at a chunk join, in dB | lower | `tools\diag_voice.py` |
| WER / CER | word / letter error of a speech recogniser (whisper); one line counts at most 1.0 | lower | `tools\eval_svc.py` |

Why the ear is the final judge: whisper reads plain Tamil speech with letter error {{cmp.tts_vs_worldB_medium.err_a}} but the clear WORLD Tamil song with {{cmp.tts_vs_worldB_medium.err_b}} (whisper-medium). It cannot judge Tamil singing. Word DTW measures "close to speech", which is not the same as "good singing". Source: `guide_numbers.json` `cmp.tts_vs_worldB_medium.*`.

### 5.2 A/B packs: how to use them

1. Open the pack: `start out\ab\<pack>\index.html` (PowerShell).
2. Each line has 2-7 columns (v1, v2, ...). The order is hidden and different per line (blind test).
3. Play each column, then fill the boxes. Press **Save ratings**: the browser downloads `ab.csv` to Downloads (a second save is named `ab (1).csv`).
4. Copy it into the pack: `Copy-Item "$HOME\Downloads\ab (1).csv" out\ab\<pack>\ab.csv`. Only a file in the pack folder is counted.

| Box | Meaning |
|---|---|
| natural (1-5) | sounds like a person singing |
| clear / clear_all (1-5) | you hear every word |
| clear_important (1-5) | you hear the key words |
| rhythm_ok (1-5) | timing feels sung: not a flat grid, not rushed |
| robotic (1-5) | how robotic (5 = very robotic) |
| voice_ok (yes / no) | one natural voice, the right singer |
| notes | free text |

How results are read: `docs\build_guide.py` uses `out\ab\<pack>\key.json` to map v1/v2/... back to the column names, then averages each box per column.

### 5.3 Every pack built so far

| Pack | What it compared | Status | Main result |
|---|---|---|---|
| `ab_ta`, `ab_en` | first listening packs: TTS / WORLD / SVC raw / SVC final | ab_ta: {{ratings.ab_ta.status}}; ab_en: {{ratings.ab_en.status}} | - |
| `abl_ta` | Tamil ablation: 7 named stages A-G | {{ratings.abl_ta.status}} | SVC most natural, TTS clearest (6.1) |
| `abl_en` | English ablation | {{ratings.abl_en.status}} | - |
| `focus_ta`, `focus_en` | focus clarity variants (before the one-voice fix) | focus_ta: {{ratings.focus_ta.status}}; focus_en: {{ratings.focus_en.status}} | found the "girl voice" bug |
| `focus_ta2`, `focus_en2` | the same after the one-voice fix | focus_ta2: {{ratings.focus_ta2.status}}; focus_en2: {{ratings.focus_en2.status}} | columns nearly the same audio |
| `final_ta` | final flows A-G, Tamil | {{ratings.final_ta.status}} | every column below 2.3 / 5 (6.2) |
| `final_en` | final flows, English | {{ratings.final_en.status}} | the build stopped: low memory |
| `pattern_xfer` | rules vs demo pattern (ta A-C, en D-F) | {{ratings.pattern_xfer.status}} | owner's ear: no audible gain (3.9) |

Source: the status column is counted from each `out\ab\<pack>\ab.csv` when the PDF is built (`docs/guide_gen.py`, `ratings`).

## 6. All results so far (honest)

> In one line: one rated pack, one partial rating, one "no improvement" by ear; the rest is metrics only.

### 6.1 Tamil ablation ratings (the only full rating file)

| Stage | natural (1-5) | clear (1-5) |
|---|---|---|
| A plain TTS speech | 1.29 | 4.67 |
| B WORLD | 1.88 | 3.40 |
| C WORLD + notes | 1.33 | 3.43 |
| D speech pitch, stretched | 1.50 | 2.57 |
| E WORLD re-synthesis | 1.25 | 3.88 |
| F WORLD + light expression | 1.75 | 3.75 |
| G Seed-VC | 2.86 | 3.75 |

One listener, 5-8 ratings per cell: a direction, not proof. Source: `guide_numbers.json` `ratings.abl_ta.*` (`out\ab\abl_ta\ab.csv`).

### 6.2 Final Tamil pack (partial ratings)

The owner rated 32 of 56 rows (saved 11 Dec 09:24 as `Downloads\ab (1).csv`, copied into `out\ab\final_ta\ab.csv` on 11 Dec). Mean per column, scale 1-5 (robotic: 1 = not robotic, 5 = very robotic):

| Column | What | natural | clear_all | robotic | voice_ok yes | ratings |
|---|---|---|---|---|---|---|
| A | raw TTS speech | 1.00 | 1.50 | 1.50 | 0 % | 2 |
| B | WORLD -> Seed-VC, onset blend + clarity mix | 1.67 | 1.75 | 1.60 | 40 % | 4-6 |
| C | B with raw source | 1.40 | 1.75 | 2.40 | 20 % | 4-5 |
| D | C + focus 0.7 | 1.40 | 1.60 | 2.00 | 0 % | 4-5 |
| E | B + focus 0.7 | 1.40 | 1.75 | 1.60 | 20 % | 4-5 |
| F | D + light expression | 1.60 | 2.20 | 2.40 | 40 % | 5 |
| G | Seed-VC only, no clarity | 1.25 | 1.33 | 2.25 | 25 % | 3-4 |

- Every column is below 2.3 out of 5. No column is clearly better: the differences are smaller than one rating step, with 2-6 ratings each.
- Line 1 got 3-4 in the rated columns. Lines 3, 6 and 7 got 1-2 almost everywhere, mostly voice_ok = no. Line 5 is not rated. Line 8 has one rating and the note "completely bad, can't understand".
- Metrics (all columns very close): word DTW 5.44-5.46, voice match 0.60-0.68.

Source: `guide_numbers.json` `ratings.final_ta.*` (from `out\ab\final_ta\ab.csv` + `key.json`); metrics `final.final_ta.*`.

### 6.3 Pattern transfer

Owner's ear: no improvement (Tamil A/B/C). Blind ratings: **ratings pending**. Details: 3.9.

### 6.4 Proven vs guess

| Proven (measured or rated) | Only a guess (not proven) |
|---|---|
| Tamil rules give 79 % of syllables the same 0.5 beat | that human timing alone would make Tamil sound sung |
| English small words: median 141 ms, 61.9 % under 180 ms (rules) | that the small-word floor sounds better (not rated) |
| WORLD steps lose the most word shape (DTW 0 -> 4.18) | which final flow B-G is best |
| Seed-VC is the most natural stage (ablation, one listener) | that focus clarity / geminate fix help by ear |
| One voice per song (0 suspect rows) | why the demo pattern gave no gain |
| Final Tamil flows: every column below 2.3 / 5 (32 of 56 rows rated) | that a better reference voice fixes Tamil |

## 7. Why it still sounds bad: ranked causes

> In one line: weak word shape and flat timing come first; the speaking base voice and the noisy reference make both worse.

| Rank | Cause | Evidence | Confidence | What would fix it |
|---|---|---|---|---|
| 1 | Tamil flat timing | 79.1 % of Tamil syllables at 0.5 beat; small / normal ratio 1.0 (3.6) | high (measured) | real human timing: a pattern from a real song section |
| 2 | WORLD loses word shape | word DTW 0 -> 4.18 over the WORLD steps; bursts kept 20 % at S1 (4.2) | high (measured) | less stretch, a real singing base, or a singing model |
| 3 | Seed-VC weak on Tamil | letter error {{cmp.tamilC_medium.err_a}} -> {{cmp.tamilC_medium.err_b}} after Seed-VC; every final-pack column below 2.3 / 5 | medium (whisper is weak on Tamil) | fine-tune on a Tamil voice; a model trained with Tamil |
| 4 | Speaking TTS voice as the base | every chain starts from speech, stretched 2-3x; TTS rated least natural (1.29) | medium | a sung base: own recording, or a singing synthesis model |
| 5 | Rule melody | notes come from a simple arch rule + random wiggle (`build_score`) | low (not measured) | melody from a template or pattern, then judged by ear |
| 6 | Noisy test reference voice `test2` | `check_recording.py`: FAIL, SNR 19.5 dB (needs 25), 24.4 s, source 1.79 % clipped | medium | own clean recording that passes the check |

Source: sections 3.6, 4.2, 4.3, 6.1; `guide_numbers.json` `rec.test2.*`.

## 8. What to do next (ranked, with cost)

> In one line: first test real human timing and a clean own voice; only then spend on training, new models or big downloads.

| # | Step | Needs | Time | Risk | How we know it worked |
|---|---|---|---|---|---|
| 1 | Hand pattern from a real song section you own (4 lines) | you type `text:N` lines while listening; `extract_pattern.py --hand` | 1-2 h | low | blind pack vs rules: rhythm_ok and natural higher by ear |
| 2 | Own voice: 3 takes + `check_recording.py` -> reference | quiet room, phone or mic, 30-60 s each | 1 h | low | check PASS; voice match and natural up in a pack |
| 3 | Seed-VC fine-tune on your own voice | step 2 done + **your approval** | half a day | medium (GPU 4 GB, untested here) | Tamil clear_all higher than zero-shot in a blind pack |
| 4 | Real singing model (DiffSinger / SoulX-Singer) | research only first: licences, Tamil support, VRAM | 1 day research | high (new setup) | a written research note; nothing installed |
| 5 | MMS_FA aligner (about 1.2 GB download) | **your OK**; only if step 1 shows patterns help | 1 h | low | audio patterns line up with the hand pattern |

## 9. How to run everything (cheat sheet)

> In one line: run every command from the project folder in PowerShell, with the right Python setup.

### 9.1 Which venv when

A **venv** is a separate Python folder with its own packages.

| Venv | Use it for |
|---|---|
| `.venv311` | everything you type: songs, packs, tools, tests, docs |
| `.venv_svs` | only the Seed-VC worker and eval tools (started for you by `--renderer svc`) |
| `.venv` | old light scripts and the tests on Python 3.14 |

### 9.2 Commands (each checked with `--help` on 2026-12-11)

```
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\ta_40.txt --voice ta-IN-PallaviNeural --renderer svc --voice-name test2 --tag _ta1
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\en_50.txt --renderer svc --voice-name test2 --tag _en1
.venv311\Scripts\python.exe sing_world.py --lyrics tests\data\test_ta8.txt --pattern patterns\demo_ta.json --tag _px2
.venv311\Scripts\python.exe tools\ab_pack.py --transfer-set --force-fresh --strict-dups --voice-name test2 --tag pattern_xfer2
start out\ab\pattern_xfer\index.html
.venv311\Scripts\python.exe tools\diag_voice.py --packs focus_ta focus_en focus_ta2 final_ta pattern_xfer --spk
.venv311\Scripts\python.exe tools\check_recording.py voices\test2_ref.wav
.venv311\Scripts\python.exe tools\lyric_shape.py patterns\demo_ta.json --check tests\data\test_ta8.txt
.venv311\Scripts\python.exe tools\show_pattern.py patterns\demo_ta.json
.venv311\Scripts\python.exe docs\check_guide.py --tests
```

`diag_voice.py` rewrites its result files with ONLY the packs you name: always list every pack, as above.

### 9.3 Where the output goes

| Path | What it is |
|---|---|
| `out\<tag>\sing_world<tag>.wav` | the finished song (also `.mp3`, `.mid`, `.lrc`) |
| `out\<tag>\score<tag>.json` | every syllable: text, note, start, length, level |
| `out\<tag>\delivery<tag>.txt` | why each word got its length (the rules that fired) |
| `out\svc_work\<tag>\` | Seed-VC job: `job.json`, `result.json`, `render.json`, `dry_world.wav`, `svc_final.wav` |
| `out\ab\<pack>\` | listening pack: `index.html`, wav per line, `ab.csv`, hidden `key.json` |
| `out\diag\` | diagnosis reports (voice, stages, timing patterns) |

### 9.4 Common errors and fixes

| Problem | Fix |
|---|---|
| A long render stops by itself | low RAM: close Brave, Discord and games; run one heavy job at a time |
| `start "" file` fails in PowerShell | use `start out\ab\<pack>\index.html` (no `""`) |
| Tamil text comes out as `????` | save the lyrics file as UTF-8 in PyCharm; do not paste Tamil into PowerShell |
| Old files overwritten | use a new `--tag` every run |
| English voice + Tamil text crashes | pass `--voice ta-IN-PallaviNeural` for Tamil |
| Seed-VC result looks old after a code change | `--no-cache`, or `ab_pack.py --force-fresh`; stop the server when done |

## 10. Glossary

> In one line: every technical word in this document, one line each.

| Word | Meaning |
|---|---|
| A/B pack | a set of the same lines in different versions, for listening side by side |
| akshara | one Tamil syllable unit: a vowel with its consonants |
| aligner | a model that finds where each word or sound starts in a recording |
| beat | one tick of the tempo |
| blind test | the listener does not know which version is which |
| bpm | beats per minute (80 = one beat every 0.75 s) |
| burst | the short "pop" of p, t, k when the mouth opens |
| CAMPPlus | a model that makes a voice fingerprint, used for speaker similarity |
| coda | the consonant(s) at the end of a syllable |
| CER / WER | letter / word error rate of a speech recogniser; 0 = perfect |
| dBTP | decibels true peak: the loudest point between samples |
| DTW | dynamic time warping: compares two sounds that have different speed |
| f0 | the basic pitch of a voice (fundamental frequency) |
| FUNC word | small word on a fixed list (a, the, is, on ...) |
| forced alignment | aligning KNOWN lyrics to a recording, word by word |
| fp32 / fp16 | full / half precision numbers on the graphics card |
| gate | the share of a note that is sung (0.75 = last quarter silent) |
| golden test | renders one fixed song and checks the output is byte-identical (SAME) |
| key / normal / soft word | importance classes used by focus clarity |
| kuril / nedil | short / long Tamil vowel |
| level | one of 4 syllable lengths: fast, normal, slow, hold |
| LUFS | a loudness unit that matches how loud people hear it |
| MFCC | numbers that describe the colour of a short piece of sound |
| onset | the start of a sound, for example the consonant before the vowel |
| pattern | per-syllable timing (and optional notes) taken from a sung line |
| reference voice | 10-30 s of the target singer, given to Seed-VC |
| Seed-VC | the open singing voice conversion model we use |
| semitone (st) | the smallest step between notes on a piano |
| slot | one place for one sung syllable in a template or pattern |
| SVC | singing voice conversion: same song, another voice |
| template | a song skeleton: tempo, sections, slots; no notes, no lyrics |
| TTS | text-to-speech: a computer voice that reads text |
| venv | a separate Python folder with its own packages |
| vocoder | a tool that splits a voice into parts and builds it again |
| voice gate | the per-chunk check that keeps one voice in a song |
| VRAM | memory on the graphics card (4 GB on the GTX 1650) |
| WORLD | the vocoder we use to change pitch and timing |
| whisper | a speech recogniser used to estimate word clarity |

## 11. File map

> In one line: where each part lives, and which section of this document explains it.

| File / folder | What it does | Section |
|---|---|---|
| `sing_world.py`, `lyricsmith/main.py` | the main command: lyrics -> song | 2, 9 |
| `lyricsmith/lyrics_parser.py` | read lyrics, markup, syllables, FUNC list | 3.1 |
| `lyricsmith/tamil_prosody.py` | Tamil aksharas, kuril/nedil, holds | 3.1, 3.4 |
| `delivery.py` | auto rules + `build_score` (levels, notes) | 3.4 |
| `lyricsmith/melody_generator.py` | levels, `speed_level`, note squeeze | 3.3 |
| `lyricsmith/word_pattern.py` | small-word floor, word floor, group small | 3.7 |
| `lyricsmith/pattern_fit.py`, `pattern_schema.py`, `pattern_sources.py`, `pattern_audio.py` | pattern transfer | 3.8 |
| `fit_template.py`, `lyricsmith/template_engine/` | templates and slots | 3.2 |
| `lyricsmith/vocal_renderer.py` | TTS + WORLD | 4.1, 4.2 |
| `lyricsmith/renderers/svc.py`, `workers/svc_worker.py` | Seed-VC client and worker | 4.3 |
| `lyricsmith/voice_gate.py` | one voice per song | 4.4 |
| `lyricsmith/importance.py`, `lyricsmith/clarity.py` | focus clarity | 4.5 |
| `lyricsmith/audio_mixer.py` | vocal chain and master | 4.6 |
| `lyricsmith/word_metrics.py`, `tools/diag_stages.py`, `tools/diag_voice.py`, `tools/diag_pattern.py` | metrics and diagnosis | 5.1 |
| `tools/ab_pack.py` (+ `ab_final.py`, `ab_transfer.py`) | listening packs | 5.2 |
| `tools/extract_pattern.py`, `show_pattern.py`, `lyric_shape.py` | make and check patterns | 3.8 |
| `tools/check_recording.py`, `tools/prepare_voice.py` | own voice check and preparation | 8 |
| `tests/`, `tools/check_golden.py` | tests and the golden check | 9 |
| `docs/` | this document, the guide, decisions, changelog, PDF builders | - |
| `out/` (private, not in git) | every render, pack and report | 9.3 |
