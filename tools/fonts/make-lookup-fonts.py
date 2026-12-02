#!/usr/bin/env python3
"""Builds the kit's synthetic lookup-test fonts into fonts/lookups/.

    python tools/fonts/make-lookup-fonts.py            write the fonts
    python tools/fonts/make-lookup-fonts.py --check    rebuild in memory and fail when a committed font differs

Every font is tiny and made only for this suite: a handful of glyphs, most of them empty, one `GSUB`/`GPOS`/`GDEF`
written out as TTX text so each lookup type, subtable format and lookup flag is stated outright, not left to a
compiler's choice. The layout tables are compiled with fontTools (used as a black box: its TTX text input and its
font builder), the glyphs are empty outlines, and the files are rebuilt byte for byte (fixed timestamps).

Needs fontTools (the version pinned in docs/recording.md), so it runs from the recording environment.
The fonts are our own work and are released under CC0 (fonts/lookups/CC0.txt).

The lookups are grouped by what they test, one font per concern:

    gsub-types      GSUB types 1-4 and 7-8, every subtable format they have, lookup and feature order
    gsub-context    GSUB types 5 and 6, formats 1-3, nested lookups, extension wrapping
    gsub-flags      every lookup flag on GSUB, and the GDEF edge cases they depend on
    gsub-flags-nogdef, gsub-flags-noclasses
                    the same lookups with no GDEF, and a GDEF without glyph classes
    gpos-adjust     GPOS types 1, 2 and 9: single and pair adjustment, both pair formats, lookup flags
    gpos-attach     GPOS types 3-6 and 9: cursive, mark-to-base, mark-to-ligature, mark-to-mark, anchor formats
    gpos-context    GPOS types 7 and 8, formats 1-3, nested lookups, extension wrapping
"""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "fonts" / "lookups"

UPEM = 1000
FIXED_TIME = 3786825600  # 2020-01-01T00:00:00Z in the 1904 epoch; only so the files are reproducible


# ---------------------------------------------------------------- TTX text helpers

