"""Is this recording good enough to become a singer voice? (PASS / FAIL + plain-English fixes)

  .venv311\\Scripts\\python.exe tools\\check_recording.py input_voice_data\\me_tamil.wav [--json]

Reports: peak dBFS, clipped frames %, noise floor, RMS of the singing, SNR, silence %, voice length,
sample rate, room echo hint. PASS needs all of:
  peak below -6 dBFS   0 % clipped frames   quiet room (noise floor <= -60 dBFS and SNR >= 25 dB)
  30-60 s of singing (after the silent ends are cut)
Sample rate under 44.1 kHz and a long echo tail are warnings only. Works in .venv311 and the old .venv
(numpy; pyworld or a numpy pitch tracker). Changes nothing; reads the file only.
"""
import argparse, json, math, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import prepare_voice as pv                                            # noqa: E402

LIMITS = {"peak_dbfs": -6.0, "clip_pct": 0.0, "noise_floor_dbfs": -60.0, "snr_db": 25.0,
          "min_s": 30.0, "max_s": 60.0, "min_sr": 44100, "echo_ms": 150.0}


def echo_ms(fdb, gate, hop_s=pv.HOP_S):
    """room echo hint: median time (ms) for the level to fall 20 dB once a phrase ends. Per voiced run:
    phrase level = median of its last 300 ms; the end = last frame within 3 dB of it; then count until
    the level is 23 dB under the phrase level. A dry room ~40-100 ms (frame length + the voice dying
    away); a bare, echoing room > 150 ms."""
    act = fdb > gate
    starts = np.flatnonzero(act[1:] & ~act[:-1]) + 1
    if act[0]:
        starts = np.concatenate([[0], starts])
    out = []
    for st in starts:
        en = st
        while en < len(act) and act[en]:
            en += 1
        if en - st < int(0.5 / hop_s):                   # too short to call a phrase
            continue
        lvl = float(np.median(fdb[max(st, en - int(0.3 / hop_s)):en]))
        near = np.flatnonzero(fdb[st:en] >= lvl - 3)
        if not len(near):
            continue
        e = st + int(near[-1])
        tail = fdb[e:e + int(1.5 / hop_s)]
        k = np.flatnonzero(tail < lvl - 23)
        if len(k):
            out.append(float(k[0]) * hop_s * 1000)
        else:                                            # never 23 dB down before the next phrase / the end:
            back = np.flatnonzero(tail[int(0.1 / hop_s):] >= lvl - 3)   # echo at least until the voice is back
            n = (int(back[0]) + int(0.1 / hop_s)) if len(back) else len(tail)
            if n * hop_s >= 0.2:
                out.append(n * hop_s * 1000)
    return float(np.median(out)) if out else None


def flat_tops(y, sr=pv.SR):
    """clipped frames: >= 3 samples in a row at full scale, OR at the file's own peak (a clipped take
    that was turned down later keeps its flat tops below 0 dBFS)."""
    c = pv.clip_frames(y, sr)
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0.05:
        c2 = pv.clip_frames(y, sr, thr=0.999 * peak)
        n = min(len(c), len(c2))
        c = c[:n] | c2[:n]
    return c


