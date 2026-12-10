"""Onset diagnosis: where consonant, vowel, note start and scoop land, onset fix OFF vs ON.

  .venv311\\Scripts\\python.exe tools\\debug_onsets.py [--words அம்மா,வாழ்க்கை,...] [--out out\\debug_onsets]
  .venv311\\Scripts\\python.exe tools\\debug_onsets.py --words சிரிப்பு சத்தம் நம்ம எல்லாம் கேட்குது
      (words space- or comma-separated; a word not in --lyrics is looked up in tests/data/ta_40.txt)

For each word (found in tests/data/tamil_listen5.txt): prints per syllable, in ms
  source: syllable span, onset consonant span (onset_consonant), vowel core span
  output: note start (beat), vowel onset, consonant time scale, scoop start, vowel late/early
and writes out/debug_onsets/<word>.png (source energy/f0/aperiodicity + output f0 OFF vs ON).
--geminate-fix on (default): a 4th panel = output level (dB) onset fix ON without vs WITH the
geminate fix; grey = stop closure (silence), red = release burst copied raw from the TTS,
orange = stretched sonorant consonant. The table adds the closure / burst / sonorant spans in ms.
Needs .venv311 (pyworld, matplotlib). Uses the TTS cache (first run downloads the lines).
"""
import argparse, os, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import make_song as ms                                            # noqa: E402
import delivery as dv                                             # noqa: E402
import expression as xp                                           # noqa: E402
from lyricsmith import vocal_renderer as vr                       # noqa: E402

VOICE = "ta-IN-PallaviNeural"
WORDS = ["அம்மா", "வாழ்க்கை", "பாட்டு", "நிலா", "மிதக்கும்"]


def plan_both(line, octave):
    """-> {False: (P, midi), True: (P, midi)} with a fresh rng/expr per run (same seed)."""
    out = {}
    for fix in (False, True):
        rng = np.random.default_rng(1)
        X = xp.Expr(xp.load_config(xp.CONFIG)[0], 1)
        P = (vr.plan_line_fix if fix else vr.plan_line)(line, VOICE, octave, rng, X)
        midi = vr.pitch_curve(P["syls"], P["offs"], P["cores"], P["N"], octave, rng, X)
        if fix:
            vr.cons_glide(midi, P["cons_spans"])
        X2 = xp.Expr(xp.load_config(xp.CONFIG)[0], 1)
        sc = xp.pitch_parts(P["syls"], P["offs"], P["cores"], P["N"], X2.cfg, X2.rng)["scoop"]
        out[fix] = (P, midi, sc)
    return out


def plan_gem(line, octave):
    """onset fix ON, without and with --geminate-fix -> (P_on, y_on, P_gem, y_gem, stats);
    y = synthesized line audio (same seed / expression for both)."""
    res = []
    st = vr.new_gem_stats()
    for gem in (False, True):
        rng = np.random.default_rng(1)
        X = xp.Expr(xp.load_config(xp.CONFIG)[0], 1)
        if gem:
            P = vr.plan_line_fix(line, VOICE, octave, rng, X, None, True, st)
        else:
            P = vr.plan_line_fix(line, VOICE, octave, rng, X)
        y, _, _ = vr.synth_line(P, octave, 0.0, rng)
        res += [P, y]
    return (*res, st)


def level_db(y, n_frames):
    """RMS level per 5 ms output frame, dB."""
    hop = int(vr.SR * vr.FP / 1000)
    y = np.concatenate([y, np.zeros(max(0, n_frames * hop + hop - len(y)))])
    fr = y[:n_frames * hop].reshape(n_frames, hop)
    return 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-6)


def gem_rows(Pg, idx):
    """per syllable of the word: text lines about the geminate fix spans (ms)."""
    rows = []
    raw = {fo: n for fo, _, n in Pg.get("raw", [])}
    clos = {b: b - a for a, b in Pg.get("closures", [])}
    for i in idx:
        d = Pg["info"][i]
        give, recv = d.get("gem", (None, None))
        ca, cb = Pg["cons_spans"][i]
        if recv == "burst":
            rows.append(f"  {d['t']:<6} GEM stop: closure {clos.get(ca, 0) * vr.FP:.0f} ms silence, "
                        f"burst {raw.get(ca, 0) * vr.FP:.0f} ms raw TTS, vowel on the beat "
                        f"({(d['vowel'] - d['note']) * vr.FP:+.0f} ms)")
        if recv == "son":
            src = d["cons_ms"][1] - d["cons_ms"][0]
            rows.append(f"  {d['t']:<6} GEM sonorant onset: {src:.0f} ms source -> {(cb - ca) * vr.FP:.0f} ms out")
        if give == "son":
            rows.append(f"  {d['t']:<6} GEM sonorant coda : {d['src'][2] * vr.FP:.0f} ms source -> "
                        f"{d['out'][2] * vr.FP:.0f} ms out")
        if give == "stop":
            rows.append(f"  {d['t']:<6} GEM stop: coda = release only, "
                        f"the closure is silence")
    return rows


