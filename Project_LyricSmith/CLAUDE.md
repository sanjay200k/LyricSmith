# LyricSmith — context for Claude sessions

## What it is
Python project that turns lyrics into a sung vocal, using rules + templates + TTS word
voices. No ML yet. Owner is a learner: explain in short simple sentences, do small steps.

Pipeline:
```
lyrics.txt ──(fit_template.py: template)──> marked_X.txt / plan_X.json
     │                                          │
     └──(delivery.py: markup + auto rules)──────┘
                         │
                    score_X.json  (one entry per syllable)
                         │
   make_song.voice_audio (sine "robot")  or  sing_voice.render_sung (TTS + phase vocoder)
                         │  + make_song.backing_audio (chords/bass/drums)
                    preview_X.wav / sing_X.wav
```

## Environment
- Windows, PowerShell, PyCharm. Main work venv: `.venv311` (Python 3.11.9, numpy scipy pyworld
  edge-tts soundfile, pinned in requirements.txt). Old `.venv` (3.14, numpy) still runs the
  non-WORLD scripts. pyworld has no 3.14 wheel.
- Run with: `.venv311\Scripts\python.exe <script>.py ...`. Tests: `tests\test_basic.py`.
- **Git root is the PARENT folder** (`...\MainFIle\LyricSmith`); this folder is `Project_LyricSmith/`.
- Windows console is cp1252: scripts call `make_song.utf8_console()`; ad-hoc `python -c`
  that prints Tamil still needs `PYTHONIOENCODING=utf-8`.
