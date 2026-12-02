"""`parse`: what a library reads out of one font face (docs/ops-parse.md).

A request holds a set of queries; the answer holds one entry per query, and every entry is compared in
full. Outlines are compared in a canonical form (`canonical_outline`) so that two correct libraries agree
even though the font format lets them choose a contour's start point and how to close a contour.
"""

from .. import jsoneq
from . import is_int, not_ok

NAME = "parse"

ERROR_CLASSES = ("invalid-font", "unsupported-format", "unsupported-variations", "face-index-out-of-range", "limit")
TABLE_TAG_LEN = 4
ROLES = ("family", "subfamily", "full", "postscript")
METRICS = (
    "units_per_em", "glyph_count", "outline_format", "ascender", "descender", "line_gap", "weight",
    "underline_position", "underline_thickness", "strikeout_position", "strikeout_size", "x_height",
    "cap_height", "subscript_y_offset", "superscript_y_offset",
)
OUTLINE_FORMATS = ("truetype", "cff", "cff2")
# Coordinates are compared at this resolution: a font stores integers or halves (the implied on-curve point
# between two TrueType off-curve points) and a library may hold them as 32-bit floats.
SCALE = 1000
# `bounds` numbers are compared to this many font units: a curve's extremum is rarely a whole number and a
# library may keep 32-bit floats.
BOUNDS_TOLERANCE = 0.01
VERBS = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}


class OutlineError(ValueError):
    pass


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise OutlineError(f"not a number: {v!r}")
    if v != v or v in (float("inf"), float("-inf")):
        raise OutlineError(f"not a finite number: {v!r}")
    return round(v * SCALE)


def _contours(commands) -> list:
    """Split a command list into contours: each a start point and a list of segments (verb, points...)."""
    if not isinstance(commands, list):
        raise OutlineError("outline is not a list of commands")
    contours, cur, pos = [], None, None
    for cmd in commands:
        if not isinstance(cmd, list) or not cmd or cmd[0] not in VERBS:
            raise OutlineError(f"bad command {cmd!r}")
        verb, nums = cmd[0], cmd[1:]
        if len(nums) != VERBS[verb]:
            raise OutlineError(f"{verb} takes {VERBS[verb]} numbers, got {len(nums)}")
        pts = [(_num(nums[i]), _num(nums[i + 1])) for i in range(0, len(nums), 2)]
        if verb == "M":
            if cur is not None:
                raise OutlineError("M inside an open contour (every contour ends with Z)")
            cur, pos = [pts[0], []], pts[0]
        elif verb == "Z":
            if cur is None:
                raise OutlineError("Z without M")
            contours.append(cur)
            cur = None
        else:
            if cur is None:
                raise OutlineError(f"{verb} outside a contour")
            cur[1].append((verb, *pts))
    if cur is not None:
        raise OutlineError("contour without Z")
    return contours


def _cycle(start, segs):
    """A contour as a cycle of (from-point, segment): the closing line explicit, lines that do not move dropped."""
    cyc, pos = [], start
    for seg in segs:
        if seg[0] == "L" and seg[1] == pos:
            continue
        cyc.append((pos, seg))
        pos = seg[-1]
    if pos != start:
        cyc.append((pos, ("L", start)))
    return cyc


def _canonical_contour(start, segs):
    # Pick the rotation of the cycle that starts lowest. A contour of nothing draws nothing and is dropped.
    cyc = _cycle(start, segs)
    if not cyc:
        return None
    best = None
    for i in range(len(cyc)):
        rot = cyc[i:] + cyc[:i]
        key = [rot[0][0]] + [s for _, s in rot]
        if best is None or key < best:
            best = key
    start, segs = best[0], best[1:]
    if segs[-1][0] == "L" and segs[-1][1] == start:
        segs = segs[:-1]  # the closing line is what Z does
    return start, segs


