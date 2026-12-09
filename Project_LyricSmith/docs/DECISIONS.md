# Decision log (v3.2 work, 2026-12-09 onward)

Choices made without asking, because they can be undone. Older decisions: guide chapter 21.
Phase 8 copies these rows into the guide.

| Date | Phase | Decision | Why | Undo |
|---|---|---|---|---|
| 2026-12-09 | 0 | `.mcp.json` is git-ignored, not committed (owner's choice) | machine-specific local IDE config | remove the line in `.gitignore` |
| 2026-12-09 | 1 | Default SVC = `balanced` = `s25_c0.9_k2` | sweep 11.9: 3rd English (WER 0.130, spk 0.736), best Tamil (CER 0.569), ~38-40 s/line vs ~73 s for `s30_c0.9_k1` | `--svc-quality best`, or `--svc-steps 15 --svc-cfg 0.7 --svc-chunk-lines 1` for the old default |
| 2026-12-09 | 2 | Clarity retry limit: WER 0.25 English, CER 0.60 Tamil (flag `--svc-asr-max`) | most Tamil lines score CER >= 0.57 today; 0.25 would retry every Tamil line and double render time | `--svc-asr-max 0.25` |
| 2026-12-09 | 2 | Whisper for the retry runs on the CPU (owner's choice) | Seed-VC peaks ~2.4 GB on the 4 GB GTX 1650; CPU = no VRAM risk, a few s per line | job key `asr_device` |
| 2026-12-09 | 2 | Retry = the one line alone, next preset's steps (25->30), kept only if its error drops | never makes a line worse; max one retry keeps the time bounded | `--no-asr-retry` |
| 2026-12-09 | 2 | Default seed 1234; each chunk seeded with seed + its start sample | same input = same output; a chunk's take does not depend on what ran before it (needed for the cache) | `--svc-seed N` |
| 2026-12-09 | 3 | `--auto-pitch` with `--backing` applies only whole octaves (nearest multiple of 12) | shifting only the voice by e.g. 5 semitones puts it in another key than the chords; without backing the exact value is used | pass `--svc-semitone N` yourself |
| 2026-12-09 | 3 | Reference = clip-free candidate with the highest mean CAMPPlus similarity to the other candidates | the most typical slice of the singer; an odd slice (cough, falsetto, noise) scores low | `--no-spk-pick` |
| 2026-12-09 | 3 | Speaker pick runs CAMPPlus on the CPU in a subprocess (`tools/spk_pick.py`, `.venv_svs`) | prepare_voice runs in `.venv311` (no torch); CPU leaves VRAM to a running SVC server | - |
| 2026-12-09 | 3 | Quality limits: clipping 1 %, length 20-60 s, SNR 25 dB, voice 50 % of the time | owner's limits (clipping, length) + two plain checks; they warn only, never block | `QUALITY_LIMITS` in `tools/prepare_voice.py` |
| 2026-12-09 | 1 | Presets live in a stdlib-only module `lyricsmith/svc_settings.py` | the sweep and worker run in `.venv_svs` and must not import scipy via the renderer package | - |
