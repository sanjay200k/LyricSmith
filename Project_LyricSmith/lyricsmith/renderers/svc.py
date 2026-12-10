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
from lyricsmith.svc_settings import resolve_svc, group_chunks, SVC_PRESETS, QUALITIES, DEFAULT_SEED  # noqa: F401

ENGINES = ("seed-vc", "soulx")
VOICES_DIR = os.path.join(jb.ROOT, "voices")
FAR_ST = 5.0                     # warn when reference and song pitch centres differ more than this


def voice_paths(name, voices_dir=None):
    """--voice-name NAME -> (voices/NAME_ref.wav, voices/NAME_info.json). Raises if the ref is missing."""
    d = voices_dir or VOICES_DIR
    ref, info = os.path.join(d, f"{name}_ref.wav"), os.path.join(d, f"{name}_info.json")
    if not os.path.isfile(ref):
        have = sorted(f[:-8] for f in os.listdir(d) if f.endswith("_ref.wav")) if os.path.isdir(d) else []
        raise FileNotFoundError(f"--voice-name {name}: {ref} not found (make it with tools/prepare_voice.py)"
                                f"; voices here: {', '.join(have) or 'none'}")
    return ref, info


def ref_median_midi(info_path):
    """median MIDI of the reference segment from prepare_voice's NAME_info.json (None if unknown)."""
    try:
        import json
        with open(info_path, encoding="utf-8") as f:
            j = json.load(f)
    except (OSError, ValueError):
        return None
    for k in ("pitch_range_ref", "pitch_range_all"):
        m = (j.get(k) or {}).get("median_midi")
        if m is not None:
            return float(m)
    return None


def song_median_midi(score, octave=0):
    """median sung MIDI note of the score after the --octave shift."""
    notes = [s["note"] for ln in score for s in ln.get("syllables", []) if s.get("note") is not None]
    return float(np.median(notes)) + 12 * octave if notes else None


def pitch_advice(score, octave, ref_midi, semitone=0.0, far=FAR_ST):
    """-> warning text or None. Seed-VC keeps the song's f0 (+ --svc-semitone), so a song far from
    the reference voice's own range makes it sing outside its comfort zone."""
    song = song_median_midi(score, octave)
    if song is None or ref_midi is None:
        return None
    gap = ref_midi - (song + semitone)
    if abs(gap) <= far:
        return None
    hint = f"--svc-semitone {int(round(gap + semitone)):+d}"
    if abs(gap) >= 9:
        hint += f" (or --octave {octave + int(round(gap / 12)):+d})"
    return (f"reference voice centre MIDI {ref_midi:.1f} vs song centre {song + semitone:.1f} "
            f"({gap:+.1f} st). Suggest {hint}")


def line_chunks(score, total_s, pre=0.25, post=0.35, gap=None, texts=False):
    """one [start_s, end_s] per lyric line (padding for onsets/release). Overlapping chunks stay
    separate: the worker crossfades them over the overlap. gap=N (old behaviour) merges chunks
    that come closer than N seconds. texts=True -> (chunks, line texts) (only with gap=None)."""
    out, txt = [], []
    for ln in score:
        syl = [s for s in ln.get("syllables", []) if "start_s" in s]
        if not syl:
            continue
        a = max(0.0, min(s["start_s"] for s in syl) - pre)
        b = min(total_s, max(s["start_s"] + s.get("dur_s", 0) for s in syl) + post)
        if out and gap is not None and a < out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        elif b > a:
            out.append([round(a, 3), round(b, 3)])
            txt.append(ln.get("text", ""))
    return (out, txt) if texts else out


def pause_gate(y, dry, sr=SR, thr_db=-45.0, min_s=0.15, ramp_s=0.03, hop_s=0.01):
    """keep the pauses of the plan: where the WORLD vocal is silent for >= min_s, the converted
    vocal is silenced too (30 ms ramps), so SVC noise/breath artefacts do not fill the pauses."""
    hop = int(hop_s * sr)
    n = int(np.ceil(len(dry) / hop))
    pad = np.concatenate([dry, np.zeros(n * hop - len(dry))])
    rms = np.sqrt((pad.reshape(n, hop) ** 2).mean(axis=1))
    ref = rms.max() + 1e-12
    quiet = 20 * np.log10(rms / ref + 1e-12) < thr_db
    keep = np.ones(n)
    k = 0
    while k < n:
        if quiet[k]:
            e = k
            while e < n and quiet[e]:
                e += 1
            if (e - k) * hop_s >= min_s:
                keep[k:e] = 0.0
            k = e
        else:
            k += 1
    r = max(1, int(ramp_s / hop_s))
    keep = np.convolve(keep, np.ones(r) / r, mode="same")
    g = np.repeat(keep, hop)[:len(y)]
    return y[:len(g)] * g if len(g) >= len(y) else y * np.concatenate([g, np.ones(len(y) - len(g))])


