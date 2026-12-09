"""LyricSmith main: runs the pipeline modules in order (the sing_world.py command line).

lyrics (lyrics_parser) -> score (delivery.build_score: markup, speed levels, melody, Tamil
tags; song_structure, melody_generator, tamil_prosody) -> WORLD vocal (vocal_renderer)
-> vocal chain + backing + master (audio_mixer) -> wav/mp3 + .mid/.lrc (export).

Moved unchanged from sing_world.py's `if __name__ == "__main__":` block in refactor day 1
(now the body of main()). Same flags. Run either:
   .venv311\\Scripts\\python.exe sing_world.py --lyrics sing.txt --tag _w1     (old command, still works)
   .venv311\\Scripts\\python.exe -m lyricsmith.main --lyrics sing.txt --tag _w1
"""
import argparse, json, os, sys, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:                     # old top-level modules (make_song, delivery, ...)
    sys.path.insert(0, ROOT)

import make_song as ms                       # noqa: E402  (read_lyrics, require_notes, SCALES, utf8_console)
import delivery as dv                        # noqa: E402  (build_score, dump_syllables, add_tamil_flags)
import export as ex                          # noqa: E402  (write_midi, write_lrc)
import expression as xp                      # noqa: E402
from lyricsmith.audio_mixer import (SR, WARN, warn, vocal_chain, master, write_wav24,  # noqa: E402
                                    write_mp3, lufs, true_peak_db)
