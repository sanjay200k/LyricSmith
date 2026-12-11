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


def apply_preset(a):
    """--tamil-preset: detect Tamil/Tanglish lyrics, fill the options not typed (tamil_preset.py)."""
    from lyricsmith import tamil_preset as tp
    try:
        with open(a.lyrics, encoding="utf-8-sig") as f:
            lang = tp.detect(f.read())
    except OSError:
        lang = None
    given = {"bpm"} if (a.template or a.pattern) else set()   # a template / pattern brings its own tempo
    rows, used = tp.resolve(a, lang, a.tamil_preset, given)
    if (a.template or a.pattern) and a.bpm is None:
        rows = [r for r in rows if r[0] != "bpm"]
    if a.stretch_cap is not None and a.stretch_cap <= 0:
        a.stretch_cap = None
    if used:
        print(tp.describe(rows, lang))
        v, note = tp.tamil_voice(a.voice, lang)
        if v != a.voice:
            if note:
                warn(note)
            else:
                print(f"Tamil preset: voice {v}")
            a.voice = v
    return used


def svc_reference(a):
    """--svc-ref / --voice-name / SVC_REF_WAV -> (ref wav or None, info.json or None, ref centre MIDI or None)."""
    from lyricsmith.renderers import svc as svc_mod
    from lyricsmith.renderers import job as jb
    from lyricsmith import pitch_gap as pg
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
    if not ref:
        jb.load_env()
        ref = os.environ.get("SVC_REF_WAV") or None
    if info is None and ref:
        guess = os.path.splitext(ref)[0].removesuffix("_ref") + "_info.json"
        info = guess if os.path.isfile(guess) else None
    ref_midi = svc_mod.ref_median_midi(info) if info else None
    if ref_midi is None and ref and os.path.isfile(ref):
        ref_midi = pg.wav_median_midi(ref)                     # no info.json: measure the wav
    return ref, info, ref_midi


