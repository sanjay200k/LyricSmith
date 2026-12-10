# LyricSmith - status for Notion (2026-12-10, guide v3.6)

## Status
- Lyrics -> sung song works (WORLD voice, or WORLD + Seed-VC singer voice).
- One-voice problem: causes found and fixed (below). Each fix measured on real audio.
- Final blind A/B packs (Tamil 8 lines, English 7 lines): **interrupted**. Tamil columns B and C are rendered;
  the run was stopped by Claude Code when the PC ran low on memory (16 GB, ~2.5 GB free). Needs a restart.
- Tamil words with SVC: still the main open problem. Waiting for the owner's ear ratings.

## What changed today
- Committed the "one song = one voice" work (blends and fallbacks use the pitch-shifted WORLD voice).
- Found why there was a "girl voice": the `--svc-source raw` path converted in the TTS's high range.
  Before: Seed-VC sang 411-517 Hz, speaker match 0.548. After `--svc-raw-register on`: 208-262 Hz,
  speaker 0.637 (normal path: 0.645).
- Found why columns sounded the same: most columns shared one Seed-VC take; the clarity variants
  differed by only 0-2 % after the one-voice fix. Not cache, not a stale server.
- Fixed the word-onset finder: 9/31 Tamil and 17/50 English onsets were 80 ms early; now 0.
- Per-chunk loudness follows the song again (`--svc-level-match`; chunk offsets were +6.6 -> -0.3 dB).
- Voice gate v2: register check against the reference singer, gated clarity retakes, whole-song warning.
- Cache key v3 (adds preset name). Server code hash now recorded at job start.

## Upgrades (new tools)
- `tools\diag_voice.py`: read-only diagnosis of renders and packs (voice, pitch, column differences).
- `ab_pack.py --final-set`: blind A-G flow pack, ratings natural / clear_important / clear_all /
  robotic / voice_ok, hidden metrics.
- `tools\check_recording.py`: PASS / FAIL for your own recording (peak, clipping, noise, length, echo).

## Not solved
- Clear Tamil words after Seed-VC (zero-shot Seed-VC is weak on Tamil).
- Which flow is best: needs the final packs + owner ratings.
- Test voice test2 fails the recording check (too short, too noisy): an own-voice recording is needed.
- Old git history still holds audio files.

## Next steps (ranked)
1. Restart the final packs (after closing big apps), rate `out\ab\final_ta` and `out\ab\final_en`.
2. Record 3 own-voice takes (Tamil song, English song, sustained vowels), check them, prepare `me`.
3. Decide the default flow from the ratings (`--svc-source`, focus on/off).
4. If Tamil is still unclear: fine-tune Seed-VC on your own voice (needs approval; see model options).
5. Commercial-use decision (licences).

## Model options for better Tamil (research only, nothing installed)
| Option | Licence | GTX 1650 4 GB | Training | Data | Tamil evidence | Risk |
|---|---|---|---|---|---|---|
| Seed-VC fine-tune (same model we use) | GPL-3.0 (code); check weights | likely (batch 1-2, fp16) - not measured | ~100+ steps; minutes on a T4, longer here | 1-10 min own voice | none found; zero-shot is weak today | low setup (already installed) |
| RVC v2 + ContentVec / RMVPE | MIT | tight: guides say 8 GB minimum, batch 2-4 may fit | 50-100 epochs, ~1-3 h (estimate) | 10-30 min | none found; widely used for Indian songs informally | new venv + downloads |
| so-vits-svc 4.1 | AGPL-3.0; many weights NC | 4 GB minimum, 10 GB+ comfortable | hours | 30+ min | none found | strong copyleft |
| FreeSVC (multilingual) | MIT code, weights CC BY-NC-SA | unknown | pretrained, zero-shot | none | multilingual by design, no Tamil test | non-commercial weights |
Recommendation: Seed-VC fine-tune on the owner's own voice (no new framework, works with the whole
pipeline). Needs the owner's OK before any training run.

## Safety
- Keys only in `.env`; audio, voices, input_voice_data, out, models never committed; nothing pushed.
- test2 = local test only, licence unknown, never publish.
- No voice cloning without consent; own voice only.
