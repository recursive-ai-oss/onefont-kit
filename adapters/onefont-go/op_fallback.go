package main

import (
	"recursiveai.org/go/onefont"
)

func init() {
	register("fallback", opFallback)
	capability("fallback-shape")
}

// opFallback chooses a font per grapheme cluster from the request's font set
// (docs/ops-fallback.md).
func opFallback(req *request) ([]byte, error) {
	fonts := make([]onefont.GlyphMapper, len(req.Fonts))
	for i, f := range req.Fonts {
		face, err := onefont.Parse(f.Data, onefont.WithFace(f.Face))
		if err != nil {
			return nil, parseError(err)
		}
		fonts[i] = face
	}
	chain := onefont.NewFallbackChain(fonts...)

	var args struct {
		Shape *struct {
			Direction string   `json:"direction"`
			Language  *string  `json:"language"`
			Features  []string `json:"features"`
		} `json:"shape"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	cps := req.codePoints()
	runeText := make([]rune, len(cps))
	for i, c := range cps {
		runeText[i] = rune(c)
	}
	runs := chain.AppendRunsRunes(nil, runeText)

	var w jw
	w.key("runs")
	w.raw(`[`)
	for i, r := range runs {
		if i > 0 {
			w.raw(`,`)
		}
		w.raw(`[`)
		w.int(r.Start)
		w.raw(`,`)
		w.int(r.End)
		w.raw(`,`)
		w.int(r.Font)
		w.raw(`]`)
	}
	w.raw(`]`)
	if args.Shape == nil {
		return w.b, nil
	}

	// Each run shaped alone in its own font: ShapeRuns takes the text as UTF-8
	// and reports byte offsets, which the answer counts as code points.
	for _, c := range cps {
		if c >= 0xD800 && c <= 0xDFFF {
			return nil, unsupported("surrogate code points are not valid UTF-8")
		}
	}
	opts, err := featureOptions(args.Shape.Language, args.Shape.Features)
	if err != nil {
		return nil, err
	}
	opts = append(opts, onefont.WithDirection(direction(args.Shape.Direction)))
	text, offsets := utf8Text(cps)
	at := byteToCodePoint(offsets)
	w.raw(`,"run_glyphs":[`)
	n := 0
	for fr, run := range chain.ShapeRuns(onefont.NewShaper(), string(text), opts...) {
		if run == nil {
			return nil, &opError{"other", "a font of the set cannot shape"}
		}
		if n > 0 {
			w.raw(`,`)
		}
		n++
		_ = fr
		if err := writeRunGlyphs(&w, run, cps, at); err != nil {
			return nil, err
		}
	}
	w.raw(`]`)
	return w.b, nil
}
