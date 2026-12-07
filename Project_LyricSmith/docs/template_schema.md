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
| `time_signature` | str | guess: `"4/4"`, `"12/8"` (4 beats per bar on a triplet grid, subdiv 3) or `"6/8"` (3 beats per bar). `"3/4"` also accepted. 12/8 must have beats_per_bar 4 + subdiv 3 |
| `grid` | obj | `subdiv`, `cells_per_bar` |
| `bars_total` | int | bars in the song |
| `sections` | list | see below, in time order |
| `groups` | list | optional: ONE canonical slot pattern per repeat group (see below). fit uses it for every section with `uses_group` |
| `analysis` | obj | tools used, `downbeat_phase`, `meter_scores`, `subdiv_error`, `repeat_threshold`, `voiced_bars` (one char per bar: `v` voice, `.` rest), `sections_from` (`auto` or `override: FILE`), `similarity` (n x n section similarity 0..1, symmetric), `similarity_len_ok` (n x n: lengths close enough to group), `energy_scale_db` ([5th, 95th] pct of voiced-bar mix dB), `warnings` |

## Section
| key | type | meaning |
|---|---|---|
| `id` | int | 0.. in time order |
| `label` | str | `intro pallavi charanam bridge interlude outro` |
| `group` | int | repeat group: sections with the same group sound alike (same music) |
| `start_bar`, `bars` | int | position + length in bars |
| `start_s`, `dur_s` | number | same in seconds (for the report; fit uses bars) |
| `energy` | 0..1 | mean mix dB over the section's VOICED bars, scaled 5th pct (0) .. 95th pct (1) of all voiced bars; sung sections are at least 0.1 |
| `rms_db` | number | that raw mean mix level in dB (report column "rms dB") |
| `uses_group` | int | sung sections: the `groups[].group` whose canonical pattern fit sings |
| `vocal` | bool | sung section (instrumental ones are `intro / interlude / outro`) |
| `vocal_frac` | 0..1 | share of bars with voice |
| `syl_per_bar`, `density` | number | syllable onsets per bar / per second |
| `rhythm` | list | per bar: `{bar, voiced, slots: [{pos, len, type: short/long/rest, stress}]}`. A bar with no voice (`voiced` false) in a sung section is one full-bar rest |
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

## Group (canonical pattern, `groups[]`)
| key | type | meaning |
|---|---|---|
| `group` | int | the repeat group id (same as `sections[].group`) |
| `sections` | list | section ids that are repeats of this group |
| `bars` | int | length = the shortest repeat |
| `rhythm` | list | per bar `{bar, slots}` like a section's rhythm |
| `lines` | list | canonical lines (same format as section lines) |

Built by `analyze.canonical_pattern()`: repeats aligned by bar (bar k of every repeat). Per bar:
slot count = median count of the repeats; positions = the most voted cells (votes on the
neighbour cells only break ties, then the earlier cell); len = median, cut at the next slot;
stress = majority. Line breaks = strict majority of the repeats (one repeat: its own breaks);
lines > 16 slots are cut at their best-voted break, lines < 3 slots join the line before.
Contour = most common shape of that line over the repeats, range = median. A group with one
section is that section's own pattern. Sections keep their measured `lines` for information.

## Repeat groups
Sections are compared bar by bar (chroma + MFCC). Pair score = mean bar similarity at the best
start shift of -2..+2 bars, best of both directions (symmetric). Pairs whose lengths differ by
more than 0.6..1.67x count 0. Average-linkage: two groups merge while the MEAN score over all
their members >= the threshold (`--repeat-threshold`, default max(0.85, 85th percentile of all
pairs)). The report prints the full matrix. Groups from `--sections-override` always win.

## Voiced bars
A frame is sung when the pitch confidence (crepe periodicity; pyin: voiced probability) > 0.6
AND the vocal stem is within 30 dB of its loud level (95th percentile). A bar is voiced when its
sung share >= 0.5 x the median bar share AND its stem level >= loud bar level - 12 dB; a 3-bar
median removes single-bar flips. Onsets in unvoiced bars are dropped (Demucs bleed).

## Sections override (`analyze --sections-override FILE`)
Your section map (by ear) replaces the guesser. Example: `docs/sections_override.example.json`.
```json
{"sections": [{"start": "0:00", "label": "intro"},
              {"start": "0:08.5", "label": "pallavi", "group": 1},
              {"start_bar": 13, "label": "charanam", "group": 2}]}
```
- `start_bar` (int), or `start` = seconds or `"m:ss.s"` (snapped to the nearest bar start).
- `label` must be one of the labels above. `group` optional: same number = same music;
  missing = automatic grouping. If the first start is not bar 0, an intro is added.
- Everything else (rhythm, lines, contour, energy) is still measured.

## How fit uses it
- tempo = `round(tempo_bpm)` (or `--bpm`); bars of `beats_per_bar` beats; cells as above.
- lyric blocks `[pallavi] [charanam] [hook] [bridge]` map to sections by label; repeat groups
  reuse the block; lyric line k -> template line k (looped when there are more lyric lines).
- syllables -> slots by a small DP (long syllables like nedil on long slots); +-20 % allowed,
  else a warning per line. A long syllable on a slot shorter than 0.25 s takes the next slot too
  (merge); the kuril that loses its slot moves into the rest after the line (up to 2 cells), or
  shares a slot when there is no rest. Otherwise the template rhythm is kept. Long syllables
  that still sit on a short slot get a warning ("no room to merge").
- melody: new, from `contour` + `range_st` + scale + seed. There are no notes to copy.

## Version rules
Adding an optional key = still v1. Renaming / removing a key or changing a meaning = v2.
