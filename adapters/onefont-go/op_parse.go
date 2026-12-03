package main

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"strconv"

	"recursiveai.org/go/onefont"
)

func init() {
	register("parse", opParse)
	capability("parse-kerning")
	capability("parse-bounds")
	capability("parse-transform")
}

// parseQueries are the keys of args.queries (docs/ops-parse.md).
type parseQueries struct {
	Tables   []string `json:"tables"`
	Metrics  []string `json:"metrics"`
	Names    []string `json:"names"`
	Cmap     []int    `json:"cmap"`
	Glyphs   []int    `json:"glyphs"`
	Outlines []int    `json:"outlines"`
	Advances []int    `json:"advances"`
	Axes     bool     `json:"axes"`
	Load     bool     `json:"load"`

	Kerning      [][2]int `json:"kerning"`
	Bounds       []int    `json:"bounds"`
	InstanceName bool     `json:"instance_names"`
	Variations   bool     `json:"variations"`
	Normalized   bool     `json:"normalized"`
	Faces        bool     `json:"faces"`
	Style        bool     `json:"style"`
	Digests      []string `json:"table_digests"`
}

// parseError maps a library error to the operation's error categories.
func parseError(err error) error {
	switch {
	case errors.Is(err, onefont.ErrFaceIndex):
		return &opError{"face-index-out-of-range", err.Error()}
	case errors.Is(err, onefont.ErrUnsupportedFormat):
		return &opError{"unsupported-format", err.Error()}
	case errors.Is(err, onefont.ErrInvalidFont), errors.Is(err, onefont.ErrGlyphID):
		return &opError{"invalid-font", err.Error()}
	}
	return err
}

