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
| 2026-12-09 | 4 | Cache key hashes the reference AUDIO (decoded samples + rate), not the file bytes | libsndfile writes a timestamped PEAK chunk into float WAVs: same audio saved twice = different bytes = needless misses | `CACHE_VERSION` in the worker |
| 2026-12-09 | 4 | Only full-quality chunks are cached (no OOM step cut / split / CPU fallback) | a degraded take must not be reused when the GPU has room next time | - |
| 2026-12-09 | 4 | Cache on by default for renders, off for sweeps / benchmark | renders repeat lines while you edit; sweeps and benchmarks must measure real conversions | `--no-cache` |
| 2026-12-09 | 5 | Test set voices: en-US-GuyNeural -1, en-IN-PrabhatNeural -1 (Tanglish), ta-IN-PallaviNeural 0 | same voices as the 2026-12-09 en_svc / ta_svc runs; an Indian-English voice reads Tanglish words more naturally | `sweep_svc.py prep --voice V --octave N` |
| 2026-12-09 | 5 | Test-set sweep = 3 presets + old default x seeds 1,2,3 | mean ± SD answers "is the difference real or seed noise" | `--only`, `--seeds` |
| 2026-12-09 | 6 | Speed model = numpy k-NN (k 7) on 8 syllable features, labels from duration relative to the song median (< 0.7 fast, < 1.25 normal, < 2 slow, else hold) | numpy only (project rule), explainable, works with little data; relative labels ignore tempo and file units; gradient boosting needs sklearn and more data | `--speed-source rules` (default) |
| 2026-12-09 | 6 | Learned mode keeps repeats (word*N) and [slow]/[fast] tags as rules | they are the writer's explicit markup, not a guess | - |
| 2026-12-09 | 6 | Default `--speed-source rules` until the owner confirms on real data | only a 3-song fixture exists; no real accuracy yet | `--speed-source learned|auto` |
| 2026-12-09 | 1 | Presets live in a stdlib-only module `lyricsmith/svc_settings.py` | the sweep and worker run in `.venv_svs` and must not import scipy via the renderer package | - |
| 2026-12-09 | v3.3-1 | Tamil clarity is judged by clarity_loss = SVC CER - WORLD CER (same line, same whisper), not absolute CER | measured: WORLD tamilB (clear by ear) CER 0.623 small / 0.537 medium, raw TTS 0.220 / 0.121: whisper cannot read Tamil singing well, only the difference means something | `--svc-asr-max X` = old absolute mode |
| 2026-12-09 | v3.3-1 | Worker retry stays on whisper-small (CPU); eval uses whisper-medium for Tamil (approved download ~1.5 GB) | medium is ~3x slower on CPU per line; in the retry only the difference to the WORLD line matters | job key `asr_model`, `eval_svc --asr-model` |
| 2026-12-09 | v3.3-1 | Per-line error capped at 1.0 for means and loss; retry skipped when the WORLD line itself has CER > 0.85 | one whisper repetition loop scored CER 7.3 and swamped the mean; a garbage baseline says nothing about SVC | `ERR_CAP`, `BASE_BAD` |
| 2026-12-09 | v3.3-2 | Pitch match on by default: octave first, semitones only without backing, never a shift back after SVC | an octave keeps the key and moves the voice into the reference range; a shift back could only land within 4 st when the octave already does, so a second WORLD pitch pass (artefacts) is never useful | `--svc-pitch-match off` or `--svc-semitone N` |
| 2026-12-09 | v3.3-2 | `--source-voice auto` is opt-in; TTS gender by reference centre below/above MIDI 60 | changes the voice colour of the WORLD stage, so the owner should choose it | `--source-voice off` (default) |
| 2026-12-09 | v3.3-3 | Consonant onsets by signal (energy + zero-crossing) around score word starts, not from the WORLD plan | the renderer throws the plan away; re-planning would duplicate code; a 30 ms fallback keeps it safe | `--onset-blend 0` |
| 2026-12-09 | v3.3-4 | Tamil preset applies to every renderer (owner's choice); golden passes `--tamil-preset off` | the same Tamil settings help the WORLD render too; golden must stay the old path | `--tamil-preset off` |
| 2026-12-09 | v3.3-4 | Stretch cap = slower edge-tts (rate) instead of capping vowel length | a cap on the vowel would leave gaps or need vowel loops; slower speech gives longer natural vowels | `--stretch-cap 0` |