LEVEL_MAX_DB = 6.0


def level_match(y, src, chunks, sr=SR, skip=(), max_db=LEVEL_MAX_DB, ramp_s=0.04):
    """Seed-VC levels each chunk on its own, so the song's dynamics between chunks get lost (measured
    2026-12-10: SVC-minus-source level drifts 6.6 -> -0.3 dB over 4 chunks, joins jump up to 3.8 dB).
    Gain per chunk so its level vs the source equals the song median, clamped +-max_db, ramped.
    chunks = [[a_s, b_s], ...]; skip = fallback ranges (already the source). -> (y, report or None)."""
    y = np.asarray(y, dtype=np.float64)
    src = np.asarray(src, dtype=np.float64)

    def db(x):
        return 10 * np.log10(float(np.mean(x ** 2)) + 1e-12)
    rng, offs = [], []
    for a, b in chunks:
        i, j = max(0, int(a * sr)), min(len(y), int(b * sr))
        if j - i < int(0.3 * sr) or any(abs(a - fa) < 0.05 and abs(b - fb) < 0.05 for fa, fb in skip):
            continue
        if db(y[i:j]) < -80 or db(src[i:j]) < -80:
            continue
        rng.append((i, j))
        offs.append(db(y[i:j]) - db(src[i:j]))
    if len(rng) < 2:
        return y, None
    target = float(np.median(offs))
    gains = [float(np.clip(target - o, -max_db, max_db)) for o in offs]
    g = np.ones(len(y))
    for (i, j), gd in zip(rng, gains):
        g[i:j] = 10 ** (gd / 20)
    k = max(1, int(ramp_s * sr))
    g = np.convolve(np.pad(g, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, mode="valid")
    return y * g, {"offsets_db": [round(o, 1) for o in offs], "gains_db": [round(x, 1) for x in gains],
                   "target_db": round(target, 1)}


class SvcRenderer(Renderer):
    name = "svc"

    def __init__(self, ref_wav=None, engine="seed-vc", steps=None, semitone=0, workdir=None,
                 world=None, runner=None, keep_dry=True, server="auto", gate=True,
                 quality=None, cfg_rate=None, chunk_lines=None, seed=DEFAULT_SEED, asr_retry=True,
                 asr_max=None, fp16=True, cache=True, job_only=False, onset_blend=0.0, clarity_mix=0.0,
                 retry_budget_s=180.0, focus=False, focus_strength=0.7, svc_source="world",
                 onset_search="v1", gate_v=1, raw_register=False, level_match=False):
        if engine not in ENGINES:
            raise ValueError(f"unknown SVC engine {engine!r}; choose from {', '.join(ENGINES)}")
        jb.load_env()
        self.ref_wav = ref_wav or os.environ.get("SVC_REF_WAV")
        self.setting = resolve_svc(quality, steps, cfg_rate, chunk_lines)   # preset, explicit values win
        self.steps, self.cfg_rate = self.setting["steps"], self.setting["cfg_rate"]
        self.chunk_lines = self.setting["chunk_lines"]
        self.engine, self.semitone = engine, float(semitone)
        self.seed = DEFAULT_SEED if seed is None else int(seed)
        self.asr_retry, self.asr_max = bool(asr_retry), asr_max
        self.fp16, self.cache = bool(fp16), bool(cache)
        self.onset_blend, self.clarity_mix = float(onset_blend or 0), float(clarity_mix or 0)   # clarity.py
        self.focus, self.focus_strength = bool(focus), float(focus_strength)   # clarity.focus_mix
        if svc_source not in ("world", "raw"):
            raise ValueError(f"svc_source must be world or raw, not {svc_source!r}")
        self.svc_source = svc_source       # raw = lyricsmith/svc_source.py (WSOLA TTS -> SVC -> WORLD pitch)
        # 2026-12-10 fixes; the defaults here are the OLD behaviour, the CLI turns the fixes on
        self.onset_search = onset_search   # clarity.find_onset v2: skip the previous word's vowel
        self.gate_v = int(gate_v)          # worker voice gate v2: register + song check, gated ASR retakes
        self.raw_register = bool(raw_register)   # --svc-source raw: Seed-VC shift includes the pitch match
        self.level_match = bool(level_match)     # per-chunk level of the SVC vocal follows its source
        self.retry_budget_s = None if retry_budget_s is None else float(retry_budget_s)
        self.job_only = bool(job_only)    # write dry_world.wav + job.json, do not convert (sweeps)
        self.workdir = workdir or os.path.join(jb.ROOT, "out", "svc_work")
        self.world = world or WorldRenderer()
        self.real_runner = runner is None
        self.server = server
        self.runner = runner or (lambda w, j, d: jb.run_worker(w, j, d, server=self.server))
        self.gate = gate
        self.keep_dry = keep_dry
        self.last = {}                    # last result (tests / reports)

    def available(self):
        if self.real_runner and not jb.svs_python():
            return False, "no SVC venv: set SVS_PYTHON or create .venv_svs"
        if not self.ref_wav:
            return False, "no reference voice: pass --svc-ref or set SVC_REF_WAV"
        if not os.path.isfile(self.ref_wav):
            return False, f"reference voice not found: {self.ref_wav}"
        return True, ""

    def job(self, in_wav, out_wav, chunks=None, lines=None):
        """The job.json contract read by workers/svc_worker.py. chunks = one [a, b] per lyric line;
        they are grouped chunk_lines at a time into "chunks", the per-line list stays in
        "score_chunks" (+ "lines" = line texts) for per-line checks."""
        j = {"task": "svc", "engine": self.engine, "in_wav": os.path.abspath(in_wav),
             "out_wav": os.path.abspath(out_wav), "ref_wav": os.path.abspath(self.ref_wav),
             "f0_condition": True, "auto_f0_adjust": False, "semitone": self.semitone,
             "steps": self.steps, "cfg_rate": self.cfg_rate, "length_adjust": 1.0,
             "chunk_lines": self.chunk_lines, "sr_hint": SR, "seed": self.seed,
             "asr_retry": self.asr_retry, "asr_max": self.asr_max, "asr_device": "cpu",
             "retry_budget_s": self.retry_budget_s,
             "fp16": self.fp16, "cache": self.cache, "gate": True, **({"gate_v": self.gate_v} if self.gate_v > 1 else {}),
             "setting": {"name": self.setting["name"], "quality": self.setting["quality"],
                         "steps": self.steps, "cfg_rate": self.cfg_rate,
                         "chunk_lines": self.chunk_lines, "length_adjust": 1.0}}
        if getattr(self, "client", None) is not None:      # every client flag -> cache key (v2)
            j["client"] = self.client
        if getattr(self, "code_hash", None):
            j["code_hash"] = self.code_hash
        if chunks:
            j["chunks"] = group_chunks(chunks, self.chunk_lines)
            j["score_chunks"] = [list(c) for c in chunks]
            if lines is not None:
                j["lines"] = list(lines)
        return j

    def shifted_dry(self, dry, semitone):
        """the WORLD vocal at the converted voice's pitch (voice_gate.shift_dry); cached per render.
        Used for every clarity blend and every fallback, so no second voice an octave away."""
        key = (id(dry), float(semitone or 0))
        if getattr(self, "_shift_key", None) != key:
            from lyricsmith import voice_gate as vg
            try:
                self._shift = vg.shift_dry(dry, semitone, SR)
            except ImportError:                               # no pyworld (old venv, fakes): unshifted
                self._shift = dry
            self._shift_key = key
            if float(semitone or 0):
                print(f"  WORLD vocal for clarity / fallback moved {float(semitone):+g} st to the converted voice")
        return self._shift

    def render_array(self, score, voice, tag="", **opts):
        cap = [] if self.svc_source == "raw" else None
        if cap is None:
            dry = self.world.render_array(score, voice, **opts)
        else:
            dry = self.world.render_array(score, voice, capture=cap, **opts)
        match_st = float(self.semitone or 0)                 # pitch-match shift of the converted voice
        print(f"TTS voice for the whole song: {voice}")
        ok, why = self.available()
        if not ok:
            warn(f"--renderer svc: {why}; using the WORLD vocal")
            self.last = {"ok": False, "error": why}
            return dry
        from lyricsmith import voice_gate as vg
        try:
            self.code_hash = vg.worker_code_hash()
        except Exception:                                    # noqa: BLE001  (no worker file: fakes)
            self.code_hash = None
        self.client = vg.client_settings(voice, opts, svc_source=self.svc_source, focus=self.focus,
                                         focus_strength=self.focus_strength if self.focus else None,
                                         onset_blend=self.onset_blend, clarity_mix=self.clarity_mix,
                                         importance=vg.importance_hash(score) if self.focus else None,
                                         **self.fix_flags())
        wd = os.path.join(self.workdir, tag.strip("_") or "default")
        os.makedirs(wd, exist_ok=True)
        in_wav, out_wav = os.path.join(wd, "dry_world.wav"), os.path.join(wd, "svc_out.wav")
        if os.path.exists(out_wav):
            os.remove(out_wav)                                   # never reuse an old result
        raw = None
        if cap is not None and cap and all("x" in c for c in cap):
            from lyricsmith import svc_source as ss
            src, midi, voiced = ss.build(cap, len(dry))
            semi = ss.speech_semitone(src, midi)
            raw = (midi, voiced, self.semitone)
            if self.raw_register and match_st:             # convert in the TARGET register (pitch match
                semi = int(round(semi + match_st))         # included), not the TTS's: timbre follows pitch
                print(f"SVC source raw: Seed-VC shift includes the pitch match {match_st:+g} st (--svc-raw-register on)")
            self.semitone = float(semi)                    # whole steps toward the melody; WORLD does the rest
            self.source = {"kind": "raw", "sha": vg.wav_head_sha(src), "sha_full": vg.wav_sha(src)}
            print(f"SVC source raw: Seed-VC input sha256 {self.source['sha_full']} (whole file)")
            jb.write_wav_mono(in_wav, src, SR)
            jb.write_wav_mono(os.path.join(wd, "raw_source.wav"), src, SR)
            print(f"SVC source raw: TTS time-warped (WSOLA, speech pitch kept), Seed-VC shift {semi:+d} st, "
                  f"then one WORLD pass sets the melody")
        else:
            if cap is not None:
                warn("--svc-source raw: no time map from the WORLD renderer; feeding the WORLD vocal")
            self.source = {"kind": "world", "sha": vg.wav_head_sha(dry), "sha_full": vg.wav_sha(dry)}
            jb.write_wav_mono(in_wav, dry, SR)
        print(f"SVC ({self.engine}, {self.setting['quality']} = {self.setting['name']}: {self.steps} steps, "
              f"cfg {self.cfg_rate}, {self.chunk_lines} line(s)/chunk) on the WORLD vocal, wait...")
        chunks, lines = line_chunks(score, len(dry) / SR, texts=True)
        if self.job_only:
            import json
            jp = os.path.join(wd, "job.json")
            with open(jp, "w", encoding="utf-8") as f:
                json.dump(dict(self.job(in_wav, out_wav, chunks, lines), result_json=os.path.join(wd, "result.json")),
                          f, ensure_ascii=False, indent=2)
            print(f"SVC job only: wrote {jp} (dry WORLD vocal + {len(chunks)} line chunks); no conversion, "
                  f"the song uses the WORLD vocal")
            self.last = {"ok": True, "job_only": True, "job_json": jp}
            return dry
        res = self.runner("svc_worker.py", self.job(in_wav, out_wav, chunks, lines), wd)
        if raw is not None:
            self.semitone = raw[2]
        self.last = res
        if not res.get("ok") or not os.path.isfile(out_wav):
            warn(f"--renderer svc failed ({res.get('error', 'no output')}); using the WORLD vocal"
                 f"{' moved %+g st to the target voice range' % match_st if match_st else ''}")
            return self.shifted_dry(dry, match_st)
        for c in res.get("chunks", []):
            what = f"retry line {c['retry_line']}" if c.get("retry_line") else f"chunk {c['chunk'] + 1}"
            print(f"  SVC {what}: {c['start_s']}-{c['end_s']} s, {c['steps']} steps, "
                  f"{c['seconds']} s{' (RTF ' + str(c['rtf']) + ')' if 'rtf' in c else ''}, {c['device']}, "
                  f"peak VRAM {c['peak_vram_mb']} MB")
        if "convert_s" in res:
            print(f"  SVC total: model load {res.get('load_s')} s{' (server: already loaded)' if res.get('server') and not res.get('load_s') else ''}"
                  f", {len(res.get('chunks', []))} lines converted in {res['convert_s']} s, job {res.get('seconds')} s")
        if "peak_vram_mb" in res:
            print(f"  SVC peak VRAM {res['peak_vram_mb']} MB allocated / {res.get('peak_vram_reserved_mb')} MB "
                  f"reserved on {res.get('device')} (fp16 {res.get('fp16')})")
        asr = res.get("asr") or {}
        if asr.get("lines") is not None:
            print(f"  SVC clarity check (whisper, {asr.get('device')}): {len(asr['lines'])} lines, mean error "
                  f"{asr.get('mean_err')}, {asr.get('retries', 0)} retried ({asr.get('retry_steps')} steps), "
                  f"{asr.get('kept', 0)} kept, {asr.get('seconds')} s; seed {res.get('seed')}")
        elif asr.get("skipped"):
            print(f"  SVC clarity check skipped: {asr['skipped']}")
        ca = res.get("cache") or {}
        if "hits" in ca:
            print(f"  SVC cache: {ca['hits']} chunk(s) reused, {ca['misses']} converted, {ca['stored']} stored "
                  f"({ca.get('dir')})")
        for w in res.get("warnings", []):
            warn("svc: " + w)
        y, sr = jb.read_wav_mono(out_wav)
        y = jb.fit_length(jb.resample(y, sr, SR), len(dry))
        if self.level_match:
            src_in, _ = jb.read_wav_mono(in_wav)
            y, lm = level_match(y, jb.fit_length(src_in, len(y)), group_chunks(chunks, self.chunk_lines), SR,
                                skip=res.get("fallback_chunks") or [])
            self.level_report = lm
            if lm:
                print("  SVC level match: chunk gains " + ", ".join(f"{g:+.1f}" for g in lm["gains_db"])
                      + f" dB (offsets vs source were {', '.join(f'{o:+.1f}' for o in lm['offsets_db'])} dB)")
        gate = res.get("gate") or []
        if gate:
            bad = [g for g in gate if g.get("fail")]
            if res.get("voice_ok") is False:
                bar = "=" * 70
                warn(f"{bar}\nVOICE: the whole song is far from the reference voice (speaker median "
                     f"{gate[0].get('spk_med')}). It may sound like another singer.\n{bar}")
            print(f"  voice gate: {len(gate)} chunk(s) checked (speaker median "
                  f"{gate[0].get('spk_med')}), {len(bad)} failed first take, "
                  f"{sum(g['path'].startswith('gate retry') for g in gate)} fixed by retry, "
                  f"{sum(g['path'] == 'fallback' for g in gate)} fallback")
        fb = res.get("fallback_chunks") or []
        if fb:
            y = vg.fill_fallback(y, self.shifted_dry(dry, match_st), fb, SR)
            bar = "=" * 70
            warn(f"{bar}\nVOICE GATE: {len(fb)} chunk(s) still sounded like another voice after 4 retries.\n"
                 f"They use the WORLD vocal moved {match_st:+g} st to the target voice range instead:\n  "
                 + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in fb) + f"\n{bar}")
        if raw is not None:
            from lyricsmith import svc_source as ss
            y = ss.repitch(y, raw[0] + raw[2], raw[1], SR)     # melody + the pitch-match shift
            if self.keep_dry:
                jb.write_wav_mono(os.path.join(wd, "svc_repitched.wav"), y, SR)
            print("  SVC source raw: melody set by one WORLD pass on the converted voice")
        if self.focus:                            # --focus on: clarity only on important words
            from lyricsmith import clarity as cl, importance as im
            table = im.word_table(score)
            y, frep = cl.focus_mix(y, self.shifted_dry(dry, match_st), table, SR, self.focus_strength,
                                   self.onset_blend, self.clarity_mix,
                                   **({"search": self.onset_search} if self.onset_search != "v1" else {}))
            self.focus_report = frep
            print(f"  SVC focus clarity (strength {self.focus_strength:g}): {frep['key']} key / {frep['normal']} "
                  f"normal / {frep['soft']} soft words, {frep['regions']} regions; normal words onset blend "
                  f"{self.onset_blend:g} + clarity mix {self.clarity_mix:g}; auto-repair {frep['repair_passes']} "
                  f"pass(es){': ' + ', '.join(frep['repaired']) if frep['repaired'] else ''}")
            if self.keep_dry:
                jb.write_wav_mono(os.path.join(wd, "svc_clarity.wav"), y, SR)
            y = pause_gate(y, dry)
        elif self.onset_blend > 0 or self.clarity_mix > 0:
            from lyricsmith import clarity as cl
            spans = cl.consonant_onsets(dry, SR, score, self.onset_search) if self.onset_blend > 0 else []
            src = self.shifted_dry(dry, match_st)               # same pitch as the converted voice
            y = cl.clarity_mix(cl.onset_blend(y, src, spans, self.onset_blend, SR), src, self.clarity_mix, SR)
            print(f"  SVC consonant protection: onset blend {self.onset_blend:g} at {len(spans)} word onsets, "
                  f"clarity mix {self.clarity_mix:g} (WORLD > 2 kHz)")
            if self.keep_dry:
                jb.write_wav_mono(os.path.join(wd, "svc_clarity.wav"), y, SR)
            y = pause_gate(y, dry)
        peak = np.abs(y).max()
        if not np.isfinite(peak) or peak < 1e-6:
            warn("--renderer svc: converted vocal is silent/invalid; using the WORLD vocal")
            return self.shifted_dry(dry, match_st)
        print(f"SVC done in {res.get('seconds', '?')} s ({res.get('model', self.engine)})")
        y = y / peak * 0.9
        if self.keep_dry:                         # for tools/ab_pack.py: stage 4 + how it was made
            jb.write_wav_mono(os.path.join(wd, "svc_final.wav"), y, SR)
            self.write_render_json(wd, voice, opts)
        else:
            os.remove(in_wav)
        return y

    def fix_flags(self):
        """the 2026-12-10 fix flags that are NOT the old value (cache key + render.json)."""
        d = {}
        if self.onset_search != "v1":
            d["onset_search"] = self.onset_search
        if self.gate_v != 1:
            d["voice_gate"] = f"v{self.gate_v}"
        if self.raw_register and self.svc_source == "raw":
            d["svc_raw_register"] = True
        if self.level_match:
            d["svc_level_match"] = True
        return d

    def write_render_json(self, wd, voice, opts):
        """render.json = the facts ab_pack needs to rebuild stage 1 (raw TTS) and label the pack."""
        import json
        info = {"voice": voice, "octave": opts.get("octave"), "stretch_cap": opts.get("stretch_cap"),
                "engine": self.engine, "setting": self.setting, "semitone": self.semitone,
                "seed": self.seed, "onset_blend": self.onset_blend, "clarity_mix": self.clarity_mix,
                "fp16": self.fp16, "ref_wav": os.path.abspath(self.ref_wav) if self.ref_wav else None}
        if self.focus:
            info["focus"] = {"strength": self.focus_strength, **getattr(self, "focus_report", {})}
        if self.svc_source != "world":
            info["svc_source"] = self.svc_source
        res = self.last or {}
        info.update(self.fix_flags(), voice_ok=res.get("voice_ok"), ref_f0=res.get("ref_f0"),
                    level_match_report=getattr(self, "level_report", None))
        info.update(tts_voice=voice, source=getattr(self, "source", None), code_hash=getattr(self, "code_hash", None),
                    client=getattr(self, "client", None), gate=res.get("gate"), joins=res.get("joins"),
                    fallback_chunks=res.get("fallback_chunks") or [], cache=res.get("cache"),
                    chunks=[{k: c.get(k) for k in ("chunk", "start_s", "end_s", "steps", "device", "cached",
                                                   "retry_line", "gate_retry")} for c in res.get("chunks", [])])
        import sys
        _vr = sys.modules.get("lyricsmith.vocal_renderer")        # loaded only when WORLD really ran
        info["tts_fallback_lines"] = list(getattr(_vr, "TTS_FALLBACK", [])) if _vr else []
        with open(os.path.join(wd, "render.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
