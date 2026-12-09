"""Extract per-syllable timing patterns from LOCAL song files you supply -> SQLite patterns.db.
Standard library only (sqlite3, struct). Runs in any venv.

   .venv311\\Scripts\\python.exe tools\\extract_patterns.py --in FOLDER [--db patterns.db] [--lang auto|en|ta]

Reads every file in FOLDER (recursively):
  *.txt          UltraStar: #BPM/#GAP headers, ": * F R G" note lines (start length pitch text), "-" line breaks
  *.mid *.kar    Standard MIDI: tempo, note on/off, lyric (FF 05) or text (FF 01) events; KAR '/' and '\\' =
                 new line, a leading space = new word
Per syllable: duration in beats, pitch (MIDI), beat position, line / word position, line end, punctuation,
language, and a speed level 1-4 from the duration RELATIVE to the song's median syllable
(< 0.7 fast, < 1.25 normal, < 2.0 slow, else hold) - so tempo and file units do not matter.

Only files on your own disk; nothing is downloaded. The .db is git-ignored (*.db). Check the licence of
every song file yourself: lyrics/melodies in karaoke files are usually copyrighted - keep the db private.
"""
import argparse, hashlib, os, re, sqlite3, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from lyricsmith import features as ft  # noqa: E402

LEVEL_EDGES = (0.7, 1.25, 2.0)          # relative duration -> 1 fast, 2 normal, 3 slow, 4 hold
SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (id INTEGER PRIMARY KEY, file TEXT, kind TEXT, title TEXT, language TEXT,
    n_syllables INTEGER, sha TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS syllables (song_id INTEGER, line INTEGER, word_idx INTEGER, n_words INTEGER,
    syl_in_word INTEGER, n_syl_word INTEGER, text TEXT, word TEXT, start_beats REAL, dur_beats REAL,
    rel_dur REAL, pitch INTEGER, beat_pos REAL, line_end INTEGER, punct INTEGER, lang TEXT,
    vowel_long INTEGER, func INTEGER, level INTEGER);
"""


def level_of(rel):
    for lvl, edge in enumerate(LEVEL_EDGES, 1):
        if rel < edge:
            return lvl
    return 4


# ---------- UltraStar ----------
def parse_ultrastar(text):
    """-> (headers, lines) where lines = [[(start, length, pitch, syllable_text), ...], ...] in file units."""
    head, lines, cur = {}, [], []
    for raw in text.splitlines():
        s = raw.rstrip("\r\n")
        if not s.strip():
            continue
        if s.startswith("#"):
            k, _, v = s[1:].partition(":")
            head[k.strip().upper()] = v.strip()
        elif s[0] in ":*FRG":
            m = re.match(r"^[:*FRG]\s+(-?\d+)\s+(\d+)\s+(-?\d+)\s?(.*)$", s)
            if m:
                cur.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)))
        elif s[0] == "-":
            if cur:
                lines.append(cur); cur = []
        elif s[0] == "E":
            break
    if cur:
        lines.append(cur)
    return head, lines


def ultrastar_syllables(head, lines):
    """file units -> beats: UltraStar #BPM counts quarter beats, so one beat = 4 units."""
    out = []
    for li, ln in enumerate(lines):
        line = []
        for start, length, pitch, txt in ln:
            if txt.strip() in ("~", "-") and line:            # melisma: extend the previous syllable
                line[-1]["dur_beats"] = (start + length) / 4.0 - line[-1]["start_beats"]
                continue
            new_word = not line or txt.startswith(" ")
            line.append({"text": txt.strip().strip("~"), "start_beats": start / 4.0, "dur_beats": length / 4.0,
                         "pitch": pitch + 60, "new_word": new_word, "line": li})
        out.append(line)
    return out


# ---------- MIDI / KAR ----------
def read_varlen(b, i):
    v = 0
    while True:
        c = b[i]; i += 1
        v = (v << 7) | (c & 0x7F)
        if not c & 0x80:
            return v, i


def parse_smf(data):
    """-> (ticks per beat, notes [(tick_on, tick_off, pitch, channel, track)], lyrics [(tick, text, track)])."""
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file")
    _fmt, ntrk, tpb = struct.unpack(">HHH", data[8:14])
    i, notes, lyrics, has_lyric = 8 + struct.unpack(">I", data[4:8])[0], [], [], False
    texts = []
    for tr in range(ntrk):
        if data[i:i + 4] != b"MTrk":
            break
        ln = struct.unpack(">I", data[i + 4:i + 8])[0]
        b, j, t, status, on = data[i + 8:i + 8 + ln], 0, 0, 0, {}
        i += 8 + ln
        while j < len(b):
            d, j = read_varlen(b, j)
            t += d
            c = b[j]
            if c == 0xFF:
                typ, j2 = b[j + 1], j + 2
                n, j2 = read_varlen(b, j2)
                payload = b[j2:j2 + n]
                j = j2 + n
                if typ in (0x01, 0x05):
                    s = payload.decode("utf-8", errors="replace")
                    if typ == 0x05:
                        has_lyric = True
                        lyrics.append((t, s, tr))
                    elif not s.startswith("@"):
                        texts.append((t, s, tr))
                continue
            if c in (0xF0, 0xF7):
                n, j = read_varlen(b, j + 1); j += n; continue
            if c & 0x80:
                status, j = c, j + 1
            kind, ch = status & 0xF0, status & 0x0F
            if kind in (0xC0, 0xD0):
                j += 1; continue
            p, v = b[j], b[j + 1]; j += 2
            if kind == 0x90 and v > 0:
                on[(ch, p)] = t
            elif kind in (0x80, 0x90):
                if (ch, p) in on:
                    notes.append((on.pop((ch, p)), t, p, ch, tr))
    return tpb, sorted(notes), (lyrics if has_lyric else texts)


def midi_syllables(tpb, notes, lyrics, tol_beats=0.125):
    """pair each lyric event with the note starting at its tick (closest within tol). The melody channel
    = the one whose note starts match the most lyric ticks. -> lines like ultrastar_syllables."""
    if not lyrics or not notes:
        return []
    tol = tol_beats * tpb
    starts = {}
    for on, off, p, ch, tr in notes:
        starts.setdefault((tr, ch), []).append((on, off, p))
    def hits(key):
        st = starts[key]
        return sum(1 for t, _, _ in lyrics if any(abs(on - t) <= tol for on, _, _ in st))
    mel = sorted(starts[max(starts, key=hits)])
    out, line = [], []
    for t, s, _ in lyrics:
        brk = s.startswith(("/", "\\")) or s.endswith(("\n", "\r"))
        txt = s.lstrip("/\\").rstrip("\r\n")
        if s.startswith(("/", "\\")) and line:
            out.append(line); line = []
        cand = [n for n in mel if abs(n[0] - t) <= tol]
        if cand and txt.strip():
            on, off, p = min(cand, key=lambda n: abs(n[0] - t))
            line.append({"text": txt.strip(), "start_beats": on / tpb, "dur_beats": max(off - on, 1) / tpb,
                         "pitch": p, "new_word": not line or txt.startswith(" "), "line": len(out)})
        if brk and not s.startswith(("/", "\\")) and line:
            out.append(line); line = []
    if line:
        out.append(line)
    return out


# ---------- rows ----------
def rows_for(lines, lang_opt="auto"):
    """syllable lines -> db rows with features + relative-duration speed level."""
    durs = sorted(s["dur_beats"] for ln in lines for s in ln if s["dur_beats"] > 0)
    if not durs:
        return []
    med = durs[len(durs) // 2]
    rows = []
    for li, ln in enumerate(lines):
        words, cur = [], []                                  # group syllables into words
        for s in ln:
            if s["new_word"] and cur:
                words.append(cur); cur = []
            cur.append(s)
        if cur:
            words.append(cur)
        nw = len(words)
        for wi, w in enumerate(words):
            wtext = "".join(x["text"] for x in w)
            lang = ft.lang_of(wtext) if lang_opt == "auto" else lang_opt
            for si, s in enumerate(w):
                f = ft.syllable_features(wtext, wi, nw, s["text"], si, len(w), lang)
                rel = s["dur_beats"] / med if med else 1.0
                rows.append((li, wi, nw, si, len(w), s["text"], wtext, s["start_beats"], s["dur_beats"], rel,
                             s["pitch"], s["start_beats"] % 4.0, f["line_end"] if f["last_syl"] else 0,
                             f["punct"] if f["last_syl"] else 0, lang, f["vowel_long"], f["func"], level_of(rel)))
    return rows


def extract_file(path, lang_opt="auto"):
    """-> (kind, title, lines) or None if the file is not a song file we read."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".txt":
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
        if "#BPM" not in text.upper():
            return None
        head, lines = parse_ultrastar(text)
        return "ultrastar", head.get("TITLE", os.path.basename(path)), ultrastar_syllables(head, lines)
    if ext in (".mid", ".midi", ".kar"):
        with open(path, "rb") as f:
            tpb, notes, lyr = parse_smf(f.read())
        return ("kar" if ext == ".kar" else "midi"), os.path.basename(path), midi_syllables(tpb, notes, lyr)
    return None


def build_db(folder, db_path, lang_opt="auto", quiet=False):
    say = (lambda *a: None) if quiet else print
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    n_songs = n_rows = skipped = 0
    for dp, _, files in os.walk(folder):
        for fn in sorted(files):
            p = os.path.join(dp, fn)
            try:
                got = extract_file(p, lang_opt)
            except Exception as e:                          # noqa: BLE001  (bad file: report, go on)
                say(f"skip {fn}: {type(e).__name__}: {e}"); skipped += 1; continue
            if not got:
                continue
            kind, title, lines = got
            rows = rows_for(lines, lang_opt)
            if not rows:
                say(f"skip {fn}: no syllables with lyrics"); skipped += 1; continue
            with open(p, "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            if con.execute("SELECT 1 FROM songs WHERE sha=?", (sha,)).fetchone():
                say(f"skip {fn}: already in the db"); continue
            langs = {r[14] for r in rows}
            cur = con.execute("INSERT INTO songs(file, kind, title, language, n_syllables, sha) VALUES (?,?,?,?,?,?)",
                              (fn, kind, title, ",".join(sorted(langs)), len(rows), sha))
            con.executemany("INSERT INTO syllables VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            [(cur.lastrowid,) + r for r in rows])
            n_songs += 1; n_rows += len(rows)
            say(f"{kind:9s} {fn}: {len(rows)} syllables")
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM syllables").fetchone()[0]
    con.close()
    say(f"added {n_songs} songs, {n_rows} syllables ({skipped} skipped); db now {total} syllables: {db_path}")
    return {"songs": n_songs, "syllables": n_rows, "skipped": skipped, "total": total}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="src", required=True, help="folder with YOUR UltraStar .txt / .mid / .kar files")
    ap.add_argument("--db", default=os.path.join(ROOT, "patterns.db"))
    ap.add_argument("--lang", default="auto", choices=["auto", "en", "ta"])
    a = ap.parse_args(argv)
    if not os.path.isdir(a.src):
        raise SystemExit(f"not a folder: {a.src}")
    build_db(a.src, a.db, a.lang)
    return 0


if __name__ == "__main__":
    sys.exit(main())