- sing_world.py = best renderer (WORLD). export.py = .mid/.lrc. eval_voice.py = measurements.
  Renders go to `out\` (git-ignored). FIX_REPORT.txt lists the 2026-12-05 fix round.
- Tests: 356 test functions in 27 files `tests\test_*.py` (all synthetic / mocked, no GPU). Per-file counts and
  the last pass/fail per venv: guide section 15.3 (generated). Run all + golden:
  `.venv311\Scripts\python.exe docs\check_guide.py --tests` (-> out\docs\test_results.json). Test lyric set:
  tests\data\en_50 / tanglish_50 / ta_40. Decisions: docs\DECISIONS.md.
- Three venvs, never mixed: `.venv311` (main, 3.11, pyworld), `.venv` (3.14, no pyworld: make_song/delivery/
  tests only), `.venv_svs` (torch + Seed-VC + whisper; only workers/svc_worker.py, tools/eval_svc.py,
  tools/bench_svc.py, tools/sweep_svc.py run, tools/spk_pick.py). torch never goes into .venv311/.venv.
- Memory (PC has 16 GB RAM, GTX 1650 4 GB): Claude Code stops background runs when Windows runs low on memory
  (happened twice on 2026-12-10, final_en pack never finished). Before SVC renders / packs: ask the owner to close
  Brave, Discord, games; check free RAM; run one heavy job at a time; never close the owner's programs yourself.
  Docs-only work = light commands only (no renders, no packs, no SVC server).
- Never reuse a stale SVC server or cache after a code change: the server restarts itself when the worker code
  hash changes, but after client-side edits (renderers/svc.py, clarity.py, svc_source.py, voice_gate.py) use
  `ab_pack.py --force-fresh` or `--no-cache`, and stop the server when done (`workers\svc_worker.py --stop`).
- `--renderer world|svc|svs` (default world = old call, golden SAME). Heavy models live in a separate
  `.venv_svs` (created 2026-12-08: Python 3.11, torch 2.4.1+cu121 - 2.4.0 needs libomp140 DLL that
  Windows lacks; Seed-VC clone in external\seed-vc, weights in external\seed-vc\checkpoints;
  torch never goes into .venv311/.venv). Root cause of the robotic voice =
  TTS spectral envelope kept by WORLD (PROJECT_SCAN O1).
- `--onset-fix on|off` (sing_world, default on): consonant copied 1:1 before the beat, vowel on
  the beat. render_world(onset_fix=False) = old path; check_golden runs with it off.
  Diagnosis: `tools\debug_onsets.py` -> out\debug_onsets\*.png.
- `--geminate-fix on|off` (default off, Tamil preset on; needs onset fix): ம்ம ல்ல consonant x1.75; stop
  geminates / clusters (ப்ப த்த ட்க) keep the TTS closure + burst (coda never squeezed, <= +20 ms). The old
  silent-closure insertion was removed 2026-12-10 (sounded like a word break). `debug_onsets.py --words சிரிப்பு`.
- Focus clarity (2026-12-10): `lyricsmith/importance.py` (word -> key/normal/soft, `--dump-importance`),
  `clarity.focus_mix` (`--focus on|off`, `--focus-strength 0..1`; key words get WORLD onset + first-syllable
  blend, soft words pure SVC, lost bursts auto-repaired <= 2 passes), `lyricsmith/svc_source.py`
  (`--svc-source world|raw`: raw = WSOLA-warped TTS -> Seed-VC -> one WORLD pitch pass), `lyricsmith/word_metrics.py`
  (MFCC-DTW / onset / burst / V-UV per word, no ASR), `tools/diag_stages.py` (S0 TTS .. S4 final per word ->
  out\diag\<lang>\report.csv + summary.txt), `ab_pack.py --focus-set` (blind A B G H I J K, 3 ratings,
  ab_metrics.csv, key.json). Tamil preset: focus on 0.7, expression light (tools/expr_light_held.json), ta-IN
  voice auto-pick.
- One song = one voice (2026-12-10): clarity blends + every SVC fallback use the WORLD vocal moved by the
  pitch-match semitones (`lyricsmith/voice_gate.py`); worker voice gate per chunk (CAMPPlus + RMVPE, retry
  ladder, never raw TTS), 40 ms chunk joins, cache key v2 (code hash + client flags), server restarts itself
  when the worker code changed. `tools/voice_check.py --pack TAG --spk` finds wrong-voice lines.
  `ab_pack.py --focus-set --force-fresh`.
- Final fix round (2026-12-10, guide v3.6): CLI defaults `--onset-search v2` (skip the previous word's vowel),
  `--voice-gate v2` (register check vs reference singer, gated ASR retakes, chained join gains, whole-song
  warning, render.json voice_ok), `--svc-raw-register on` (raw source converts in the target register),
  `--svc-level-match on` (per-chunk level vs source). Old value of each = exact old call; SvcRenderer /
  library defaults stay old. Cache key v3 (+ preset name). `tools/diag_voice.py` (read-only phase-0 diagnosis
  -> out\diag\phase0_report.txt + phase0_numbers.json), `ab_pack.py --final-set` (tools/ab_final.py: A-G,
  robotic + voice_ok ratings, hidden ab_metrics.csv), `tools/check_recording.py WAV` (PASS/FAIL own-voice take).
- Pattern transfer (2026-12-11, guide v3.8, section 15.12): `--pattern patterns\X.json` (sing_world / lyricsmith.main /
  fit_template.py; default none = golden SAME) takes per-syllable timing from a pattern (`lyricsmith/pattern_fit.py`:
  1:1 + swaps, +-2 split/merge, more = refused or `--pattern-loose`, word floor `--min-word-ms`, auto when 0).
  `--pattern-pitch on` = reference notes (test only, default off). Sources `tools\extract_pattern.py`: --hand (text),
  --ultrastar, --kar, --audio + --lyrics (heuristic onsets, NO aligner model: MMS_FA ~1.2 GB needs the owner's OK).
  `tools\show_pattern.py`, `tools\lyric_shape.py [--check LYRICS]`, `ab_pack.py --transfer-set` (ta A/B/C, en D/E/F).
  patterns/* and reference_song/ are git-ignored (private); only synthetic patterns/demo* are tracked.
- Docs v3.9 (2026-12-11): owner explainer `docs\HOW_IT_WORKS.md/.pdf`. Demo pattern = no gain by the owner's ear
  (blind ratings pending); final_ta 32/56 rows rated, all columns < 2.3/5. Owner listening notes without a rating
  file go in `docs\owner_ear.json` (-> `ear.*`). Pack ratings are saved to Downloads as `ab (1).csv` etc.: copy
  into `out\ab\<pack>\ab.csv`. `tools\diag_voice.py` keeps ONLY the packs named: always pass every pack.
- Docs + data fixes v3.10 (2026-12-23): one error cap (`eval_svc.ERR_CAP`, `capped_error`, `asr_means`; raw values in
  `err_raw` / `*_raw`; old files: `tools\eval_svc.py --recompute`, no models). `diag_voice.py` pitch error = each column
  vs its OWN score + octave. New listening pack: add its tag to `guide_gen.PACKS`. New decisions go at the END of
  DECISIONS.md (sorted by date). Docs builder tests: `tests\test_docs.py`. Tamil in PDFs = `/ActualText`.
- Template section map by ear: `analyze --sections-override FILE` (docs/sections_override.example.json).
  Repeats of a group share ONE canonical slot pattern (template `groups[]`, fit uses it).
- Template analyze extras (torch CPU, demucs, librosa, torchcrepe): `requirements-template.txt`,
  .venv311 only. Reference songs `refs\` and stems `cache\stems\` are git-ignored: never commit.
  Golden: `tools\check_golden.py` must print SAME. Tag `v1-working` = pipeline before refactor day 1.
- PROJECT_SCAN.txt = full reference (pipeline, flags, numbers, file:line). Old scans in `docs\`.

## File map
| File | Purpose | Key functions |
|---|---|---|
| lyricsmith/ (refactor day 1) | the pipeline split into modules; code MOVED unchanged, old files re-export every name (ms.parse, sw.render_world still work). MODULE MAP with file:line in PROJECT_SCAN section 2 | |
| lyricsmith/lyrics_parser.py | read lyrics, labels, markup, words, syllables | read_lyrics, parse, syllables, build_line, parse_line, show, FUNC, EMOTION, SOUND |
| lyricsmith/tamil_prosody.py | Tamil front-end v0 (was text_frontend/tamil.py, now a shim) | normalize, split_aksharas, tag, romanize, holdable, hold_index, junction(s) |
| lyricsmith/song_structure.py | stanzas, open/closed line ends, rests | is_closed, line_gap, line_info, split_stanzas, STANZA_GAP |
| lyricsmith/template_engine/ | template engine v0: analyze.py (ref WAV -> template.json: Demucs, librosa beats/sections, onset slots, crepe contour SHAPE; never notes/lyrics), fit.py (template + [pallavi]/[charanam] lyrics -> normal score.json, DP syllables->slots, new seeded melody), schema.py (validate, forbids note/lyrics keys). Schema: docs/template_schema.md | analyze, fit, validate, align, timings, line_degrees |
| lyricsmith/melody_generator.py | scales, note helpers, speed levels, squeeze to +-4 st | TONIC, SCALES, midi_hz, LEVELS, BEAT_UNIT, speed_level, squeeze_notes, level_summary |
| lyricsmith/vocal_renderer.py | WORLD renderer (all of old sing_world except CLI); CACHE = one folder up = Project_LyricSmith/cache | tts_line, analyse, split_syllables, pitch_curve(_expr), plan_line, synth_line, render_world, stop_spans, plan_geminates, splice_raw |
| lyricsmith/audio_mixer.py | backing, vocal chain, LUFS/true peak/limiter, master, wav/mp3 writers; SR 44100 + PREVIEW_SR 22050 (= make_song.SR); warn/WARN | backing_audio, vocal_chain, lufs, limit, master, write_wav24, write_wav |
| lyricsmith/main.py | sing_world CLI (main()); sing_world.py is now a thin wrapper | main |
| lyricsmith/renderers/ | one interface for singing renderers (2026-12-08): world (render_world, unchanged), svc (WORLD vocal -> workers/svc_worker.py in .venv_svs via job.json; failure = WORLD), svs (placeholder). Licences: LICENSES_MODELS.md | get_renderer, Renderer.render_array/render, SvcRenderer, run_worker |
| lyricsmith/svc_settings.py | SVC presets fast/balanced/best (stdlib, shared with .venv_svs) | SVC_PRESETS, resolve_svc, next_quality, group_chunks |
| lyricsmith/pitch_gap.py | song vs reference pitch -> suggested --svc-semitone; plan_match (--svc-pitch-match, default on); pick_source (--source-voice auto) | suggest_semitone, in_key, median_f0, gap_report, plan_match, pick_source |
| lyricsmith/features.py + speed_model.py | per-syllable features + numpy k-NN speed level from patterns.db (--speed-source) | syllable_features, vector, rule_level, SpeedModel, choose, level_for, evaluate |
| lyricsmith/clarity.py + tamil_preset.py | v3.3 Tamil clarity: consonant onset blend + clarity mix after SVC; Tamil/Tanglish preset (fills untyped flags) | consonant_onsets, onset_blend, clarity_mix, detect, resolve |
| lyricsmith/pattern_schema.py, pattern_sources.py, pattern_audio.py, pattern_fit.py | pattern transfer v3.8: schema `pattern/1` (docs/pattern_schema.md), hand / UltraStar / KAR parsers, audio + known lyrics (.venv311, librosa), fit onto slots -> normal score | validate, load, save, parse_hand, to_hand, parse_ultrastar_text, parse_kar_bytes, extract, apply, fit_line, from_args |
| tools/extract_pattern.py, show_pattern.py, lyric_shape.py, ab_transfer.py | make a pattern; print table + timeline; lyric shape + --check PASS/FAIL; ab_pack --transfer-set | |
| tools/extract_patterns.py | YOUR UltraStar/.mid/.kar -> patterns.db (SQLite, git-ignored) | parse_ultrastar, parse_smf, rows_for, build_db |
| tools/ab_pack.py | listening pack: SVC render (or --reuse) -> out\ab\<T>\ per-line wavs 1_tts / 2_world / 3_svc_raw / 4_svc_final (-23 LUFS), index.html (rate + Save -> ab.csv), ab.csv, pack.json. SvcRenderer saves svc_final.wav + render.json for it. | build_pack, loud_match, trim_lyrics |
| tools/bench_svc.py, tools/doctor.py, tools/spk_pick.py | speed table (fp16/fp32 x steps); setup check OK/FIX; CAMPPlus leave-one-out ref pick (.venv_svs) | |
| workers/svc_worker.py | runs ONLY in .venv_svs (stdlib at top); imports Seed-VC inference.py (f0-conditioned), models cached per process, one chunk per line, crossfade join; `--serve` = persistent queue worker (out\svc_work\server\queue), `--stop` | run_job, run_seedvc_lib, assemble, get_engine, serve, seedvc_cmd |
| make_song.py | annotate (15 singer tricks) + sine voice + CLI; re-exports moved names | annotate, voice_audio, utf8_console |
| delivery.py | auto rules + build_score (main score builder, NOT split yet) + CLI; re-exports moved names | auto_decide, build_score, dump_syllables, add_tamil_flags |
| sing_voice.py | ONE voice per song: edge says each line once, cut by WordBoundary times (sapi/espeak per word); equal word RMS, 15 ms crossfades, one pitch centre; pitch-shift + time-stretch to score; caps: stretch 3x (then vowel loop), shift +-4 st; WORLD shifter if pyworld | pick_voice, edge_line, word_spans, split_by_silence, rms_norm, synth_all, est_f0, hold_vowel, shift_stretch, world_shift_stretch, render_sung |
| fit_template.py | templates (from templates.json, built-in fallback); feature-based auto pick with reason; fit lyrics; markup -> plan | WEIGHTS, load_templates, song_features, score_template, reason, choose, fit_line, fit_song, markup_to_plan |
| text_frontend/tamil.py | shim -> lyricsmith/tamil_prosody.py | |
| tools/prepare_voice.py | singer file (input_voice_data/) -> voices/NAME_ref.wav (best 10-30 s, mono 44.1k, -20 LUFS) + NAME_candidates/1..3.wav + NAME_full.wav + NAME_info.json (licence "unknown - test only"); music check (score >= 0.45 = music; --demucs uses the Demucs already in .venv311). | load_audio, music_check, pick_segments, prepare |
| tools/eval_svc.py | SVC metrics, runs in .venv_svs: per job.json a world row (dry WORLD) + svc row (Seed-VC out); CAMPPlus speaker cosine vs ref (biased toward SVC), whisper-small WER (en) / CER (ta) vs score text, RMVPE pitch kept (median st, % within 0.5 st) -> out\eval\eval_TAG.json. | strip_markup, wer, cer, pitch_stats, Models, eval_job |
| tools/check_golden.py + golden/ | refactor guard: renders tests/data/tamil_one.txt, compares score.json + sha256 of wav/mid/lrc/delivery -> SAME/DIFFERENT (`--make` rewrites golden) | |
| expression.py + expression.json | phase A expression for sing_world (--expression on): scoop, drift, jitter, late vibrato, glide inside a word, release, phrase breaths, dynamics, humanize, gamaka v0; numbers in the json, clamped to LIMITS; own rng [seed, 0xE5] | load_config, Expr, phrases, humanize, pitch_parts, glide_span, gain_db_parts, breath_marks, breath_clip |
| templates.json | editable templates + profiles + 8 mood word lists | |
| sing.txt cat.txt hook.txt japan.txt lyrics.txt soft.txt angry.txt | sample lyrics (soft/angry have a UTF-8 BOM; lyrics.txt has Male/Males labels + Tanglish) | |

Imports: old scripts -> lyricsmith.* (re-exports); delivery -> make_song, tamil; sing_voice -> make_song, delivery; fit_template -> all three.
Inside lyricsmith/ only lyricsmith.* (+ expression in vocal_renderer; main.py also uses make_song/delivery/export, where build_score still lives).
audio_mixer has no pyworld, so make_song/delivery still run in the old .venv (3.14).
Not split yet (several jobs each; split later with a golden check): delivery.build_score, make_song.annotate, delivery.auto_decide.
sing_world outputs go to `out\<tag>\` (`--out-dir`, '.' = old behaviour); other scripts write to the **current folder** as `score{tag}.json`, `preview{tag}.wav`,
`delivery{tag}.txt/.json`, `sing{tag}.wav`, `plan{tag}.json`, `marked{tag}.txt`, `fit{tag}.txt`.
Without `--tag` they overwrite `score.json` / `preview.wav`.

## Score JSON (list of lines -> `syllables`)
Line: `id, role, text, syllables`. Syllable: `t` (text, "~" = melisma tail), `note` (MIDI,
tonic D4=62), `start_s`, `dur_s`, `vol_db` (-30..-3), `style` (normal/hold/chant/shout),
optional `gate`, `glide_from`, `bend_start_st`, `bend_end_st`, `vib_cents`, `vib_delay`,
`shape` (swell/fade), `breath`, `detune_cents`, `tricks`, `speed` (level 1-4). delivery.py also adds
`word, wid, sidx, nsy` (needed by sing_voice). `start_s` is absolute (not recomputed).
Schema 2 (2026-12-06): line key `schema: 2`; Tamil notes also get `length` (kuril/nedil), `coda`,
`coda_type` (sonorant/stop/null), `weight` (heavy/light), `rom` (romanized; used as MIDI lyric).

## Markup (delivery.py, sing_voice.py, marked_X.txt)
`love~~` drag · `fa*4` fast repeat · `word^` loud · `word_` soft · `|` pause ·
`[slow] [fast] [soft] [loud] [whisper]` at line start · `looove` = drag.
`--auto off` = only manual markup.

## Commands
```
py make_song.py --lyrics japan.txt --bpm 90 [--scale minor|major|pentatonic] [--seed N] [--tag _x]
                [--beat pop|ballad|none] [--no-backing] [--stems] [--plain] [--off vibrato,scoop]
