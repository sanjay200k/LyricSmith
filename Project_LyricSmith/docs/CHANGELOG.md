# LyricSmith changelog

Short list per guide version. Full detail with file names: `PROJECT_SCAN.txt` section 1. Why each choice
was made: `docs/DECISIONS.md`.

## v3.6 - 2026-12-10: one voice, fixes that show, own-voice readiness

Found (tools/diag_voice.py, numbers in out\diag\phase0_report.txt):
- The "girl voice" was the `--svc-source raw` column: first a whole octave high, after the first fix the
  right pitch but another timbre (speaker 0.37 vs 0.68).
- "Columns sound the same": most columns shared one Seed-VC take; after the one-voice fix the clarity
  variants differed by 0-2 %.
- The word-onset finder put about 30 % of consonant onsets 80 ms early.
- Seed-VC levelled each chunk on its own (up to 6.9 dB drift over a song).

Changed (each with an off switch; old value = old behaviour):
- `--svc-raw-register on`: the raw source converts in the target singer's register.
- `--onset-search v2`: onsets are found after the previous word's vowel.
- `--voice-gate v2`: register check against the reference singer, gated clarity retakes, chained join
  levels, whole-song warning, `voice_ok` in render.json, a log line per chunk.
- `--svc-level-match on`: the song keeps its dynamics between chunks.
- Cache key v3 (adds the preset name).

New tools:
- `tools/diag_voice.py`: read-only diagnosis of finished renders and packs.
- `ab_pack.py --final-set`: blind flow pack A-G with natural / clear / robotic / voice_ok ratings.
- `tools/check_recording.py`: PASS / FAIL check for your own recording.

## v3.5 - 2026-12-10: clear where it matters

Stage diagnosis, importance map, focus clarity, `--svc-source raw`, Tamil geminate fix, one-voice gate
(voice-1). See guide chapter B13.

## v3.0 - v3.4 (2026-12-05 - 2026-12-09)

WORLD renderer, Seed-VC renderer, presets, sweeps, clarity retry, pitch match, Tamil preset,
listening packs. See guide chapter B12.
