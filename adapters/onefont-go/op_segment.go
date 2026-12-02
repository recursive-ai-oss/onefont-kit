package main

import "recursiveai.org/go/onefont"

func init() { register("segment", opSegment) }

// opSegment finds line, grapheme, word and sentence boundaries (docs/ops-segment.md).
func opSegment(req *request) ([]byte, error) {
	var args struct {
		Kind      string `json:"kind"`
		Mandatory bool   `json:"mandatory"`
		After     *int   `json:"after"`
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
	var byteOff []int
	if surrogates {
		runeText = make([]rune, len(cps))
		for i, c := range cps {
			runeText[i] = rune(c)
		}
		toCP = func(p int) int { return p }
	} else {
		var b []byte
		b, byteOff = utf8Text(cps)
		text = string(b)
		m := byteToCodePoint(byteOff)
		toCP = func(p int) int { return m[p] }
	}

	if args.After != nil {
		if args.Kind != "word" && args.Kind != "sentence" {
			return nil, unsupported("after for kind " + args.Kind)
		}
		n := len(cps)
		after := *args.After
		var next int
		switch {
		case after >= n:
			next = n
		case surrogates && args.Kind == "word":
			next = s.NextWordBreakRunes(runeText, after)
		case surrogates:
			next = s.NextSentenceBreakRunes(runeText, after)
		default:
			// The library walks in bytes; the case's positions are code points.
			var b int
			if args.Kind == "word" {
				b = s.NextWordBreak(text, byteOff[after])
			} else {
				b = s.NextSentenceBreak(text, byteOff[after])
			}
			next = toCP(b)
		}
		var w jw
		w.key("next")
		w.int(next)
		return w.b, nil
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
