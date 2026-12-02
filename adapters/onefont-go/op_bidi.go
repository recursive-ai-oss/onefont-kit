package main

import (
	"strconv"

	"recursiveai.org/go/onefont"
)

func init() { register("bidi", opBidi) }

// opBidi resolves one paragraph shown as one line (docs/ops-bidi.md).
func opBidi(req *request) ([]byte, error) {
	var args struct {
		Direction string `json:"direction"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	var dir onefont.BidiDirection
	switch args.Direction {
	case "auto", "":
		dir = onefont.BidiAuto
	case "ltr":
		dir = onefont.BidiLTR
	case "rtl":
		dir = onefont.BidiRTL
	default:
		return nil, unsupported("direction " + args.Direction)
	}

	cps := req.codePoints()
	var b onefont.Bidi
	if hasSurrogate(cps) {
		// A Go string cannot hold a surrogate code point; the rune form can.
		runeText := make([]rune, len(cps))
		for i, c := range cps {
			runeText[i] = rune(c)
		}
		b.ResolveRunes(runeText, dir)
	} else {
		text, _ := utf8Text(cps)
		b.ResolveString(string(text), dir)
	}
	if b.Len() != len(cps) {
		return nil, &opError{"other", "the library saw " + strconv.Itoa(b.Len()) + " code points, not " + strconv.Itoa(len(cps))}
	}

	var w jw
	w.key("paragraph_level")
	w.int(int(b.ParagraphLevel()))
	w.raw(`,`)
	w.key("levels")
	w.raw(`[`)
	for i, l := range b.Levels() {
		if i > 0 {
			w.raw(`,`)
		}
		if l == onefont.BidiRemoved {
			w.raw(`"x"`)
		} else {
			w.int(int(l))
		}
	}
	w.raw(`],`)
	w.key("order")
	w.raw(`[`)
	for i, v := range b.VisualOrder(nil, 0, b.Len()) {
		if i > 0 {
			w.raw(`,`)
		}
		w.int(v)
	}
	w.raw(`]`)
	return w.b, nil
}

func hasSurrogate(cps []int) bool {
	for _, c := range cps {
		if c >= 0xD800 && c <= 0xDFFF {
			return true
		}
	}
	return false
}