class Font:
    """A glyph list plus the layout tables, as TTX text."""

    def __init__(self, name: str, glyphs: list, upem: int = UPEM):
        # glyphs: (name, advance, unicode or None, outline flag)
        self.name = name
        self.glyphs = [g + (None,) * (4 - len(g)) for g in glyphs]
        self.order = [g[0] for g in self.glyphs]
        self.gsub: list[tuple[str, str]] = []   # (lookup name, xml with placeholders)
        self.gpos: list[tuple[str, str]] = []
        self.gsub_features: dict[str, list[str]] = {}
        self.gpos_features: dict[str, list[str]] = {}
        self.gdef = ""
        self.extra_cmap: dict[int, str] = {}

    def hebrew(self):
        """Also maps Hebrew letters to the glyphs of a to g, so right-to-left runs can be written in a script
        that runs that way (a reference shaper reverses a run whose direction differs from its script's before
        it looks anything up). The marks stay the combining marks U+0300 to U+0303, which share one combining
        class and so are never reordered."""
        for i, n in enumerate("abcdefg"):
            if n in self.order:
                self.extra_cmap[0x05D0 + i] = n

    def gid(self, n: str) -> int:
        return self.order.index(n)

    def srt(self, names):
        return sorted(set(names), key=self.gid)

    def cov(self, names, tag="Coverage", index=None):
        i = "" if index is None else f' index="{index}"'
        body = "".join(f'<Glyph value="{n}"/>' for n in self.srt(names))
        return f"<{tag}{i}>{body}</{tag}>"

    def classdef(self, tag, mapping: dict):
        body = "".join(f'<ClassDef glyph="{n}" class="{c}"/>' for n, c in sorted(mapping.items(), key=lambda kv: self.gid(kv[0])))
        return f"<{tag}>{body}</{tag}>"

    # --- GSUB subtables
    def single(self, mapping: dict):
        # the compiler picks format 1 (one delta) when every output is its input plus the same number
        body = "".join(f'<Substitution in="{a}" out="{b}"/>' for a, b in sorted(mapping.items(), key=lambda kv: self.gid(kv[0])))
        return f"<SingleSubst @I>{body}</SingleSubst>"

    def multiple(self, mapping: dict):
        body = "".join(f'<Substitution in="{a}" out="{",".join(b)}"/>' for a, b in sorted(mapping.items(), key=lambda kv: self.gid(kv[0])))
        return f"<MultipleSubst @I>{body}</MultipleSubst>"

    def alternate(self, mapping: dict):
        body = "".join(f'<AlternateSet glyph="{a}">' + "".join(f'<Alternate glyph="{b}"/>' for b in alts) + "</AlternateSet>"
                       for a, alts in sorted(mapping.items(), key=lambda kv: self.gid(kv[0])))
        return f"<AlternateSubst @I>{body}</AlternateSubst>"

    def ligature(self, sets: dict):
        # sets: first glyph -> [(rest components, ligature glyph)] in the order the font lists them
        body = ""
        for first, ligs in sorted(sets.items(), key=lambda kv: self.gid(kv[0])):
            body += f'<LigatureSet glyph="{first}">' + "".join(
                f'<Ligature components="{",".join(rest)}" glyph="{g}"/>' for rest, g in ligs) + "</LigatureSet>"
        return f"<LigatureSubst @I>{body}</LigatureSubst>"

    def reverse(self, inp, subs: list, back=(), ahead=()):
        # subs: the substitute glyph for each input glyph, in glyph-id order of the input coverage
        b = "".join(self.cov(c, "BacktrackCoverage", i) for i, c in enumerate(back))
        a = "".join(self.cov(c, "LookAheadCoverage", i) for i, c in enumerate(ahead))
        s = "".join(f'<Substitute index="{i}" value="{g}"/>' for i, g in enumerate(subs))
        return f'<ReverseChainSingleSubst @I Format="1">{self.cov(inp)}{b}{a}{s}</ReverseChainSingleSubst>'

    # --- contextual subtables; `kind` is "Subst" or "Pos"
    @staticmethod
    def recs(kind, records):
        return "".join(
            f'<{kind}LookupRecord index="{i}"><SequenceIndex value="{s}"/><LookupListIndex value="@L:{n}@"/></{kind}LookupRecord>'
            for i, (s, n) in enumerate(records))

    def context1(self, kind, rules: dict):
        # rules: first glyph -> [(following glyphs, records)]
        tag = {"Subst": ("ContextSubst", "SubRuleSet", "SubRule"), "Pos": ("ContextPos", "PosRuleSet", "PosRule")}[kind]
        firsts = self.srt(rules)
        sets = ""
        for i, f in enumerate(firsts):
            sets += f'<{tag[1]} index="{i}">'
            for j, (rest, records) in enumerate(rules[f]):
                inp = "".join(f'<Input index="{k}" value="{g}"/>' for k, g in enumerate(rest))
                sets += f'<{tag[2]} index="{j}">{inp}{self.recs(kind, records)}</{tag[2]}>'
            sets += f"</{tag[1]}>"
        return f'<{tag[0]} @I Format="1">{self.cov(firsts)}{sets}</{tag[0]}>'

    def context2(self, kind, cov, classes: dict, rules: dict):
        # rules: class of the first glyph -> [(classes of the following glyphs, records)]
        tag = {"Subst": ("ContextSubst", "SubClassSet", "SubClassRule"), "Pos": ("ContextPos", "PosClassSet", "PosClassRule")}[kind]
        top = max(max(classes.values()), max(rules))
        sets = ""
        for c in range(top + 1):
            if c not in rules:
                sets += f'<{tag[1]} index="{c}" empty="1"/>'
                continue
            sets += f'<{tag[1]} index="{c}">'
            for j, (rest, records) in enumerate(rules[c]):
                inp = "".join(f'<Class index="{k}" value="{v}"/>' for k, v in enumerate(rest))
                sets += f'<{tag[2]} index="{j}">{inp}{self.recs(kind, records)}</{tag[2]}>'
            sets += f"</{tag[1]}>"
        return f'<{tag[0]} @I Format="2">{self.cov(cov)}{self.classdef("ClassDef", classes)}{sets}</{tag[0]}>'

    def context3(self, kind, covs: list, records):
        tag = {"Subst": "ContextSubst", "Pos": "ContextPos"}[kind]
        c = "".join(self.cov(x, "Coverage", i) for i, x in enumerate(covs))
        return f'<{tag} @I Format="3">{c}{self.recs(kind, records)}</{tag}>'

    def chain1(self, kind, rules: dict):
        # rules: first input glyph -> [(backtrack nearest first, following input glyphs, lookahead, records)]
        tag = {"Subst": ("ChainContextSubst", "ChainSubRuleSet", "ChainSubRule"),
               "Pos": ("ChainContextPos", "ChainPosRuleSet", "ChainPosRule")}[kind]
        firsts = self.srt(rules)
        sets = ""
        for i, f in enumerate(firsts):
            sets += f'<{tag[1]} index="{i}">'
            for j, (back, rest, ahead, records) in enumerate(rules[f]):
                b = "".join(f'<Backtrack index="{k}" value="{g}"/>' for k, g in enumerate(back))
                n = "".join(f'<Input index="{k}" value="{g}"/>' for k, g in enumerate(rest))
                a = "".join(f'<LookAhead index="{k}" value="{g}"/>' for k, g in enumerate(ahead))
                sets += f'<{tag[2]} index="{j}">{b}{n}{a}{self.recs(kind, records)}</{tag[2]}>'
            sets += f"</{tag[1]}>"
        return f'<{tag[0]} @I Format="1">{self.cov(firsts)}{sets}</{tag[0]}>'

    def chain2(self, kind, cov, back_classes, input_classes, ahead_classes, rules: dict):
        # rules: input class of the first glyph -> [(backtrack classes, following input classes, lookahead classes, records)]
        tag = {"Subst": ("ChainContextSubst", "ChainSubClassSet", "ChainSubClassRule"),
               "Pos": ("ChainContextPos", "ChainPosClassSet", "ChainPosClassRule")}[kind]
        top = max(max(input_classes.values()), max(rules))
        sets = ""
        for c in range(top + 1):
            if c not in rules:
                sets += f'<{tag[1]} index="{c}" empty="1"/>'
                continue
            sets += f'<{tag[1]} index="{c}">'
            for j, (back, rest, ahead, records) in enumerate(rules[c]):
                b = "".join(f'<Backtrack index="{k}" value="{g}"/>' for k, g in enumerate(back))
                n = "".join(f'<Input index="{k}" value="{g}"/>' for k, g in enumerate(rest))
                a = "".join(f'<LookAhead index="{k}" value="{g}"/>' for k, g in enumerate(ahead))
                sets += f'<{tag[2]} index="{j}">{b}{n}{a}{self.recs(kind, records)}</{tag[2]}>'
            sets += f"</{tag[1]}>"
        return (f'<{tag[0]} @I Format="2">{self.cov(cov)}{self.classdef("BacktrackClassDef", back_classes)}'
                f'{self.classdef("InputClassDef", input_classes)}{self.classdef("LookAheadClassDef", ahead_classes)}{sets}</{tag[0]}>')

    def chain3(self, kind, back, inp, ahead, records):
        tag = {"Subst": "ChainContextSubst", "Pos": "ChainContextPos"}[kind]
        b = "".join(self.cov(c, "BacktrackCoverage", i) for i, c in enumerate(back))
        n = "".join(self.cov(c, "InputCoverage", i) for i, c in enumerate(inp))
        a = "".join(self.cov(c, "LookAheadCoverage", i) for i, c in enumerate(ahead))
        return f'<{tag} @I Format="3">{b}{n}{a}{self.recs(kind, records)}</{tag}>'

    # --- GPOS subtables
    @staticmethod
    def vfmt(*records) -> int:
        bits = {"XPlacement": 1, "YPlacement": 2, "XAdvance": 4, "YAdvance": 8}
        v = 0
        for r in records:
            for k in r:
                v |= bits[k]
        return v

    @staticmethod
    def val(tag, r):
        return f"<{tag} " + " ".join(f'{k}="{v}"' for k, v in r.items()) + "/>" if r else f"<{tag}/>"

    def single_pos1(self, glyphs, value: dict):
        return f'<SinglePos @I Format="1">{self.cov(glyphs)}<ValueFormat value="{self.vfmt(value)}"/>{self.val("Value", value)}</SinglePos>'

    def single_pos2(self, values: dict, vf: int | None = None):
        vf = self.vfmt(*values.values()) if vf is None else vf
        order = self.srt(values)
        body = "".join(self.val("Value", values[g]).replace("<Value ", f'<Value index="{i}" ', 1) for i, g in enumerate(order))
        return f'<SinglePos @I Format="2">{self.cov(order)}<ValueFormat value="{vf}"/>{body}</SinglePos>'

    def pair1(self, pairs: dict, vf1: int, vf2: int):
        # pairs: first glyph -> [(second glyph, value1, value2)]
        firsts = self.srt(pairs)
        sets = ""
        for i, f in enumerate(firsts):
            sets += f'<PairSet index="{i}">'
            for j, (second, v1, v2) in enumerate(pairs[f]):
                sets += (f'<PairValueRecord index="{j}"><SecondGlyph value="{second}"/>'
                         f'{self.val("Value1", v1) if vf1 else ""}{self.val("Value2", v2) if vf2 else ""}</PairValueRecord>')
            sets += "</PairSet>"
        return f'<PairPos @I Format="1">{self.cov(firsts)}<ValueFormat1 value="{vf1}"/><ValueFormat2 value="{vf2}"/>{sets}</PairPos>'

    def pair2(self, cov, class1: dict, class2: dict, rows: list, vf1: int, vf2: int):
        # rows[c1][c2] = (value1, value2)
        body = ""
        for i, row in enumerate(rows):
            body += f'<Class1Record index="{i}">'
            for j, (v1, v2) in enumerate(row):
                body += (f'<Class2Record index="{j}">{self.val("Value1", v1) if vf1 else ""}'
                         f'{self.val("Value2", v2) if vf2 else ""}</Class2Record>')
            body += "</Class1Record>"
        return (f'<PairPos @I Format="2">{self.cov(cov)}<ValueFormat1 value="{vf1}"/><ValueFormat2 value="{vf2}"/>'
                f'{self.classdef("ClassDef1", class1)}{self.classdef("ClassDef2", class2)}{body}</PairPos>')

    @staticmethod
    def anchor(tag, a, index=None):
        # a: (x, y) is format 1, (x, y, point) is format 2, (x, y, "device") is format 3 with pixel-size deltas
        i = "" if index is None else f' index="{index}"'
        if a is None:  # no anchor for this mark class on this glyph: a null offset
            return f"<{tag}{i} empty=\"1\"/>"
        if len(a) == 2:
            return f'<{tag}{i} Format="1"><XCoordinate value="{a[0]}"/><YCoordinate value="{a[1]}"/></{tag}>'
        if a[2] == "device":
            dev = lambda t: (f'<{t}><StartSize value="9"/><EndSize value="12"/><DeltaFormat value="1"/>'
                             f'<DeltaValue value="[1, -1, 1, -1]"/></{t}>')
            return (f'<{tag}{i} Format="3"><XCoordinate value="{a[0]}"/><YCoordinate value="{a[1]}"/>'
                    f'{dev("XDeviceTable")}{dev("YDeviceTable")}</{tag}>')
        return (f'<{tag}{i} Format="2"><XCoordinate value="{a[0]}"/><YCoordinate value="{a[1]}"/>'
                f'<AnchorPoint value="{a[2]}"/></{tag}>')

    def cursive(self, anchors: dict):
        # anchors: glyph -> (entry or None, exit or None)
        order = self.srt(anchors)
        body = ""
        for i, g in enumerate(order):
            ent, ext = anchors[g]
            body += (f'<EntryExitRecord index="{i}">' + (self.anchor("EntryAnchor", ent) if ent else "")
                     + (self.anchor("ExitAnchor", ext) if ext else "") + "</EntryExitRecord>")
        return f'<CursivePos @I Format="1">{self.cov(order)}{body}</CursivePos>'

    def mark_array(self, tag, marks: dict):
        # marks: mark glyph -> (class, anchor)
        order = self.srt(marks)
        body = "".join(f'<MarkRecord index="{i}"><Class value="{marks[g][0]}"/>{self.anchor("MarkAnchor", marks[g][1])}</MarkRecord>'
                       for i, g in enumerate(order))
        return order, f"<{tag}>{body}</{tag}>"

    def mark_base(self, marks: dict, bases: dict, classes: int):
        # bases: base glyph -> [anchor or None per class]
        morder, marr = self.mark_array("MarkArray", marks)
        border = self.srt(bases)
        body = ""
        for i, g in enumerate(border):
            body += f'<BaseRecord index="{i}">' + "".join(
                self.anchor("BaseAnchor", a, k) for k, a in enumerate(bases[g])) + "</BaseRecord>"
        return (f'<MarkBasePos @I Format="1">{self.cov(morder, "MarkCoverage")}{self.cov(border, "BaseCoverage")}'
                f'{marr}<BaseArray>{body}</BaseArray></MarkBasePos>')

    def mark_lig(self, marks: dict, ligs: dict, classes: int):
        # ligs: ligature glyph -> [[anchor or None per class] per component]
        morder, marr = self.mark_array("MarkArray", marks)
        lorder = self.srt(ligs)
        body = ""
        for i, g in enumerate(lorder):
            body += f'<LigatureAttach index="{i}">'
            for j, comp in enumerate(ligs[g]):
                body += f'<ComponentRecord index="{j}">' + "".join(
                    self.anchor("LigatureAnchor", a, k) for k, a in enumerate(comp)) + "</ComponentRecord>"
            body += "</LigatureAttach>"
        return (f'<MarkLigPos @I Format="1">{self.cov(morder, "MarkCoverage")}{self.cov(lorder, "LigatureCoverage")}'
                f'{marr}<LigatureArray>{body}</LigatureArray></MarkLigPos>')

    def mark_mark(self, marks: dict, bases: dict, classes: int):
        m1, m1arr = self.mark_array("Mark1Array", marks)
        order = self.srt(bases)
        body = ""
        for i, g in enumerate(order):
            body += f'<Mark2Record index="{i}">' + "".join(
                self.anchor("Mark2Anchor", a, k) for k, a in enumerate(bases[g])) + "</Mark2Record>"
        return (f'<MarkMarkPos @I Format="1">{self.cov(m1, "Mark1Coverage")}{self.cov(order, "Mark2Coverage")}'
                f'{m1arr}<Mark2Array>{body}</Mark2Array></MarkMarkPos>')

    # --- lookups and tables
    def lookup(self, table, name, ltype, subtables, flag=0, markset=None, mark_attach=0, ext=False):
        """Adds a lookup. `ext` wraps every subtable in an extension subtable (type 7 in GSUB, 9 in GPOS)."""
        value = flag | (mark_attach << 8) | (0x10 if markset is not None else 0)
        if ext:
            wrapped = "".join(
                f'<ExtensionSubst @I Format="1"><ExtensionLookupType value="{ltype}"/>{s.replace(" @I", "", 1)}</ExtensionSubst>'
                for s in subtables)
            xml_type = 7 if table == "GSUB" else 9
            wrapped = wrapped if table == "GSUB" else wrapped.replace("ExtensionSubst", "ExtensionPos")
        else:
            wrapped, xml_type = "".join(subtables), ltype
        ms = f'<MarkFilteringSet value="{markset}"/>' if markset is not None else ""
        # `@I` becomes the subtable's position
        parts = wrapped.split(" @I")
        out = parts[0]
        for i, p in enumerate(parts[1:]):
            out += f' index="{i}"' + p
        xml = f'<LookupType value="{xml_type}"/><LookupFlag value="{value}"/>{out}{ms}'
        (self.gsub if table == "GSUB" else self.gpos).append((name, xml))

    def layout_xml(self, table, lookups, features) -> str:
        if not lookups:
            return ""
        names = [n for n, _ in lookups]
        feats = sorted(features.items())
        lk = ""
        for i, (_, xml) in enumerate(lookups):
            for n, j in zip(names, range(len(names))):
                xml = xml.replace(f"@L:{n}@", str(j))
            lk += f'<Lookup index="{i}">{xml}</Lookup>'
        fl = ""
        for i, (tag, refs) in enumerate(feats):
            fl += (f'<FeatureRecord index="{i}"><FeatureTag value="{tag}"/><Feature>'
                   + "".join(f'<LookupListIndex index="{k}" value="{names.index(r)}"/>' for k, r in enumerate(refs))
                   + "</Feature></FeatureRecord>")
        idx = "".join(f'<FeatureIndex index="{i}" value="{i}"/>' for i in range(len(feats)))
        langsys = f'<Script><DefaultLangSys><ReqFeatureIndex value="65535"/>{idx}</DefaultLangSys></Script>'
        scripts = "".join(f'<ScriptRecord index="{i}"><ScriptTag value="{t}"/>{langsys}</ScriptRecord>' for i, t in enumerate(sorted(("DFLT", "latn") + (("hebr",) if self.extra_cmap else ()))))
        return (f'<{table}><Version value="0x00010000"/><ScriptList>{scripts}</ScriptList>'
                f'<FeatureList>{fl}</FeatureList><LookupList>{lk}</LookupList></{table}>')

    def set_gdef(self, classes: dict | None = None, attach: dict | None = None, sets: list | None = None):
        body = ""
        if classes:
            body += self.classdef("GlyphClassDef", classes)
        if attach:
            body += self.classdef("MarkAttachClassDef", attach)
        version = "0x00010000"
        if sets:
            version = "0x00010002"
            body += ('<MarkGlyphSetsDef><MarkSetTableFormat value="1"/>'
                     + "".join(self.cov(s, "Coverage", i) for i, s in enumerate(sets)) + "</MarkGlyphSetsDef>")
        self.gdef = f'<GDEF><Version value="{version}"/>{body}</GDEF>'

    def build(self) -> bytes:
        from fontTools.fontBuilder import FontBuilder
        from fontTools.pens.ttGlyphPen import TTGlyphPen
        from fontTools.ttLib import TTFont

        fb = FontBuilder(UPEM, isTTF=True)
        fb.font.recalcTimestamp = False
        fb.setupGlyphOrder(self.order)
        fb.setupCharacterMap({**{g[2]: g[0] for g in self.glyphs if g[2] is not None}, **self.extra_cmap})
        glyphs = {}
        for n, adv, uni, outline in self.glyphs:
            pen = TTGlyphPen(None)
            if outline:
                # a plain 300 x 700 rectangle, so contour points exist for format 2 anchors
                pen.moveTo((100, 0)); pen.lineTo((100, 700)); pen.lineTo((400, 700)); pen.lineTo((400, 0)); pen.closePath()
            glyphs[n] = pen.glyph()
        fb.setupGlyf(glyphs)
        fb.setupHorizontalMetrics({g[0]: (g[1], 100 if g[3] else 0) for g in self.glyphs})
        fb.setupHorizontalHeader(ascent=800, descent=-200)
        fb.setupNameTable({"familyName": f"OneFont Kit Lookups {self.name}", "styleName": "Regular"})
        fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
        fb.setupPost(keepGlyphNames=True)
        head = fb.font["head"]
        head.created = head.modified = FIXED_TIME
        xml = "".join((self.layout_xml("GSUB", self.gsub, self.gsub_features),
                       self.layout_xml("GPOS", self.gpos, self.gpos_features), self.gdef))
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "layout.ttx"
            p.write_text('<?xml version="1.0" encoding="UTF-8"?><ttFont sfntVersion="\\x00\\x01\\x00\\x00">' + xml + "</ttFont>", "utf-8")
            fb.font.importXML(str(p))
            out = Path(tmp) / "font.ttf"
            fb.font.save(str(out))
            return out.read_bytes()


