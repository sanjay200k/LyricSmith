"""SVC renderer: WORLD vocal first, then singing voice conversion to a target voice.

Why: the WORLD vocal keeps the speaking voice's timbre (spectral envelope copied from TTS,
vocal_renderer.synth_line). An SVC model trained on singing re-creates the audio with a
singing timbre and a neural vocoder, while keeping our f0 (melody) and timing.
It does NOT change articulation (consonants and vowel shapes still come from the TTS).

Steps:
 1. WorldRenderer -> dry vocal (same as --renderer world)
 2. write dry.wav, job.json in out/svc_work/<tag>/
 3. <SVS_PYTHON> workers/svc_worker.py job.json  (separate venv; torch lives only there)
 4. read the converted wav, resample to 44.1 kHz, pad/cut to the dry length, peak 0.9
Any failure: warning + the plain WORLD vocal (the pipeline never breaks).

Settings (flag > env/.env): --svc-ref / SVC_REF_WAV (a recording of YOUR voice, 10-30 s),
--svc-engine seed-vc|soulx, --svc-steps, SVS_PYTHON, SEEDVC_DIR, SOULX_DIR.
"""
import os
import numpy as np

from lyricsmith.audio_mixer import SR, warn
from lyricsmith.renderers.base import Renderer
from lyricsmith.renderers.world import WorldRenderer
from lyricsmith.renderers import job as jb

ENGINES = ("seed-vc", "soulx")


class SvcRenderer(Renderer):
    name = "svc"

    def __init__(self, ref_wav=None, engine="seed-vc", steps=30, semitone=0, workdir=None,
                 world=None, runner=None, keep_dry=True):
        if engine not in ENGINES:
            raise ValueError(f"unknown SVC engine {engine!r}; choose from {', '.join(ENGINES)}")
        jb.load_env()
        self.ref_wav = ref_wav or os.environ.get("SVC_REF_WAV")
        self.engine, self.steps, self.semitone = engine, int(steps), float(semitone)
        self.workdir = workdir or os.path.join(jb.ROOT, "out", "svc_work")
        self.world = world or WorldRenderer()
        self.runner = runner or jb.run_worker
        self.keep_dry = keep_dry
        self.last = {}                    # last result (tests / reports)

    def available(self):
        if self.runner is jb.run_worker and not jb.svs_python():
            return False, "no SVC venv: set SVS_PYTHON or create .venv_svs"
        if not self.ref_wav:
            return False, "no reference voice: pass --svc-ref or set SVC_REF_WAV"
        if not os.path.isfile(self.ref_wav):
            return False, f"reference voice not found: {self.ref_wav}"
        return True, ""

    def job(self, in_wav, out_wav):
        """The job.json contract read by workers/svc_worker.py."""
        return {"task": "svc", "engine": self.engine, "in_wav": os.path.abspath(in_wav),
                "out_wav": os.path.abspath(out_wav), "ref_wav": os.path.abspath(self.ref_wav),
                "f0_condition": True, "auto_f0_adjust": False, "semitone": self.semitone,
                "steps": self.steps, "sr_hint": SR}

    def render_array(self, score, voice, tag="", **opts):
        dry = self.world.render_array(score, voice, **opts)
        ok, why = self.available()
        if not ok:
            warn(f"--renderer svc: {why}; using the WORLD vocal")
            self.last = {"ok": False, "error": why}
            return dry
        wd = os.path.join(self.workdir, tag.strip("_") or "default")
        os.makedirs(wd, exist_ok=True)
        in_wav, out_wav = os.path.join(wd, "dry_world.wav"), os.path.join(wd, "svc_out.wav")
        if os.path.exists(out_wav):
            os.remove(out_wav)                                   # never reuse an old result
        jb.write_wav_mono(in_wav, dry, SR)
        print(f"SVC ({self.engine}, {self.steps} steps) on the WORLD vocal, wait...")
        res = self.runner("svc_worker.py", self.job(in_wav, out_wav), wd)
        self.last = res
        if not res.get("ok") or not os.path.isfile(out_wav):
            warn(f"--renderer svc failed ({res.get('error', 'no output')}); using the WORLD vocal")
            return dry
        y, sr = jb.read_wav_mono(out_wav)
        y = jb.fit_length(jb.resample(y, sr, SR), len(dry))
        peak = np.abs(y).max()
        if not np.isfinite(peak) or peak < 1e-6:
            warn("--renderer svc: converted vocal is silent/invalid; using the WORLD vocal")
            return dry
        print(f"SVC done in {res.get('seconds', '?')} s ({res.get('model', self.engine)})")
        if not self.keep_dry:
            os.remove(in_wav)
        return y / peak * 0.9
