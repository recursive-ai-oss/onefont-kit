package main

import (
	"strconv"
	"strings"

	"recursiveai.org/go/onefont"
)

func init() {
	register("shape", opShape)
	capability("shape-forced-script")
	capability("shape-inferred-script")
	capability("shape-origins")
	capability("shape-runs")
	capability("shape-grapheme-clusters")
	capability("shape-feature-ranges")
}

// shapeArgs are the arguments of a shape request (docs/ops-shape.md).
type shapeArgs struct {
	Direction  string             `json:"direction"`
	Script     *string            `json:"script"`
	Language   *string            `json:"language"`
	Features   []string           `json:"features"`
	Variations map[string]float64 `json:"variations"`
	ScriptMode string             `json:"script_mode"`
	Origins    bool               `json:"origins"`
	// ClusterLevel is "grapheme" for clusters that are UAX #29 grapheme clusters.
	ClusterLevel string `json:"cluster_level"`
	Runs         []struct {
		Start     int    `json:"start"`
		End       int    `json:"end"`
		Direction string `json:"direction"`
	} `json:"runs"`
}

func direction(s string) onefont.Direction {
	if s == "rtl" {
		return onefont.DirectionRTL
	}
	return onefont.DirectionLTR
}

// shapeFont opens the request's one font, at the requested variation instance.
func shapeFont(req *request, variations map[string]float64) (onefont.Font, error) {
	if len(req.Fonts) != 1 {
		return nil, unsupported("shape takes exactly one font")
	}
	fo := req.Fonts[0]
	face, err := onefont.Parse(fo.Data, onefont.WithFace(fo.Face))
	if err != nil {
		return nil, parseError(err)
	}
	if len(variations) > 0 && face.IsVariable() {
		var vars []onefont.Variation
		for tag, v := range variations {
			vars = append(vars, onefont.Variation{Tag: onefont.MakeTag(tag), Value: float32(v)})
		}
		inst, err := face.Instance(vars...)
		if err != nil {
			return nil, parseError(err)
		}
		return inst, nil
	}
	return face, nil
}

// featureOptions turns language and feature settings into options. A setting
// may carry a range of code point indices, "tag[a:b]", "tag[a:]", "tag[:b]"
// or "tag[a]"; offsets maps a code point index to a byte offset of the text
// (one entry more than the text has code points).
func featureOptions(language *string, features []string, offsets []int) ([]onefont.ShapeOption, error) {
	var opts []onefont.ShapeOption
	if language != nil {
		opts = append(opts, onefont.WithLanguage(*language))
	}
	for _, s := range features {
		open := strings.IndexByte(s, '[')
		if open < 0 {
			f, err := onefont.ParseFeature(s)
			if err != nil {
				return nil, &opError{"syntax", err.Error()}
			}
			opts = append(opts, onefont.WithFeatures(f))
			continue
		}
		closing := strings.IndexByte(s, ']')
		if closing < open {
			return nil, &opError{"syntax", "unclosed feature range in " + s}
		}
		f, err := onefont.ParseFeature(s[:open] + s[closing+1:])
		if err != nil {
			return nil, &opError{"syntax", err.Error()}
		}
		first, last, err := parseIndexRange(s[open+1:closing], len(offsets)-1)
		if err != nil {
			return nil, &opError{"syntax", err.Error()}
		}
		opts = append(opts, onefont.WithFeatureRanges(onefont.FeatureRange{
			Feature: f, Start: offsets[first], End: offsets[last],
		}))
	}
	return opts, nil
}

