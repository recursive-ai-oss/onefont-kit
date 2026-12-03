package main

import "recursiveai.org/go/onefont"

func init() { register("segment", opSegment) }

// opSegment finds line, grapheme, word and sentence boundaries (docs/ops-segment.md).
func opSegment(req *request) ([]byte, error) {
	var args struct {
		Kind       string `json:"kind"`
		Mandatory  bool   `json:"mandatory"`
		Dictionary bool   `json:"dictionary"`
		After      *int   `json:"after"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	cps := req.codePoints()
	if hasSurrogate(cps) {
		return nil, unsupported("surrogate code points are not valid UTF-8")
	}
	// Cases ask for dictionary line breaking explicitly; the conformance files describe the rules alone.
	s := onefont.Segmenter{NoDictionary: !args.Dictionary}

	// The library walks the string in bytes and lists the boundaries after 0; the case's
	// positions are code points and its lists start at 0.
	b, byteOff := utf8Text(cps)
	text := string(b)
	m := byteToCodePoint(byteOff)
	toCP := func(p int) int { return m[p] }
	withStart := func(raw []int) []int {
		out := make([]int, 0, len(raw)+1)
		if len(cps) > 0 {
			out = append(out, 0)
		}
		for _, p := range raw {
			out = append(out, toCP(p))
		}
		return out
	}

	var breaks []int
	var mandatory []int
	switch args.Kind {
	case "line":
		for _, b := range s.AppendLineBreaks(nil, text) {
			breaks = append(breaks, toCP(b.Pos))
			if b.Mandatory {
				mandatory = append(mandatory, toCP(b.Pos))
			}
		}
	case "grapheme":
		breaks = withStart(s.AppendGraphemeBreaks(nil, text))
	case "word":
		breaks = withStart(s.AppendWordBreaks(nil, text))
	case "sentence":
		breaks = withStart(s.AppendSentenceBreaks(nil, text))
	default:
		return nil, unsupported("kind " + args.Kind)
	}

	if args.After != nil {
		if args.Kind != "word" && args.Kind != "sentence" {
			return nil, unsupported("after for kind " + args.Kind)
		}
		// The first break after the position, from the list; the end of the text when none.
		next := len(cps)
		for _, p := range breaks {
			if p > *args.After {
				next = p
				break
			}
		}
		var w jw
		w.key("next")
		w.int(next)
		return w.b, nil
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
