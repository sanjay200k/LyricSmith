"""Renderer interface: every singing-voice renderer turns a score into a DRY mono vocal.

One interface for all renderers (world, svc, svs):
    r = get_renderer("svc")
    ok, why = r.available()
    y = r.render_array(score, voice, octave=-1, formant=0.0, seed=1, expr=None, onset_fix=True)
    r.render(score, "dry.wav", voice, **same_opts)          # same, written to a file

Output is always mono float at 44.1 kHz (audio_mixer.SR), peak about 0.9, BEFORE the vocal
chain (EQ, de-ess, compressor, reverb). Post-processing stays in lyricsmith.main.
"""
from lyricsmith.audio_mixer import SR


class RenderError(RuntimeError):
    """A renderer could not produce audio (bad setup, worker failed)."""


class Renderer:
    name = "base"

    def available(self):
        """(ok, reason). ok=False means render_array will fall back or fail; reason says why."""
        return True, ""

    def render_array(self, score, voice, **opts):
        """Score -> dry mono numpy array at SR. Must be overridden."""
        raise NotImplementedError

    def render(self, score, out_wav, voice, **opts):
        """Score -> dry mono 24-bit WAV at SR (the file contract shared by all renderers)."""
        from lyricsmith.renderers.job import write_wav_mono
        write_wav_mono(out_wav, self.render_array(score, voice, **opts), SR)
