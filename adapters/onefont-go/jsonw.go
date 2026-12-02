package main

import (
	"strconv"
	"unicode/utf8"
)

// jw appends JSON text. It writes strings itself because the library's text
// can hold a lone surrogate (three bytes, the form UTF-8 would use), which
// encoding/json would replace; JSON writes it as a \uD800-style escape.
type jw struct{ b []byte }

func (w *jw) raw(s string) { w.b = append(w.b, s...) }

func (w *jw) int(n int) { w.b = strconv.AppendInt(w.b, int64(n), 10) }

func (w *jw) bool(v bool) {
	if v {
		w.raw("true")
	} else {
		w.raw("false")
	}
}

func (w *jw) null() { w.raw("null") }

const hexDigits = "0123456789abcdef"

func (w *jw) str(s string) {
	w.b = append(w.b, '"')
	for i := 0; i < len(s); {
		c := s[i]
		switch {
		case c == '"' || c == '\\':
			w.b = append(w.b, '\\', c)
			i++
		case c == '\n':
			w.raw(`\n`)
			i++
		case c == '\r':
			w.raw(`\r`)
			i++
		case c == '\t':
			w.raw(`\t`)
			i++
		case c < 0x20 || c == 0x7F:
			w.raw(`\u00`)
			w.b = append(w.b, hexDigits[c>>4], hexDigits[c&15])
			i++
		case c < 0x80:
			w.b = append(w.b, c)
			i++
		default:
			// A surrogate code point in its three-byte form: ED A0..BF 80..BF.
			if c == 0xED && i+2 < len(s) && s[i+1] >= 0xA0 && s[i+1] <= 0xBF && s[i+2] >= 0x80 && s[i+2] <= 0xBF {
				u := 0xD000 | int(s[i+1]&0x3F)<<6 | int(s[i+2]&0x3F)
				w.raw(`\u`)
				w.b = append(w.b, hexDigits[u>>12], hexDigits[u>>8&15], hexDigits[u>>4&15], hexDigits[u&15])
				i += 3
				continue
			}
			r, n := utf8.DecodeRuneInString(s[i:])
			if r == utf8.RuneError && n == 1 {
				w.raw(`\ufffd`)
			} else {
				w.b = append(w.b, s[i:i+n]...)
			}
			i += n
		}
	}
	w.b = append(w.b, '"')
}

// key writes `"name":`.
func (w *jw) key(name string) {
	w.str(name)
	w.b = append(w.b, ':')
}
