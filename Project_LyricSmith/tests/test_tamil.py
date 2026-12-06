"""Tamil front-end tests (text_frontend/tamil.py + hold rules in delivery.build_score).

   .venv311\\Scripts\\python.exe tests\\test_tamil.py
"""
import json, os, sys, tempfile, traceback
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import make_song as ms
import delivery as dv
import export as ex
from text_frontend import tamil as ta

try:
    import sing_world as sw
except ImportError:
    sw = None

DATA = os.path.join(HERE, "data", "tamil_lines.txt")
VOICE_TA = "ta-IN-PallaviNeural"

# word -> [(syllable, length, coda_type, weight, romanized)]   hand-checked
GOLD = {
    "அம்மா":   [("அம்", "kuril", "sonorant", "heavy", "am"), ("மா", "nedil", None, "heavy", "mā")],
    "தமிழ்":   [("த", "kuril", None, "light", "ta"), ("மிழ்", "kuril", "sonorant", "heavy", "miḻ")],
    "கண்ணே":   [("கண்", "kuril", "sonorant", "heavy", "kaṇ"), ("ணே", "nedil", None, "heavy", "ṇē")],
    "பாட்டு":  [("பாட்", "nedil", "stop", "heavy", "pāṭ"), ("டு", "kuril", None, "light", "ṭu")],
    "ஸ்ரீ":     [("ஸ்ரீ", "nedil", None, "heavy", "srī")],
    "வாழ்க்கை": [("வாழ்க்", "nedil", "stop", "heavy", "vāḻk"), ("கை", "nedil", None, "heavy", "kai")],
    "உள்ளம்":  [("உள்", "kuril", "sonorant", "heavy", "uḷ"), ("ளம்", "kuril", "sonorant", "heavy", "ḷam")],
    "அன்பு":   [("அன்", "kuril", "sonorant", "heavy", "aṉ"), ("பு", "kuril", None, "light", "pu")],
    "கண்":     [("கண்", "kuril", "sonorant", "heavy", "kaṇ")],
    "நிலா":    [("நி", "kuril", None, "light", "ni"), ("லா", "nedil", None, "heavy", "lā")],
    "எஃகு":    [("எஃ", "kuril", None, "heavy", "eḵ"), ("கு", "kuril", None, "light", "ku")],
    "லக்ஷ்மி":  [("லக்ஷ்", "kuril", "stop", "heavy", "lakṣ"), ("மி", "kuril", None, "light", "mi")],
    "ஔவை":    [("ஔ", "nedil", None, "heavy", "au"), ("வை", "nedil", None, "heavy", "vai")],
    "காற்று":  [("காற்", "nedil", "stop", "heavy", "kāṟ"), ("று", "kuril", None, "light", "ṟu")],
    "ஜன்னல்":  [("ஜன்", "kuril", "sonorant", "heavy", "jaṉ"), ("னல்", "kuril", "sonorant", "heavy", "ṉal")],
}


def _score(text, hch=None):
    return dv.build_score(ms.parse(text), 80, 1, "minor", True, heavy_coda_hold=hch)[0]


def _syl(sc):
    return [e for l in sc for e in l["syllables"]]


def _file_score(hch=None):
    with open(DATA, encoding="utf-8-sig") as f:
        return _score(f.read(), hch)


def _stretched(e):
    return e["speed"] > 2 or e["style"] == "hold" or "vib_cents" in e or e.get("shape") == "swell"


# ---------- module ----------
def test_gold_splits_and_tags():
    for w, want in GOLD.items():
        got = [(t["text"], t["length"], t["coda_type"], t["weight"], t["romanized"])
               for t in ta.syllables_tagged(w)]
        assert got == want, (w, got)
        assert ms.syllables(w) == [x[0] for x in want], w            # parser hook uses the same split


def test_vowel_and_coda_fields():
    t = ta.tag("மிழ்")
    assert t["vowel"] == "இ" and t["coda"] == "ழ்"
    assert ta.tag("க")["vowel"] == "அ" and ta.tag("க")["coda"] is None     # inherent a
    assert ta.tag("வாழ்க்")["coda"] == "ழ்க்"


def test_normalize_keeps_markup():
    s = "[slow] அம்மா~~   என்*2‍ உயிரே^ | தமிழ்_ ..."
    assert ta.normalize(s) == "[slow] அம்மா~~ என்*2 உயிரே^ | தமிழ்_ ..."
    decomposed = "கொ".replace("ொ", "ொ")             # ெ + ா -> ொ
    assert ta.normalize(decomposed) == "கொ"


def test_hold_index_rules():
    tg = lambda w: ta.syllables_tagged(w)
    assert ta.hold_index(tg("பாட்டு")) == 0                             # open kuril -> earlier nedil
    assert ta.hold_index(tg("தமிழ்"), True) == 1                         # sonorant coda holds (on)
    assert ta.hold_index(tg("தமிழ்"), False) is None                     # strict: none -> short
    assert ta.hold_index(tg("அன்பு"), True) == 0
    assert ta.hold_index(tg("அன்பு"), False) is None
    assert ta.hold_index(tg("லக்ஷ்மி"), True) is None                    # stop-coda kuril never holds


# ---------- score rules ----------
def test_dataset_has_20_lines():
    with open(DATA, encoding="utf-8-sig") as f:
        assert len(ms.parse(f.read())) == 20


