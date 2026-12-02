package main

import (
	"recursiveai.org/go/onefont"
)

func init() { register("shape", opShape) }

// opShape shapes the case text with its one font (docs/ops-shape.md). The
// library reports clusters as byte offsets; the answer counts code points.
func opShape(req *request) ([]byte, error) {
	var args struct {
		Direction  string             `json:"direction"`
		Script     string             `json:"script"`
		Language   *string            `json:"language"`
		Features   []string           `json:"features"`
		Variations map[string]float64 `json:"variations"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	if len(req.Fonts) != 1 {
		return nil, unsupported("shape takes exactly one font")
	}
	cps := req.codePoints()
	for _, c := range cps {
		if c >= 0xD800 && c <= 0xDFFF {
			return nil, unsupported("surrogate code points are not valid UTF-8")
		}
	}
	fo := req.Fonts[0]
	face, err := onefont.Parse(fo.Data, onefont.WithFace(fo.Face))
	if err != nil {
		return nil, parseError(err)
	}
	var font onefont.ShapeFont = face
	if len(args.Variations) > 0 && face.IsVariable() {
		var vars []onefont.Variation
		for tag, v := range args.Variations {
			vars = append(vars, onefont.Variation{Tag: onefont.MakeTag(tag), Value: v})
		}
		inst, err := face.Instance(vars...)
		if err != nil {
			return nil, parseError(err)
		}
		font = inst
	}

	opts := []onefont.ShapeOption{onefont.WithScript(args.Script)}
	if args.Direction == "rtl" {
		opts = append(opts, onefont.WithDirection(onefont.DirectionRTL))
	} else {
		opts = append(opts, onefont.WithDirection(onefont.DirectionLTR))
	}
	if args.Language != nil {
		opts = append(opts, onefont.WithLanguage(*args.Language))
	}
	for _, s := range args.Features {
		f, err := onefont.ParseFeature(s)
		if err != nil {
			return nil, &opError{"syntax", err.Error()}
		}
		opts = append(opts, onefont.WithFeatures(f))
	}

	text, offsets := utf8Text(cps)
	var run onefont.Run
	if err := onefont.NewShaper().Shape(&run, string(text), font, opts...); err != nil {
		return nil, err
	}
	at := byteToCodePoint(offsets)

	var w jw
	w.key("glyphs")
	w.raw(`[`)
	for i := range run.Len() {
		g := run.At(i)
		if i > 0 {
			w.raw(`,`)
		}
		cl, ok := at[g.Cluster]
		if !ok {
			return nil, &opError{"other", "cluster is not at a code point boundary"}
		}
		w.raw(`{"gid":`)
		w.int(int(g.Glyph))
		w.raw(`,"cluster":`)
		w.int(cl)
		w.raw(`,"ax":`)
		w.int(int(g.AdvanceX))
		w.raw(`,"ay":`)
		w.int(int(g.AdvanceY))
		w.raw(`,"dx":`)
		w.int(int(g.OffsetX))
		w.raw(`,"dy":`)
		w.int(int(g.OffsetY))
		w.raw(`}`)
	}
	w.raw(`]`)
	return w.b, nil
}