from lyricsmith.vocal_renderer import VOICE, list_voices, split_test, check_range, render_world  # noqa: E402


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--lyrics", default="sing.txt")
    ap_.add_argument("--bpm", type=int, default=None, help="tempo (default 80; with --template: the template's)")
    ap_.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--tag", default="")
    ap_.add_argument("--auto", default="on", choices=["on", "off"])
    ap_.add_argument("--voice", default=VOICE,
                     help="edge-tts voice (default en-US-GuyNeural); 'list' or 'list:en-US' shows voices")
    ap_.add_argument("--backing", action="store_true")
    ap_.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap_.add_argument("--formant", type=float, default=0.0, help="-0.15..0.15 envelope warp")
    ap_.add_argument("--octave", type=int, default=-1, help="shift score octaves (-1 = male range)")
    ap_.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    ap_.add_argument("--split-test", help="words to split and print, e.g. \"moonlight little\"")
    ap_.add_argument("--expression", default="on", choices=["on", "off"],
                     help="phase A expression rules: scoop, drift, jitter, late vibrato, glide, release, "
                          "breaths, phrase dynamics, humanized timing (off = old output)")
    ap_.add_argument("--gamaka", action="store_true",
                     help="gamaka v0: held nedil notes get one step up-and-back mid-note (needs --expression on)")
    ap_.add_argument("--expr-config", default=xp.CONFIG, help="expression settings (default expression.json)")
    ap_.add_argument("--onset-fix", default="on", choices=["on", "off"],
                     help="on: onset consonants copied unchanged and placed before the beat (vowel on "
                          "the beat), expression starts at vowel onset, 10 ms crossfades (off = old output)")
    ap_.add_argument("--template", help="template.json (template engine v0): fit the lyrics into its "
                                        "skeleton ([pallavi]/[charanam] tags) instead of the normal score")
    ap_.add_argument("--layout", default="compact", choices=["compact", "full"],
                     help="with --template: compact = sung sections until every lyric block is used; "
                          "full = whole template timeline")
    ap_.add_argument("--renderer", default="world", choices=["world", "svc", "svs"],
                     help="world = edge-tts + WORLD (default); svc = WORLD vocal + singing voice "
                          "conversion in .venv_svs (needs --svc-ref); svs = singing model (not built "
                          "yet, falls back to world)")
    ap_.add_argument("--svc-ref", help="with --renderer svc: 10-30 s WAV of the target voice (your own); "
                                       "default SVC_REF_WAV from .env")
    ap_.add_argument("--svc-engine", default="seed-vc", choices=["seed-vc", "soulx"])
    ap_.add_argument("--svc-quality", default="balanced", choices=["fast", "balanced", "best"],
                     help="with --renderer svc: preset. fast = 15 steps, cfg 0.9, 2 lines/chunk; "
                          "balanced (default) = 25 steps, cfg 0.9, 2 lines/chunk; best = 30 steps, cfg 0.9, "
                          "1 line/chunk. --svc-steps/--svc-cfg/--svc-chunk-lines override single values")
    ap_.add_argument("--svc-steps", type=int, default=None,
                     help="SVC diffusion steps (default: from --svc-quality, balanced = 25; the old default "
                          "was 15)")
    ap_.add_argument("--svc-cfg", type=float, default=None,
                     help="SVC classifier-free guidance rate 0..1 (default: from --svc-quality = 0.9; old 0.7)")
    ap_.add_argument("--svc-chunk-lines", type=int, default=None,
                     help="lyric lines per SVC chunk (default: from --svc-quality, balanced = 2; old 1)")
    ap_.add_argument("--svc-fp16", default="on", choices=["on", "off"],
                     help="with --renderer svc: half precision on the GPU (default on; off = fp32, see "
                          "out/eval/speed.md)")
    ap_.add_argument("--no-cache", action="store_true",
                     help="with --renderer svc: always convert; default reuses converted line chunks from "
                          "out/cache/svc when the line audio, reference voice and settings are the same")
    ap_.add_argument("--svc-job-only", action="store_true",
                     help="with --renderer svc: write out/svc_work/<tag>/dry_world.wav + job.json and stop "
                          "before the conversion (the song itself uses the WORLD vocal); for tools/sweep_svc.py")
    ap_.add_argument("--auto-pitch", action="store_true",
                     help="with --renderer svc: apply the suggested --svc-semitone (song centre -> reference "
                          "voice centre); with --backing only whole octaves, so the voice stays in key")
    ap_.add_argument("--svc-seed", type=int, default=1234,
                     help="with --renderer svc: random seed for Seed-VC sampling (default 1234 = same "
                          "result every run; change it to hear another take)")
    ap_.add_argument("--no-asr-retry", action="store_true",
                     help="with --renderer svc: skip the per-line whisper clarity check (default on: a line "
                          "with WER > 0.25 (Tamil CER > 0.60) is converted once more with more steps)")
    ap_.add_argument("--svc-asr-max", type=float, default=None,
                     help="with --renderer svc: error limit per line for the clarity retry (default 0.25 "
                          "English WER, 0.60 Tamil CER)")
    ap_.add_argument("--voice-name", help="with --renderer svc: shortcut for --svc-ref voices/NAME_ref.wav "
                                          "(made by tools/prepare_voice.py); --svc-ref wins if both")
    ap_.add_argument("--svc-semitone", type=float, default=0.0,
                     help="with --renderer svc: shift the converted melody by N semitones "
                          "(Seed-VC --semi-tone-shift; rounded to whole semitones)")
    ap_.add_argument("--svc-server", default="auto", choices=["auto", "start", "off"],
                     help="with --renderer svc: auto = use a running SVC server (models already loaded) "
                          "if there is one; start = start one if needed, it stays loaded 30 min after "
                          "the last job (stop: workers/svc_worker.py --stop); off = one-shot process")
    dv.add_tamil_flags(ap_)
    a = ap_.parse_args()
    ms.utf8_console()
    if a.voice.lower().startswith("list"):
        list_voices(a.voice.split(":", 1)[1] if ":" in a.voice else ""); sys.exit()
    if a.split_test:
        split_test(a.split_test.split(), a.voice); sys.exit()
    if not -0.15 <= a.formant <= 0.15:
        a.formant = float(np.clip(a.formant, -0.15, 0.15)); warn(f"--formant clipped to {a.formant}")
    a.wiggle = float(np.clip(a.wiggle, 0.0, 1.0))
    T0 = time.time()
    fit_text = None
    if a.template:
        from lyricsmith.template_engine import fit as tf
        tpl = tf.load_template(a.template)
        score, frep = tf.fit(tpl, a.lyrics, a.seed, a.scale, a.layout, a.auto == "on", a.heavy_coda_hold,
                             bpm=a.bpm)                  # --bpm given = override the template tempo
        a.bpm = frep["bpm"]
        if frep["time_signature"] != "4/4" and a.backing:
            warn(f"template is {frep['time_signature']}; --backing plays straight 4/4 bars")
        fit_text = tf.report_text(frep, a.template, a.lyrics)
        print(fit_text)
        report = []
    else:
        if a.bpm is None:
            a.bpm = 80
        lines = ms.read_lyrics(a.lyrics)
        score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle,
                                       heavy_coda_hold=a.heavy_coda_hold,
                                       speed_model=dv.speed_model_from_args(a))
    ms.require_notes(score, a.lyrics)
    if a.dump_syllables:
        print(dv.dump_syllables(score)); sys.exit()
    with open(f"score{a.tag}.json", "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    with open(f"delivery{a.tag}.txt", "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
    check_range(score, a.octave)
    expr = None
    if a.expression == "on":
        cfg, notes = xp.load_config(a.expr_config)
        for n_ in notes:
            warn("expression: " + n_)
        expr = xp.Expr(cfg, a.seed, a.gamaka)
    elif a.gamaka:
        warn("--gamaka ignored: needs --expression on")
    print(f"singing {len(score)} lines with {a.voice} (WORLD, expression {a.expression}, onset fix {a.onset_fix}"
          f"{' + gamaka' if expr and a.gamaka else ''}"
          f"{'' if a.renderer == 'world' else ', renderer ' + a.renderer}), wait...")
    if a.renderer == "world":                    # unchanged path (golden stays SAME)
        dry = render_world(score, a.voice, a.octave, a.formant, a.seed, expr, onset_fix=a.onset_fix == "on")
    else:
        from lyricsmith.renderers import get_renderer
        kw = {}
        if a.renderer == "svc":
            from lyricsmith.renderers import svc as svc_mod
            ref, info = a.svc_ref, None
            if a.voice_name:
                try:
                    vref, info = svc_mod.voice_paths(a.voice_name)
                except FileNotFoundError as e:
                    sys.exit(str(e))
                if a.svc_ref:
                    warn(f"--svc-ref and --voice-name both given; using --svc-ref {a.svc_ref}")
                    info = None
                else:
                    ref = vref
                    print(f"voice {a.voice_name}: {ref} (test only unless its licence is known)")
            if info is None and ref:
                guess = os.path.splitext(ref)[0].removesuffix("_ref") + "_info.json"
                info = guess if os.path.isfile(guess) else None
            from lyricsmith import pitch_gap as pg
            ref_midi = svc_mod.ref_median_midi(info) if info else None
            if ref_midi is None and ref and os.path.isfile(ref):
                ref_midi = pg.wav_median_midi(ref)                     # no info.json: measure the wav
            gap = pg.gap_report(svc_mod.song_median_midi(score, a.octave), ref_midi, a.svc_semitone,
                                backing=a.backing)
            print("svc pitch gap: " + pg.describe(gap))
            if a.auto_pitch and gap:
                if a.svc_semitone:
                    print(f"--auto-pitch: keeping your --svc-semitone {a.svc_semitone:+g}")
                else:
                    a.svc_semitone = float(gap["apply"])
                    print(f"--auto-pitch: using --svc-semitone {gap['apply']:+d}"
                          + (" (whole octaves: stays in key with --backing)" if a.backing else ""))
            adv = svc_mod.pitch_advice(score, a.octave, ref_midi, a.svc_semitone)
            if adv and not a.auto_pitch:
                warn("svc pitch: " + adv)
            kw = dict(ref_wav=ref, engine=a.svc_engine, steps=a.svc_steps, semitone=a.svc_semitone,
                      server=a.svc_server, quality=a.svc_quality, cfg_rate=a.svc_cfg,
                      chunk_lines=a.svc_chunk_lines, seed=a.svc_seed, asr_retry=not a.no_asr_retry,
                      asr_max=a.svc_asr_max, fp16=a.svc_fp16 == "on", cache=not a.no_cache,
                      job_only=a.svc_job_only)
        elif a.voice_name or a.svc_semitone:
            warn("--voice-name/--svc-semitone ignored: need --renderer svc")
        dry = get_renderer(a.renderer, **kw).render_array(
            score, a.voice, octave=a.octave, formant=a.formant, seed=a.seed, expr=expr,
            onset_fix=a.onset_fix == "on", tag=a.tag)
    if expr is not None:
        print("expression:", expr.summary())
    st = vocal_chain(dry)
    back = None
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, st.shape[1], a.beat, sr=SR)
        print("chords per bar:", " ".join(names))
    out = master(st, back)
    wav = f"sing_world{a.tag}.wav"
    write_wav24(wav, out)
    mp3 = write_mp3(wav)
    mid = ex.write_midi(f"sing_world{a.tag}.mid", score, a.bpm, a.octave)
    lrc = ex.write_lrc(f"sing_world{a.tag}.lrc", score, os.path.basename(a.lyrics))
    print(f"render time {time.time() - T0:.1f} s | sample peak {20 * np.log10(np.abs(out).max()):.1f} dBFS"
          f" | true peak {true_peak_db(out):.1f} dBTP | {lufs(out):.1f} LUFS")
    if WARN:
        print("fallbacks/warnings:", *WARN, sep="\n  - ")
    print("wrote", *[os.path.abspath(p) for p in (wav, mp3, mid, lrc, f"score{a.tag}.json",
                                                  f"delivery{a.tag}.txt") if p], sep="\n  ")


if __name__ == "__main__":
    main()
