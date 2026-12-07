"""LyricSmith v2: lyrics -> score.json (with singer tricks) -> preview.wav
Input = plain lyrics. Program decides phrasing, dynamics, vibrato, etc.

Run:   py make_song.py --lyrics japan.txt --bpm 90
Flags: --scale minor|major|pentatonic   --seed N   --tag _name
       --beat pop|ballad|none   drum style (default pop)
       --no-backing       voice only, no chords/bass/drums
       --stems            also save _voice.wav and _backing.wav
       --plain            all tricks off (compare)
       --off vibrato,scoop   turn some tricks off
Tricks: dynamics rubato backphrase emphasis cadence scoop fall vibrato
        swell portamento melisma breath staccato drift fermata
Voice is still a robot sine tone. Backing = chords + bass + drums (synth).
"""
import json, os, re, random, math, sys, wave, argparse
from collections import Counter
import numpy as np
from text_frontend import tamil
from lyricsmith.lyrics_parser import (FUNC, LABEL, ROLE, read_lyrics, require_notes,  # noqa: F401
                                      end_punct, parse, ONSETS, _onset_ok, syllables, build_line)
from lyricsmith.song_structure import STANZA_GAP, is_closed, line_gap, line_info  # noqa: F401
from lyricsmith.melody_generator import TONIC, SCALES, midi_hz  # noqa: F401  (moved, day 1)

from lyricsmith.audio_mixer import PREVIEW_SR as SR   # 22050 preview / sing_voice rate (sing_world: 44.1k)
from lyricsmith.audio_mixer import (ROMAN, pick_chords, _add, _pad, _bass, _kick, _snare,  # noqa: F401
                                    _hat, backing_audio, write_wav)
ALL_TRICKS = ["dynamics", "rubato", "backphrase", "emphasis", "cadence", "scoop",
              "fall", "vibrato", "swell", "portamento", "melisma", "breath",
              "staccato", "drift", "fermata"]


