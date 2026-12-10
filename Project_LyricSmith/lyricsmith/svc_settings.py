"""SVC quality presets and chunk grouping. Standard library only (used by the renderer in .venv311,
by tools/sweep_svc.py and by workers/svc_worker.py in .venv_svs).

Presets come from the 2026-12-09 sweep (guide 11.9): cfg 0.9 was best for both English and Tamil.
    fast     = s15_c0.9_k2  (15 diffusion steps, cfg 0.9, 2 lyric lines per chunk)
    balanced = s25_c0.9_k2  (default: 3rd English, best Tamil, ~half the time of "best")
    best     = s30_c0.9_k1  (best English WER, ~2x slower)
The old renderer default (s15_c0.7_k1) stays reachable with
    --svc-steps 15 --svc-cfg 0.7 --svc-chunk-lines 1
"""

SVC_PRESETS = {
    "fast": {"steps": 15, "cfg_rate": 0.9, "chunk_lines": 2},
    "balanced": {"steps": 25, "cfg_rate": 0.9, "chunk_lines": 2},
    "best": {"steps": 30, "cfg_rate": 0.9, "chunk_lines": 1},
}
QUALITIES = ("fast", "balanced", "best")
DEFAULT_QUALITY = "balanced"
DEFAULT_SEED = 1234
# fp32 on the GTX 1650 (2026-12-10, 8 Tamil lines, 25 steps): 115.5 s vs 379.4 s fp16, VRAM 2251 vs 2392 MB,
# same word metric (MFCC-DTW 5.463 vs 5.460). fp16 stays the default only for `best`.
FP16_DEFAULT = {"fast": False, "balanced": False, "best": True}


def default_fp16(quality=None):
    """--svc-fp16 not given -> fp16 for this quality preset (fast / balanced: fp32)."""
    return FP16_DEFAULT.get(quality or DEFAULT_QUALITY, True)


def setting_name(steps, cfg, k):
    return f"s{int(steps)}_c{float(cfg):.1f}_k{int(k)}"


def resolve_svc(quality=None, steps=None, cfg=None, chunk_lines=None):
    """preset (default balanced) with any explicit value winning -> dict steps/cfg_rate/chunk_lines/name."""
    q = quality or DEFAULT_QUALITY
    if q not in SVC_PRESETS:
        raise ValueError(f"unknown --svc-quality {q!r}; choose from {', '.join(QUALITIES)}")
    s = dict(SVC_PRESETS[q])
    if steps is not None:
        s["steps"] = int(steps)
    if cfg is not None:
        s["cfg_rate"] = float(cfg)
    if chunk_lines is not None:
        s["chunk_lines"] = max(1, int(chunk_lines))
    s["quality"] = q
    s["name"] = setting_name(s["steps"], s["cfg_rate"], s["chunk_lines"])
    return s


def next_quality(steps, chunk_lines):
    """settings for a clarity retry of ONE line: the next preset above the current steps, always
    one line per chunk. Already at/above 'best' -> best steps again (the caller changes the seed)."""
    for q in QUALITIES:
        p = SVC_PRESETS[q]
        if p["steps"] > steps:
            return {"steps": p["steps"], "chunk_lines": 1, "quality": q, "same_steps": False}
    return {"steps": max(int(steps), SVC_PRESETS["best"]["steps"]), "chunk_lines": 1, "quality": "best",
            "same_steps": True}


def group_chunks(chunks, k):
    """line chunks [[a, b], ...] -> one chunk per k lines: [a_first, b_last]."""
    if not chunks or k <= 1:
        return [list(c) for c in (chunks or [])]
    return [[g[0][0], max(c[1] for c in g)] for g in (chunks[i:i + k] for i in range(0, len(chunks), k))]


def chunk_lines_map(n_lines, k):
    """which line indices each grouped chunk holds (same grouping as group_chunks)."""
    k = max(1, int(k))
    return [list(range(i, min(i + k, n_lines))) for i in range(0, n_lines, k)]
