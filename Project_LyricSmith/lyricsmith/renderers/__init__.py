"""Singing-voice renderers behind one interface (see base.py).

    world : edge-tts + WORLD (default, unchanged output)
    svc   : WORLD vocal + singing voice conversion in a separate venv (.venv_svs)
    svs   : real singing model (placeholder until Phase 5b; falls back to world)
"""
from lyricsmith.renderers.base import Renderer, RenderError

NAMES = ("world", "svc", "svs")


def get_renderer(name, **kw):
    """Make a renderer by name. kw go to its constructor (svc: ref_wav, engine, steps, ...)."""
    if name == "world":
        from lyricsmith.renderers.world import WorldRenderer
        return WorldRenderer(**kw)
    if name == "svc":
        from lyricsmith.renderers.svc import SvcRenderer
        return SvcRenderer(**kw)
    if name == "svs":
        from lyricsmith.renderers.svs import SvsRenderer
        return SvsRenderer(**kw)
    raise ValueError(f"unknown renderer {name!r}; choose from {', '.join(NAMES)}")


__all__ = ["Renderer", "RenderError", "NAMES", "get_renderer"]