def letters(first: str, count: int, adv0: int = 500, step: int = 10):
    return [(chr(ord(first) + i), adv0 + step * i, ord(first) + i) for i in range(count)]


# ---------------------------------------------------------------- the fonts

def unused_mark_lookup(f: Font, mark: str, base: str):
    """A `mark` feature whose only lookup attaches a mark to a base that no test text contains. It changes
    nothing, but a font with marks and no `mark` feature makes a reference shaper place marks itself from
    glyph extents, which is not what these fonts test."""
    f.lookup("GPOS", "unused-mark", 4, [f.mark_base({mark: (0, (0, 0))}, {base: [(0, 0)]}, 1)])
    f.gpos_features["mark"] = ["unused-mark"]


def gsub_types() -> Font:
    f = Font("GsubTypes", [(".notdef", 600)] + letters("a", 7)
             + [("a.alt", 700), ("b.alt", 710), ("c.alt", 720), ("d.alt", 730), ("e.alt", 740), ("f.alt", 750), ("g.alt", 760),
                ("a.1", 801), ("a.2", 802), ("a.3", 803), ("b.1", 811),
                ("lig_ab", 900), ("lig_abc", 910), ("lig_ac", 920), ("x1", 951), ("x2", 952), ("x3", 953)])
    L = lambda *a, **k: f.lookup("GSUB", *a, **k)
    # lookups run in list order, whatever order the features name them in
    L("pre", 1, [f.single({"a.alt": "x1"})])                                      # before `single1` on purpose
    L("single1", 1, [f.single({"a": "a.alt", "b": "b.alt", "c": "c.alt"})])      # a, b, c at gids 1-3; the alternates at 8-10: one delta, format 1
    L("single2", 1, [f.single({"a": "c.alt", "b": "a.alt", "c": "b.alt"})])      # no common delta: format 2
    L("multiple", 2, [f.multiple({"a": ["b", "c"], "b": ["c", "c", "c"], "c": ["d"]})])
    L("alternate", 3, [f.alternate({"a": ["a.1", "a.2", "a.3"], "b": ["b.1"]})])
    L("lig-long-first", 4, [f.ligature({"a": [(["b", "c"], "lig_abc"), (["b"], "lig_ab"), (["c"], "lig_ac")]})])
    L("lig-short-first", 4, [f.ligature({"a": [(["b"], "lig_ab"), (["b", "c"], "lig_abc")], "d": [([], "d.alt")]})])
    L("single-two-subtables", 1, [f.single({"a": "a.alt"}), f.single({"b": "b.alt", "a": "c.alt"})])
    L("ext-single", 1, [f.single({"a": "a.alt", "b": "c.alt"}), f.single({"c": "x3", "d": "d.alt"})], ext=True)
    L("ext-multiple", 2, [f.multiple({"a": ["c", "b"]})], ext=True)
    L("ext-alternate", 3, [f.alternate({"a": ["a.1", "a.2", "a.3"]})], ext=True)
    L("ext-ligature", 4, [f.ligature({"a": [(["b"], "lig_ab")]})], ext=True)
    L("c-first", 1, [f.single({"c": "c.alt"})])
    L("reverse-ahead", 8, [f.reverse(["a"], ["a.alt"], ahead=[["a.alt", "c.alt"]])])
    L("reverse-both", 8, [f.reverse(["b"], ["b.alt"], back=[["a"]], ahead=[["c"]])])
    L("ext-reverse", 8, [f.reverse(["a"], ["a.alt"], ahead=[["d"]])], ext=True)
    L("late", 1, [f.single({"a.alt": "x2"})])                                       # after `single1`
    F = f.gsub_features
    F.update({"ss01": ["single1"], "ss02": ["single2"], "ss03": ["multiple"], "ss04": ["alternate"], "salt": ["alternate"],
              "liga": ["lig-long-first"], "ss05": ["lig-long-first"], "ss06": ["lig-short-first"],
              "ss07": ["single-two-subtables"], "ss08": ["ext-single"], "ss09": ["ext-multiple"], "ss10": ["ext-alternate"],
              "ss11": ["ext-ligature"], "ss12": ["c-first", "reverse-ahead"], "ss13": ["reverse-both"], "ss14": ["late"],
              "ss15": ["pre"], "ss16": ["ext-reverse"], "ss17": ["late", "single1"]})
    f.hebrew()
    return f