// parseIndexRange reads "a:b", "a:", ":b" or "a" as code point indices,
// clamped to the text of n code points. An empty or reversed range comes back
// with last == first.
func parseIndexRange(s string, n int) (first, last int, err error) {
	clamp := func(v int) int { return min(max(v, 0), n) }
	a, b, isRange := strings.Cut(s, ":")
	first, last = 0, n
	if a != "" {
		v, err := strconv.Atoi(a)
		if err != nil {
			return 0, 0, err
		}
		first = clamp(v)
		if !isRange {
			return first, clamp(v + 1), nil
		}
	}
	if b != "" {
		v, err := strconv.Atoi(b)
		if err != nil {
			return 0, 0, err
		}
		last = clamp(v)
	}
	if last < first {
		last = first
	}
	return first, last, nil
}

// writeRunGlyphs writes the glyphs of run as a JSON array. Clusters (and
// origins) are byte offsets into the text; at maps them to code points.
func writeRunGlyphs(w *jw, run *onefont.Run, cps []int, at map[int]int) error {
	w.raw(`[`)
	for i := range run.Len() {
		g := run.At(i)
		if i > 0 {
			w.raw(`,`)
		}
		cl, ok := at[g.Cluster]
		if !ok {
			return &opError{"other", "cluster is not at a code point boundary"}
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
		if len(run.Origins) > 0 {
			o, ok := at[run.Origins[i]]
			if !ok {
				return &opError{"other", "origin is not at a code point boundary"}
			}
			w.raw(`,"codepoint":`)
			w.int(cps[o])
			w.raw(`,"order":`)
			w.int(i)
		}
		w.raw(`}`)
	}
	w.raw(`]`)
	return nil
}

// opShape shapes the case text with its one font (docs/ops-shape.md). The
// library reports clusters as byte offsets; the answer counts code points.
func opShape(req *request) ([]byte, error) {
	var args shapeArgs
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	cps := req.codePoints()
	for _, c := range cps {
		if c >= 0xD800 && c <= 0xDFFF {
			return nil, unsupported("surrogate code points are not valid UTF-8")
		}
	}
	font, err := shapeFont(req, args.Variations)
	if err != nil {
		return nil, err
	}
	text, offsets := utf8Text(cps)
	at := byteToCodePoint(offsets)
	opts, err := featureOptions(args.Language, args.Features, offsets)
	if err != nil {
		return nil, err
	}
	if args.ClusterLevel == "grapheme" {
		opts = append(opts, onefont.WithGraphemeClusters())
	}
	if args.Origins {
		opts = append(opts, onefont.WithOrigins())
	}
	script := ""
	if args.Script != nil {
		script = *args.Script
	}
	var w jw

	if args.Runs != nil {
		// The script of the case is the one carried in before the first run.
		opts = append(opts, onefont.WithDefaultScript(script))
		cpAt := func(i int) int { return offsets[min(max(i, 0), len(cps))] }
		var runs []onefont.TextRun
		for _, r := range args.Runs {
			runs = append(runs, onefont.TextRun{Start: cpAt(r.Start), End: cpAt(r.End), Direction: direction(r.Direction)})
		}
		w.key("runs")
		w.raw(`[`)
		n := 0
		for sr, err := range onefont.NewShaper().ShapeRuns(string(text), font, runs, opts...) {
			if err != nil {
				return nil, err
			}
			run := sr.Run
			if n > 0 {
				w.raw(`,`)
			}
			n++
			w.raw(`{"script":`)
			if run.Script == "Zyyy" || run.Script == "" {
				w.null()
			} else {
				w.str(run.Script)
			}
			w.raw(`,"glyphs":`)
			if err := writeRunGlyphs(&w, run, cps, at); err != nil {
				return nil, err
			}
			w.raw(`}`)
		}
		w.raw(`]`)
		return w.b, nil
	}

	opts = append(opts, onefont.WithDirection(direction(args.Direction)))
	if script != "" {
		opts = append(opts, onefont.WithScript(script))
	}
	var run onefont.Run
	if err := onefont.NewShaper().Shape(&run, string(text), font, opts...); err != nil {
		return nil, err
	}
	w.key("glyphs")
	if err := writeRunGlyphs(&w, &run, cps, at); err != nil {
		return nil, err
	}
	return w.b, nil
}
