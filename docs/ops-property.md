# `property`

Unicode properties of code points that shaping needs: how a character joins its neighbours, whether it is wide,
and whether its script is shaped in reordering syllables. One operation, a property per `kind`.

## Request

`text` or `codepoints`: the code points to ask about, in order (a code point may be asked more than once).
`input` is empty and no font is sent. `args.kind`:

| `kind` | Value of each code point | Source |
|---|---|---|
| `joining-type` | the Unicode short name of Joining_Type as a string: `U` Non_Joining, `C` Join_Causing, `D` Dual_Joining, `L` Left_Joining, `R` Right_Joining, `T` Transparent | `ArabicShaping.txt` and `extracted/DerivedJoiningType.txt` |
| `east-asian-wide` | `true` when East_Asian_Width is `F` (Fullwidth), `W` (Wide) or `H` (Halfwidth), else `false` (`A`, `N`, `Na`) | `EastAsianWidth.txt` |
| `syllable-script` | `true` when the code point's script is one the family shapes in reordering syllables, `false` when it is one of the scripts listed below as not | `Scripts.txt` and the list below |

All files are from the Unicode Character Database 17.0.0. A library on another Unicode release fails the cases
that differ.

`east-asian-wide` is the Fullwidth, Wide or Halfwidth test and not the whole property, because that is what
text layout asks (a character that occupies two cells or a full em). A library that has the six values answers
this kind from them.

## Answer

```json
{"status": "ok", "values": ["D", "T", "U"]}
```

`values` has one entry per code point of the text, in order: a string of the table above for `joining-type`, a
boolean for the other two kinds. Every entry is compared.

## `syllable-script`

Unicode has no property for "shaped in reordering syllables"; this is the family's rule. A script is shaped in
syllables when its characters form syllable clusters in which marks, vowel signs, medials or subscripts are
moved, stacked or substituted around a base: the Indic scripts and the other scripts of the Universal Shaping
Engine. The rule is a list, written out so that two libraries agree:

- **true** for the code points of the scripts Devanagari, Bengali, Gurmukhi, Gujarati, Oriya, Tamil, Telugu,
  Kannada, Malayalam, Sinhala, Khmer, Myanmar, Tibetan, Balinese and Javanese;
- **false** for those of Latin, Greek, Cyrillic, Arabic, Hebrew, Thai, Lao, Han, Hiragana, Katakana, Hangul,
  Armenian, Georgian and Ethiopic. Thai and Lao only move a leading vowel before its consonant, so they are
  not syllable scripts.

The script of a code point is its Script property value in `Scripts.txt`. Every other script (the remaining
scripts of the Universal Shaping Engine, common and inherited characters, unassigned code points) is not
specified by the family and no case asks about it. The first list is the scripts the reference library's
documentation names for its Indic and Universal Shaping Engine shapers; the list can grow as scripts get fonts
and cases.

## Comparison

Every value of `values`, in order, exactly. A failure names the code point and both values. The judge rejects a
list of the wrong length and a value that is not of the kind's type (a string where a boolean is asked, a
letter other than the six).

## Cases

`suites/property/unicode/` holds the files unchanged, each read through a `*.source.json` of the `property-file`
format ([case-format.md](case-format.md)). A data line of a file is one case, with the id
`unicode:<file>#<line>`; it asks the first, the last and a middle code point of the line's range, and the code
points just outside the range where the file or its default says what they are, so a range one code point too
wide or too narrow fails.

- `DerivedJoiningType.txt` lists the code points of every value but Non_Joining; a code point it does not list
  is `U`, and the code points beside a range ask for that.
- `ArabicShaping.txt` has one line for each code point it states, with the value in its third field, including
  the `U` ones.
- `EastAsianWidth.txt` is read for the values it states; the unassigned code points it leaves to defaults are
  not asked.
- `Scripts.txt` is read for the lines of the scripts in the two lists above, and only the range's own code
  points are asked.
