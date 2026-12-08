"""SVS renderer (placeholder): a real singing model (DiffSinger ONNX voicebank) from the score.

Not built yet (plan Phase 5b: needs an English G2P, a voicebank and the ONNX chain in
.venv_svs). Until then it warns and returns the WORLD vocal, so --renderer svs never breaks.
"""
from lyricsmith.audio_mixer import warn
from lyricsmith.renderers.base import Renderer
from lyricsmith.renderers.world import WorldRenderer


class SvsRenderer(Renderer):
    name = "svs"

    def __init__(self, world=None):
        self.world = world or WorldRenderer()

    def available(self):
        return False, "SVS renderer not built yet (plan Phase 5b)"

    def render_array(self, score, voice, **opts):
        warn("--renderer svs: " + self.available()[1] + "; using the WORLD vocal")
        return self.world.render_array(score, voice, **opts)
