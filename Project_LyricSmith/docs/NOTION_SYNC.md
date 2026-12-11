# LyricSmith - Project State (2026-12-11, guide v3.8)

Paste-ready for the Notion page "LyricSmith - Project State" (same sections). Numbers: `docs/guide_numbers.json`.

## Status
- Lyrics -> sung song works: WORLD voice, or WORLD + Seed-VC singer voice (`--renderer svc`).
- English with SVC works (voice match 0.736, word error 0.130). Tamil with the WORLD voice + Tamil preset is clear by ear.
- Tamil words with SVC: **not solved** (whisper-medium letter error 0.511 before, 0.667 after SVC on the same lines).
- One voice per song: fixed and checked (72 voice rows in the final Tamil pack, 0 suspect; 282 rows over 4 packs, 0 suspect).
- Final Tamil flow pack (`out\ab\final_ta`, 8 lines, A-G): built, **ratings pending**.
- Final English flow pack: **not measured** (stopped twice by Claude Code when the PC ran low on memory).
- Docs: guide v3.8, every table of flags, tools, tests and code files generated from the code.
- Pattern transfer (v3.8): new lyrics sung with the timing of a reference pattern. Built and tested on synthetic
  data; listening pack `out\ab\pattern_xfer`: **ratings pending** (rule: stays "ratings pending" until real ratings exist).

## What changed on 2026-12-11 (v3.8)
- Pattern transfer: `--pattern patterns\X.json` takes per-syllable timing (holds, pauses, stress) from a
  reference instead of the rules. Sources: hand pattern text, UltraStar / KAR, audio + known lyrics
  (heuristic, no aligner model). `--pattern-pitch` off by default (own melody).
- Tools: `tools\extract_pattern.py`, `tools\show_pattern.py`, `tools\lyric_shape.py` (shape for new lyrics, PASS / FAIL check).
- Pack `ab_pack.py --transfer-set` (Tamil A/B/C + English D/E/F, blind). Ratings pending.
- Copyright: patterns and reference audio private and git-ignored; outputs from real-song patterns = test only.

## What changed on 2026-12-10
- Found why there was a "girl voice": the `--svc-source raw` column. First 12 semitones too high; after the
  one-voice fix right pitch but voice match only 0.37 (normal path 0.68). Fixed by `--svc-raw-register on`;
  in the final pack raw-source voice match is 0.603 vs 0.679 for the normal path.
- Found why columns sounded the same: they shared one Seed-VC take (clarity variants differed by 0-2 %).
  Not cache, not a stale server.
- Word-onset finder fixed (`--onset-search v2`): 9/31 Tamil and 17/50 English onsets were 80 ms early; now 0.
- Per-chunk loudness follows the song (`--svc-level-match on`; offsets were +6.6 to -0.3 dB).
- Voice gate v2, cache key v3 (+ preset name), server code hash at job start.
- "~380 samples above full scale": resolved. Only the debug file `svc_clarity.wav` is clipped when saved;
  the song is scaled to peak 0.9.
- Guide v3.7 + `docs/check_guide.py` (flag table = `--help`, commands checked, tests in both venvs + golden).

## Upgrades (new tools)
- `tools\diag_voice.py`: read-only diagnosis of renders and packs (voice, pitch, column differences).
- `ab_pack.py --final-set`: blind A-G flow pack, ratings natural / clear_important / clear_all / robotic / voice_ok, hidden metrics.
- `tools\check_recording.py`: PASS / FAIL for your own recording (peak, clipping, noise, length, echo).
- `docs\check_guide.py`: checks every document against the code.

## Results (honest)
- Only real ratings: Tamil ablation pack, 53 of 56 rows rated (one listener). Plain TTS clearest (4.67) but least
  natural (1.29); SVC most natural (2.86), as clear as WORLD + light expression (3.75 vs 3.75).
- Final Tamil pack, metrics only: D vs E near tie (word DTW 5.453 vs 5.470) -> F = D + light expression.
  Voice match B 0.68, C 0.60, D 0.61, F 0.63. Line 7: E and G differ by 0.63 % (no key word -> focus does nothing).
- Stage diagnosis: most word shape is lost at the WORLD stage; Seed-VC adds less. Bursts: only 5 of 31 words
  have one (small sample).
- fp32 115.5 s vs fp16 379.4 s on the GTX 1650 (same quality) -> fp32 default.
- Test voice test2 fails the recording check: 24.4 s of singing, too noisy, source 1.79 % clipped.

## Not solved
- Clear Tamil words after Seed-VC (the speech encoder hears Tamil badly; whisper cannot judge Tamil singing).
- Which flow is best: ratings pending (Tamil), not measured (English).
- Tamil timing without a pattern: the rules still give a flat grid (a kuril gets at most 0.5 beat).
- Pattern transfer: ratings pending; source B (audio) on real Tamil singing not measured.
- Own clean voice: recording guide ready, no recording yet.
- Old git history still holds audio files.

## Next steps (ranked)
1. Record 3 own-voice takes (Tamil song, English song, sustained vowels), pass `check_recording.py`, prepare `me`.
2. Rate `out\ab\pattern_xfer` (pattern transfer) and `out\ab\final_ta`; build `final_en` after closing Brave, Discord and other big apps, then rate it.
3. Decide the default flow from the ratings (`--svc-source`, focus on/off).
4. If Tamil is still unclear: fine-tune Seed-VC on your own voice (needs approval).
5. Real pattern data for the speed model (your own UltraStar / KAR files).
6. Commercial-use decision (licences).

## Model options for better Tamil (research only, nothing installed)
| Option | Licence | GTX 1650 4 GB | Training | Data | Tamil evidence | Risk |
|---|---|---|---|---|---|---|
| Seed-VC fine-tune (same model we use) | GPL-3.0 code; weights' training data licence not stated | not documented; likely with batch 1-2 | README: about 100 steps in about 2 min on a T4; here not measured | 1-30 min own voice | none found | low setup (already installed) |
| RVC v2 + ContentVec / RMVPE | MIT | tight: a guide lists 8 GB minimum for training | not measured | 10-30 min | none found | new venv + downloads |
| so-vits-svc 4.1 | AGPL-3.0; many shared weights non-commercial | 4 GB stated as minimum by a fork; others say 10 GB+ | not measured | 30+ min | none found | strong copyleft |
| FreeSVC (multilingual) | MIT code, weights CC BY-NC-SA | not documented | pretrained, zero-shot | none | multilingual by design, no Tamil test found | non-commercial weights |

No published Tamil evidence was found for any option. Recommendation: Seed-VC fine-tune on the owner's own voice
(no new framework, works with the whole pipeline). Needs the owner's OK before any training run.

## Safety
- Keys only in `.env`; audio, voices, input_voice_data, external, out, models never committed; nothing pushed.
- test2 = local test only, licence unknown, never publish.
- No voice cloning without consent; own voice only.
- Downloads over 500 MB and any training need the owner's OK.