def canonical_outline(commands) -> list:
    """The canonical form of an outline: every contour as `M`, its segments, `Z`, with the closing line
    left to `Z`, the start at the lowest (x, then y) vertex, coordinates in thousandths, and nothing for
    a contour that draws nothing. Contour order and winding direction are kept."""
    out = []
    for start, segs in _contours(commands):
        c = _canonical_contour(start, segs)
        if c is not None:
            out.append(c)
    return out


def outlines_close(want, got, tolerance) -> bool:
    """Whether two outlines agree to within `tolerance` font units per coordinate: the same contours in the same
    order, each with the same segment kinds, matched from any start point."""
    tol = round(tolerance * SCALE)
    wc = [c for c in (_cycle(*k) for k in _contours(want)) if c]
    gc = [c for c in (_cycle(*k) for k in _contours(got)) if c]
    if len(wc) != len(gc):
        return False

    def flat(item):
        pos, seg = item
        return seg[0], (pos, *seg[1:])
    for w, g in zip(wc, gc):
        n = len(w)
        if len(g) != n:
            return False
        for r in range(n):
            ok = True
            for i in range(n):
                (wv, wp), (gv, gp) = flat(w[i]), flat(g[(i + r) % n])
                if wv != gv or any(abs(a - b) > tol for p, q in zip(wp, gp) for a, b in zip(p, q)):
                    ok = False
                    break
            if ok:
                break
        else:
            return False
    return True


def _unscale(n: int):
    v = n / SCALE
    return int(v) if n % SCALE == 0 else v


def outline_commands(canon) -> list:
    """The canonical form as the command lists a case file holds."""
    cmds = []
    for start, segs in canon:
        cmds.append(["M", _unscale(start[0]), _unscale(start[1])])
        for seg in segs:
            cmds.append([seg[0]] + [_unscale(n) for p in seg[1:] for n in p])
        cmds.append(["Z"])
    return cmds


def _compare(kind: str, want, got, tolerance=0):
    """None when equal, else the first difference."""
    if kind == "normalized":
        # One integer per axis (2.14), or none at the default instance. Libraries round the last bit differently
        # (docs/variations.md, step 4), so a case may allow `normalized_tolerance` units of 1/16384.
        if len(got) != len(want) or any(abs(g - w) > tolerance for g, w in zip(got, want)):
            return f"normalized: expected {want} (within {tolerance}), got {got}"
        return None
    if kind in ("faces", "instance_names"):
        return None if jsoneq.equal(got, want) else f"{kind}: expected {_short(want)}, got {_short(got)}"
    if kind == "outlines":
        if got.keys() != want.keys():
            return f"outlines: expected glyphs {sorted(want)}, got {sorted(got)}"
        for gid, w in want.items():
            try:
                g = canonical_outline(got[gid])
            except OutlineError as e:
                return f"outlines[{gid}]: {e}"
            if tolerance:
                if not outlines_close(w, got[gid], tolerance):
                    return f"outlines[{gid}]: not within {tolerance} unit: expected {_short(outline_commands(canonical_outline(w)))}, got {_short(g and outline_commands(g))}"
            elif g != canonical_outline(w):
                return f"outlines[{gid}]: expected {_short(outline_commands(canonical_outline(w)))}, got {_short(outline_commands(g))}"
        return None
    if got.keys() != want.keys():
        return f"{kind}: expected keys {sorted(want)}, got {sorted(got)}"
    if kind == "bounds":
        for gid, w in want.items():
            for box in ("tight", "control"):
                if any(abs(a - b) > BOUNDS_TOLERANCE for a, b in zip(w[box], got[gid][box])):
                    return f"bounds[{gid}][{box}]: expected {w[box]}, got {got[gid][box]}"
        return None
    for key, w in want.items():
        if not jsoneq.equal(got[key], w):
            return f"{kind}[{key}]: expected {_short(w)}, got {_short(got[key])}"
    return None


def _short(v, n=240):
    import json
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[:n] + "..."


