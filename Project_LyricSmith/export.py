"""LyricSmith EXPORT: score -> .mid melody (with lyrics) and .lrc timed lyrics.
No extra libraries. Used by sing_world.py; can also run alone:
   py export.py score_w1.json --bpm 80 --octave -1      (writes score_w1.mid + score_w1.lrc)
"""
import argparse, json, re, struct

TPB = 480                                   # MIDI ticks per beat


def _vlq(n):
    """MIDI variable-length number."""
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _meta(kind, data):
    return b"\xff" + bytes([kind]) + _vlq(len(data)) + data


def velocity(vol_db):
    """vol_db -30..-3 -> MIDI velocity 40..120."""
    return int(round(40 + 80 * (min(-3, max(-30, vol_db)) + 30) / 27))


def midi_events(score, bpm, octave):
    """-> sorted [(tick, order, bytes)]; note-offs (order 0) before lyric/note-ons at a tick."""
    tick = lambda s: int(round(s * bpm / 60 * TPB))
    ev = []
    for line in score:
        for e in line["syllables"]:
            note = max(0, min(127, int(e["note"]) + 12 * octave))
            on, off = tick(e["start_s"]), tick(e["start_s"] + e["dur_s"] * e.get("gate", 1.0))
            off = max(off, on + 1)
            if e["t"] != "~":
                ev.append((on, 1, _meta(0x05, e.get("rom", e["t"]).encode("utf-8"))))  # lyric (Tamil: romanized)
            ev.append((on, 2, bytes([0x90, note, velocity(e["vol_db"])])))
            ev.append((off, 0, bytes([0x80, note, 0])))
    return sorted(ev, key=lambda x: (x[0], x[1]))


def write_midi(path, score, bpm, octave=0, name="LyricSmith melody"):
    """Format-0 MIDI file: tempo, track name, one note + lyric per syllable."""
    us = int(round(60_000_000 / bpm))
    trk = b"\x00" + _meta(0x51, us.to_bytes(3, "big")) + b"\x00" + _meta(0x03, name.encode("utf-8"))
    last = 0
    for t, _, data in midi_events(score, bpm, octave):
        trk += _vlq(t - last) + data
        last = t
    trk += b"\x00" + _meta(0x2F, b"")
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, TPB))
        f.write(b"MTrk" + struct.pack(">I", len(trk)) + trk)
    return path


def clean_text(text):
    """Line text without markup: [slow] word~ fa*4 loud^ soft_ | (inner _ is kept)."""
    t = re.sub(r"\[[A-Za-z]+\]\s*|\*\d+|[~^|]|_(?=[\s.,;:!?…]|$)", "", text)
    return re.sub(r"\s+", " ", t).strip()


def stamp(s):
    m, sec = divmod(max(0.0, s), 60)
    return f"[{int(m):02d}:{sec:05.2f}]"


def write_lrc(path, score, title=""):
    """Standard .lrc: one [mm:ss.xx] line per sung line, at its first syllable."""
    rows = [f"[ti:{title}]", "[re:LyricSmith]"] if title else ["[re:LyricSmith]"]
    for line in score:
        if line["syllables"]:
            rows.append(stamp(line["syllables"][0]["start_s"]) + clean_text(line["text"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows) + "\n")
    return path


def read_midi_notes(path):
    """Tiny reader for tests: -> (ticks_per_beat, [(tick, note, velocity)] note-ons)."""
    with open(path, "rb") as f:
        d = f.read()
    tpb = struct.unpack(">H", d[12:14])[0]
    i, end, t, notes, run = 22, 22 + struct.unpack(">I", d[18:22])[0], 0, [], 0
    while i < end:
        n = 0
        while True:
            b = d[i]; i += 1; n = (n << 7) | (b & 0x7F)
            if b < 0x80:
                break
        t += n
        st = d[i]
        if st == 0xFF:
            ln = 0; i += 2
            while True:
                b = d[i]; i += 1; ln = (ln << 7) | (b & 0x7F)
                if b < 0x80:
                    break
            i += ln
            continue
        if st & 0x80:
            run = st; i += 1
        if run & 0xF0 == 0x90 and d[i + 1] > 0:
            notes.append((t, d[i], d[i + 1]))
        i += 2
    return tpb, notes


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("score")
    ap.add_argument("--bpm", type=int, default=80)
    ap.add_argument("--octave", type=int, default=0, help="octave the melody is sung in")
    a = ap.parse_args()
    with open(a.score, encoding="utf-8") as f:
        sc = json.load(f)
    base = a.score[:-5] if a.score.endswith(".json") else a.score
    print("wrote", write_midi(base + ".mid", sc, a.bpm, a.octave), write_lrc(base + ".lrc", sc))
