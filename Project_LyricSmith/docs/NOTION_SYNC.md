# LyricSmith - Project State (2026-12-23, guide v3.10)

Paste-ready for the Notion page "LyricSmith - Project State" (same sections). Numbers: `docs/guide_numbers.json`,
`out\diag\pattern_*.json`, `out\ab\<pack>\ab.csv`. Plain-English explainer: `docs\HOW_IT_WORKS.pdf`.

## Status
- Lyrics -> sung song works: WORLD voice, or WORLD + Seed-VC singer voice (`--renderer svc`).
- English with SVC works (voice match 0.736, word error 0.130). Tamil with the WORLD voice + Tamil preset is clear by ear.
- Tamil with SVC still sounds bad. Final Tamil pack: 32 of 56 rows rated by the owner, every column's mean below 2.3 out of 5.
- Pattern transfer (v3.8) with the synthetic demo pattern: **no improvement by the owner's ear**. Blind ratings pending.
- Biggest problem: Tamil words lose their shape and almost every Tamil syllable gets the same length (flat grid).
- One voice per song: checked (0 suspect rows in 72, final Tamil pack).
- Final English flow pack: **not measured** (stopped twice when the PC ran low on memory).

## What changed on 2026-12-23 (v3.10: docs and data fixes, no change to any song)
- 17 fixes in the docs builder, the checks and two wrong measurements. Golden test: SAME.
- Item 12, whisper errors: one line now counts at most 1.0 in every average, rank and loss. Tamil sweep
  `s30_c0.7_k1` 2.157 -> 0.784; `tamilC` whisper-small loss -0.859 -> -0.063. The big "SVC is clearer" number was
  false. No rank changed, `balanced` stays the default. Tamil after SVC is still unclear (whisper-medium loss +0.156).
- Item 16, pitch: the "12 st pitch error" of the English columns was a bug in the diagnosis, not in the songs. It
  compared English with the Tamil song. New values for D / E / F: 0.4 / 0.6 / 0.4 st.
- Both PDFs: Tamil text can now be searched and copied. Status of every listening pack comes from the rating files.
- Ratings: no new ones. Nothing here says the songs sound better.

## What changed on 2026-12-11
- v3.8 pattern transfer: `--pattern patterns\X.json` takes per-syllable timing from a pattern (hand / UltraStar /
  KAR / audio + lyrics). Pack `out\ab\pattern_xfer` built (Tamil A/B/C, English D/E/F).
- v3.9 docs: `docs\HOW_IT_WORKS.md` + `.pdf` (21 pages, owner explainer with a worked timing example from the
  real code). Guide v3.9, changelog, decisions.
- The owner's partial final Tamil ratings (`ab (1).csv` from Downloads) are now in `out\ab\final_ta\ab.csv`.
- `diag_voice.py` numbers restored after a one-pack run had emptied them; always name every pack.

## Results (honest)
- Pattern transfer, owner's ear: Tamil A/B/C "still same, no improvement". Measured: the pattern did change the
  timing (Tamil syllable length spread 146 -> 221 ms). The English demo pattern made small words shorter
  (77.8 % -> 100 % under 180 ms). English columns: pitch is right (see 2026-12-23).
- Final Tamil pack (partial, 32 of 56 rows): natural 1.0-1.67, clear_all 1.33-2.20, voice_ok yes 0-40 % per column.
  No column is clearly better. Line 8 note: "completely bad, can't understand".
- Tamil flat grid (rules, `ta_40`, bpm 80): 72 of 91 syllables (79.1 %) are exactly 0.5 beat; small / normal ratio 1.0.
- English small words (rules, `en_50`): median 141 ms, 61.9 % under 180 ms. With `--small-word-floor on`: 375 ms, 0 %
  (not rated by ear).
- Only full rating file: Tamil ablation (53 of 56 rows): SVC most natural (2.86), plain TTS clearest (4.67).
- Stage diagnosis: most word shape is lost in the WORLD steps (word DTW 0 -> 4.18); Seed-VC adds about 1.3.

## Not solved
- Clear Tamil words after Seed-VC.
- Tamil timing: flat grid without a real pattern; the demo pattern did not help by ear.
- Which flow is best: not decided (all Tamil columns rated low); English pack not measured.
- Own clean voice: no recording yet; test2 fails the recording check (SNR 19.5 dB).
- Pattern source B (audio) on real singing: not measured. Old git history still holds audio files.

## Next steps (ranked)
1. Hand pattern (4 lines) from a real song section you own -> blind pack vs the rules (1-2 h, no download).
2. Own voice: 3 takes, pass `check_recording.py`, use as the reference (1 h).
3. Seed-VC fine-tune on your own voice (needs your approval).
4. Research a real singing model (DiffSinger / SoulX-Singer): licences, Tamil, VRAM. Research only.
5. MMS_FA aligner download (about 1.2 GB) only if step 1 shows that patterns help (needs your OK).

## Upgrades (new tools)
- `tools\extract_pattern.py`, `tools\show_pattern.py`, `tools\lyric_shape.py`, `ab_pack.py --transfer-set` (v3.8).
- `docs\build_how_it_works.py` (v3.9): builds the owner explainer PDF; `docs\owner_ear.json` keeps listening notes.
- `tools\diag_voice.py`, `ab_pack.py --final-set`, `tools\check_recording.py`, `docs\check_guide.py` (v3.6-v3.7).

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