def analyse(y, sr_orig, sr=pv.SR):
    """y = mono float at pv.SR -> report dict (numbers, checks, ok, advice)."""
    fdb = pv.frame_db(y, sr)
    clip = flat_tops(y, sr)
    gate = max(-60.0, float(np.percentile(fdb, 95)) - 45)
    a, b = pv.trim_ends(fdb, gate)
    f0 = pv.f0_track(y, sr)
    n = min(len(fdb), len(f0), len(clip))
    fdb, f0, clip = fdb[:n], f0[:n], clip[:n]
    a, b = min(a, n), min(b, n)
    q = pv.quality_report(fdb[a:b], f0[a:b], clip[a:b], gate, (b - a) * pv.HOP_S)
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    act = fdb > gate
    rms = 10 * math.log10(float(np.mean(10 ** (fdb[act] / 10))) + 1e-20) if act.any() else -120.0
    r = {"length_total_s": round(len(y) / sr, 1), "voice_length_s": q["length_s"],
         "sample_rate": sr_orig, "peak_dbfs": round(20 * math.log10(peak + 1e-12), 1),
         "clip_pct": round(100 * float(np.mean(clip)), 2) if len(clip) else 0.0,
         "noise_floor_dbfs": q["noise_floor_dbfs"], "rms_dbfs": round(rms, 1), "snr_db": q["snr_db"],
         "silence_pct": round(100 * float(np.mean(~act)), 1) if len(act) else 100.0,
         "echo_ms": None}
    e = echo_ms(fdb, gate)
    r["echo_ms"] = None if e is None else round(e)
    L = LIMITS
    checks = {
        "peak below -6 dBFS": r["peak_dbfs"] < L["peak_dbfs"],
        "no clipped frames": r["clip_pct"] <= L["clip_pct"],
        "quiet room": r["noise_floor_dbfs"] <= L["noise_floor_dbfs"] and r["snr_db"] >= L["snr_db"],
        "30-60 s of singing": L["min_s"] <= r["voice_length_s"] <= L["max_s"],
    }
    fix = []
    if not checks["peak below -6 dBFS"] or not checks["no clipped frames"]:
        fix.append("Too loud: turn the mic / input gain down (Windows: Settings > System > Sound > Input > "
                   "volume about 60-70), or sit 20-30 cm from the mic. Loudest notes must stay under -6 dBFS.")
    if not checks["quiet room"]:
        fix.append("Too noisy: fan / AC / TV off, close the window, record in a small room with curtains, "
                   "bed or sofa (soft things stop noise and echo). Keep 10-20 cm from the mic.")
    if r["voice_length_s"] < L["min_s"]:
        fix.append(f"Too short ({r['voice_length_s']} s of singing): sing 30-60 s, e.g. a verse and the chorus.")
    elif r["voice_length_s"] > L["max_s"]:
        fix.append(f"Long ({r['voice_length_s']} s of singing): fine for prepare_voice (it picks the best "
                   f"10-30 s), but for this check cut it to your best 30-60 s.")
    warn = []
    if sr_orig and sr_orig < L["min_sr"]:
        warn.append(f"sample rate {sr_orig} Hz: record at 44100 or 48000 Hz (Voice Recorder / Audacity "
                    f"project rate) for the best quality")
    if r["echo_ms"] is None and r["silence_pct"] < 2:
        warn.append("echo not measurable: no clear pauses between phrases (continuous singing, or so much "
                    "echo that it fills every pause). Leave a short silence between lines")
    if r["echo_ms"] is not None and r["echo_ms"] > L["echo_ms"]:
        warn.append(f"room echo: the voice takes ~{r['echo_ms']} ms to die away after a phrase (> "
                    f"{L['echo_ms']:g} ms). Record in a smaller room with soft furnishings, or hang a blanket "
                    f"behind you")
    r.update(checks=checks, ok=all(checks.values()), fixes=fix, warnings=warn)
    return r


def print_report(path, r):
    print(f"\nRECORDING CHECK: {os.path.basename(path)}")
    print(f"  length {r['length_total_s']} s, singing {r['voice_length_s']} s, sample rate {r['sample_rate']} Hz")
    print(f"  peak {r['peak_dbfs']} dBFS, clipped frames {r['clip_pct']} %, RMS of the singing {r['rms_dbfs']} dBFS")
    print(f"  noise floor {r['noise_floor_dbfs']} dBFS, SNR {r['snr_db']} dB, silence {r['silence_pct']} %, "
          f"echo tail {r['echo_ms'] if r['echo_ms'] is not None else '-'} ms")
    for k, v in r["checks"].items():
        print(f"  [{'PASS' if v else 'FAIL'}] {k}")
    for w in r["warnings"]:
        print("  [WARN]", w)
    print(f"\n  RESULT: {'PASS - good enough for prepare_voice' if r['ok'] else 'FAIL - record again'}")
    for f in r["fixes"]:
        print("  fix:", f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wav", help="recording (.wav/.flac; mp3/m4a need ffmpeg)")
    ap.add_argument("--json", action="store_true", help="also print the report as JSON")
    a = ap.parse_args(argv)
    from make_song import utf8_console
    utf8_console()
    if not os.path.isfile(a.wav):
        print("no such file:", a.wav); return 1
    y, info = pv.load_audio(a.wav)
    r = analyse(y, info.get("orig_sr"))
    print_report(a.wav, r)
    if a.json:
        print(json.dumps(r, indent=1))
    return 0 if r["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