func opParse(req *request) ([]byte, error) {
	var args struct {
		Queries    parseQueries       `json:"queries"`
		Variations map[string]float64 `json:"variations"`
		Instance   *string            `json:"instance"`
		Transform  []float32          `json:"transform"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	if len(req.Fonts) != 1 {
		return nil, unsupported("parse takes exactly one font")
	}
	q := args.Queries
	fo := req.Fonts[0]
	data := fo.Data
	if onefont.IsWebFont(data) {
		// WOFF and WOFF2 files are unpacked to the font they hold first.
		unpacked, err := onefont.UnwrapWebFont(data)
		if err != nil {
			return nil, parseError(err)
		}
		data = unpacked
	}
	face, err := onefont.Parse(data, onefont.WithFace(fo.Face))
	if err != nil {
		return nil, parseError(err)
	}

	var vars []onefont.Variation
	for tag, v := range args.Variations {
		vars = append(vars, onefont.Variation{Tag: onefont.MakeTag(tag), Value: float32(v)})
	}
	var inst *onefont.Instance
	if args.Instance != nil {
		inst, err = face.InstanceNamed(*args.Instance)
		if errors.Is(err, onefont.ErrNotFound) {
			return nil, unsupported("no instance named " + *args.Instance)
		}
	} else {
		inst, err = face.Instance(vars...)
	}
	if err != nil {
		return nil, parseError(err)
	}
	if args.Transform != nil && len(args.Transform) != 6 {
		return nil, unsupported("transform needs six numbers")
	}

	var w jw
	first := true
	section := func(name string) {
		if !first {
			w.raw(",")
		}
		first = false
		w.key(name)
	}

	if q.Tables != nil {
		section("tables")
		w.raw("{")
		for i, t := range q.Tables {
			if i > 0 {
				w.raw(",")
			}
			w.key(t)
			w.bool(face.HasTable(onefont.MakeTag(t)))
		}
		w.raw("}")
	}
	if q.Metrics != nil {
		m := inst.Metrics()
		section("metrics")
		w.raw("{")
		for i, name := range q.Metrics {
			if i > 0 {
				w.raw(",")
			}
			w.key(name)
			if name == "outline_format" {
				switch face.OutlineFormat() {
				case onefont.OutlineTrueType:
					w.str("truetype")
				case onefont.OutlineCFF:
					w.str("cff")
				case onefont.OutlineCFF2:
					w.str("cff2")
				default:
					w.null()
				}
				continue
			}
			vals := map[string]int{
				"units_per_em": int(m.UnitsPerEm), "glyph_count": m.NumGlyphs,
				"ascender": int(m.Ascender), "descender": int(m.Descender), "line_gap": int(m.LineGap),
				"weight":             m.Weight,
				"underline_position": int(m.UnderlinePosition), "underline_thickness": int(m.UnderlineThickness),
				"strikeout_position": int(m.StrikeoutPosition), "strikeout_size": int(m.StrikeoutSize),
				"x_height": int(m.XHeight), "cap_height": int(m.CapHeight),
				"subscript_y_offset": int(m.SubscriptYOffset), "superscript_y_offset": int(m.SuperscriptYOffset),
			}
			v, ok := vals[name]
			if !ok {
				return nil, unsupported("metric " + name)
			}
			w.int(v)
		}
		w.raw("}")
	}
	if q.Names != nil {
		section("names")
		w.raw("{")
		for i, role := range q.Names {
			if i > 0 {
				w.raw(",")
			}
			w.key(role)
			var s string
			switch role {
			case "family":
				s = face.Family()
			case "subfamily":
				s = face.Subfamily()
			case "full":
				s = face.FullName()
			case "postscript":
				s = face.PostScriptName()
			default:
				return nil, unsupported("name role " + role)
			}
			if s == "" {
				w.null()
			} else {
				w.str(s)
			}
		}
		w.raw("}")
	}
	if q.Cmap != nil {
		section("cmap")
		w.raw("{")
		for i, cp := range q.Cmap {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(cp))
			w.int(int(face.GlyphIndex(rune(cp))))
		}
		w.raw("}")
	}
	if q.Glyphs != nil {
		section("glyphs")
		w.raw("{")
		for i, g := range q.Glyphs {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(g))
			adv, lsb := inst.HMetrics(onefont.GlyphID(g))
			w.raw(`{"advance":`)
			w.int(int(adv))
			w.raw(`,"lsb":`)
			w.int(int(lsb))
			w.raw("}")
		}
		w.raw("}")
	}
	if q.Advances != nil {
		section("advances")
		w.raw("{")
		for i, g := range q.Advances {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(g))
			w.int(int(inst.Advance(onefont.GlyphID(g))))
		}
		w.raw("}")
	}
	if q.Axes {
		section("axes")
		w.raw(`{"axes":[`)
		for i, a := range face.Axes() {
			if i > 0 {
				w.raw(",")
			}
			w.raw(`{"tag":`)
			w.str(a.Tag.String())
			w.raw(`,"name":`)
			w.str(a.Name)
			w.raw(`,"min":`)
			w.num(float64(a.Min))
			w.raw(`,"default":`)
			w.num(float64(a.Default))
			w.raw(`,"max":`)
			w.num(float64(a.Max))
			w.raw(`,"hidden":`)
			w.bool(a.Hidden)
			w.raw("}")
		}
		w.raw(`],"instances":[`)
		axes := face.Axes()
		for i, ni := range face.NamedInstances() {
			if i > 0 {
				w.raw(",")
			}
			w.raw(`{"name":`)
			w.str(ni.Name)
			w.raw(`,"coordinates":{`)
			for j, c := range ni.Coords {
				if j > 0 {
					w.raw(",")
				}
				w.key(axes[j].Tag.String())
				w.num(float64(c))
			}
			w.raw("}}")
		}
		w.raw("]}")
	}
	if q.Outlines != nil {
		section("outlines")
		w.raw("{")
		for i, g := range q.Outlines {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(g))
			path, err := inst.GlyphPath(onefont.GlyphID(g))
			if err != nil {
				return nil, parseError(err)
			}
			if t := args.Transform; t != nil {
				path.Transform(onefont.Affine{A: t[0], B: t[1], C: t[2], D: t[3], E: t[4], F: t[5]})
			}
			w.raw("[")
			for j, s := range path.Segments {
				if j > 0 {
					w.raw(",")
				}
				letter, n := "Z", 0
				switch s.Kind {
				case onefont.PathMove:
					letter, n = "M", 1
				case onefont.PathLine:
					letter, n = "L", 1
				case onefont.PathQuad:
					letter, n = "Q", 2
				case onefont.PathCubic:
					letter, n = "C", 3
				}
				w.raw(`["` + letter + `"`)
				for _, p := range s.Pts[:n] {
					w.raw(",")
					w.b = strconv.AppendFloat(w.b, float64(p.X), 'f', -1, 32)
					w.raw(",")
					w.b = strconv.AppendFloat(w.b, float64(p.Y), 'f', -1, 32)
				}
				w.raw("]")
			}
			w.raw("]")
		}
		w.raw("}")
	}
	if q.Kerning != nil {
		section("kerning")
		w.raw("{")
		for i, p := range q.Kerning {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(p[0]) + "," + strconv.Itoa(p[1]))
			w.int(int(inst.Kerning(onefont.GlyphID(p[0]), onefont.GlyphID(p[1]))))
		}
		w.raw("}")
	}
	if q.Bounds != nil {
		section("bounds")
		w.raw("{")
		for i, g := range q.Bounds {
			if i > 0 {
				w.raw(",")
			}
			w.key(strconv.Itoa(g))
			tight, control, err := inst.GlyphBounds(onefont.GlyphID(g))
			if err != nil {
				return nil, parseError(err)
			}
			w.raw(`{"tight":`)
			writeRect(&w, tight)
			w.raw(`,"control":`)
			writeRect(&w, control)
			w.raw("}")
		}
		w.raw("}")
	}
	if q.InstanceName {
		section("instance_names")
		w.raw("[")
		for i, ni := range face.NamedInstances() {
			if i > 0 {
				w.raw(",")
			}
			w.raw(`{"name":`)
			w.str(ni.Name)
			w.raw(`,"postscript_name":`)
			if ni.PostScriptName == "" {
				w.null()
			} else {
				w.str(ni.PostScriptName)
			}
			w.raw("}")
		}
		w.raw("]")
	}
	if q.Variations {
		section("variations")
		w.raw("{")
		for i, v := range inst.Variations() {
			if i > 0 {
				w.raw(",")
			}
			w.key(v.Tag.String())
			w.num(float64(v.Value))
		}
		w.raw("}")
	}
	if q.Normalized {
		section("normalized")
		w.raw("[")
		c := inst.Coords()
		active := false
		for _, v := range c {
			active = active || v != 0
		}
		if !active {
			c = nil
		}
		for i, v := range c {
			if i > 0 {
				w.raw(",")
			}
			w.int(int(v))
		}
		w.raw("]")
	}
	if q.Faces {
		n, err := onefont.NumFaces(data)
		if err != nil {
			return nil, parseError(err)
		}
		section("faces")
		w.int(n)
	}
	if q.Style {
		m := face.Metrics()
		section("style")
		w.raw(`{"is_bold":`)
		w.bool(m.IsBold)
		w.raw(`,"is_italic":`)
		w.bool(m.IsItalic)
		w.raw("}")
	}
	if q.Digests != nil {
		section("table_digests")
		w.raw("{")
		for i, t := range q.Digests {
			if i > 0 {
				w.raw(",")
			}
			w.key(t)
			tag := onefont.MakeTag(t)
			if !face.HasTable(tag) {
				w.null()
				continue
			}
			data := face.Table(tag)
			sum := sha256.Sum256(data)
			w.raw(`{"length":`)
			w.int(len(data))
			w.raw(`,"sha256":"` + hex.EncodeToString(sum[:]) + `"}`)
		}
		w.raw("}")
	}
	if first {
		// A load-only request answers nothing beyond ok.
		return nil, nil
	}
	return w.b, nil
}

// num appends a JSON number, an integer when the value is one.
func (w *jw) num(v float64) { w.b = strconv.AppendFloat(w.b, v, 'f', -1, 64) }

// writeRect writes [xMin, yMin, xMax, yMax].
func writeRect(w *jw, r onefont.Rect) {
	w.raw("[")
	for i, v := range []float32{r.MinX, r.MinY, r.MaxX, r.MaxY} {
		if i > 0 {
			w.raw(",")
		}
		w.b = strconv.AppendFloat(w.b, float64(v), 'f', -1, 32)
	}
	w.raw("]")
}
