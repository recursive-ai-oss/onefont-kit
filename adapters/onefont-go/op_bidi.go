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
	var dir onefont.Direction
	switch args.Direction {
	case "auto", "":
		dir = onefont.DirectionAuto
	case "ltr":
		dir = onefont.DirectionLTR
	case "rtl":
		dir = onefont.DirectionRTL
	default:
		return nil, unsupported("direction " + args.Direction)
	}

	cps := req.codePoints()
	if hasSurrogate(cps) {
		// The library takes UTF-8 and offsets in bytes; a Go string cannot hold a
		// surrogate code point.
		return nil, unsupported("surrogate code points are not valid UTF-8")
	}
	var b onefont.Bidi
	text, offsets := utf8Text(cps)
	b.Resolve(string(text), dir)
	if b.NumRunes() != len(cps) {
		return nil, &opError{"other", "the library saw " + strconv.Itoa(b.NumRunes()) + " code points, not " + strconv.Itoa(len(cps))}
	}
	at := byteToCodePoint(offsets)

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
	// The library gives the byte offset of each character; the answer counts code points.
	for i, v := range b.VisualOrder(nil, 0, len(text)) {
		if i > 0 {
			w.raw(`,`)
		}
		w.int(at[v])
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
