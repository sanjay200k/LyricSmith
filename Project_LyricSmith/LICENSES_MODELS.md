# Models, voices and licences used by LyricSmith renderers

Rule: every model, voicebank and voice used by a renderer is listed here, with its source and
licence, BEFORE it is used. Commercial use is "not decided yet" (2026-12-08), so anything
non-commercial (NC) is marked clearly. Checked 2026-12-08 from the linked pages.

| Item | Used by | Source | Code licence | Weights licence | Commercial? | Status |
|---|---|---|---|---|---|---|
| edge-tts voices (Microsoft neural TTS) | world (all renderers start here) | https://github.com/rany2/edge-tts | GPL-3.0 (client) | Microsoft service terms | Unclear: unofficial client | in use |
| WORLD (pyworld) | world | https://github.com/JeremyCCHsu/Python-Wrapper-for-World-Vocoder | MIT (wrapper), WORLD: modified BSD | none | yes | in use |
| Seed-VC code (v1 inference.py) | svc engine `seed-vc` | https://github.com/Plachtaa/seed-vc (LICENSE file = GPL-3.0, checked in the clone external/seed-vc) | GPL-3.0. workers/svc_worker.py IMPORTS inference.py in .venv_svs (nothing copied). Private use OK; if svc_worker.py is ever distributed it must be GPL-3.0 too | - | GPL allows commercial use, but see weights + training data | installed 2026-12-08 (external/seed-vc, git-ignored) |
| Seed-VC SVC weights `DiT_seed_v2_uvit_whisper_base_f0_44k_bigvgan_pruned_ft_ema_v2.pth` (782 MB) | svc | https://huggingface.co/Plachta/Seed-VC | - | HF repo tag: GPL-3.0 | UNCLEAR: training data licences are not listed; treat as **test only / non-commercial until checked** | downloaded on first run to external/seed-vc/checkpoints |
| openai/whisper-small (922 MB, encoder used as content features) | svc (Seed-VC) | https://huggingface.co/openai/whisper-small | - | Apache-2.0 | yes | downloaded on first run |
| nvidia/bigvgan_v2_44khz_128band_512x (466 MB vocoder) | svc (Seed-VC) | https://huggingface.co/nvidia/bigvgan_v2_44khz_128band_512x | MIT | MIT (HF tag) | yes (check NVIDIA card) | downloaded on first run |
| RMVPE `rmvpe.pt` (172 MB pitch extractor) | svc (Seed-VC) | https://huggingface.co/lj1995/VoiceConversionWebUI | - | MIT (HF tag) | yes | downloaded on first run |
| CAMPPlus `campplus_cn_common.bin` (26 MB speaker embedding) | svc (Seed-VC) | https://huggingface.co/funasr/campplus | - | Apache-2.0 | yes | downloaded on first run |
| torch 2.4.1+cu121 / torchaudio | .venv_svs only | https://pytorch.org | BSD-3 / BSD-2 | - | yes | installed 2026-12-08 |
| SoulX-Singer / SoulX-Singer-SVC | svc engine `soulx` | https://github.com/Soul-AILab/SoulX-Singer | Apache-2.0 | Apache-2.0 (README) | yes (Apache-2.0) | planned (POC) |
| RVC | possible later svc engine | https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI | MIT | base model: not stated | UNKNOWN | not used |
| DiffSinger | future svs | https://github.com/openvpi/DiffSinger | Apache-2.0 | per voicebank | per voicebank | not used |
| openvpi NSF-HiFiGAN vocoder | future svs | https://github.com/openvpi/vocoders/releases | AGPL-3.0 (repo) | CC BY-NC-SA 4.0 | **NO (NC)** | not used |

## Target voice for SVC
- Only the user's OWN voice (`voices/me_ref.wav`, git-ignored, never committed). No cloning of
  other singers without their written permission.
- 2026-12-08 test exception: `voices/test2_ref.wav` (from input_voice_data/song1.mp3), licence
  UNKNOWN. Local A/B test only (out/ab/). Outputs made with it must NOT be published or shared.
