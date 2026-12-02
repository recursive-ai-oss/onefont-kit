package main

import (
	"encoding/json"
	"unicode/utf8"
)

// request is one line from the kit (docs/adapter-protocol.md, Messages).
type request struct {
	Type       string          `json:"type"`
	ID         string          `json:"id"`
	Op         string          `json:"op"`
	Input      []byte          `json:"input"` // base64 in the line, decoded by encoding/json
	Text       *string         `json:"text"`
	CodePoints []int           `json:"codepoints"`
	Fonts      []requestFont   `json:"fonts"`
	Args       json.RawMessage `json:"args"`
}

// requestFont is a font of the case: its corpus path, face index and the file's bytes.
type requestFont struct {
	Path string `json:"path"`
	Face int    `json:"face"`
	Data []byte `json:"base64"`
}

func parseRequest(line []byte) (*request, error) {
	var r request
	if err := json.Unmarshal(line, &r); err != nil {
		return nil, err
	}
	return &r, nil
}

// decodeArgs reads the request's args into v (a pointer to a struct or map).
func (r *request) decodeArgs(v any) error {
	if len(r.Args) == 0 {
		return nil
	}
	return json.Unmarshal(r.Args, v)
}

// codePoints is the case text as code points, from `codepoints` as given (it may hold surrogate
// code points) or from `text`. Every position in an answer counts these.
func (r *request) codePoints() []int {
	if r.CodePoints != nil {
		return r.CodePoints
	}
	if r.Text == nil {
		return nil
	}
	out := make([]int, 0, len(*r.Text))
	for _, c := range *r.Text {
		out = append(out, int(c))
	}
	return out
}

// utf8Text encodes code points as UTF-8 and returns the bytes with offsets, where offsets[i] is the
// byte offset of code point i and offsets[len(cps)] is the length. A surrogate code point is written
// in its three-byte form (what the Go library would see as invalid UTF-8), so a library that keeps
// such bytes can be asked about them; a library that rejects them should answer unsupported.
func utf8Text(cps []int) (text []byte, offsets []int) {
	offsets = make([]int, 0, len(cps)+1)
	for _, c := range cps {
		offsets = append(offsets, len(text))
		if c >= 0xD800 && c <= 0xDFFF {
			text = append(text, 0xE0|byte(c>>12), 0x80|byte(c>>6&0x3F), 0x80|byte(c&0x3F))
		} else {
			text = utf8.AppendRune(text, rune(c))
		}
	}
	return text, append(offsets, len(text))
}

// byteToCodePoint maps a byte offset into the text utf8Text built to a code point index. An offset
// inside a code point is not in the map. Build it once per request when an answer holds many offsets.
func byteToCodePoint(offsets []int) map[int]int {
	m := make(map[int]int, len(offsets))
	for i, o := range offsets {
		m[o] = i
	}
	return m
}
