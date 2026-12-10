"""Tamil preset (--tamil-preset auto|on|off): settings that keep Tamil words clear.

Detects Tamil script (any Tamil letter) or Tanglish (Tamil in Latin letters: >= 15 % common
Tamil words, at least 2). Fills ONLY the options you did not type:
  octave 0           the ta-IN TTS voices are female: their own range, no strain
  expression light   scoop / drift / vibrato on HELD vowels only (tools/expr_light_held.json);
                     short syllables and consonants keep the plain note (2026-12-10; was off)
  bpm 80             room for every akshara
  stretch cap 2x     a line sung > 2x longer than spoken -> slower TTS instead of longer vowels
  svc pitch match on, onset blend 0.4, clarity mix 0.15   (only used by --renderer svc)
  geminate fix on    ம்ம ல்ல: consonant 1.75x; ப்ப த்த: closure never squeezed (needs onset fix)
  focus on           SVC clarity only on important words (importance.py; --focus-strength 0.7)
  voice              Tamil script + a non ta-IN voice -> ta-IN-PallaviNeural (tamil_voice)
Without the preset (English, or --tamil-preset off) the old defaults stay: octave -1,
expression on, bpm 80, no stretch cap, onset blend 0, clarity mix 0, geminate fix off, focus off.
"""
import re

from lyricsmith.tamil_prosody import has_tamil

PRESET = {"octave": 0, "expression": "light", "bpm": 80, "stretch_cap": 2.0,
          "svc_pitch_match": "on", "onset_blend": 0.4, "clarity_mix": 0.15, "geminate_fix": "on",
          "focus": "on"}
DEFAULTS = {"octave": -1, "expression": "on", "bpm": None, "stretch_cap": None,
            "svc_pitch_match": "on", "onset_blend": 0.0, "clarity_mix": 0.0, "geminate_fix": "off",
            "focus": "off"}
FLAG = {k: "--" + k.replace("_", "-") for k in PRESET}

TANGLISH = set("""
nee naan naa enna enakku unakku unnai ennai unnoda ennoda un en kadhal kaadhal kaathal vaa vaa po poga
nenje nenjam kanne kannu penne anbe uyire uyir nila nilave nilavu mazhai kanavu kanavugal vaanam vaanil
kaatru kaatre solla sollu sollividu paadu paattu manasu manam azhagu azhage ullam thaan dhaan illa illai
venum vendum oru ithu idhu adhu athu naal iravu iravil paarvai idhayam ennil unnil kooda thaane romba
konjam ponnu paiyan amma appa vandhu vanthu varum varuven pogum ninaivu ninaivil kalyanam kannil
""".split())
TANGLISH_SHARE = 0.15


def detect(lines):
    """list of lyric lines (or one string) -> 'ta' (Tamil script), 'tanglish' or None."""
    text = lines if isinstance(lines, str) else " ".join(lines)
    if has_tamil(text):
        return "ta"
    words = [w for w in re.findall(r"[a-z]+", text.lower())]
    hits = sum(w in TANGLISH for w in words)
    if words and hits >= 2 and hits / len(words) >= TANGLISH_SHARE:
        return "tanglish"
    return None


def resolve(args, lang, mode="auto", given=()):
    """set every PRESET key on args (argparse Namespace). Typed flags (names in `given`, or a value
    that is not None) always win. -> list of (key, value, source) with source preset|you|default.
    mode: auto = preset when lang is Tamil/Tanglish; on = always; off = never."""
    use = mode == "on" or (mode == "auto" and lang is not None)
    out = []
    for k in PRESET:
        v = getattr(args, k, None)
        if k in given or v is not None:
            out.append((k, v, "you"))
            continue
        nv = PRESET[k] if use else DEFAULTS[k]
        setattr(args, k, nv)
        out.append((k, nv, "preset" if use else "default"))
    return out, use


TA_VOICE = "ta-IN-PallaviNeural"


def tamil_voice(voice, lang):
    """Tamil script lyrics need a ta-IN edge voice: an English voice gets no audio from edge-tts,
    falls back to SAPI and crashes pyworld (0xC0000374). -> (voice to use, note or None).
    Only for lang "ta" (Tanglish is Latin text: any voice can read it)."""
    if lang != "ta" or (voice and voice.lower().startswith("ta-in")):
        return voice, None
    if voice:
        return TA_VOICE, f"--voice {voice} cannot read Tamil script; using {TA_VOICE}"
    return TA_VOICE, None


def describe(rows, lang):
    names = {"ta": "Tamil", "tanglish": "Tanglish"}
    def show(k, v):
        if k == "stretch_cap":
            return f"stretch cap {v:g}x" if v else "stretch cap off"
        return f"{FLAG[k][2:].replace('-', ' ')} {v}"
    pre = [show(k, v) for k, v, src in rows if src == "preset"]
    you = [f"{FLAG[k]} {v}" for k, v, src in rows if src == "you"]
    return (f"Tamil preset ({names.get(lang, 'forced on')}): " + ", ".join(pre)
            + (f" (you set: {', '.join(you)})" if you else ""))