def _check_shape(kind: str, asked, got):
    """A malformed answer entry (wrong type) is a failure whatever the expectation says."""
    if kind == "faces":
        return None if is_int(got) and got >= 1 else f"faces is not a positive integer: {got!r}"
    if kind == "normalized":
        return None if isinstance(got, list) and all(is_int(v) for v in got) else "normalized is not a list of integers"
    if kind == "instance_names":
        ok = isinstance(got, list) and all(isinstance(e, dict) and set(e) == {"name", "postscript_name"}
                                           and all(v is None or isinstance(v, str) for v in e.values()) for e in got)
        return None if ok else "instance_names is not a list of {name, postscript_name}"
    if not isinstance(got, dict):
        return f"{kind} is not an object"
    for key, v in got.items():
        if kind == "tables" and not isinstance(v, bool):
            return f"tables[{key}] is not a boolean"
        if kind == "metrics" and key == "outline_format":
            if v not in OUTLINE_FORMATS:
                return f"metrics[outline_format] is {v!r}"
        elif kind == "metrics" and not is_int(v):
            return f"metrics[{key}] is not an integer"
        if kind == "names" and not (v is None or isinstance(v, str)):
            return f"names[{key}] is not a string or null"
        if kind in ("cmap",) and not is_int(v):
            return f"cmap[{key}] is not an integer"
        if kind == "style" and not (key in ("is_bold", "is_italic") and isinstance(v, bool)):
            return f"style[{key}] is not a boolean of the style answer"
        if kind == "table_digests" and not (v is None or (isinstance(v, dict) and set(v) == {"length", "sha256"}
                                                         and is_int(v["length"]) and isinstance(v["sha256"], str))):
            return f"table_digests[{key}] is not null or an object with length and sha256"
        if kind == "variations" and (isinstance(v, bool) or not isinstance(v, (int, float))):
            return f"variations[{key}] is not a number"
        if kind == "kerning" and not is_int(v):
            return f"kerning[{key}] is not an integer"
        if kind == "bounds":
            ok = isinstance(v, dict) and set(v) == {"tight", "control"} and all(
                isinstance(v[b], list) and len(v[b]) == 4 and all(
                    isinstance(n, (int, float)) and not isinstance(n, bool) and n == n and abs(n) != float("inf")
                    for n in v[b]) for b in v)
            if not ok:
                return f"bounds[{key}] is not {{tight, control}} of four finite numbers"
        if kind == "advances" and not is_int(v):
            return f"advances[{key}] is not an integer"
        if kind == "axes" and not isinstance(v, list):
            return f"axes[{key}] is not a list"
        if kind == "glyphs" and not (isinstance(v, dict) and all(is_int(x) for x in v.values())):
            return f"glyphs[{key}] is not an object of integers"
    return None


def judge(case, response, args):
    want = case.expect
    if "error" in want:
        # The font is invalid whichever way a library reads it: it has to say so, in the named class.
        if response.get("status") != "error":
            return f"expected error {want['error']}, got {response.get('status')}"
        cat = (response.get("error") or {}).get("category")
        return None if cat == want["error"] else f"expected error {want['error']}, got {cat!r}"
    if want.get("robust"):
        # Damaged in a way the format leaves open: answering or refusing cleanly are both right.
        st = response.get("status")
        if st == "ok":
            return None
        if st == "error" and (response.get("error") or {}).get("category") in ERROR_CLASSES:
            return None
        return not_ok(response) or "error outside the parse error classes"
    bad = not_ok(response)
    if bad:
        err = response.get("error")
        return f"error {err.get('category')}: {err.get('message')}" if isinstance(err, dict) else bad
    for kind in args["queries"]:
        if kind not in want:
            continue
        got = response.get(kind)
        if got is None:
            return f"{kind}: no answer"
        shape = _check_shape(kind, want[kind], got)
        if shape:
            return shape
        diff = _compare(kind, want[kind], got,
                        want.get("normalized_tolerance", 0) if kind == "normalized" else want.get("outline_tolerance", 0))
        if diff:
            return diff
    return None
