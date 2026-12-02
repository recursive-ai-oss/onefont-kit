package main

import "sort"

// An op handles one operation. It returns the fields of the answer (the text
// of a JSON object's members, without braces) or an error: errUnsupported to
// decline the case, *opError for a library refusal. Any other error, and any
// panic, is reported as a crash.
type op func(req *request) (fields []byte, err error)

var ops = map[string]op{}

// extraCapabilities are the capabilities beyond the operation names.
var extraCapabilities = map[string]bool{}

// register adds an operation. Each operation lives in its own file and
// registers itself from init, so a new operation is one new file.
func register(name string, f op) { ops[name] = f }

// capability declares an extra capability the adapter has.
func capability(name string) { extraCapabilities[name] = true }

func capabilities() []string {
	var out []string
	for k := range ops {
		out = append(out, k)
	}
	for k := range extraCapabilities {
		out = append(out, k)
	}
	sort.Strings(out)
	return out
}
