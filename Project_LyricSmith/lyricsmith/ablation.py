"""Ablation variants: find WHY the WORLD voice sounds robotic (tools/ab_pack.py --ablation).

Each variant changes ONE thing against B (the current WORLD render of the line):
  A_tts      raw TTS speech (natural reference)
  B_world    WORLD as rendered today (same voice / octave / stretch cap / expression as the render)
  C_notes    speech timing kept, speech pitch replaced by the notes   -> pitch flattening alone
  D_speechf0 stretched to the notes, ORIGINAL speech pitch kept       -> stretch + vocoder alone
  E_resynth  WORLD analyse -> synthesize, nothing changed               -> vocoder artefacts alone
  F_light    B + light expression (scoop, drift, vibrato only)          -> does pitch life help?
  G_svc      SVC final (sliced from an existing render)
Render-only: nothing here is used by sing_world unless asked. Needs pyworld (.venv311).
"""
import os
import numpy as np
import pyworld as pw

import expression as xp
from lyricsmith import vocal_renderer as vr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIGHT_CONFIG = os.path.join(ROOT, "tools", "expr_light.json")
VARIANTS = [("A_tts", "A raw TTS"), ("B_world", "B WORLD now"),
            ("C_notes", "C notes on speech timing"), ("D_speechf0", "D stretch, speech pitch"),
            ("E_resynth", "E WORLD resynth only"), ("F_light", "F B + light expression"),
            ("G_svc", "G SVC final")]


def _tts(line, voice, cap):
    words = vr.line_words(line)
    syls = [e for _, sy in words for e in sy]
    x, marks, key = vr.tts_for_line(" ".join(w for w, _ in words), voice, syls, cap)
    return words, syls, x, marks, key


def tts(line, voice, cap):
    return _tts(line, voice, cap)[2]


def resynth(line, voice, cap):
    """E: the TTS line through WORLD with no change at all."""
    _, _, x, _, key = _tts(line, voice, cap)
    f0, sp, ap = vr.analyse(x, key)
    return pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap),
                         vr.SR, vr.FP)


def speech_segments(words, f0s, sp, ap, marks, n_samples):
    """-> (offs, cores) per syllable on the SPEECH timeline (frames), same cuts as plan_line."""
    F = vr.features(f0s, sp, ap)
    spans = vr.snap_spans(vr.align_words(marks, [w for w, _ in words], n_samples / vr.SR), F["en"])
    offs, cores = [], []
    for (w, sy), (ws, we) in zip(words, spans):
        a = int(ws * vr.FPS)
        b = min(len(f0s), max(int(np.ceil(we * vr.FPS)), a + 3 * len(sy)))
        for e, (s0, v0, v1, s1) in zip(sy, vr.split_syllables(a, b, [s.get("rom", s["t"]) for s in sy], F)):
            offs.append(int(s0))
            cores.append((int(v0), int(max(v1, v0 + 1))))
    return offs, cores


def notes_on_speech(line, voice, octave, cap, rng, expr=None):
    """C: speech timing + spectrum untouched; voiced frames get the note pitch curve."""
    words, syls, x, marks, key = _tts(line, voice, cap)
    f0s, sp, ap = vr.analyse(x, key)
    offs, cores = speech_segments(words, f0s, sp, ap, marks, len(x))
    midi = vr.pitch_curve(syls, offs, cores, len(f0s), octave, rng, expr)
    f0 = np.where(f0s > 0, vr.midi_hz(midi), 0.0)
    return pw.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp), np.ascontiguousarray(ap),
                         vr.SR, vr.FP)


def world_line(line, voice, octave, cap, rng, expr=None, ablate=None):
    """B (ablate None), D (ablate 'speechpitch'), F (expr = light): one line, onset fix on."""
    P = vr.plan_line_fix(line, voice, octave, rng, expr, cap)
    if ablate:
        P["ablate"] = ablate
    y, _, _ = vr.synth_line(P, octave, 0.0, rng)
    return y


def make_expr(mode, seed=1, path=None):
    """'off' -> None; 'on' -> expression.json; 'light' -> tools/expr_light.json."""
    if mode == "off":
        return None
    cfg, _ = xp.load_config(path or (LIGHT_CONFIG if mode == "light" else xp.CONFIG))
    return xp.Expr(cfg, seed, False)


def line_fns(voice, octave, cap, b_expr="off", seed=1):
    """{variant: fn(line) -> (y, sr)} for A-F. Every call gets fresh seeded rngs, so each variant
    of a line starts from the same random state (differences come from the variant only)."""
    def rng():
        return np.random.default_rng(seed)

    def ex(mode):
        return make_expr(mode, seed)

    sr = vr.SR
    return {
        "A_tts": lambda ln: (tts(ln, voice, cap), sr),
        "B_world": lambda ln: (world_line(ln, voice, octave, cap, rng(), ex(b_expr)), sr),
        "C_notes": lambda ln: (notes_on_speech(ln, voice, octave, cap, rng(), ex(b_expr)), sr),
        "D_speechf0": lambda ln: (world_line(ln, voice, octave, cap, rng(), ex(b_expr), "speechpitch"), sr),
        "E_resynth": lambda ln: (resynth(ln, voice, cap), sr),
        "F_light": lambda ln: (world_line(ln, voice, octave, cap, rng(), ex("light")), sr),
    }
