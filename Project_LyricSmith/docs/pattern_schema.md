# Pattern schema (`pattern/1`, 2026-12-11)

A **pattern** is the singing TIMING of a reference, syllable by syllable: a slot map. LyricSmith fits NEW
lyrics onto it (`--pattern`) instead of guessing durations with rules. Code: `lyricsmith/pattern_schema.py`
(validate, load, save), `lyricsmith/pattern_sources.py` (hand file, UltraStar, KAR), `lyricsmith/pattern_audio.py`
(audio + known lyrics), `lyricsmith/pattern_fit.py` (fit).

**Copyright rule.** A pattern keeps timing and shape. `text_ref` (the reference syllables) and `note_midi` (the
reference notes) are PRIVATE. Patterns from real songs stay in `patterns/` and reference audio stays in
`reference_song/`; both folders are git-ignored (only the synthetic `patterns/demo*` files are tracked).
`--pattern-pitch` is `off` by default, so the song keeps its own melody. Any output made from a real song's
pattern is for testing only. New lyrics must use different words and a different meaning.

## Song

| key | type | meaning |
|---|---|---|
| `schema` | string | always `pattern/1` |
| `name` | string | pattern name (the file name by default) |
| `bpm` | number | tempo 20-400. UltraStar / KAR file tempos are moved into 60-180 (x2 or /2) |
| `key` | string or null | optional musical key |
| `lang` | `ta` / `en` | language of the reference |
| `source` | `hand` / `ultrastar` / `kar` / `audio` | where the timing came from |
| `confidence` | 0..1 | lowest line confidence |
| `private` | true | reminder: never publish |
| `lines` | list | the lines (below) |
| `notes` | list (optional) | source B messages (bpm estimate, Demucs) |

## Line

| key | type | meaning |
|---|---|---|
| `id` | int | 0-based line number |
| `phrase_id` | int | phrase of the first slot |
| `start_ms` | int | start in the reference |
| `dur_ms` | int | sum of the slot `dur_ms` + `pause_after_ms` of every slot except the last (checked) |
| `gap_after_ms` | int | silence until the next line starts |
| `confidence` | 0..1 | 1 for hand / UltraStar / KAR; source B: line-break clarity x onset margin x real-onset share |
| `flags` | list | `low_confidence` (< 0.5), `filled_onsets`, `weak_line_break`, `tempo_change_ignored` |
| `slots` | list | one slot per sung syllable |

## Slot

| key | type | meaning |
|---|---|---|
| `index` | int | 0-based in the line |
| `text_ref` | string | reference syllable (PRIVATE) |
| `word_start` | bool | the syllable starts a word |
| `dur_ms` | int > 0 | sung length |
| `dur_beats` | number | `dur_ms` / (60000 / bpm) |
| `level` | 1-4 | from beats: <= 0.375 -> 1, <= 0.625 -> 2, < 1.0 -> 3, else 4 (hand files: the level typed) |
| `is_hold` | bool | >= 1 beat, `!` in a hand file, or (audio) a voiced stretch > 1.5 x the median syllable |
| `vowel_type` | `kuril` / `nedil` / `open` / `closed` | Tamil vowel length, or for English whether the syllable ends on a vowel |
| `stress` | 0 / 1 | `^` in a hand file; audio: > +3 dB over the line median |
| `loud_db` | number | loudness compared with the line (hand: +3 for `^`) |
| `pause_after_ms` | int | silence after this syllable inside the line (last slot: 0) |
| `breath` | bool | the pause is a breath (`~`) |
| `note_midi` | int or null | reference note, used only with `--pattern-pitch on` (PRIVATE) |
| `phrase_id` | int | phrase number (a breath starts a new phrase) |
| `confidence` | 0..1 | per slot (source B) |

## Hand pattern text (source C)

```text
#name demo_ta
#bpm 84
#lang ta
#gap_ms 700
na:1 naa:3! | na:1 -na:1 naa:2 -na:2 ~ naa:2^ -nam:4 .
```

- One lyric line per text line. A `#` line is a header (`name bpm lang gap_ms key`) or a comment.
- A syllable token is `TEXT:N`, optionally followed by `^` (stress), `!` (hold) and `@MIDI` (a note), in that order.
- `N` from 1 to 4 is a level (0.25, 0.5, 0.75 or 1.25 beats). `N` of 20 or more is milliseconds. `1.5b` is a number of beats.
- A leading `-` keeps the syllable in the same word as the one before it.
- `|` is a 150 ms pause and `|N` a pause of N ms. `~` is a 300 ms breath and `~N` a breath of N ms.
- `gap:N` sets this line's gap to the next line. `.` ends the line.
- The format round-trips exactly: `parse_hand(to_hand(p)) == p`.

## Checks

- `validate()` checks every key, its type and range, and that each line's `dur_ms` adds up. `save()` refuses an invalid pattern.
- Tests: `tests\test_pattern_transfer.py`.
  - Exact round trips: hand file, json, UltraStar.
  - KAR timing checked to the exact millisecond.
  - Source B on synthetic tones.
