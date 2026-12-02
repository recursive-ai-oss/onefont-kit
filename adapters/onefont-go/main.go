// Command adapter connects onefont-go to the onefont kit: it reads requests as
// JSON Lines on standard input and answers each on standard output
// (docs/adapter-protocol.md). It only decodes, calls the library and encodes;
// the kit does all comparison.
package main

import (
	"bufio"
	"errors"
	"fmt"
	"os"
	"runtime/debug"

	"recursiveai.org/go/onefont"
)

// libraryRevision is set by build.sh to the revision of the checkout the adapter was built against.
var libraryRevision = "dev"

// errUnsupported declines a case; wrap it with a reason (use unsupported).
var errUnsupported = errors.New("unsupported")

func unsupported(reason string) error { return fmt.Errorf("%w: %s", errUnsupported, reason) }

// opError is a refusal by the library: category is limit, syntax, other, or one the
// operation's page defines.
type opError struct{ category, message string }

func (e *opError) Error() string { return e.message }

func main() {
	in := bufio.NewReaderSize(os.Stdin, 1<<20)
	out := bufio.NewWriterSize(os.Stdout, 1<<20)
	defer out.Flush()
	for {
		line, err := in.ReadBytes('\n')
		if len(line) > 0 {
			req, jerr := parseRequest(line)
			if jerr != nil {
				// Answer every line we can; a line with no usable id gets a crash answer with an empty id.
				out.WriteString(`{"id":"","status":"crash","detail":"bad request line"}` + "\n")
			} else {
				switch req.Type {
				case "hello":
					writeHello(out)
				case "bye":
					return
				case "run":
					out.Write(answer(req))
					out.WriteByte('\n')
				}
			}
			out.Flush()
		}
		if err != nil {
			return
		}
	}
}

func writeHello(out *bufio.Writer) {
	var w jw
	w.raw(`{"type":"hello","protocol":2,"name":"onefont-go","version":`)
	w.str(libraryRevision)
	w.raw(`,"language":"go","capabilities":[`)
	for i, c := range capabilities() {
		if i > 0 {
			w.raw(",")
		}
		w.str(c)
	}
	w.raw("]}\n")
	out.Write(w.b)
}

// answer runs one request. A panic in the library becomes a crash answer and the adapter keeps serving.
func answer(req *request) (resp []byte) {
	var w jw
	w.raw(`{"id":`)
	w.str(req.ID)
	defer func() {
		if r := recover(); r != nil {
			var c jw
			c.raw(`{"id":`)
			c.str(req.ID)
			c.raw(`,"status":"crash","detail":`)
			c.str(fmt.Sprintf("panic: %v\n%s", r, firstLines(debug.Stack(), 12)))
			c.raw("}")
			resp = c.b
		}
	}()
	f, ok := ops[req.Op]
	if !ok {
		w.raw(`,"status":"unsupported","reason":`)
		w.str("operation not implemented: " + req.Op)
		w.raw("}")
		return w.b
	}
	fields, err := f(req)
	var oe *opError
	switch {
	case err == nil:
		w.raw(`,"status":"ok"`)
		if len(fields) > 0 {
			w.raw(",")
			w.b = append(w.b, fields...)
		}
	case errors.Is(err, errUnsupported):
		w.raw(`,"status":"unsupported","reason":`)
		w.str(err.Error())
	case errors.As(err, &oe):
		w.raw(`,"status":"error","error":{"category":`)
		w.str(oe.category)
		w.raw(`,"message":`)
		w.str(oe.message)
		w.raw("}")
	case errors.Is(err, onefont.ErrLimit):
		// A refusal at one of the library's documented limits, whichever operation hit it.
		w.raw(`,"status":"error","error":{"category":"limit","message":`)
		w.str(err.Error())
		w.raw("}")
	default:
		w.raw(`,"status":"crash","detail":`)
		w.str(err.Error())
	}
	w.raw("}")
	return w.b
}

func firstLines(b []byte, n int) string {
	lines := 0
	for i, c := range b {
		if c == '\n' {
			lines++
			if lines == n {
				return string(b[:i])
			}
		}
	}
	return string(b)
}
