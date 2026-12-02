package main

import (
	"recursiveai.org/go/onefont"
)

func init() { register("fallback", opFallback) }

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
	return w.b, nil
}
