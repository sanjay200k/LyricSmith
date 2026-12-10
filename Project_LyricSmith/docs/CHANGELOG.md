# LyricSmith changelog

Short version of guide chapter 3 (`docs\LyricSmith_Guide.pdf`). Why each choice was made: `docs/DECISIONS.md`.
Numbers come from `docs/guide_numbers.json`. Status words: done, tested, experimental, in progress.

## v3.7 - 2026-12-10: documents match the code

- Guide rebuilt in 15 chapters (summary, how it works, changes, upgrades, why Tamil is hard, results, how to run,
  recording, judging by ear, problems, status, roadmap, safety, glossary, appendix).
- Generated from the code at build time: flag table (from `sing_world.py --help`), tools, tests, decision log,
  every code file with its functions (`docs/guide_gen.py`).
- New `docs/check_guide.py`: flag table = `--help`, every doc flag exists, every guide command checked (or marked
  "not run"), no old references, no empty table cells; `--tests` runs all tests in `.venv311` and `.venv` + golden.
- `--help` text fixed for `--geminate-fix` (no silent closure) and `--tamil-preset` (expression light, focus on).
- Status: done.

## v3.6 - 2026-12-10: one voice, fixes that show, own-voice readiness

- Found with `tools/diag_voice.py`: the "girl voice" was the `--svc-source raw` column (first 12 semitones
  high; after the first fix right pitch but voice match 0.37 vs 0.68); columns sounded the same because they
  shared one Seed-VC take; the onset finder put 9/31 Tamil and 17/50 English word starts 80 ms early; Seed-VC
  levelled each chunk itself (+6.6 to -0.3 dB).
- Fixed (each with an off switch, old value = old sound): `--svc-raw-register on`, `--onset-search v2`,
  `--voice-gate v2` (register check, gated retakes, chained joins, whole-song warning, `voice_ok`),
  `--svc-level-match on`, cache key v3 (+ preset name). Status: tested.
- New: `ab_pack.py --final-set` (blind flow pack A-G), `tools/check_recording.py` (PASS / FAIL).
- Final Tamil pack built: 72 voice rows, 0 suspect; raw-source voice match 0.603 (normal path 0.679).
  Ratings pending. Final English pack: not built (stopped on low memory). Status: in progress.

## v3.5 - 2026-12-10: clear where it matters, one voice

- Stage diagnosis without ASR (`tools/diag_stages.py`), importance map, focus clarity (`--focus`,
  `--focus-strength`), raw source (`--svc-source raw`, experimental), expression light, Tamil voice auto-pick.
- fp32 default for `fast` / `balanced`: 115.5 s vs 379.4 s in fp16, same quality.
- Geminate fix (`--geminate-fix`): sonorant x1.75, stop closure kept; the silent-closure insertion was dropped
  (it sounded like a word break).
- One voice per song: blends and fallbacks use the pitch-moved WORLD vocal, voice gate + retry ladder, never
  raw TTS, 40 ms joins, cache key with code hash + client flags, server restarts on code change, `--force-fresh`.
- Listening packs: `tools/ab_pack.py` (blind), `--ablation` (named stages; the only real ratings so far:
  53 of 56 rows rated).

## v3.0 - v3.4 (2026-12-05 to 2026-12-09)

- v3.0: Seed-VC renderer (`--renderer svc`) in `.venv_svs`, worker server, crossfade joins, pause gate.
- v3.2: presets fast / balanced / best (default balanced = 25 steps, cfg 0.9, 2 lines per chunk), whisper
  clarity retry, chunk cache, fp16 switch, pattern DB + learned speed model (experimental, no real data), doctor.
- v3.3: pitch match, consonant onset blend, clarity mix, Tamil preset, stretch cap, `out\<tag>\` folders.
- v3.4: complete guide with numbers from files.
