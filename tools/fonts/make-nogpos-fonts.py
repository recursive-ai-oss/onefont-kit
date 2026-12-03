#!/usr/bin/env python3
"""Builds the fonts without positioning tables that the `marks-nogpos` shape group uses.

Usage: make-nogpos-fonts.py <fonts-dir>      (reads <fonts-dir>, writes <fonts-dir>/nogpos)
Requires fontTools (used as a black-box tool). The output is committed; this script documents how it was made.

Each font is a committed Noto subset with its GPOS table removed, so the shaper has no mark anchors and must
place combining marks from the glyph boxes. The `-NoGDEF` font also loses GDEF, so no glyph has a class and
every mark is known only by its character. Everything else, GSUB included, is kept.
"""
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

fonts = Path(sys.argv[1])
DERIVED = fonts / "nogpos"
DERIVED.mkdir(exist_ok=True)

JOBS = [
    ("NotoSans-Shaping-Subset.ttf", "NotoSans-Shaping-NoGPOS.ttf", ["GPOS"]),
    ("NotoSans-Shaping-Subset.ttf", "NotoSans-Shaping-NoGPOS-NoGDEF.ttf", ["GPOS", "GDEF"]),
    ("NotoSansHebrew-Subset-Regular.ttf", "NotoSansHebrew-NoGPOS.ttf", ["GPOS"]),
    ("NotoSansArabic-Subset-Regular.ttf", "NotoSansArabic-NoGPOS.ttf", ["GPOS"]),
]
for src, dst, drop in JOBS:
    f = TTFont(fonts / src, recalcTimestamp=False)
    for tag in drop:
        if tag in f:
            del f[tag]
    f.save(DERIVED / dst)
    print(dst)
