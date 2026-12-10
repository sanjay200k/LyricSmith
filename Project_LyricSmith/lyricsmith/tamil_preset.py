"""Tamil preset (--tamil-preset auto|on|off): settings that keep Tamil words clear.

Detects Tamil script (any Tamil letter) or Tanglish (Tamil in Latin letters: >= 15 % common
Tamil words, at least 2). Fills ONLY the options you did not type:
  octave 0           the ta-IN TTS voices are female: their own range, no strain
  expression off     no scoops/drifts across consonants (they smear short Tamil syllables)
  bpm 80             room for every akshara
  stretch cap 2x     a line sung > 2x longer than spoken -> slower TTS instead of longer vowels
  svc pitch match on, onset blend 0.4, clarity mix 0.15   (only used by --renderer svc)
  geminate fix on    ப்ப த்த: silent closure + raw burst; ம்ம ல்ல: longer consonant (needs onset fix)
Without the preset (English, or --tamil-preset off) the old defaults stay: octave -1,
expression on, bpm 80, no stretch cap, onset blend 0, clarity mix 0, geminate fix off.
"""
import re

from lyricsmith.tamil_prosody import has_tamil

PRESET = {"octave": 0, "expression": "off", "bpm": 80, "stretch_cap": 2.0,
          "svc_pitch_match": "on", "onset_blend": 0.4, "clarity_mix": 0.15, "geminate_fix": "on"}
DEFAULTS = {"octave": -1, "expression": "on", "bpm": None, "stretch_cap": None,
            "svc_pitch_match": "on", "onset_blend": 0.0, "clarity_mix": 0.0, "geminate_fix": "off"}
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