def gsub_context() -> Font:
    f = Font("GsubContext", [(".notdef", 600)] + letters("a", 5)
             + [("a.1", 601), ("b.1", 611), ("c.1", 621), ("d.1", 631), ("e.1", 641), ("lig_ab", 900)])
    L = lambda *a, **k: f.lookup("GSUB", *a, **k)
    for n in "abcde":
        L(f"n_{n}", 1, [f.single({n: f"{n}.1"})])
    L("n_dup", 2, [f.multiple({"a": ["a", "a"]})])
    L("n_lig", 4, [f.ligature({"a": [(["b"], "lig_ab")]})])
    L("n_a1e", 1, [f.single({"a.1": "e.1"})])
    cx = lambda *a, **k: L(*a, **k)
    cx("ctx1", 5, [f.context1("Subst", {"a": [(["b", "c"], [(0, "n_a"), (2, "n_c")]), (["b"], [(0, "n_a"), (1, "n_b")])],
                                         "c": [(["d"], [(1, "n_d")])]})])
    cx("ctx2", 5, [f.context2("Subst", ["a", "b", "c", "d"], {"a": 1, "b": 1, "c": 2, "d": 2},
                              {1: [([2, 2], [(0, "n_a"), (1, "n_c"), (2, "n_d")]), ([2], [(0, "n_b")]), ([1], [(0, "n_a"), (1, "n_b")])],
                               2: [([0], [(0, "n_c")])]})])
    cx("ctx3", 5, [f.context3("Subst", [["a"], ["b", "c"], ["d"]], [(0, "n_a"), (2, "n_d")])])
    cx("grow-then-index", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "n_dup"), (1, "n_b")])])
    cx("index-then-grow", 5, [f.context3("Subst", [["a"], ["b"]], [(1, "n_b"), (0, "n_dup")])])
    cx("chain1", 6, [f.chain1("Subst", {"a": [(["d", "c"], [], ["e"], [(0, "n_a")])], "b": [([], [], ["b"], [(0, "n_b")])]})])
    cx("chain2", 6, [f.chain2("Subst", ["c", "d"], {"a": 1, "b": 1}, {"c": 1, "d": 2}, {"e": 1},
                              {1: [([1], [], [1], [(0, "n_c")])], 2: [([1], [], [1], [(0, "n_d")])]})])
    cx("chain3", 6, [f.chain3("Subst", [["a", "b"], ["c"]], [["d"], ["e"]], [["a"]], [(0, "n_d"), (1, "n_e")])])
    cx("inner", 5, [f.context3("Subst", [["a"]], [(0, "n_a")])])
    cx("nested", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "inner")])])
    cx("mixed-formats", 5, [f.context1("Subst", {"a": [(["b", "c"], [(0, "n_a")])]}),
                            f.context2("Subst", ["a"], {"b": 1, "d": 2}, {0: [([2], [(0, "n_a")])]}),
                            f.context3("Subst", [["a"], ["b"], ["e"]], [(2, "n_e")])])
    cx("same-index-twice", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "n_a"), (0, "n_a1e")])])
    cx("ext-context3", 5, [f.context3("Subst", [["a"], ["b"]], [(1, "n_b")])], ext=True)
    cx("ext-chain1", 6, [f.chain1("Subst", {"b": [(["a"], [], ["c"], [(0, "n_b")])]})], ext=True)
    cx("ligature-nested", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "n_lig")])])
    cx("index-out-of-range", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "n_a"), (5, "n_c")])])
    F = f.gsub_features
    F.update({"ss01": ["ctx1"], "ss02": ["ctx2"], "ss03": ["ctx3"], "ss04": ["grow-then-index"], "ss05": ["index-then-grow"],
              "ss06": ["chain1"], "ss07": ["chain2"], "ss08": ["chain3"], "ss09": ["nested"], "ss10": ["mixed-formats"],
              "ss11": ["same-index-twice"], "ss12": ["ext-context3"], "ss13": ["ext-chain1"], "ss14": ["ligature-nested"],
              "ss15": ["index-out-of-range"]})
    return f


