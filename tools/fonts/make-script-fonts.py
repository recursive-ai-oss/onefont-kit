#!/usr/bin/env python3
"""Builds the Syriac, N'Ko, further Universal Shaping Engine and Hangul subsets in fonts/.

Usage: make-script-fonts.py <dir-with-upstream-fonts> <outdir>
Requires fontTools (used as a black-box tool). The output is committed; this script documents how it was made.

The inputs are the Noto fonts (SIL OFL 1.1, no Reserved Font Name), for example
https://github.com/notofonts/notofonts.github.io/raw/main/fonts/NotoSansSyriac/unhinted/ttf/NotoSansSyriac-Regular.ttf
and, for Hangul, https://github.com/notofonts/noto-cjk/raw/main/Sans/OTF/Korean/NotoSansCJKkr-Regular.otf.
Each subset keeps the script's Unicode blocks plus the space, no-break space, hyphen, joiners, dotted circle,
common punctuation and ASCII digits, with all GSUB/GPOS/GDEF layout kept and hinting removed. The Hangul
subset keeps every jamo block and the compatibility jamo, and a fixed list of syllables.
"""
import os
import sys
from fontTools import subset
from fontTools.ttLib import TTFont

src, out = sys.argv[1:3]

BLOCKS = {
    "NotoSansSyriac": ("Regular.ttf", [(0x700, 0x74F), (0x860, 0x86F), (0x640, 0x640), (0x60C, 0x60C), (0x61B, 0x61C),
                                        (0x61F, 0x61F), (0x64B, 0x655), (0x670, 0x670), (0x200C, 0x200F)]),
    "NotoSansNKo": ("Regular.ttf", [(0x7C0, 0x7FF), (0x640, 0x640)]),
    "NotoSansTaiTham": ("Regular.ttf", [(0x1A20, 0x1AAF)]),
    "NotoSansBatak": ("Regular.ttf", [(0x1BC0, 0x1BFF)]),
    "NotoSansCham": ("Regular.ttf", [(0xAA00, 0xAA5F)]),
    "NotoSansKharoshthi": ("Regular.ttf", [(0x10A00, 0x10A5F)]),
    "NotoSansSundanese": ("Regular.ttf", [(0x1B80, 0x1BBF), (0x1CC0, 0x1CCF)]),
    "NotoSansChakma": ("Regular.ttf", [(0x11100, 0x1114F)]),
    "NotoSansTirhuta": ("Regular.ttf", [(0x11480, 0x114DF)]),
    "NotoSansGrantha": ("Regular.ttf", [(0x11300, 0x1137F)]),
}
COMMON = [(0x20, 0x20), (0xA0, 0xA0), (0x2D, 0x2D), (0x200B, 0x200D), (0x2013, 0x2014), (0x25CC, 0x25CC), (0x30, 0x39)]

# Hangul: the jamo blocks, compatibility jamo, and these syllables (U+AC00 plus a 588*L + 28*V + T index).
HANGUL_SYLLABLES = [0xAC00, 0xAC01, 0xAC04, 0xAC08, 0xAC10, 0xAC11, 0xAC70, 0xB098, 0xB09C, 0xB2E4, 0xB77C,
                    0xB9C8, 0xBC14, 0xC0AC, 0xC544, 0xC548, 0xC5B4, 0xC6B0, 0xC774, 0xC790, 0xCC28, 0xD558,
                    0xD55C, 0xD569, 0xD6C4, 0xAE00, 0xD55C, 0xAD6D, 0xC5B4, 0xB300, 0xBBFC, 0xD0C0, 0xD30C,
                    0xCE74, 0xB791, 0xB2C8, 0xB2D8, 0xB4DC, 0xC0C1, 0xD7A3]
HANGUL = {
    "NotoSansCJKkr": ("Regular.otf", [(0x1100, 0x11FF), (0x3130, 0x318F), (0xA960, 0xA97F), (0xD7B0, 0xD7FF),
                                      (0x3000, 0x3000), (0x3041, 0x3096), (0x30A1, 0x30FA)]
                      + [(c, c) for c in HANGUL_SYLLABLES]),
}


def make(name, suffix, ranges, dst_name, ext):
    path = os.path.join(src, f"{name}-{suffix}")
    unicodes = [c for lo, hi in ranges + COMMON for c in range(lo, hi + 1)]
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.layout_scripts = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    opts.hinting = False
    opts.drop_tables += ["DSIG"]
    font = TTFont(path)
    s = subset.Subsetter(opts)
    s.populate(unicodes=unicodes)
    s.subset(font)
    dst = os.path.join(out, dst_name + ext)
    font.save(dst)
    print(dst, os.path.getsize(dst))


for name, (suffix, ranges) in BLOCKS.items():
    make(name, suffix, ranges, f"{name}-Subset-Regular", ".ttf")
for name, (suffix, ranges) in HANGUL.items():
    make(name, suffix, ranges, f"{name}-Subset-Hangul", ".otf")
