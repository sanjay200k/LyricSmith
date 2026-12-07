# Template schema v1 (`*.template.json`)

A template is the **abstract skeleton** of a reference song. It has tempo, meter, bar grid,
sections, syllable rhythm, stress, energy and the *shape* of the pitch contour.
It never holds note values, absolute pitch, lyrics or audio. `schema.validate()` rejects any
key named `note notes midi pitch_hz f0 lyrics text words audio`, anywhere in the file.

Made by `python -m lyricsmith.template_engine.analyze`, read by `...template_engine.fit`.
Validator: `lyricsmith/template_engine/schema.py` (plain Python, no extra library).

## Units
- **bar**: index of a bar. Inside a section, bars count from 0 at the section start.
- **cell**: one grid step. `grid.subdiv` cells per beat (2 = 8th notes, 3 = triplets / 6/8
  feel, 4 = 16ths). `grid.cells_per_bar = beats_per_bar * subdiv`.
- **pos**: cell index inside a bar (0 .. cells_per_bar-1). **len**: length in cells.

## Top level
| key | type | meaning |
|---|---|---|
| `schema` | str | always `"lyricsmith.template"` |
| `version` | int | `1` |
| `source` | obj | `name` (file stem), `sha1_16` (hash of the WAV, to tell files apart), `duration_s`, `comment` |
| `tempo_bpm` | number | median beat spacing -> bpm (30..300) |
| `beats_per_bar` | int | 4 or 3 (from accent pattern) |
| `time_signature` | str | guess: `"4/4"` or `"6/8"` (6/8 = 3 beats per bar, or a triplet grid) |
| `grid` | obj | `subdiv`, `cells_per_bar` |
| `bars_total` | int | bars in the song |
| `sections` | list | see below, in time order |
| `analysis` | obj | tools used, `downbeat_phase`, `meter_scores`, `subdiv_error`, `repeat_threshold`, `warnings` |

## Section
| key | type | meaning |
|---|---|---|
| `id` | int | 0.. in time order |
| `label` | str | `intro pallavi charanam bridge interlude outro` |
| `group` | int | repeat group: sections with the same group sound alike (same music) |
| `start_bar`, `bars` | int | position + length in bars |
| `start_s`, `dur_s` | number | same in seconds (for the report; fit uses bars) |
| `energy` | 0..1 | mean loudness of the mix, scaled between the quietest (0) and loudest (1) section |
| `vocal` | bool | sung section (instrumental ones are `intro / interlude / outro`) |
| `vocal_frac` | 0..1 | share of bars with voice |
| `syl_per_bar`, `density` | number | syllable onsets per bar / per second |
| `rhythm` | list | per bar: `{bar, slots: [{pos, len, type: short/long/rest, stress}]}` |
| `lines` | list | sung phrases, see below |
| `rhyme_slots` | list | `{bar, pos}` where a line ends before a rest (rhyme position) |

## Line (one sung phrase)
| key | type | meaning |
|---|---|---|
| `start`, `end` | `{bar, pos}` | where the phrase starts / ends (end = cell after the last slot) |
| `slots` | list | one per syllable onset: `{bar, pos, len, type: short/long, stress}` |
| `contour` | str | pitch SHAPE: `up down flat hold arch dip` |
| `range_st` | 0..12 | pitch range of the phrase in semitones (p90 - p10), 0.5 steps |
| `rhyme` | bool | phrase is followed by a rest of >= 1 beat (line end) |

`type`: `long` = the note lasts >= 1 beat, `short` = less. `rest` (only in `rhythm`) = >= 1 beat
of silence inside a sung bar. `stress` = strong onset (top 35 % in the section, or a fairly
strong onset on beat 1).

## How fit uses it
- tempo = `round(tempo_bpm)` (or `--bpm`); bars of `beats_per_bar` beats; cells as above.
- lyric blocks `[pallavi] [charanam] [hook] [bridge]` map to sections by label; repeat groups
  reuse the block; lyric line k -> template line k (looped when there are more lyric lines).
- syllables -> slots by a small DP (long syllables like nedil on long slots); +-20 % allowed,
  else a warning per line.
- melody: new, from `contour` + `range_st` + scale + seed. There are no notes to copy.

## Version rules
Adding an optional key = still v1. Renaming / removing a key or changing a meaning = v2.