def gsub_flags(gdef: str = "full") -> Font:
    f = Font({"full": "GsubFlags", "none": "GsubFlagsNoGdef", "noclasses": "GsubFlagsNoClasses"}[gdef],
             [(".notdef", 600), ("a", 500, ord("a")), ("b", 510, ord("b")), ("c", 520, ord("c")),
              ("d", 530, ord("d")),                                 # no GDEF class
              ("m1", 0, 0x300), ("m2", 0, 0x301), ("m3", 0, 0x302),
              ("m4", 0, 0x303),                                     # a mark character whose glyph GDEF calls a base
              ("lig_ab", 900), ("lig_ac", 920), ("mm", 0), ("a.alt", 700), ("m1.alt", 0), ("m2.alt", 0), ("m3.alt", 0)])
    L = lambda *a, **k: f.lookup("GSUB", *a, **k)
    ab = lambda: f.ligature({"a": [(["b"], "lig_ab")]})
    L("lig", 4, [ab()])
    L("lig-ignore-marks", 4, [ab()], flag=8)
    L("lig-attach1", 4, [ab()], mark_attach=1)
    L("lig-set0", 4, [ab()], markset=0)
    L("lig-attach1-set1", 4, [ab()], mark_attach=1, markset=1)
    L("marklig-ignore-bases", 4, [f.ligature({"m1": [(["m2"], "mm")]})], flag=2)
    L("lig-ac-ignore-ligs", 4, [f.ligature({"a": [(["c"], "lig_ac")]})], flag=4)
    marks = {"m1": "m1.alt", "m2": "m2.alt", "m3": "m3.alt"}
    L("single-attach1", 1, [f.single(marks)], mark_attach=1)
    L("single-set0", 1, [f.single(marks)], markset=0)
    L("single-ignore-marks", 1, [f.single({"a": "a.alt", "m1": "m1.alt"})], flag=8)
    L("lig-rtl-flag", 4, [ab()], flag=1)
    L("n_a", 1, [f.single({"a": "a.alt"})])
    L("ctx-ignore-marks", 5, [f.context3("Subst", [["a"], ["b"]], [(0, "n_a")])], flag=8)
    L("n_b2", 1, [f.single({"b": "c"})])
    L("chain-ignore-marks", 6, [f.chain3("Subst", [["c"]], [["b"]], [["a"]], [(0, "n_b2")])], flag=8)
    L("reverse-ignore-marks", 8, [f.reverse(["a"], ["a.alt"], ahead=[["b"]])], flag=8)
    L("marklig-plain", 4, [f.ligature({"m1": [(["m2"], "mm")]})])
    unused_mark_lookup(f, "m3.alt", "lig_ac")
    F = f.gsub_features
    F.update({"ss01": ["lig"], "ss02": ["lig-ignore-marks"], "ss03": ["lig-attach1"], "ss04": ["lig-set0"],
              "ss05": ["lig-attach1-set1"], "ss06": ["marklig-ignore-bases"], "ss07": ["marklig-plain"],
              "ss08": ["lig", "lig-ac-ignore-ligs"], "ss09": ["single-attach1"], "ss10": ["single-set0"],
              "ss11": ["single-ignore-marks"], "ss12": ["lig-rtl-flag"], "ss13": ["ctx-ignore-marks"],
              "ss14": ["chain-ignore-marks"], "ss15": ["reverse-ignore-marks"]})
    if gdef == "full":
        f.set_gdef(classes={**{g: 1 for g in ["a", "b", "c", "m4"]}, **{g: 3 for g in ["m1", "m2", "m3", "mm", "m1.alt", "m2.alt", "m3.alt"]},
                            "lig_ab": 2, "lig_ac": 2},
                   attach={"m1": 1, "m2": 2, "m3": 1, "m1.alt": 1, "m2.alt": 2, "m3.alt": 1},
                   sets=[["m1"], ["m2"]])
    elif gdef == "noclasses":
        f.set_gdef(attach={"m1": 1, "m2": 2, "m3": 1}, sets=[["m1"], ["m2"]])
    return f


