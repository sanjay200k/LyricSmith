# Models, voices and licences used by LyricSmith renderers

Rule: every model, voicebank and voice used by a renderer is listed here, with its source and
licence, BEFORE it is used. Commercial use is "not decided yet" (2026-12-08), so anything
non-commercial (NC) is marked clearly. Checked 2026-12-08 from the linked pages.

| Item | Used by | Source | Code licence | Weights licence | Commercial? | Status |
|---|---|---|---|---|---|---|
| edge-tts voices (Microsoft neural TTS) | world (all renderers start here) | https://github.com/rany2/edge-tts | GPL-3.0 (client) | Microsoft service terms | Unclear: unofficial client | in use |
| WORLD (pyworld) | world | https://github.com/JeremyCCHsu/Python-Wrapper-for-World-Vocoder | MIT (wrapper), WORLD: modified BSD | none | yes | in use |
| Seed-VC (seed-uvit-whisper-base, SVC, 44.1 kHz) | svc engine `seed-vc` | https://github.com/Plachtaa/seed-vc | GPL-3.0 (we call it as a separate process; its code is not copied) | not stated in README | UNKNOWN: check HF model card Plachta/Seed-VC before any commercial use | planned (POC); repo archived Nov 2025 |
| SoulX-Singer / SoulX-Singer-SVC | svc engine `soulx` | https://github.com/Soul-AILab/SoulX-Singer | Apache-2.0 | Apache-2.0 (README) | yes (Apache-2.0) | planned (POC) |
| RVC | possible later svc engine | https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI | MIT | base model: not stated | UNKNOWN | not used |
| DiffSinger | future svs | https://github.com/openvpi/DiffSinger | Apache-2.0 | per voicebank | per voicebank | not used |
| openvpi NSF-HiFiGAN vocoder | future svs | https://github.com/openvpi/vocoders/releases | AGPL-3.0 (repo) | CC BY-NC-SA 4.0 | **NO (NC)** | not used |

## Target voice for SVC
- Only the user's OWN voice (`voices/me_ref.wav`, git-ignored, never committed). No cloning of
  other singers without their written permission.