def main():
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--lyrics", default="sing.txt")
    ap_.add_argument("--bpm", type=int, default=None, help="tempo (default 80; with --template: the template's)")
    ap_.add_argument("--scale", default="minor", choices=list(ms.SCALES))
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--tag", default="")
    ap_.add_argument("--auto", default="on", choices=["on", "off"])
    ap_.add_argument("--voice", default=None,
                     help="edge-tts voice (default en-US-GuyNeural); 'list' or 'list:en-US' shows voices")
    ap_.add_argument("--backing", action="store_true")
    ap_.add_argument("--beat", default="ballad", choices=["pop", "ballad", "none"])
    ap_.add_argument("--formant", type=float, default=0.0, help="-0.15..0.15 envelope warp")
    ap_.add_argument("--octave", type=int, default=None, help="shift score octaves (default -1 = male range)")
    ap_.add_argument("--wiggle", type=float, default=0.2, help="chance a melody note moves a step (0 = off)")
    ap_.add_argument("--split-test", help="words to split and print, e.g. \"moonlight little\"")
    ap_.add_argument("--expression", default=None, choices=["on", "off", "light"],
                     help="phase A expression rules: scoop, drift, jitter, late vibrato, glide, release, "
                          "breaths, phrase dynamics, humanized timing (off = old output). Default on; "
                          "light = tools/expr_light_held.json: scoop/drift/vibrato on held vowels only "
                          "(Tamil preset)")
    ap_.add_argument("--gamaka", action="store_true",
                     help="gamaka v0: held nedil notes get one step up-and-back mid-note (needs --expression on)")
    ap_.add_argument("--expr-config", default=xp.CONFIG, help="expression settings (default expression.json)")
    ap_.add_argument("--onset-fix", default="on", choices=["on", "off"],
                     help="on: onset consonants copied unchanged and placed before the beat (vowel on "
                          "the beat), expression starts at vowel onset, 10 ms crossfades (off = old output)")
    ap_.add_argument("--geminate-fix", default=None, choices=["on", "off"],
                     help="Tamil geminates (pp tt mm ll) and stop clusters (tk): stop geminate / cluster = the TTS "
                          "closure is never squeezed (held at most 20 ms longer, no silence inserted), release "
                          "burst copied 1:1 from the TTS; sonorant geminate consonant 1.75x longer. Needs "
                          "--onset-fix on. Default off; Tamil preset on")
    ap_.add_argument("--focus", default=None, choices=["on", "off"],
                     help="with --renderer svc: clarity only where it matters. Key words (importance map) get "
                          "a strong WORLD consonant onset + first-syllable body blend, normal words the "
                          "--onset-blend/--clarity-mix values, soft words stay pure SVC; lost bursts are "
                          "re-blended (max 2 passes). Default off; Tamil preset on")
    ap_.add_argument("--focus-strength", type=float, default=None,
                     help="0..1 strength of the key-word blend (default 0.7 Tamil preset, 0.5 otherwise)")
    ap_.add_argument("--svc-source", default="world", choices=["world", "raw"],
                     help="with --renderer svc: what Seed-VC converts. world (default) = the WORLD vocal; "
                          "raw = the raw TTS, only time-warped (WSOLA, speech pitch), then ONE WORLD pass "
                          "sets the melody on the converted voice")
    ap_.add_argument("--onset-search", default="v2", choices=["v2", "v1"],
                     help="with --renderer svc: how word onsets are found for --onset-blend / --focus. v2 "
                          "(default, 2026-12-10) skips the previous word's vowel when it is still sounding; "
                          "v1 = old (put ~30 %% of onsets 80 ms early)")
    ap_.add_argument("--voice-gate", default="v2", choices=["v2", "v1"],
                     help="with --renderer svc: v2 (default) = per-chunk log (seed/steps/spk/f0), a chunk "
                          "more than an octave from the reference singer fails, ASR retakes pass the full "
                          "gate, joins level-matched in a chain, loud warning when the whole song is far "
                          "from the reference voice; v1 = old gate")
    ap_.add_argument("--svc-raw-register", default="on", choices=["on", "off"],
                     help="with --svc-source raw: on (default) = Seed-VC converts in the target register "
                          "(its shift includes the pitch match); off = old (TTS register, WORLD moves it "
                          "an octave after: right pitch, wrong timbre)")
    ap_.add_argument("--svc-level-match", default="on", choices=["on", "off"],
                     help="with --renderer svc: on (default) = each converted chunk keeps its level relative "
                          "to its source (Seed-VC levels chunks on its own); off = old")
    ap_.add_argument("--dump-importance", action="store_true",
                     help="print the importance map (key / normal / soft per word) and write "
                          "importance<tag>.json next to the score")
    ap_.add_argument("--template", help="template.json (template engine v0): fit the lyrics into its "
                                        "skeleton ([pallavi]/[charanam] tags) instead of the normal score")
    ap_.add_argument("--layout", default="compact", choices=["compact", "full"],
                     help="with --template: compact = sung sections until every lyric block is used; "
                          "full = whole template timeline")
    from lyricsmith import pattern_fit as _pf
    _pf.add_flags(ap_)                                     # --pattern --pattern-pitch --pattern-loose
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
    ap_.add_argument("--svc-fp16", default=None, choices=["on", "off"],
                     help="with --renderer svc: half precision on the GPU. Default: off (fp32) for "
                          "--svc-quality fast/balanced (3.3x faster on a GTX 1650, same quality), on for best")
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
    ap_.add_argument("--svc-semitone", type=float, default=None,
                     help="with --renderer svc: shift the converted melody by N semitones "
                          "(Seed-VC --semi-tone-shift; rounded to whole semitones). Given = no automatic "
                          "--svc-pitch-match")
    ap_.add_argument("--svc-pitch-match", default=None, choices=["on", "off"],
                     help="with --renderer svc: when the song centre is > 4 st from the reference voice "
                          "centre, convert in the reference range: nearest octave (in key) when that "
                          "lands within 4 st, else whole semitones (no backing only; voice stays in the "
                          "reference range + warning). Default on; an explicit --svc-semitone turns it off")
    ap_.add_argument("--onset-blend", type=float, default=None,
                     help="with --renderer svc: 0..1, crossfade 20-40 ms of the WORLD consonant into the "
                          "SVC vocal at every word start (default 0.4 Tamil, 0 English)")
    ap_.add_argument("--clarity-mix", type=float, default=None,
                     help="with --renderer svc: 0..0.3, WORLD vocal high-passed above 2 kHz mixed under "
                          "the SVC vocal for articulation (default 0.15 Tamil, 0 English)")
    ap_.add_argument("--out-dir", default=None,
                     help="folder for every output (score, delivery, wav/mp3/mid/lrc); default "
                          "out\\<tag>\\ in the project folder (out\\run\\ without --tag); '.' = current folder")
    ap_.add_argument("--svc-retry-budget-s", type=float, default=180.0,
                     help="with --renderer svc: stop clarity retries once they used this many seconds in "
                          "total (default 180; 0 = no retries)")
    ap_.add_argument("--tamil-preset", default="auto", choices=["auto", "on", "off"],
                     help="auto (default) = Tamil script or Tanglish lyrics get: octave 0, expression light, "
                          "bpm 80, stretch cap 2x, svc pitch match on, onset blend 0.4, clarity mix 0.15, geminate fix on, "
                          "focus on (strength 0.7), a ta-IN voice for Tamil script. "
                          "Options you type always win. off = old defaults")
    ap_.add_argument("--stretch-cap", type=float, default=None,
                     help="a line sung more than N x longer than the TTS says it -> ask edge-tts to speak "
                          "slower (down to -50 %%) instead of stretching vowels (default off; Tamil preset 2; "
                          "0 = off)")
    ap_.add_argument("--source-voice", default="off", choices=["auto", "off"],
                     help="with --renderer svc: auto = pick the edge-tts voice (female/male) and octave "
                          "closest to the reference voice range; --voice / --octave given = kept")
    ap_.add_argument("--svc-server", default="auto", choices=["auto", "start", "off"],
                     help="with --renderer svc: auto = use a running SVC server (models already loaded) "
                          "if there is one; start = start one if needed, it stays loaded 30 min after "
                          "the last job (stop: workers/svc_worker.py --stop); off = one-shot process")
    dv.add_tamil_flags(ap_)
    a = ap_.parse_args()
    ms.utf8_console()
    voice_given, octave_given = a.voice is not None, a.octave is not None
    if a.voice and a.voice.lower().startswith("list"):
        list_voices(a.voice.split(":", 1)[1] if ":" in a.voice else ""); sys.exit()
    if a.split_test:
        split_test(a.split_test.split(), a.voice or VOICE); sys.exit()
    if not -0.15 <= a.formant <= 0.15:
        a.formant = float(np.clip(a.formant, -0.15, 0.15)); warn(f"--formant clipped to {a.formant}")
    a.wiggle = float(np.clip(a.wiggle, 0.0, 1.0))
    preset_used = apply_preset(a)
    if a.focus_strength is None:
        a.focus_strength = 0.7 if preset_used else 0.5      # English: milder
    a.focus_strength = float(np.clip(a.focus_strength, 0.0, 1.0))
    od = a.out_dir or os.path.join(ROOT, "out", a.tag.strip("_") or "run")
    os.makedirs(od, exist_ok=True)
    P = lambda name: os.path.join(od, name)                                  # noqa: E731
    svc_ref = svc_info = ref_midi = None
    if a.renderer == "svc":
        svc_ref, svc_info, ref_midi = svc_reference(a)
        if not svc_ref or not os.path.isfile(svc_ref):
            bar = "!" * 78
            print(f"{bar}\n!! WARNING: --renderer svc WITHOUT a reference voice"
                  f"{' (' + svc_ref + ' not found)' if svc_ref else ''}.\n"
                  f"!! The song will use the plain WORLD vocal. Give --voice-name NAME, --svc-ref WAV\n"
                  f"!! or SVC_REF_WAV in .env.\n{bar}", flush=True)
            warn("--renderer svc without a reference voice: WORLD vocal used")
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
        if a.bpm is None and a.pattern:
            from lyricsmith import pattern_fit as pf
            a.bpm = int(round(pf.pattern_bpm(a.pattern)))   # --bpm typed = override the pattern tempo
        if a.bpm is None:
            a.bpm = 80
        lines = ms.read_lyrics(a.lyrics)
        score, report = dv.build_score(lines, a.bpm, a.seed, a.scale, a.auto == "on", wiggle=a.wiggle,
                                       heavy_coda_hold=a.heavy_coda_hold,
                                       speed_model=dv.speed_model_from_args(a))
    pfit_text = None
    if a.pattern and not a.template:
        from lyricsmith import pattern_fit as pf
        score, pfrep = pf.from_args(score, a, a.bpm)   # pattern transfer: timing from the pattern
        pfit_text = pf.report_text(pfrep)
        print(pfit_text)
    elif a.pattern:
        warn("--pattern is ignored with --template")
    from lyricsmith import word_pattern as wp
    score, prep = wp.from_args(score, a, a.bpm)          # v3.8 pattern pass; all flags off = skipped
    if prep:
        print(wp.report_text(prep))
    ms.require_notes(score, a.lyrics)
    if a.dump_syllables:
        print(dv.dump_syllables(score)); sys.exit()
    with open(P(f"score{a.tag}.json"), "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    if prep:
        with open(P(f"fit{a.tag}.txt"), "w", encoding="utf-8") as f:
            f.write((fit_text + "\n" if fit_text else "") + wp.report_text(prep))
    if pfit_text:
        with open(P(f"fit_report{a.tag}.txt"), "w", encoding="utf-8") as f:
            f.write(pfit_text)
        with open(P(f"fit_report{a.tag}.json"), "w", encoding="utf-8") as f:
            json.dump(pfrep, f, ensure_ascii=False, indent=1)
    if a.dump_importance:
        from lyricsmith import importance as im
        itab = im.word_table(score)
        with open(P(f"importance{a.tag}.json"), "w", encoding="utf-8") as f:
            json.dump(im.to_json(itab), f, ensure_ascii=False, indent=2)
        print(im.dump(itab)); print(im.summary(itab))
    with open(P(f"delivery{a.tag}.txt"), "w", encoding="utf-8") as f:
        for r in report:
            f.write(f"LINE {r['line']}\nINPUT : {r['input']}\nOUTPUT: {r['output']}\n")
            f.write("\n".join(f"  - {x}" for x in r["why"]) + "\n\n")
    if a.renderer == "svc":
        if a.source_voice == "auto":
            from lyricsmith import pitch_gap as pg
            from lyricsmith.features import lang_of
            from lyricsmith.renderers import svc as svc_mod
            pick = pg.pick_source(svc_mod.song_median_midi(score, 0), ref_midi,
                                  lang_of(" ".join(ln.get("text", "") for ln in score)))
            if pick is None:
                warn("--source-voice auto: reference pitch unknown; keeping the defaults")
            else:
                v, o, why = pick
                keep = [n for n, g in (("--voice", voice_given), ("--octave", octave_given)) if g]
                a.voice = a.voice if voice_given else v
                a.octave = a.octave if octave_given else o
                print(f"source voice: {a.voice}, octave {a.octave:+d} ({why})"
                      + (f"; you set {', '.join(keep)}: kept" if keep else ""))
    elif a.source_voice == "auto":
        warn("--source-voice auto ignored: needs --renderer svc")
    if a.voice is None:
        a.voice = VOICE
    if a.octave is None:
        a.octave = -1
    check_range(score, a.octave)
    expr = None
    if a.expression in ("on", "light"):
        cfg, notes = xp.load_config(a.expr_config if a.expression == "on" else xp.LIGHT_HELD)
        for n_ in notes:
            warn("expression: " + n_)
        expr = xp.Expr(cfg, a.seed, a.gamaka)
    elif a.gamaka:
        warn("--gamaka ignored: needs --expression on")
    print(f"singing {len(score)} lines with {a.voice} (WORLD, expression {a.expression}, onset fix {a.onset_fix}"
          f"{', geminate fix on' if a.geminate_fix == 'on' else ''}"
          f"{' + gamaka' if expr and a.gamaka else ''}"
          f"{'' if a.renderer == 'world' else ', renderer ' + a.renderer}), wait...")
    if a.renderer == "world":                    # unchanged path (golden stays SAME)
        gkw = {"geminate_fix": True} if a.geminate_fix == "on" else {}   # off = the exact old call
        dry = render_world(score, a.voice, a.octave, a.formant, a.seed, expr, onset_fix=a.onset_fix == "on",
                           stretch_cap=a.stretch_cap, **gkw)
    else:
        from lyricsmith.renderers import get_renderer
        kw = {}
        if a.renderer == "svc":
            from lyricsmith.renderers import svc as svc_mod
            from lyricsmith import pitch_gap as pg
            ref = svc_ref
            semitone_given = a.svc_semitone is not None
            a.svc_semitone = a.svc_semitone or 0.0
            song_midi = svc_mod.song_median_midi(score, a.octave)
            gap = pg.gap_report(song_midi, ref_midi, a.svc_semitone, backing=a.backing)
            print("svc pitch gap: " + pg.describe(gap))
            matched = False
            if a.auto_pitch and gap:
                if semitone_given:
                    print(f"--auto-pitch: keeping your --svc-semitone {a.svc_semitone:+g}")
                else:
                    a.svc_semitone = float(gap["apply"])
                    matched = True
                    print(f"--auto-pitch: using --svc-semitone {gap['apply']:+d}"
                          + (" (whole octaves: stays in key with --backing)" if a.backing else ""))
            elif a.svc_pitch_match == "on" and not semitone_given:
                m = pg.plan_match(song_midi, ref_midi, backing=a.backing)
                print(pg.describe_match(m))
                if m:
                    a.svc_semitone, matched = float(m["convert"]), True
                    if m["warn"]:
                        warn("svc pitch match: " + m["warn"])
            elif semitone_given and a.svc_pitch_match == "on":
                print(f"svc pitch match: off (you set --svc-semitone {a.svc_semitone:+g})")
            adv = svc_mod.pitch_advice(score, a.octave, ref_midi, a.svc_semitone)
            if adv and not matched:
                warn("svc pitch: " + adv)
            from lyricsmith import clarity as cl
            for name, hi in (("onset_blend", cl.BLEND_MAX), ("clarity_mix", cl.MIX_MAX)):
                v, w = cl.clamp("--" + name.replace("_", "-"), getattr(a, name), hi)
                if w:
                    warn(w)
                setattr(a, name, v)
            from lyricsmith.svc_settings import default_fp16
            fp16 = (a.svc_fp16 == "on") if a.svc_fp16 else default_fp16(a.svc_quality)
            kw = dict(ref_wav=ref, engine=a.svc_engine, steps=a.svc_steps, semitone=a.svc_semitone,
                      onset_blend=a.onset_blend, clarity_mix=a.clarity_mix,
                      server=a.svc_server, quality=a.svc_quality, cfg_rate=a.svc_cfg,
                      chunk_lines=a.svc_chunk_lines, seed=a.svc_seed, asr_retry=not a.no_asr_retry,
                      asr_max=a.svc_asr_max, fp16=fp16, cache=not a.no_cache,
                      job_only=a.svc_job_only, retry_budget_s=a.svc_retry_budget_s)
            if a.focus == "on":                   # focus off = the exact old renderer call
                kw.update(focus=True, focus_strength=a.focus_strength)
            if a.svc_source != "world":
                kw.update(svc_source=a.svc_source)
            if a.onset_search != "v1":            # every *old* value = the exact old renderer call
                kw.update(onset_search=a.onset_search)
            if a.voice_gate != "v1":
                kw.update(gate_v=int(a.voice_gate[1:]))
            if a.svc_raw_register == "on" and a.svc_source == "raw":
                kw.update(raw_register=True)
            if a.svc_level_match == "on":
                kw.update(level_match=True)
        elif a.voice_name or a.svc_semitone is not None:
            warn("--voice-name/--svc-semitone ignored: need --renderer svc")
        dry = get_renderer(a.renderer, **kw).render_array(
            score, a.voice, octave=a.octave, formant=a.formant, seed=a.seed, expr=expr,
            onset_fix=a.onset_fix == "on", tag=a.tag, stretch_cap=a.stretch_cap,
            **({"geminate_fix": True} if a.geminate_fix == "on" else {}))
    if expr is not None:
        print("expression:", expr.summary())
    st = vocal_chain(dry)
    back = None
    if a.backing:
        back, names = ms.backing_audio(score, a.bpm, a.scale, st.shape[1], a.beat, sr=SR)
        print("chords per bar:", " ".join(names))
    out = master(st, back)
    wav = P(f"sing_world{a.tag}.wav")
    write_wav24(wav, out)
    mp3 = write_mp3(wav)
    mid = ex.write_midi(P(f"sing_world{a.tag}.mid"), score, a.bpm, a.octave)
    lrc = ex.write_lrc(P(f"sing_world{a.tag}.lrc"), score, os.path.basename(a.lyrics))
    print(f"render time {time.time() - T0:.1f} s | sample peak {20 * np.log10(np.abs(out).max()):.1f} dBFS"
          f" | true peak {true_peak_db(out):.1f} dBTP | {lufs(out):.1f} LUFS")
    if WARN:
        print("fallbacks/warnings:", *WARN, sep="\n  - ")
    print("wrote", *[os.path.abspath(p) for p in (wav, mp3, mid, lrc, P(f"score{a.tag}.json"),
                                                  P(f"delivery{a.tag}.txt")) if p], sep="\n  ")
    print(f'\nlisten: start "{os.path.abspath(wav)}"')


if __name__ == "__main__":
    main()