def gpos_adjust() -> Font:
    f = Font("GposAdjust", [(".notdef", 600)] + letters("a", 6) + [("m1", 0, 0x300), ("m2", 0, 0x301)])
    L = lambda *a, **k: f.lookup("GPOS", *a, **k)
    L("single1", 1, [f.single_pos1(["a", "b"], {"XPlacement": 10, "YPlacement": 20, "XAdvance": 30})])
    L("single2", 1, [f.single_pos2({"a": {"XPlacement": 5, "YPlacement": 0, "XAdvance": -40, "YAdvance": 0},
                                    "b": {"XPlacement": 0, "YPlacement": 15, "XAdvance": 0, "YAdvance": 99},
                                    "c": {"XPlacement": -7, "YPlacement": -9, "XAdvance": 12, "YAdvance": -3}})])
    L("pair1", 2, [f.pair1({"a": [("b", {"XPlacement": 10, "XAdvance": -50}, {}), ("c", {"XPlacement": 0, "XAdvance": -70}, {})],
                            "c": [("a", {"XPlacement": 0, "XAdvance": 25}, {})]}, 5, 0)])
    L("pair1-second-value", 2, [f.pair1({"a": [("b", {"XAdvance": -20}, {"XPlacement": 7})],
                                         "b": [("c", {"XAdvance": -33}, {})]}, 4, 1)])
    L("pair2", 2, [f.pair2(["a", "b"], {"a": 1}, {"c": 1, "d": 2},
                           [[({"XAdvance": 0}, {}), ({"XAdvance": -10}, {}), ({"XAdvance": -11}, {})],
                            [({"XAdvance": -20}, {}), ({"XAdvance": -21}, {}), ({"XAdvance": -22}, {})]], 4, 0)])
    L("pair2-both-values", 2, [f.pair2(["a", "c"], {"a": 1, "c": 2}, {"b": 1, "d": 2},
                                       [[({"XPlacement": 1}, {"XAdvance": 2}), ({"XPlacement": 3}, {"XAdvance": 4}), ({"XPlacement": 5}, {"XAdvance": 6})],
                                        [({"XPlacement": 11}, {"XAdvance": 12}), ({"XPlacement": 13}, {"XAdvance": 14}), ({"XPlacement": 15}, {"XAdvance": 16})],
                                        [({"XPlacement": 21}, {"XAdvance": 22}), ({"XPlacement": 23}, {"XAdvance": 24}), ({"XPlacement": 25}, {"XAdvance": 26})]], 1, 4)])
    L("pair-two-subtables", 2, [f.pair1({"a": [("b", {"XAdvance": -10}, {})]}, 4, 0),
                                f.pair2(["a", "c"], {"a": 1, "c": 2}, {"c": 1, "d": 1}, [[({"XAdvance": 0}, {}), ({"XAdvance": 0}, {})],
                                                                                           [({"XAdvance": 0}, {}), ({"XAdvance": -60}, {})],
                                                                                           [({"XAdvance": 0}, {}), ({"XAdvance": -61}, {})]], 4, 0)])
    L("ext-single2", 1, [f.single_pos2({"a": {"XAdvance": 17}, "d": {"XPlacement": 3}})], ext=True)
    L("ext-pair1", 2, [f.pair1({"a": [("b", {"XAdvance": -44}, {})]}, 4, 0)], ext=True)
    L("ext-pair2", 2, [f.pair2(["c"], {"c": 1}, {"d": 1}, [[({"XAdvance": 0}, {}), ({"XAdvance": 0}, {})], [({"XAdvance": 0}, {}), ({"XAdvance": -55}, {})]], 4, 0)], ext=True)
    L("stack-single", 1, [f.single_pos1(["a"], {"XAdvance": 100})])
    L("stack-pair", 2, [f.pair1({"a": [("b", {"XAdvance": -30}, {})]}, 4, 0)])
    pair_ab = lambda: f.pair1({"a": [("b", {"XAdvance": -50}, {})]}, 4, 0)
    L("pair-ignore-marks", 2, [pair_ab()], flag=8)
    L("pair-plain", 2, [pair_ab()])
    L("pair-set0", 2, [pair_ab()], markset=0)
    L("kern1", 2, [f.pair1({"a": [("b", {"XAdvance": -15}, {})]}, 4, 0)])
    L("kern2", 2, [f.pair2(["c"], {"c": 1}, {"d": 1}, [[({"XAdvance": 0}, {}), ({"XAdvance": 0}, {})], [({"XAdvance": 0}, {}), ({"XAdvance": -25}, {})]], 4, 0)])
    unused_mark_lookup(f, "m2", "f")
    F = f.gpos_features
    F.update({"ss01": ["single1"], "ss02": ["single2"], "ss03": ["pair1"], "ss04": ["pair1-second-value"], "ss05": ["pair2"],
              "ss06": ["pair2-both-values"], "ss07": ["pair-two-subtables"], "ss08": ["ext-single2"], "ss09": ["ext-pair1"],
              "ss10": ["ext-pair2"], "ss11": ["stack-single", "stack-pair"], "ss12": ["pair-ignore-marks"], "ss13": ["pair-plain"],
              "ss14": ["pair-set0"], "kern": ["kern1", "kern2"]})
    f.set_gdef(classes={g: 1 for g in "abcdef"} | {"m1": 3, "m2": 3}, sets=[["m1"]])
    f.hebrew()
    return f


