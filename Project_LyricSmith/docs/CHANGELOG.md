# LyricSmith changelog

Short version of guide chapter 3 (`docs\LyricSmith_Guide.pdf`). Why each choice was made: `docs/DECISIONS.md`.
Numbers come from `docs/guide_numbers.json`. Status words: done, tested, experimental, in progress.

## v3.10 - 2026-12-23: docs builder and data fixes (no change to any song; golden SAME)

Undo of any item: `git revert` its commit ("Docs N: ..."); the reasons are in `docs/DECISIONS.md` (v3.10-1 to -17).

- Numbers that were wrong:
  - 12: one whisper loop could spoil a whole average. Every line now counts at most 1.0 in all WER / CER means, ranks
    and losses; raw values are kept. Tamil sweep `s30_c0.7_k1` 2.157 -> 0.784; `tamilC` small loss -0.859 -> -0.063.
    No rank changed. Errors are now counted line by line, so other Tamil sweep rows moved by up to +0.04.
  - 16: English columns D-F of `pattern_xfer` never sang 12 semitones wrong. The diagnosis compared them with the
    Tamil song. Now each column is compared with its own score.
- Docs build is safer:
  - 1 saved numbers survive on a PC without results; 2 + 3 odd or old rating files give a warning, not a crash.
  - 6 the previous PDF is never lost; 7 + 8 long code lines (English and Tamil) never stop or hang the build.
- PDFs: 5 real TOC check; 9 Tamil can be searched and copied; 10 no false links on values like "3.5 s"; 11 cover text
  from the headings.
- Checks and texts: 4 flag table found by title; 13 decision log is one sorted table; 14 pack status generated;
  15 commands of `HOW_IT_WORKS.md` checked; 17 missing packages in the optional `.venv` are skipped, not failed.
- New: `tests\test_docs.py`, `tools\eval_svc.py --recompute` (applies the cap to old result files, no models).

## v3.9 - 2026-12-11: owner explainer + honest results (docs only)

- New `docs\HOW_IT_WORKS.md` + `docs\HOW_IT_WORKS.pdf` (21 pages, built by `docs\build_how_it_works.py`, which
  reuses the guide builder). It explains every step, the timing rules with a worked example from the real code,
  the voice chain, how quality is checked, every result so far, ranked causes and next steps.
- Results recorded:
  - Pattern transfer with the synthetic demo pattern: **no improvement by the owner's ear** (Tamil A/B/C).
    Blind ratings of `out\ab\pattern_xfer`: ratings pending.
  - Final Tamil pack: the owner's partial ratings (`Downloads\ab (1).csv`) copied into `out\ab\final_ta\ab.csv`.
    32 of 56 rows rated; every column's mean is below 2.3 out of 5.
- `docs\owner_ear.json`: owner listening notes that have no rating file -> `ear.*` in `guide_numbers.json`.
- `diag_voice.py` numbers restored: a run with only `pattern_xfer` had emptied `phase0_numbers.json`,
  `voice_consistency.csv` and `pack_columns.csv` for the other packs. Re-run with every pack; the guide's
  command now names every pack.
- Guide v3.9: status lines, 11.2, 15.12 (pattern status), chapter 3 row. No code changes; golden SAME.

## v3.8 - 2026-12-11: pattern transfer (human timing from a reference)

- Why: final Tamil ratings mostly 1/5. The rules give a Tamil kuril at most 0.5 beat (a flat grid) and English
  small words 0.25 beat with gate 0.75.
- New pattern file `pattern/1` (`docs/pattern_schema.md`, `lyricsmith/pattern_schema.py`): per syllable ms, beats,
  level, hold, vowel type, stress, loudness, pause, optional note; validator; json + readable txt.
- Three sources (`tools/extract_pattern.py`):
  - C, hand pattern text: exact round trip.
  - A, UltraStar / KAR: reuses the `tools/extract_patterns.py` parsers, plus a tempo read.
  - B, audio + known lyrics: energy + pitch onsets snapped to the syllable count, with a confidence per line.
    There is no aligner model, and no download was done.
- Fit (`lyricsmith/pattern_fit.py`):
  - Same syllable count = 1:1 + swaps; off by 1-2 = split / merge; off by more = refused or `--pattern-loose`.
  - Long vowels go to holds, and the word floor is kept.
  - The line keeps the pattern's length; output is a normal `score.json`.
- Flags (sing_world, `lyricsmith.main`, `fit_template.py`): `--pattern` (none), `--pattern-pitch` (off),
  `--pattern-loose`. Without `--pattern` the output is unchanged (golden SAME).
- `fit_template.py --pattern ... --sing` renders with sing_world (WORLD chain), not sing_voice.
- Helpers: `tools/show_pattern.py` (table + bar timeline), `tools/lyric_shape.py` (shape for new lyrics,
  `--check` PASS / FAIL).
- Pack `ab_pack.py --transfer-set`: Tamil A/B/C + English D/E/F = default / pattern / pattern + pattern pitch.
  Blind; ratings natural / clear_all / rhythm_ok / robotic / voice_ok; hidden `ab_metrics.csv`.
- Demo: `patterns/demo_ta.pat`, `demo_en.pat`, `demo.pat` (synthetic) and `tests/data/test_ta8.txt`,
  `test_en8.txt` (original lines).
- Tests: `tests/test_pattern_transfer.py`.
- Also in v3.8 (code from 2026-12-10, documented now): delivery pattern pass `--small-word-floor`,
  `--min-word-ms`, `--group-small`, `ab_pack.py --pattern-set`. Status: experimental, pack not built.
- Status: experimental; listening ratings pending; source B quality on real Tamil singing not measured.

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
