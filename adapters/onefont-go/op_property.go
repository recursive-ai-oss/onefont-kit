package main

import "recursiveai.org/go/onefont"

func init() { register("property", opProperty) }

// opProperty answers a Unicode property of each code point (docs/ops-property.md).
func opProperty(req *request) ([]byte, error) {
	var args struct {
		Kind string `json:"kind"`
	}
	if err := req.decodeArgs(&args); err != nil {
		return nil, err
	}
	var w jw
	w.key("values")
	w.raw("[")
	for i, c := range req.codePoints() {
		if i > 0 {
			w.raw(",")
		}
		r := rune(c)
		switch args.Kind {
		case "joining-type":
			w.str(onefont.JoiningTypeOf(r).String())
		case "east-asian-wide":
			w.bool(onefont.IsEastAsianWide(r))
		case "syllable-script":
			w.bool(onefont.IsSyllableScript(r))
		default:
			return nil, unsupported("kind " + args.Kind)
		}
	}
	w.raw("]")
	return w.b, nil
}