def gpos_attach() -> Font:
    f = Font("GposAttach", [(".notdef", 600), ("a", 500, ord("a"), True), ("b", 510, ord("b")), ("c", 520, ord("c")),
                            ("d", 530, ord("d")), ("e", 540, ord("e")), ("f", 550, ord("f")), ("g", 560, ord("g")),
                            ("lig_ab", 900), ("m1", 0, 0x300), ("m2", 0, 0x301), ("m3", 300, 0x302), ("m4", 0, 0x303)])
    G = lambda *a, **k: f.lookup("GSUB", *a, **k)
    G("lig-ignore-marks", 4, [f.ligature({"a": [(["b"], "lig_ab")]})], flag=8)
    G("lig-plain", 4, [f.ligature({"a": [(["b"], "lig_ab")]})])
    f.gsub_features.update({"liga": ["lig-ignore-marks"], "ss01": ["lig-plain"]})
    L = lambda *a, **k: f.lookup("GPOS", *a, **k)
    curs = lambda: f.cursive({"d": (None, (500, 30)), "e": ((0, 10), (520, 50)), "f": ((0, 20), None)})
    L("curs", 3, [curs()])
    L("curs-rtl", 3, [curs()], flag=1)
    L("curs-ignore-marks", 3, [curs()], flag=8)
    L("curs-ext", 3, [curs()], ext=True)
    marks = {"m1": (0, (0, 100)), "m2": (1, (0, -50)), "m3": (0, (10, 80)), "m4": (0, (5, 60))}
    bases = {"a": [(250, 700), (250, -100)], "b": [(300, 650), None], "g": [(280, 600), (280, -90)]}
    L("mark-base", 4, [f.mark_base(marks, bases, 2)])
    L("mark-base-attach1", 4, [f.mark_base(marks, bases, 2)], mark_attach=1)
    L("mark-base-set0", 4, [f.mark_base(marks, bases, 2)], markset=0)
    L("mark-base-ext", 4, [f.mark_base(marks, bases, 2)], ext=True)
    L("mark-lig", 5, [f.mark_lig(marks, {"lig_ab": [[(100, 700), (100, -100)], [(400, 720), None]]}, 2)])
    mk2 = {"m1": [(0, 300), None], "m2": [None, (0, -200)]}
    L("mark-mark", 6, [f.mark_mark({"m1": (0, (0, 100)), "m2": (1, (0, -50)), "m3": (0, (10, 80))}, mk2, 2)])
    L("mark-mark-ext", 6, [f.mark_mark({"m1": (0, (0, 100)), "m2": (1, (0, -50))}, mk2, 2)], ext=True)
    L("mark-base-anchor2", 4, [f.mark_base({"m1": (0, (0, 100))}, {"a": [(999, 999, 2)]}, 1)])
    L("mark-base-anchor3", 4, [f.mark_base({"m1": (0, (0, 100, "device"))}, {"a": [(250, 700, "device")]}, 1)])
    L("mark-lig-ext", 5, [f.mark_lig(marks, {"lig_ab": [[(100, 700), (100, -100)], [(400, 720), None]]}, 2)], ext=True)
    F = f.gpos_features
    F.update({"curs": ["curs"], "mark": ["mark-base", "mark-lig"], "mkmk": ["mark-mark"], "ss02": ["curs-rtl"], "ss03": ["curs-ignore-marks"],
              "ss04": ["mark-base-attach1"], "ss05": ["mark-base-set0"], "ss06": ["mark-base-anchor2"], "ss07": ["mark-base-anchor3"],
              "ss08": ["mark-base-ext", "mark-lig-ext"], "ss09": ["curs-ext"], "ss10": ["mark-mark-ext"]})
    f.set_gdef(classes={**{g: 1 for g in "abcdefg"}, "lig_ab": 2, "m1": 3, "m2": 3, "m3": 3, "m4": 3},
               attach={"m1": 1, "m2": 2, "m3": 1, "m4": 2}, sets=[["m2"], ["m1"]])
    f.hebrew()
    return f