def test_no_open_kuril_stretched():
    for hch in (True, False):
        for e in _syl(_file_score(hch)):
            if e.get("weight") == "light":
                assert not _stretched(e), (hch, e["t"], e)


def test_stop_coda_kuril_never_holds():
    for hch in (True, False):
        for e in _syl(_file_score(hch)):
            if e.get("length") == "kuril" and e.get("coda_type") == "stop":
                assert not _stretched(e), (hch, e["t"])


def test_sonorant_kuril_holds_only_when_on():
    on, off = _syl(_file_score(True)), _syl(_file_score(False))
    son = lambda e: e.get("length") == "kuril" and e.get("coda_type") == "sonorant"
    assert any(son(e) and e["style"] == "hold" for e in on)
    assert not any(son(e) and _stretched(e) for e in off)


def test_thamizh_line_end():
    on = _syl(_score("இது தமிழ்.", True))
    off = _syl(_score("இது தமிழ்.", False))
    assert on[-1]["t"] == "மிழ்" and on[-1]["style"] == "hold"
    assert off[-1]["style"] != "hold" and off[-1]["speed"] <= 2


def test_paattu_hold_moves_to_nedil():
    s = _syl(_score("ஒரு பாட்டு."))
    paat, du = s[-2], s[-1]
    assert paat["t"] == "பாட்" and paat["style"] == "hold" and paat["speed"] >= 3
    assert du["t"] == "டு" and not _stretched(du)


def test_score_fields_schema():
    sc = _score("அம்மா என் உயிரே")
    assert sc[0]["schema"] == dv.SCHEMA == 2
    for e in sc[0]["syllables"]:
        for k in ("length", "coda", "coda_type", "weight", "rom", "t", "note", "start_s", "dur_s"):
            assert k in e, k


def test_mixed_and_english_lines():
    s = _syl(_score("love அம்மா"))
    assert [e["t"] for e in s] == ["love", "அம்", "மா"]
    assert "length" not in s[0] and s[1]["length"] == "kuril"
    with open(os.path.join(ROOT, "sing.txt"), encoding="utf-8-sig") as f:
        assert not any("length" in e or "rom" in e for e in _syl(_score(f.read())))
    assert ms.syllables("moonlight") == ["moon", "light"]


def test_old_score_still_exports():
    sc = _score("அம்மா என் உயிரே")
    old = json.loads(json.dumps(sc))
    for l in old:
        l.pop("schema")
        for e in l["syllables"]:
            for k in ("length", "coda", "coda_type", "weight", "rom"):
                e.pop(k)
    d = tempfile.mkdtemp()
    _, notes = ex.read_midi_notes(ex.write_midi(os.path.join(d, "old.mid"), old, 80, 0))
    assert len(notes) == len(old[0]["syllables"])


def test_midi_romanized_lrc_tamil():
    sc = _score("அம்மா என் உயிரே")
    d = tempfile.mkdtemp()
    with open(ex.write_midi(os.path.join(d, "t.mid"), sc, 80, 0), "rb") as f:
        raw = f.read()
    assert "mā".encode("utf-8") in raw and "மா".encode("utf-8") not in raw
    with open(ex.write_lrc(os.path.join(d, "t.lrc"), sc), encoding="utf-8") as f:
        assert "அம்மா என் உயிரே" in f.read()


def test_dump_syllables_text():
    out = dv.dump_syllables(_score("பாட்டு"))
    assert "பாட்" in out and "nedil" in out and "pāṭ" in out and "HOLD" in out


# ---------- WORLD alignment ----------
def test_world_borders_match_aksharas():
    """sing_world splits a Tamil line into exactly one segment per akshara (cache needed)."""
    if not sw:
        return print("  SKIP (no pyworld)")
    with open(os.path.join(HERE, "data", "tamil_one.txt"), encoding="utf-8-sig") as f:
        sc = _score(f.read())
    words = [w for w, _ in sw.line_words(sc[0])]
    if not os.path.exists(os.path.join(sw.CACHE, sw._key(" ".join(words), VOICE_TA) + ".mp3")):
        return print("  SKIP (Tamil line not in cache/; render tests\\data\\tamil_one.txt once)")
    P = sw.plan_line(sc[0], VOICE_TA, 0, np.random.default_rng(1))
    n_ak = sum(len(ta.split_aksharas(w)) for w in words)
    assert len(P["info"]) == n_ak == len(sc[0]["syllables"])
    ms_borders = [i["ms"] for i in P["info"]]
    assert all(b > a for a, b in ms_borders)                          # every akshara got frames
    for e, d in zip(sc[0]["syllables"], P["info"]):                   # held: coda in last ~15 %, not stretched
        if e.get("style") == "hold" and e.get("coda"):
            on, v, co = d["out"]
            assert co <= sw.TAMIL_HOLD_CODA * (on + v + co) + 1 and co <= d["src"][2], (e["t"], d)


if __name__ == "__main__":
    ms.utf8_console()
    tests = [(k, v) for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    bad = 0
    for name, fn in tests:
        try:
            fn(); print("PASS", name)
        except Exception:
            bad += 1; print("FAIL", name); traceback.print_exc()
    print(f"{len(tests) - bad}/{len(tests)} passed")
    sys.exit(1 if bad else 0)
