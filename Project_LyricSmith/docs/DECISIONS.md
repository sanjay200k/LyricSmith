# Decision log (v3.2 work, 2026-12-09 onward)

Choices made without asking, because they can be undone. Older decisions: guide chapter 21.
Phase 8 copies these rows into the guide.

| Date | Phase | Decision | Why | Undo |
|---|---|---|---|---|
| 2026-12-09 | 0 | `.mcp.json` is git-ignored, not committed (owner's choice) | machine-specific local IDE config | remove the line in `.gitignore` |
| 2026-12-09 | 1 | Default SVC = `balanced` = `s25_c0.9_k2` | sweep 11.9: 3rd English (WER 0.130, spk 0.736), best Tamil (CER 0.569), ~38-40 s/line vs ~73 s for `s30_c0.9_k1` | `--svc-quality best`, or `--svc-steps 15 --svc-cfg 0.7 --svc-chunk-lines 1` for the old default |
| 2026-12-09 | 1 | Presets live in a stdlib-only module `lyricsmith/svc_settings.py` | the sweep and worker run in `.venv_svs` and must not import scipy via the renderer package | - |