py delivery.py  --lyrics sing.txt --bpm 80 --tag _s1 [--auto on|off] [--backing] [--beat ...]
py sing_voice.py --list-voices
py sing_voice.py --lyrics sing.txt --bpm 80 --tag _v1 [--engine edge|sapi|espeak] [--voice NAME]
                 (default edge; voice = --voice > EDGE_VOICE in .env > en-US-JennyNeural)
                 [--shift N] [--depth 0.7] [--backing] [--auto off] [--shifter auto|vocoder|world]
py delivery.py / sing_world.py ... [--dump-syllables] [--heavy-coda-hold | --no-heavy-coda-hold]
py sing_world.py --lyrics tests\data\tamil_one.txt --voice ta-IN-PallaviNeural --octave 0 --tag _ta1
py sing_world.py ... [--expression on|off] [--gamaka] [--expr-config expression.json] [--onset-fix on|off]
                 (off = byte-identical old output; golden in tests\data\expr_off_golden.json)
py fit_template.py --list
py fit_template.py --lyrics sing.txt [--template auto|ballad|...] [--sing] --tag _f1
py fit_template.py --markup-to-plan marked_f1.txt      (writes plan_from_markup.json)
.venv311\Scripts\python.exe -m lyricsmith.main ...      (same flags as sing_world.py)
py sing_world.py ... --renderer svc [--svc-ref voices\me_ref.wav | --voice-name NAME] [--svc-semitone N]
                 [--svc-engine seed-vc|soulx] [--svc-quality fast|balanced|best]
                 (presets in lyricsmith\svc_settings.py: balanced = s25_c0.9_k2 DEFAULT; single values:
                  --svc-steps N --svc-cfg X --svc-chunk-lines K; old default = 15 / 0.7 / 1)
                 [--svc-seed 1234] [--no-asr-retry] [--svc-asr-max X]
                 (worker checks each line with whisper-small on CPU; WER > 0.25 en / CER > 0.60 ta ->
                  that line once more with the next preset's steps, kept only if clearer; result.json asr{})
                 (always prints "svc pitch gap" (lyricsmith\pitch_gap.py); --auto-pitch applies it,
                  with --backing only whole octaves so the voice stays in key)
                 [--svc-fp16 on|off] [--no-cache] (chunk cache out\cache\svc, key = samples + ref audio +
                  settings + chunk seed) [--svc-job-only] (dry vocal + job.json only, for sweeps)
py sing_world.py ... [--tamil-preset auto|on|off] [--stretch-cap N] [--svc-pitch-match on|off]
                 [--source-voice auto|off] [--onset-blend 0..1] [--clarity-mix 0..0.3]
                 (Tamil preset auto: octave 0, expression off, bpm 80, stretch cap 2, onset blend 0.4,
                  clarity mix 0.15; typed flags win. Tamil clarity = clarity_loss vs WORLD, eval:
                  .venv_svs\Scripts\python.exe tools\eval_svc.py --compare WORLD.wav SVC.wav --score S --asr-model medium)
py delivery.py / sing_world.py ... [--speed-source rules|learned|auto] [--patterns-db patterns.db]
                 (default rules; learned = numpy k-NN lyricsmith\speed_model.py on patterns.db from
                  .venv311\Scripts\python.exe tools\extract_patterns.py --in FOLDER  (YOUR UltraStar/.mid/.kar))
.venv_svs\Scripts\python.exe tools\bench_svc.py --song en_svc --score out\full\score_en_svc.json
                 (fp16/fp32 x steps 15/20/25 -> out\eval\speed.md)
.venv311\Scripts\python.exe tools\sweep_svc.py prep --song tests\data\en_50.txt   (then prints the run
                 command + time estimate; run --seeds 1,2,3; report = mean ± SD)
.venv311\Scripts\python.exe tools\doctor.py [--skip-env] [--skip-gpu]   (OK/WARN/FIX + fix command)
                 [--svc-server auto|start|off]
                 (--voice-name = voices\NAME_ref.wav; warns + suggests a shift if the ref's pitch centre
                  is > 5 st from the song's. Worker converts ONE CHUNK PER LINE, models loaded once,
                  prints time per line + total + peak VRAM; OOM -> fewer steps -> shorter chunks -> CPU.
                  Line chunks overlap and are joined with an equal-power crossfade; pauses where the
                  WORLD vocal is silent >= 150 ms are silenced in the SVC vocal (pause_gate).
                  --svc-server start = keep a worker alive (models stay loaded ~80-120 s saved per
                  render, exits 30 min after the last job; state out\svc_work\server\alive.json;
                  stop: .venv_svs\Scripts\python.exe workers\svc_worker.py --stop). auto = use it if running)
                 (.env: SVS_PYTHON, SEEDVC_DIR, SVC_REF_WAV; missing setup = warning + WORLD vocal)
.venv311\Scripts\python.exe tools\check_golden.py      (SAME / DIFFERENT; run after every refactor step)
.venv311\Scripts\python.exe docs\build_how_it_works.py (owner explainer docs\HOW_IT_WORKS.md -> .pdf, reuses build_guide)
.venv311\Scripts\python.exe docs\build_guide.py        (guide md -> PDF v3.10; numbers from out\ -> docs\guide_numbers.json;
                 tables flags/tools/tests/decisions/code files generated by docs\guide_gen.py; old PDF -> _prev.pdf)
.venv311\Scripts\python.exe docs\check_guide.py [--tests] [--no-dry]   (docs vs code: flag table = --help, doc flags exist,
                 guide commands checked or marked "not run", refs, empty cells; --tests = all tests both venvs + golden)
.venv311\Scripts\python.exe tools\ab_pack.py --final-set --force-fresh --lyrics tests\data\ta_40.txt --lines 8 --voice-name test2 --tag final_ta --voice ta-IN-PallaviNeural [--strict-dups]
.venv311\Scripts\python.exe tools\diag_voice.py --packs final_ta final_en [--spk]
.venv311\Scripts\python.exe tools\extract_pattern.py --hand patterns\demo_ta.pat -o patterns\demo_ta.json
.venv311\Scripts\python.exe tools\show_pattern.py patterns\demo_ta.json      (lyric_shape.py patterns\demo.json [--check L])
.venv311\Scripts\python.exe fit_template.py --lyrics tests\data\test_ta8.txt --pattern patterns\demo_ta.json --tag _px1 --sing
.venv311\Scripts\python.exe tools\ab_pack.py --transfer-set --force-fresh --strict-dups --voice-name test2 --tag pattern_xfer
.venv311\Scripts\python.exe tools\check_recording.py input_voice_data\FILE.wav [--json]
.venv311\Scripts\python.exe tools\ab_pack.py --lyrics tests\data\ta_40.txt --lines 8 --voice-name test2 --tag ab_ta --voice ta-IN-PallaviNeural
                 [--reuse] [any sing_world flag]  (Tamil needs --voice ta-IN-...: the preset does not pick
                  a Tamil voice; English voice + Tamil text -> SAPI fallback -> pyworld crash 0xC0000374)
.venv311\Scripts\python.exe tools\prepare_voice.py --in input_voice_data\FILE --name NAME [--demucs] [--no-spk-pick]
                 (prints a quality report: clipping/noise/SNR/length/voice share + fix advice -> info.json
                  quality{}; reference = candidate most like the others by CAMPPlus via tools\spk_pick.py)
.venv_svs\Scripts\python.exe tools\eval_svc.py --tag T --job out\svc_work\X\job.json --score out\full\score_X.json
                 [--job .. --score ..] [--extra voices\NAME_candidates\2.wav] [--ref WAV] [--lang auto|en|ta]
                 (stop the SVC server first to free VRAM) [--sweep out\sweep\SONG = every setting's job.json]
.venv_svs\Scripts\python.exe tools\sweep_svc.py run --song en_svc [--only s15_c0.5_k1,...]   (steps x cfg x lines/chunk)
.venv311\Scripts\python.exe tools\sweep_svc.py gate --song en_svc     (pause gate -> svc_gated.wav)
.venv311\Scripts\python.exe tools\sweep_svc.py report --song en_svc   (rank -> out\eval\sweep_en_svc.md)
                 (worker job keys cfg_rate / length_adjust; defaults 0.7 / 1.0 = old behaviour)
.venv311\Scripts\python.exe -m lyricsmith.template_engine.analyze refs\X.wav -o templates\X.template.json
.venv311\Scripts\python.exe -m lyricsmith.template_engine.fit --template templates\X.template.json --lyrics songs\my.txt -o score.json
.venv311\Scripts\python.exe sing_world.py --lyrics my.txt --template templates\X.template.json [--layout compact|full]
                 (-m needs the project folder as cwd or on PYTHONPATH)
```
Audit tip: run from a scratch folder with full script paths so committed outputs are not overwritten.

## Rules
- Small changes. Run the sample commands after every change and show output.
- Never break or rename existing CLI flags; only add new ones.
- Prefer numpy/scipy. Before any other library, check it installs on Python 3.14 Windows and say so.
- No admin rights. API keys only from environment variables (e.g. `ELEVENLABS_API_KEY`).
- Never commit audio files, zips, or keys. No scraping copyrighted lyrics/audio; check and
  report every dataset license.
- At end of each task: what changed, files touched, exact test commands, what was uncertain.
- After any code change, update PROJECT_SCAN.txt (sections affected + CHANGELOG). Keep it the
  single source of truth.

## Known issues
Audit 2026-12-04 issues 1-4 and 6-11 were fixed on 2026-12-05 (details: FIX_REPORT.txt).
Still open:
- sing_voice.py (old renderer): one voice + pitch pull + caps (2026-12-06). On 3.14 still a
  phase vocoder (pyworld has no 3.14 wheel); in .venv311 it uses WORLD per clip.
  ~20 syllables per song hit the +-4 st cap (melody + speech-pitch pull add up).
- Tamil: aksharas + hold rules done (v0); open grammar questions in TODO_TAMIL.md. No `--mood`. No plan -> markup converter.
- Old git commits still contain .wav/.zip files (needs a history rewrite to remove).
- sing_world "note life" (drift/shimmer) effect is not measurable yet; judged by ear.
- parse() now returns (role, text, stanza, k_in_stanza); use make_song.line_info() to read it.

## Roadmap
1. Audit + CLAUDE.md — done
2. Hygiene: requirements.txt, README, tests — done (2026-12-05)
3. Edit loop: `--score score.json`, recompute start_s, CSV export/import
4. Stanza pause (done) + `--mood`
5. learn_templates.py from GTSinger (check license) -> templates.json
6. Tamil syllables, Tanglish helper, ta-IN edge voices
7. Optional ElevenLabs Music adapter

Later (NOT built yet):
- `input_voice_data/` (git-ignored, test only, never commit/print) = singer audio for SVC tests.
  The same files will later feed extract_pattern.py (learn speed/drag patterns).
- Optional: convert the owner's own sung recording with Seed-VC to hear the quality ceiling.
