"""Learned speed level (1 fast, 2 normal, 3 slow, 4 hold) from patterns.db (tools/extract_patterns.py).
numpy only. PLAN v4 step 1: small and explainable, not a big model.

Model: k nearest neighbours (k = 7) over the syllable features of lyricsmith/features.py, majority vote;
a tie goes to the rule level. With an empty / missing db every call returns the rule level.

--speed-source rules   (default) old rules only (melody_generator.speed_level)
               learned the model where it has data, rules otherwise (warning if the db is empty)
               auto    learned only when the db has >= MIN_ROWS syllables, else rules

What stays a rule in every mode: repeats (word*N = level 1) and [slow]/[fast] line tags (+-1 level).
"""
import os
import sqlite3
from collections import Counter

import numpy as np

from lyricsmith import features as ft

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "patterns.db")
K = 7
MIN_ROWS = 500
SOURCES = ("rules", "learned", "auto")
COLS = "song_id, word_idx, n_words, syl_in_word, n_syl_word, text, word, lang, level"


def load_rows(db_path=DEFAULT_DB):
    """-> list of (song_id, feature dict, level); [] if the db is missing or empty."""
    if not db_path or not os.path.isfile(db_path):
        return []
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(f"SELECT {COLS} FROM syllables").fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        con.close()
    out = []
    for song, wi, nw, si, ns, text, word, lang, level in rows:
        f = ft.syllable_features(word, wi, nw, text, si, ns, lang)
        out.append((song, f, int(level)))
    return out


class SpeedModel:
    def __init__(self, rows=(), k=K):
        self.k = k
        self.rows = list(rows)
        self.X = np.array([ft.vector(f) for _, f, _ in self.rows], dtype=float) if self.rows else np.zeros((0, 8))
        self.y = np.array([lvl for _, _, lvl in self.rows], dtype=int)

    @classmethod
    def from_db(cls, db_path=DEFAULT_DB, k=K):
        return cls(load_rows(db_path), k)

    @property
    def n(self):
        return len(self.y)

    def predict(self, f, rule=None):
        """feature dict -> level 1..4. No data -> rule (or the feature rule baseline)."""
        base = rule if rule is not None else ft.rule_level(f)
        if not self.n:
            return base
        d = np.sqrt(((self.X - np.array(ft.vector(f))) ** 2).sum(axis=1))
        idx = np.argsort(d, kind="stable")[:min(self.k, self.n)]
        votes = Counter(int(v) for v in self.y[idx]).most_common()
        top = [lvl for lvl, c in votes if c == votes[0][1]]
        return base if base in top else top[0] if len(top) == 1 else min(top, key=lambda v: abs(v - base))

    def summary(self):
        if not self.n:
            return "empty (rules only)"
        c = Counter(int(v) for v in self.y)
        songs = len({s for s, _, _ in self.rows})
        return f"{self.n} syllables from {songs} songs, levels " + ", ".join(f"{k}:{c[k]}" for k in sorted(c))


def choose(source="rules", db_path=DEFAULT_DB, warn=print):
    """-> SpeedModel to use, or None for plain rules."""
    if source not in SOURCES:
        raise ValueError(f"--speed-source {source!r}: choose from {', '.join(SOURCES)}")
    if source == "rules":
        return None
    m = SpeedModel.from_db(db_path)
    if source == "auto" and m.n < MIN_ROWS:
        warn(f"--speed-source auto: patterns db has {m.n} syllables (< {MIN_ROWS}); using the rules")
        return None
    if not m.n:
        warn(f"--speed-source learned: no patterns in {db_path} (make it with tools/extract_patterns.py); "
             "using the rules")
        return None
    return m


def level_for(model, w, wi, n_words, syl, si, n_syl, rule_lvl, tags):
    """build_score hook: learned base level for one syllable, keeping the rules for repeats and tags."""
    if model is None or w.get("rep", 1) > 1:
        return rule_lvl
    f = ft.syllable_features(w.get("raw") or w.get("clean", ""), wi, n_words, syl, si, n_syl)
    if w.get("punct"):
        f["punct"] = 1
    shift = ("slow" in tags) - ("fast" in tags)
    base_rule = max(1, min(4, rule_lvl - shift))           # undo the tag shift, predict, then re-apply
    return max(1, min(4, model.predict(f, base_rule) + shift))


def evaluate(rows, holdout_songs=None):
    """leave-one-song-out (or the given held-out songs): accuracy of the model vs the feature rules.
    -> dict with n, accuracy_model, accuracy_rules, per-song rows."""
    songs = sorted({s for s, _, _ in rows})
    test = holdout_songs or songs
    res, n, ok_m, ok_r = [], 0, 0, 0
    for s in test:
        train = [r for r in rows if r[0] != s]
        held = [r for r in rows if r[0] == s]
        m = SpeedModel(train)
        pm = [m.predict(f) for _, f, _ in held]
        pr = [ft.rule_level(f) for _, f, _ in held]
        y = [lvl for _, _, lvl in held]
        am = sum(a == b for a, b in zip(pm, y)); ar = sum(a == b for a, b in zip(pr, y))
        res.append({"song": s, "n": len(y), "model": am / len(y) if y else None, "rules": ar / len(y) if y else None})
        n += len(y); ok_m += am; ok_r += ar
    return {"n": n, "songs": len(test), "accuracy_model": ok_m / n if n else None,
            "accuracy_rules": ok_r / n if n else None, "per_song": res}
