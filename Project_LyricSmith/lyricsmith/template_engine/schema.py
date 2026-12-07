"""Template schema v1: names + a plain-Python validator (no jsonschema library needed).

Full description: docs/template_schema.md. validate(t) -> list of error strings ([] = ok).
The schema has NO field for note values, absolute pitch, lyrics or audio; validate() also
refuses any key that looks like one (FORBIDDEN), so a template can never carry them.
"""
SCHEMA_NAME = "lyricsmith.template"
SCHEMA_VERSION = 1

LABELS = ("intro", "pallavi", "charanam", "bridge", "interlude", "outro")
SUNG = ("pallavi", "charanam", "bridge")
SHAPES = ("up", "down", "flat", "hold", "arch", "dip")
SLOT_TYPES = ("short", "long", "rest")
TIME_SIGS = ("4/4", "6/8", "3/4", "12/8")     # 12/8 = 4 beats per bar, triplet grid
FORBIDDEN = ("note", "notes", "midi", "pitch_hz", "f0", "lyrics", "text", "words", "audio")


def _walk_keys(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield f"{path}.{k}", k
            yield from _walk_keys(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _walk_keys(v, f"{path}[{i}]")


def check_lines(lines, w, bars, cpb, need, e):
    """Validate a list of line objects (section lines or group canonical lines)."""
    for k, l in enumerate(lines):
        wl = f"{w}.lines[{k}]"
        if not isinstance(l, dict):
            e.append(f"{wl}: not an object"); continue
        if need(l, "contour", str, wl) and l["contour"] not in SHAPES:
            e.append(f"{wl}.contour: {l['contour']!r} not in {SHAPES}")
        if need(l, "range_st", (int, float), wl) and not 0 <= l["range_st"] <= 12:
            e.append(f"{wl}.range_st: outside 0..12")
        need(l, "rhyme", bool, wl)
        if need(l, "slots", list, wl):
            if not l["slots"]:
                e.append(f"{wl}.slots: empty")
            for j, x in enumerate(l["slots"]):
                ws = f"{wl}.slots[{j}]"
                if not isinstance(x, dict):
                    e.append(f"{ws}: not an object"); continue
                if need(x, "type", str, ws) and x["type"] not in ("short", "long"):
                    e.append(f"{ws}.type: line slots are short or long")
                if need(x, "pos", int, ws) and not 0 <= x["pos"] < cpb:
                    e.append(f"{ws}.pos: outside 0..cells_per_bar-1")
                if need(x, "len", int, ws) and x["len"] < 1:
                    e.append(f"{ws}.len: < 1")
                if need(x, "bar", int, ws) and isinstance(bars, int) and not 0 <= x["bar"] < bars + 1:
                    e.append(f"{ws}.bar: outside the section")
                need(x, "stress", bool, ws)


def validate(t):
    e = []
    need = lambda obj, key, typ, where: (key in obj and isinstance(obj[key], typ)) or \
        e.append(f"{where}.{key}: missing or not {typ if isinstance(typ, type) else typ}") and False
    if not isinstance(t, dict):
        return ["template is not an object"]
    if t.get("schema") != SCHEMA_NAME:
        e.append(f"schema: expected {SCHEMA_NAME!r}")
    if t.get("version") != SCHEMA_VERSION:
        e.append(f"version: expected {SCHEMA_VERSION}")
    for p, k in _walk_keys(t):
        if k in FORBIDDEN:
            e.append(f"{p}: forbidden key (templates never store notes/pitch/lyrics/audio)")
    if need(t, "tempo_bpm", (int, float), "") and not 30 <= t["tempo_bpm"] <= 300:
        e.append(".tempo_bpm: outside 30..300")
    if need(t, "beats_per_bar", int, "") and t["beats_per_bar"] not in (2, 3, 4, 6):
        e.append(".beats_per_bar: expected 2, 3, 4 or 6")
    if need(t, "time_signature", str, "") and t["time_signature"] not in TIME_SIGS:
        e.append(f".time_signature: expected one of {TIME_SIGS}")
    if need(t, "grid", dict, ""):
        g = t["grid"]
        if need(g, "subdiv", int, ".grid") and g["subdiv"] not in (1, 2, 3, 4):
            e.append(".grid.subdiv: expected 1..4")
        if need(g, "cells_per_bar", int, ".grid") and isinstance(t.get("beats_per_bar"), int) \
                and isinstance(g.get("subdiv"), int) and g["cells_per_bar"] != t["beats_per_bar"] * g["subdiv"]:
            e.append(".grid.cells_per_bar: must be beats_per_bar * subdiv")
    if t.get("time_signature") == "12/8" and (t.get("beats_per_bar") != 4 or t.get("grid", {}).get("subdiv") != 3):
        e.append(".time_signature: 12/8 needs beats_per_bar 4 and grid.subdiv 3")
    if not need(t, "sections", list, "") or not t["sections"]:
        if isinstance(t.get("sections"), list):
            e.append(".sections: empty")
        return e
    cpb = t.get("grid", {}).get("cells_per_bar", 999)
    gids = set()
    if "groups" in t:                                        # optional: canonical pattern per group
        if not isinstance(t["groups"], list):
            e.append(".groups: not a list")
        else:
            for i, g in enumerate(t["groups"]):
                w = f".groups[{i}]"
                if not isinstance(g, dict):
                    e.append(f"{w}: not an object"); continue
                if need(g, "group", int, w):
                    gids.add(g["group"])
                need(g, "sections", list, w)
                if need(g, "bars", int, w) and g["bars"] < 1:
                    e.append(f"{w}.bars: < 1")
                if need(g, "lines", list, w):
                    check_lines(g["lines"], w, g.get("bars"), cpb, need, e)
    for i, s in enumerate(t["sections"]):
        w = f".sections[{i}]"
        if not isinstance(s, dict):
            e.append(f"{w}: not an object"); continue
        if need(s, "label", str, w) and s["label"] not in LABELS:
            e.append(f"{w}.label: {s['label']!r} not in {LABELS}")
        need(s, "group", int, w)
        need(s, "start_bar", int, w)
        if need(s, "bars", int, w) and s["bars"] < 1:
            e.append(f"{w}.bars: < 1")
        if need(s, "energy", (int, float), w) and not 0 <= s["energy"] <= 1:
            e.append(f"{w}.energy: outside 0..1")
        need(s, "vocal", bool, w)
        if need(s, "lines", list, w):
            check_lines(s["lines"], w, s.get("bars"), cpb, need, e)
        if "uses_group" in s and s["uses_group"] not in gids:
            e.append(f"{w}.uses_group: {s['uses_group']!r} is not in .groups")
        if "rhythm" in s and isinstance(s["rhythm"], list):
            for k, r in enumerate(s["rhythm"]):
                for j, x in enumerate(r.get("slots", []) if isinstance(r, dict) else []):
                    if x.get("type") not in SLOT_TYPES:
                        e.append(f"{w}.rhythm[{k}].slots[{j}].type: not in {SLOT_TYPES}")
    return e