def gpos_context() -> Font:
    f = Font("GposContext", [(".notdef", 600)] + letters("a", 5))
    L = lambda *a, **k: f.lookup("GPOS", *a, **k)
    L("p_a", 1, [f.single_pos1(["a"], {"XAdvance": 100})])
    L("p_b", 1, [f.single_pos1(["b"], {"XPlacement": 50, "YPlacement": 25})])
    L("p_c", 1, [f.single_pos1(["c"], {"XAdvance": -50})])
    L("p_d", 1, [f.single_pos1(["d"], {"XAdvance": 10, "YPlacement": 5})])
    L("p_e", 1, [f.single_pos1(["e"], {"XAdvance": 7})])
    L("p_a2", 1, [f.single_pos1(["a"], {"XAdvance": 7})])
    L("p_pair", 2, [f.pair1({"b": [("c", {"XAdvance": -80}, {})]}, 4, 0)])
    L("ctx1", 7, [f.context1("Pos", {"a": [(["b", "c"], [(0, "p_a"), (2, "p_c")]), (["b"], [(0, "p_a"), (1, "p_b")])],
                                     "c": [(["d"], [(1, "p_d")])]})])
    L("ctx2", 7, [f.context2("Pos", ["a", "b", "c", "d"], {"a": 1, "b": 1, "c": 2, "d": 2},
                             {1: [([2, 2], [(0, "p_a"), (1, "p_c"), (2, "p_d")]), ([2], [(0, "p_b")]), ([1], [(0, "p_a"), (1, "p_b")])],
                              2: [([0], [(0, "p_c")])]})])
    L("ctx3", 7, [f.context3("Pos", [["a"], ["b", "c"], ["d"]], [(0, "p_a"), (2, "p_d")])])
    L("chain1", 8, [f.chain1("Pos", {"a": [(["d", "c"], [], ["e"], [(0, "p_a")])], "b": [([], [], ["b"], [(0, "p_b")])]})])
    L("chain2", 8, [f.chain2("Pos", ["c", "d"], {"a": 1, "b": 1}, {"c": 1, "d": 2}, {"e": 1},
                             {1: [([1], [], [1], [(0, "p_c")])], 2: [([1], [], [1], [(0, "p_d")])]})])
    L("chain3", 8, [f.chain3("Pos", [["a", "b"], ["c"]], [["d"], ["e"]], [["a"]], [(0, "p_d"), (1, "p_e")])])
    L("ext-ctx3", 7, [f.context3("Pos", [["a"], ["b"]], [(1, "p_b")])], ext=True)
    L("ext-chain1", 8, [f.chain1("Pos", {"b": [(["a"], [], ["c"], [(0, "p_b")])]})], ext=True)
    L("same-index-twice", 7, [f.context3("Pos", [["a"], ["b"]], [(0, "p_a"), (0, "p_a2")])])
    L("nested-pair", 7, [f.context3("Pos", [["a"], ["b"], ["c"]], [(1, "p_pair")])])
    L("inner", 7, [f.context3("Pos", [["a"]], [(0, "p_a")])])
    L("nested", 7, [f.context3("Pos", [["a"], ["b"]], [(0, "inner")])])
    F = f.gpos_features
    F.update({"ss01": ["ctx1"], "ss02": ["ctx2"], "ss03": ["ctx3"], "ss04": ["chain1"], "ss05": ["chain2"], "ss06": ["chain3"],
              "ss07": ["ext-ctx3"], "ss08": ["ext-chain1"], "ss09": ["same-index-twice"], "ss10": ["nested-pair"], "ss11": ["nested"]})
    return f


FONTS = {"gsub-types": gsub_types, "gsub-context": gsub_context, "gsub-flags": lambda: gsub_flags("full"),
         "gsub-flags-nogdef": lambda: gsub_flags("none"), "gsub-flags-noclasses": lambda: gsub_flags("noclasses"),
         "gpos-adjust": gpos_adjust, "gpos-attach": gpos_attach, "gpos-context": gpos_context}


def main(argv: list[str]) -> int:
    check = "--check" in argv
    problems = 0
    for name, make in FONTS.items():
        data = make().build()
        path = OUT / f"{name}.ttf"
        if check:
            if not path.exists() or path.read_bytes() != data:
                print(f"differs or missing: {path.relative_to(ROOT)}")
                problems += 1
        else:
            OUT.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"wrote {path.relative_to(ROOT)} ({len(data)} bytes)")
    if check:
        print("fonts clean" if not problems else f"{problems} fonts differ")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