def scoop_start(sc, c0, c1):
    """A scoop always starts at its note's c0 (expression.pitch_parts); None = no scoop."""
    return c0 if c1 > c0 and sc[c0] != 0 else None


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--words", nargs="+", default=[",".join(WORDS)])
    ap_.add_argument("--geminate-fix", default="on", choices=["on", "off"])
    ap_.add_argument("--lyrics", default=os.path.join(ROOT, "tests", "data", "tamil_listen5.txt"))
    ap_.add_argument("--out", default=os.path.join(ROOT, "out", "debug_onsets"))
    ap_.add_argument("--octave", type=int, default=-1)
    a = ap_.parse_args()
    ms.utf8_console()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Nirmala UI", "DejaVu Sans"]   # Windows font with Tamil glyphs
    os.makedirs(a.out, exist_ok=True)
    score, _ = dv.build_score(ms.read_lyrics(a.lyrics), 80, 1, "minor", True)
    want = [w for arg in a.words for w in arg.split(",") if w]
    alt_path = os.path.join(ROOT, "tests", "data", "ta_40.txt")
    alt = None
    gem_cache = {}
    cache = {}
    summary = []
    for word in want:
        line = next((l for l in score if any(e["word"] == word for e in l["syllables"])), None)
        src_name = "main"
        if line is None and os.path.abspath(a.lyrics) != alt_path:
            if alt is None:
                alt, _ = dv.build_score(ms.read_lyrics(alt_path), 80, 1, "minor", True)
            line = next((l for l in alt if any(e["word"] == word for e in l["syllables"])), None)
            src_name = "ta_40"
        if line is None:
            print(f"{word}: not in {a.lyrics} (nor tests/data/ta_40.txt)"); continue
        key = (src_name, line["id"])
        if key not in cache:
            cache[key] = plan_both(line, a.octave)
            if a.geminate_fix == "on":
                gem_cache[key] = plan_gem(line, a.octave)
        R = cache[key]
        P0, m0, sc0 = R[False]
        P1, m1, sc1 = R[True]
        f0s, ap, sp = P1["f0s"], P1["ap"], P1["sp"]
        F = vr.features(f0s, sp, ap)
        idx = [i for i, d in enumerate(P1["info"]) if d["word"] == word]
        print(f"\n=== {word}  (line {line['id'] + 1}: {line['text']})")
        print(f"  {'syl':<6}{'cons src ms':>13}{'core src ms':>13}{'cons ms':>8} |"
              f"{'OFF: vowel after beat':>22}{'cons scale':>11}{'scoop@':>8} |"
              f"{'ON: lead':>9}{'vowel-beat':>11}{'scoop@':>8}")
        for i in idx:
            d0, d1 = P0["info"][i], P1["info"][i]
            o0, (c00, c01) = P0["offs"][i], P0["cores"][i]
            n_on_src = d0["src"][0]
            cons_src = int(round((d1["cons_ms"][1] - d1["cons_ms"][0]) / vr.FP))
            scale = d0["out"][0] / n_on_src if n_on_src else 1.0
            # OFF: consonant frames occupy the start of the onset part, linearly scaled
            v_off = (o0 + int(round(cons_src * scale)) - o0) * vr.FP
            s0_ = scoop_start(sc0, c00, c01)
            s1_ = scoop_start(sc1, *P1["cores"][i])
            row = dict(word=word, syl=d1["t"], cons=cons_src * vr.FP, off_late=v_off, scale=scale,
                       off_scoop=None if s0_ is None else (s0_ - o0) * vr.FP,
                       lead=d1["lead"] * vr.FP, on_vowel=(d1["vowel"] - d1["note"]) * vr.FP,
                       on_scoop=None if s1_ is None else (s1_ - d1["vowel"]) * vr.FP,
                       core_late_off=(c00 - o0) * vr.FP)
            summary.append(row)
            fmt = lambda v: "-" if v is None else f"{v:.0f}"
            print(f"  {d1['t']:<6}{d1['cons_ms'][0]:>6.0f}-{d1['cons_ms'][1]:<6.0f}"
                  f"{d1['core_ms'][0]:>6.0f}-{d1['core_ms'][1]:<6.0f}{row['cons']:>8.0f} |"
                  f"{v_off:>14.0f} (core {row['core_late_off']:.0f}){scale:>8.2f}{fmt(row['off_scoop']):>8} |"
                  f"{row['lead']:>9.0f}{row['on_vowel']:>11.0f}{fmt(row['on_scoop']):>8}")
        G = gem_cache.get(key)
        if G is not None:
            rows = gem_rows(G[2], idx)
            print("\n".join(rows) if rows else "  (no geminate / stop cluster in this word)")
        # ---- plot ----
        fig, axs = plt.subplots(4 if G is not None else 3, 1, figsize=(11, 12 if G is not None else 9))
        # source window = the source frames this word's syllables use (from the ON plan)
        on_frames = [P1["src"][P1["cons_spans"][i][0]] for i in idx]
        s_lo = int(min(on_frames)) - 10
        s_hi = int(max(P1["src"][P1["offs"][idx[-1]]:P1["cores"][idx[-1]][1]].max(), s_lo + 20)) + 20
        s_lo = max(0, s_lo); s_hi = min(len(f0s), s_hi)
        t = np.arange(s_lo, s_hi) * vr.FP
        ax = axs[0]
        ax.plot(t, F["en"][s_lo:s_hi], label="low-band energy dB")
        ax.plot(t, F["vs"][s_lo:s_hi], label="vowel strength dB")
        ax2 = axs[1]
        ax2.plot(t, np.where(f0s[s_lo:s_hi] > 0, f0s[s_lo:s_hi], np.nan), label="source f0 Hz", color="C2")
        ax2b = ax2.twinx()
        ax2b.plot(t, ap[s_lo:s_hi, 1:vr.kbin(ap.shape[1], 3000)].mean(axis=1), color="C3", label="aperiodicity <3k")
        ax2b.set_ylim(0, 1.05)
        for i in idx:
            d = P1["info"][i]
            cons0 = P1["src"][P1["cons_spans"][i][0]] if P1["cons_spans"][i][1] > P1["cons_spans"][i][0] else None
            seg_src0 = int(P1["src"][P1["cons_spans"][i][0]]) if cons0 is not None else int(P1["src"][d["vowel"]])
            base = seg_src0 * vr.FP - d["cons_ms"][0]          # ms of the word start in source time
            for axx in (ax, ax2):
                axx.axvspan(base + d["cons_ms"][0], base + d["cons_ms"][1], color="orange", alpha=0.25)
                axx.axvspan(base + d["core_ms"][0], base + d["core_ms"][1], color="green", alpha=0.12)
                axx.text(base + d["cons_ms"][0], axx.get_ylim()[1], d["t"], va="top", fontsize=9)
        ax.set_title(f"{word}: SOURCE (TTS)  orange = onset consonant, green = vowel core")
        ax.legend(loc="lower right", fontsize=8); ax2.legend(loc="upper left", fontsize=8)
        ax2b.legend(loc="upper right", fontsize=8)
        # output f0 OFF vs ON around this word
        ax3 = axs[2]
        for fix, (P, midi, sc), col in ((False, R[False], "C0"), (True, R[True], "C1")):
            lo = max(0, P["offs"][idx[0]] - 30)
            hi = min(P["N"], P["cores"][idx[-1]][1] + 10)
            tt = (np.arange(lo, hi) + P["t0"] * vr.FPS) * vr.FP
            ax3.plot(tt, midi[lo:hi], color=col, label=f"output pitch (MIDI) onset fix {'ON' if fix else 'OFF'}")
            for i in idx:
                o = P["offs"][i]
                ax3.axvline((o + P["t0"] * vr.FPS) * vr.FP, color=col, ls=":", lw=1)
                c0, c1 = P["cores"][i]
                ss = scoop_start(sc, c0, c1)
                if ss is not None:
                    ax3.plot([(ss + P["t0"] * vr.FPS) * vr.FP], [midi[ss]], "v", color=col)
                if fix and P["cons_spans"][i][1] > P["cons_spans"][i][0]:
                    ca, cb = P["cons_spans"][i]
                    ax3.axvspan((ca + P["t0"] * vr.FPS) * vr.FP, (cb + P["t0"] * vr.FPS) * vr.FP,
                                color="orange", alpha=0.2)
        for e in line["syllables"]:
            if e["word"] == word:
                ax3.axvline(e["start_s"] * 1000, color="k", lw=1.5, alpha=0.6)
        ax3.set_title("OUTPUT: black = beat (score start_s), dotted = note/vowel start used, "
                      "v = scoop start, orange = consonant (ON, before the beat)", fontsize=9)
        ax3.set_xlabel("ms"); ax3.legend(fontsize=8)
        if G is not None:                              # 4th panel: output level, geminate fix off/on
            ax4 = axs[3]
            P_on, y_on, Pg, y_g, _ = G
            for P, y, col, lab in ((P_on, y_on, "C0", "onset fix ON"), (Pg, y_g, "C3", "+ geminate fix")):
                lo = max(0, P["offs"][idx[0]] - 40)
                hi = min(P["N"], P["cores"][idx[-1]][1] + 10)
                db = level_db(y, P["N"])
                tt = (np.arange(lo, hi) + P["t0"] * vr.FPS) * vr.FP
                ax4.plot(tt, db[lo:hi], color=col, label=f"output level dB, {lab}")
            T0 = Pg["t0"] * vr.FPS
            lo, hi = Pg["offs"][idx[0]] - 40, Pg["cores"][idx[-1]][1] + 10
            for ca, cb in Pg.get("closures", []):
                if lo <= cb <= hi:
                    ax4.axvspan((ca + T0) * vr.FP, (cb + T0) * vr.FP, color="grey", alpha=0.3)
            for fo, _, n in Pg.get("raw", []):
                if lo <= fo <= hi:
                    ax4.axvspan((fo + T0) * vr.FP, (fo + n + T0) * vr.FP, color="red", alpha=0.35)
            for i in idx:
                if Pg["info"][i].get("gem", (None, None))[1] == "son":
                    ca, cb = Pg["cons_spans"][i]
                    ax4.axvspan((ca + T0) * vr.FP, (cb + T0) * vr.FP, color="orange", alpha=0.3)
            for e in line["syllables"]:
                if e["word"] == word:
                    ax4.axvline(e["start_s"] * 1000, color="k", lw=1.5, alpha=0.6)
            ax4.set_ylim(-90, 0)
            ax4.set_title("OUTPUT level: grey = stop closure (silence), red = burst copied raw from the TTS, "
                          "orange = stretched sonorant consonant, black = beat", fontsize=9)
            ax4.set_xlabel("ms"); ax4.legend(fontsize=8, loc="lower right")
        fig.tight_layout()
        png = os.path.join(a.out, f"{word}.png")
        fig.savefig(png, dpi=90); plt.close(fig)
        print("  png:", png)
    if summary:
        sy = [r for r in summary if r["cons"] > 0]
        print("\nSUMMARY over", len(summary), "syllables,", len(sy), "with an onset consonant")
        if sy:
            print(f"  OFF: vowel starts {np.mean([r['off_late'] for r in sy]):.0f} ms after the beat (mean), "
                  f"steady core {np.mean([r['core_late_off'] for r in sy]):.0f} ms; consonant time scale "
                  f"{min(r['scale'] for r in sy):.2f}..{max(r['scale'] for r in sy):.2f}")
            ons = [r['off_scoop'] for r in sy if r['off_scoop'] is not None]
            if ons:
                print(f"  OFF: scoop starts {np.mean(ons):.0f} ms after the beat (mean)")
            print(f"  ON : consonant lead {np.mean([r['lead'] for r in sy]):.0f} ms (mean), vowel - beat "
                  f"{np.mean([r['on_vowel'] for r in sy]):.0f} ms (mean, 0 = on the beat)")
            ons1 = [r['on_scoop'] for r in sy if r['on_scoop'] is not None]
            if ons1:
                print(f"  ON : scoop starts {np.mean(ons1):.0f} ms after vowel onset (mean)")


if __name__ == "__main__":
    main()