# ---------- 0. shared helpers ----------
def utf8_console():
    """Print Tamil etc. on a cp1252 Windows console without crashing."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# ---------- 2. annotate: singer tricks ----------
def annotate(lines, bpm, seed=1, scale="minor", off=frozenset()):
    rnd = random.Random(seed)
    on = lambda k: k not in off
    iv = SCALES[scale]; n = len(iv)
    dom = iv.index(7) if 7 in iv else n - 1
    note_of = lambda d: TONIC + iv[d % n] + 12 * (d // n)
    beat = 60 / bpm
    N = len(lines)
    t, score = 0.0, []

    for lid in range(N):
        role, line, _, k_st, st_end = line_info(lines, lid)
        phrases, ends = build_line(line)
        if not phrases:
            continue
        group = role.endswith("group")
        final_line = lid == N - 1
        f = lid / max(1, N - 1)
        base_db = (-17 + 9 * f) if on("dynamics") else -12
        closed = is_closed(end_punct(line), k_st, final_line)
        if not on("cadence"):
            closed = True

        # chant line: fa fa fa fa
        allsyl = [s for ph in phrases for w in ph for s in syllables(w)]
        if len(allsyl) >= 4 and len(set(allsyl)) == 1:
            out, st = [], t
            for s in allsyl:
                out.append(dict(t=s, note=note_of(0), start_s=round(st, 3),
                                dur_s=round(0.25 * beat, 3),
                                vol_db=-14 + (4 if group else 0),
                                style="chant", tricks=["chant"]))
                st += 0.25 * beat
            score.append(dict(id=lid, role=role, text=line, syllables=out))
            t = st + line_gap(False, st_end and not final_line, beat)
            continue

        if final_line and on("dynamics"):
            t += 0.5 * beat                           # breath before last line
        off_s = (0.05 if f < 0.5 else -0.03) if on("backphrase") else 0.0
        t = max(0.0, t + off_s)                       # laid back early, ahead late
        out = []

        for pi, (ph, endch) in enumerate(zip(phrases, ends)):
            last_phrase = pi == len(phrases) - 1
            content = [w for w in ph if w.lower() not in FUNC]
            keyw = max(content, key=len) if content else None
            recs = []
            for w in ph:
                sy = syllables(w)
                func = w.lower() in FUNC
                stretch = bool(re.search(r"[aeiou]{2}", w.lower())) and not func
                for k, s in enumerate(sy):
                    recs.append(dict(t=s, func=func, first=(k == 0),
                                     key=(w == keyw and k == 0), stretch=stretch))
            m = len(recs)
            target = (0 if closed else dom) if last_phrase else 2
            start_deg = 1 if pi == 0 else 2
            peak = 2 + 2 * f
            pn, scooped = None, False

            for j, r in enumerate(recs):
                p = j / (m - 1) if m > 1 else 1.0
                is_end = j == m - 1
                tricks = []

                # melody: arch, then settle on cadence note
                arch = start_deg + peak * math.sin(math.pi * p)
                deg = round(arch * (1 - p ** 3) + target * p ** 3)
                if r["key"]:
                    deg += 1
                if rnd.random() < 0.2 and not is_end:
                    deg += rnd.choice([-1, 1])
                deg = max(0, deg)
                if is_end:
                    deg = target
                note = note_of(deg)

                # length
                if not on("emphasis"):
                    b = 0.5
                else:
                    b = 0.35 if r["func"] else 1.0 if r["key"] else 0.75 if r["first"] else 0.55
                    if r["stretch"]:
                        b *= 1.3; tricks.append("vowel_stretch")
                    if r["key"]:
                        tricks.append("key_word")
                if is_end:
                    b *= 2.2 if not last_phrase else (3.0 if closed else 2.4)
                    if final_line and last_phrase and on("fermata"):
                        b *= 2.2; tricks.append("fermata")
                if on("rubato"):
                    rf = 1 + 0.07 * math.sin(2 * math.pi * p + lid)
                    if j == m - 2 and m > 2:
                        rf *= 1.12
                    if is_end:
                        rf *= 1.25
                        tricks.append("ritardando")
                    b *= rf
                dur = b * beat

                # volume
                vol = base_db
                if on("dynamics"):
                    if r["first"] and not r["func"]:
                        vol += 4
                    if r["func"]:
                        vol -= 4
                    vol += 3 * math.sin(math.pi * p / 2) - 2 * p ** 3
                    if r["key"]:
                        vol += 3
                if group:
                    vol += 4
                vol = max(-30, min(-3, round(vol, 1)))

                e = dict(t=r["t"], note=note, dur_s=dur, vol_db=vol,
                         style=("hold" if is_end and last_phrase else "shout" if group else "normal"))

                if on("staccato") and r["func"]:
                    e["gate"] = 0.7; tricks.append("staccato")
                if on("scoop") and not scooped and not r["func"] and r["first"] and j <= 1:
                    e["bend_start_st"] = -1.0; tricks.append("scoop"); scooped = True
                if on("portamento") and pn is not None and abs(note - pn) >= 3:
                    e["glide_from"] = pn; tricks.append("portamento")
                if on("breath"):
                    if lid == 0 or (pi == 0 and j == 0):
                        e["breath"] = 0.3; tricks.append("breath_onset")
                    if base_db < -15:
                        e["breath"] = max(e.get("breath", 0), 0.15)
                        if "breathy" not in tricks:
                            tricks.append("breathy")
                if on("drift"):
                    e["detune_cents"] = round(rnd.uniform(-8, 8), 1)
                if on("vibrato") and dur >= 0.55:
                    big = final_line and is_end
                    e["vib_cents"] = 45 if big else 35
                    e["vib_delay"] = 0.3 if big else 0.4
                    tricks.append("delayed_vibrato")
                if on("swell") and dur >= 0.8:
                    if final_line and is_end:
                        e["shape"] = "fade"; tricks.append("fade_out")
                    else:
                        e["shape"] = "swell"; tricks.append("messa_di_voce")

                did_run = False
                if (on("melisma") and closed and not final_line and is_end
                        and last_phrase and dur >= 1.2 * beat):
                    did_run = True
                    parts = [(deg + 2, 0.35), (deg + 1, 0.30), (deg, 0.35)]
                    for q, (d2, frac) in enumerate(parts):
                        ee = dict(e); ee["t"] = r["t"] if q == 0 else "~"
                        ee["note"] = note_of(d2); ee["dur_s"] = dur * frac
                        if q < 2:
                            ee.pop("vib_cents", None); ee.pop("vib_delay", None)
                            ee.pop("shape", None)
                        if q > 0:
                            ee.pop("bend_start_st", None); ee.pop("breath", None)
                            ee.pop("glide_from", None)
                        ee["tricks"] = tricks + ["melisma"]
                        out.append(ee)
                    pn = note_of(deg)
                if (not did_run and on("fall") and is_end and last_phrase
                        and closed and not final_line):
                    e["bend_end_st"] = -1.2; tricks.append("fall")
                if not did_run:
                    e["tricks"] = tricks
                    out.append(e)
                    pn = note

            t_ph = 0.35 * beat if not last_phrase else 0.0
            # place syllables of this phrase on the time grid
            # (start times assigned after loop to keep one pass)
            out.append(dict(_pause=t_ph))

        # assign start times, drop pause markers
        final_out, tt = [], t
        for e in out:
            if "_pause" in e:
                tt += e["_pause"]
                continue
            e["start_s"] = round(tt, 3)
            e["dur_s"] = round(e["dur_s"], 3)
            tt += e["dur_s"]
            final_out.append(e)
        t = tt - off_s + line_gap(closed, st_end and not final_line, beat)
        score.append(dict(id=lid, role=role, text=line, syllables=final_out))
    return score


# ---------- 3. voice render ----------
def voice_audio(score, sr=SR):
    syl = [s for l in score for s in l["syllables"]]
    if not syl:                                        # empty lyrics: 1 s of silence
        return np.zeros(sr)
    end = max(s["start_s"] + s["dur_s"] for s in syl) + 1.0
    audio = np.zeros(int(end * sr) + sr)
    rng = np.random.default_rng(0)
    for l in score:
        for s in l["syllables"]:
            dur = s["dur_s"]
            n = int(dur * sr)
            if n < 20:
                continue
            tt = np.arange(n) / sr
            semis = np.zeros(n)
            g = s.get("glide_from")
            if g is not None:                                  # portamento
                semis += (g - s["note"]) * np.exp(-tt / 0.035)
            if s.get("bend_start_st"):                         # scoop
                semis += s["bend_start_st"] * np.exp(-tt / 0.05)
            if s.get("bend_end_st"):                           # fall
                semis += s["bend_end_st"] * np.clip((tt / dur - 0.7) / 0.3, 0, 1)
            vc = s.get("vib_cents", 0)
            if vc:                                             # delayed vibrato
                ramp = np.clip((tt - s.get("vib_delay", 0.4) * dur) / 0.2, 0, 1)
                semis += ramp * (vc / 100) * np.sin(2 * np.pi * 5.5 * tt)
            semis += s.get("detune_cents", 0) / 100
            ph = 2 * np.pi * np.cumsum(midi_hz(s["note"] + semis)) / sr
            w = (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.3 * np.sin(3 * ph)
                 + 0.15 * np.sin(4 * ph))
            sound = dur * s.get("gate", 1.0)
            env = np.minimum(1, tt / 0.02) * np.clip((sound - tt) / 0.05, 0, 1)
            shape = s.get("shape")
            if shape == "swell":                               # messa di voce
                env *= 0.55 + 0.45 * np.sin(np.pi * tt / dur)
            elif shape == "fade":
                env *= 1 - 0.6 * np.clip((tt / dur - 0.4) / 0.6, 0, 1)
            br = s.get("breath", 0)
            if br:                                             # breath noise
                w = w + rng.standard_normal(n) * br * 0.5 * (0.3 + 0.7 * np.exp(-tt / 0.12))
            a = int(s["start_s"] * sr)
            audio[a:a + n] += w * env * 10 ** (s["vol_db"] / 20)
    return audio / max(1e-9, np.abs(audio).max())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lyrics", default="lyrics.txt")
    ap.add_argument("--bpm", type=int, default=90)
    ap.add_argument("--scale", default="minor", choices=list(SCALES))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plain", action="store_true", help="all tricks off")
    ap.add_argument("--off", default="", help="comma list of tricks to turn off")
    ap.add_argument("--tag", default="", help="suffix for output names")
    ap.add_argument("--beat", default="pop", choices=["pop", "ballad", "none"])
    ap.add_argument("--no-backing", action="store_true")
    ap.add_argument("--stems", action="store_true")
    a = ap.parse_args()
    utf8_console()
    off = set(ALL_TRICKS) if a.plain else {x.strip() for x in a.off.split(",") if x.strip()}
    bad = off - set(ALL_TRICKS)
    if bad:
        ap.error(f"unknown trick(s): {', '.join(sorted(bad))}. valid: {', '.join(ALL_TRICKS)}")
    score = annotate(read_lyrics(a.lyrics), a.bpm, a.seed, a.scale, frozenset(off))
    require_notes(score, a.lyrics)
    jf, wf_ = f"score{a.tag}.json", f"preview{a.tag}.wav"
    with open(jf, "w", encoding="utf-8") as f:
        json.dump(score, f, ensure_ascii=False, indent=2)
    voice = voice_audio(score)
    if a.no_backing:
        mix = voice
    else:
        back, names = backing_audio(score, a.bpm, a.scale, len(voice), a.beat)
        mix = voice * 0.9 + back
        print("chords per bar:", " ".join(names))
        if a.stems:
            write_wav(f"preview{a.tag}_voice.wav", voice)
            write_wav(f"preview{a.tag}_backing.wav", back)
    write_wav(wf_, mix)
    cnt = Counter(x for l in score for s in l["syllables"] for x in s.get("tricks", []))
    print(f"lines={len(score)} syllables={sum(len(l['syllables']) for l in score)}")
    print("tricks used:", dict(cnt) if cnt else "none")
    print("wrote", jf, wf_)
