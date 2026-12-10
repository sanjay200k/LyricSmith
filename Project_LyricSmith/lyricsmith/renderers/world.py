"""WORLD renderer: the existing edge-tts + WORLD path (vocal_renderer.render_world), unchanged.

render_array returns exactly what render_world returns, so output stays byte-identical
(tools/check_golden.py must still print SAME).
"""
from lyricsmith.renderers.base import Renderer


class WorldRenderer(Renderer):
    name = "world"

    def __init__(self, render_fn=None):
        self._fn = render_fn              # tests pass a fake; None = the real render_world

    def available(self):
        if self._fn is not None:
            return True, ""
        try:
            import pyworld  # noqa: F401
        except ImportError:
            return False, "pyworld not installed (use .venv311)"
        return True, ""

    def render_array(self, score, voice, octave=-1, formant=0.0, seed=1, expr=None, onset_fix=True,
                     stretch_cap=None, geminate_fix=False, capture=None, **_):
        fn = self._fn
        if fn is None:
            from lyricsmith.vocal_renderer import render_world   # imports pyworld: only when used
            fn = render_world
        kw = {"stretch_cap": stretch_cap} if stretch_cap else {}   # unset = the exact old call
        if geminate_fix:
            kw["geminate_fix"] = True
        if capture is not None:
            kw["capture"] = capture
        return fn(score, voice, octave, formant, seed, expr, onset_fix=onset_fix, **kw)
