package main

import "recursiveai.org/go/onefont"

func init() { register("segment", opSegment) }

// opSegment finds line, grapheme, word and sentence boundaries (docs/ops-segment.md).
func opSegment(req *request) ([]byte, error) {
	var args struct {
		Kind      string `json:"kind"`
		Mandatory bool   `json:"mandatory"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	cps := req.codePoints()
	var s onefont.Segmenter

	// Without surrogate code points the case goes through the string form
	// and its byte offsets, as a caller's would; with them, the rune form.
	surrogates := hasSurrogate(cps)
	var runeText []rune
	var text string
	var toCP func(int) int
	if surrogates {
		runeText = make([]rune, len(cps))
		for i, c := range cps {
			runeText[i] = rune(c)
		}
		toCP = func(p int) int { return p }
	} else {
		b, offsets := utf8Text(cps)
		text = string(b)
		m := byteToCodePoint(offsets)
		toCP = func(p int) int { return m[p] }
	}

	var breaks []int
	var mandatory []int
	switch args.Kind {
	case "line":
		var lb []onefont.LineBreak
		if surrogates {
			lb = s.AppendLineBreaksRunes(nil, runeText)
		} else {
			lb = s.AppendLineBreaks(nil, text)
		}
		for _, b := range lb {
			breaks = append(breaks, toCP(b.Pos))
			if b.Mandatory {
				mandatory = append(mandatory, toCP(b.Pos))
			}
		}
	case "grapheme", "word", "sentence":
		var raw []int
		switch {
		case surrogates && args.Kind == "grapheme":
			raw = s.AppendGraphemeBreaksRunes(nil, runeText)
		case surrogates && args.Kind == "word":
			raw = s.AppendWordBreaksRunes(nil, runeText)
		case surrogates:
			raw = s.AppendSentenceBreaksRunes(nil, runeText)
		case args.Kind == "grapheme":
			raw = s.AppendGraphemeBreaks(nil, text)
		case args.Kind == "word":
			raw = s.AppendWordBreaks(nil, text)
		default:
			raw = s.AppendSentenceBreaks(nil, text)
		}
		for _, p := range raw {
			breaks = append(breaks, toCP(p))
		}
	default:
		return nil, unsupported("kind " + args.Kind)
	}

	var w jw
	w.key("breaks")
	writeInts(&w, breaks)
	if args.Mandatory && args.Kind == "line" {
		w.raw(`,`)
		w.key("mandatory")
		writeInts(&w, mandatory)
	}
	return w.b, nil
}

func writeInts(w *jw, v []int) {
	w.raw(`[`)
	for i, n := range v {
		if i > 0 {
			w.raw(`,`)
		}
		w.int(n)
	}
	w.raw(`]`)
}
