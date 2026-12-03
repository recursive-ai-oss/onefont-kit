package main

import (
	"errors"

	"recursiveai.org/go/onefont"
)

func init() {
	register("fallback", opFallback)
	capability("fallback-shape")
	capability("fallback-emoji-presentation")
}

// opFallback chooses a font per grapheme cluster from the request's font set
// (docs/ops-fallback.md).
func opFallback(req *request) ([]byte, error) {
	fonts := make([]onefont.Font, len(req.Fonts))
	for i, f := range req.Fonts {
		face, err := onefont.Parse(f.Data, onefont.WithFace(f.Face))
		if err != nil {
			return nil, parseError(err)
		}
		fonts[i] = face
	}
	chain := onefont.NewFallbackChain(fonts...)

	var args struct {
		EmojiPresentation bool `json:"emoji_presentation"`
		Shape             *struct {
			Direction string   `json:"direction"`
			Language  *string  `json:"language"`
			Features  []string `json:"features"`
		} `json:"shape"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	if args.EmojiPresentation {
		chain = chain.WithEmojiPresentation()
	}
	cps := req.codePoints()
	for _, c := range cps {
		if c >= 0xD800 && c <= 0xDFFF {
			return nil, unsupported("surrogate code points are not valid UTF-8")
		}
	}
	// The library takes UTF-8 and reports byte offsets, which the answer counts as code points.
	text, offsets := utf8Text(cps)
	at := byteToCodePoint(offsets)
	runs := chain.AppendRuns(nil, string(text))

	var w jw
	w.key("runs")
	w.raw(`[`)
	for i, r := range runs {
		if i > 0 {
			w.raw(`,`)
		}
		w.raw(`[`)
		w.int(at[r.Start])
		w.raw(`,`)
		w.int(at[r.End])
		w.raw(`,`)
		w.int(r.Font)
		w.raw(`]`)
	}
	w.raw(`]`)
	if args.Shape == nil {
		return w.b, nil
	}

	// Each run shaped alone in its own font, in text order (ShapeRuns resolves no bidi).
	opts, err := featureOptions(args.Shape.Language, args.Shape.Features, offsets)
	if err != nil {
		return nil, err
	}
	opts = append(opts, onefont.WithDirection(direction(args.Shape.Direction)))
	w.raw(`,"run_glyphs":[`)
	n := 0
	for sr, err := range chain.ShapeRuns(onefont.NewShaper(), string(text), opts...) {
		if err != nil {
			if errors.Is(err, onefont.ErrLimit) {
				return nil, err
			}
			return nil, &opError{"other", err.Error()}
		}
		if n > 0 {
			w.raw(`,`)
		}
		n++
		if err := writeRunGlyphs(&w, sr.Run, cps, at); err != nil {
			return nil, err
		}
	}
	w.raw(`]`)
	return w.b, nil
}
