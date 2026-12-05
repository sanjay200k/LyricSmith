"""Measure a sung wav against its score (for A/B tests).

   .venv311\\Scripts\\python.exe eval_voice.py sing_world_w1.wav score_w1.json [--octave -1]

Prints: median pitch error (cents) vs score, the same after removing one global
offset (fair for the old renderer, whose key is the TTS speaking pitch),
% voiced frames inside sung notes, sample peak dBFS, true peak dBTP (4x oversampled),
BS.1770 LUFS. --frames bright,little also prints onset/core/coda frame counts
(source -> output) from the CURRENT sing_world renderer.
"""
import argparse, json, wave
import numpy as np
import pyworld as pw
from scipy import signal
import sing_world as sw

EV_SR = 16000            # analyse at 16 kHz (faster, same pitch)


def read_wav(path):
    with wave.open(path) as w:
        ch, sw_, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw_ == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8)
             | (b[:, 2].astype(np.int8).astype(np.int32) << 16)) / 2 ** 23
    else:
        x = np.frombuffer(raw, {1: np.uint8, 2: np.int16, 4: np.int32}[sw_]).astype(float)
        x = (x - 128) / 128 if sw_ == 1 else x / 2 ** (8 * sw_ - 1)
    return x.reshape(-1, ch).T, sr


def evaluate(path, score_path, octave):
    st, sr = read_wav(path)
    peak = 20 * np.log10(np.abs(st).max() + 1e-12)
    tpk = sw.true_peak_db(st)
    loud = sw.lufs(st, sr)
    x = signal.resample_poly(st.mean(axis=0), EV_SR, sr) if sr != EV_SR else st.mean(axis=0)
    x = np.ascontiguousarray(x, dtype=np.float64)
    f0, t = pw.harvest(x, EV_SR, f0_floor=60.0, f0_ceil=800.0, frame_period=5.0)
    with open(score_path, encoding="utf-8") as f:
        score = json.load(f)
    errs, vcount, ncount = [], 0, 0
    for l in score:
        for e in l["syllables"]:
            s, d = e["start_s"], e["dur_s"]
            snd = d * e.get("gate", 1.0)
            a, b = int(s * 200), int((s + snd) * 200)
            vcount += (f0[a:b] > 0).sum(); ncount += max(0, min(b, len(f0)) - a)
            m0, m1 = int((s + 0.3 * snd) * 200), int((s + 0.85 * snd) * 200)
            fv = f0[m0:m1]; fv = fv[fv > 0]
            if len(fv) < 3:
                continue
            target = e["note"] + 12 * octave + e.get("detune_cents", 0) / 100
            errs.append(1200 * np.log2(np.median(fv) / sw.ms.midi_hz(target)))
    errs = np.array(errs)
    off = np.median(errs) if len(errs) else 0.0
    return dict(file=path, notes_measured=len(errs),
                pitch_err_cents=float(np.median(np.abs(errs))) if len(errs) else float("nan"),
                pitch_err_offset_removed=float(np.median(np.abs(errs - off))) if len(errs) else float("nan"),
                global_offset_cents=float(off),
                voiced_pct=100.0 * vcount / max(1, ncount), peak_dbfs=float(peak),
                true_peak_dbtp=tpk, lufs=float(loud))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("score")
    ap.add_argument("--octave", type=int, default=-1, help="octave the renderer used")
    ap.add_argument("--frames", default="", help="words for a frame report, e.g. bright,little")
    ap.add_argument("--voice", default=sw.VOICE)
    a = ap.parse_args()
    r = evaluate(a.wav, a.score, a.octave)
    print(f"{r['file']}: notes={r['notes_measured']} | pitch err median {r['pitch_err_cents']:.1f} c"
          f" (offset-removed {r['pitch_err_offset_removed']:.1f} c, global offset {r['global_offset_cents']:+.0f} c)"
          f" | voiced {r['voiced_pct']:.0f}% | peak {r['peak_dbfs']:.1f} dBFS"
          f" | true peak {r['true_peak_dbtp']:.1f} dBTP | {r['lufs']:.1f} LUFS")
    if a.frames:
        with open(a.score, encoding="utf-8") as f:
            sc = json.load(f)
        for d in sw.frame_report(sc, a.voice, a.octave, a.frames.split(",")):
            print(f"  {d['word']:8} {d['t']:6} onset/core/coda frames: source {tuple(map(int, d['src']))}"
                  f" -> output {tuple(map(int, d['out']))}  (1 frame = 5 ms)")
