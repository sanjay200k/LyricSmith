"""Song structure: stanzas, line endings (open/closed), rests between lines and stanzas.

Moved unchanged from make_song.py (STANZA_GAP, is_closed, line_gap, line_info) and
fit_template.py (split_stanzas) in refactor day 1. Named sections (pallavi, charanam,
hook, bridge) and bar counts do not exist in the code yet; old modules re-export these names.
"""
from lyricsmith.lyrics_parser import LABEL


STANZA_GAP = 1.0                                     # extra beats of rest between stanzas



def is_closed(punct, k, final=False):
    """Shared line-ending rule. Closed = sounds finished: melody goes home, longer rest.
    k = line index inside its stanza (lines without punctuation alternate open/closed)."""
    if final:
        return True
    if "..." in punct or "…" in punct:
        return False
    if punct[:1] in (".", "!", "?"):
        return True
    return punct == "" and k % 2 == 1



def line_gap(closed, stanza_end, beat):
    """Rest after a line, in seconds."""
    return ((0.9 if closed else 0.5) + (STANZA_GAP if stanza_end else 0.0)) * beat



def line_info(lines, i):
    """-> (role, text, stanza, k_in_stanza, last_in_stanza). Accepts old (role, text) pairs."""
    it = lines[i]
    if len(it) >= 4:
        role, raw, st, k = it[:4]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        return role, raw, st, k, nxt is None or len(nxt) < 4 or nxt[2] != st
    return it[0], it[1], 0, i, i == len(lines) - 1


def split_stanzas(text):
    st, cur = [], []
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            if cur:
                st.append(cur); cur = []
            continue
        m = LABEL.match(s)
        if m:
            s = m.group(3).strip()
            if not s:
                continue
        cur.append(s)
    if cur:
        st.append(cur)
    return st
