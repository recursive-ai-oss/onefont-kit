#!/bin/sh
# Builds the adapter against the onefont-go checkout that ONEFONT_GO_DIR names.
# A generated go.work puts the checkout and the adapter in one workspace, so
# neither go.mod needs to know where the other lives.
# KIT_GO_ARTIFACTS says where the output goes (default: out/artifacts/onefont-go in the kit).
set -eu
dir=$(cd "$(dirname "$0")" && pwd)
art=${KIT_GO_ARTIFACTS:-$dir/../../out/artifacts/onefont-go}
mkdir -p "$art"
art=$(cd "$art" && pwd)
lib=$(cd "$ONEFONT_GO_DIR" && pwd)
cat > "$art/go.work" <<EOF
go 1.24

use (
	$dir
	$lib
)
EOF
# The library is unreleased, so the hello names the checkout's revision.
rev=$(git -C "$lib" rev-parse --short=12 HEAD 2>/dev/null || echo unknown)
cd "$dir"
GOWORK="$art/go.work" exec go build -ldflags "-X main.libraryRevision=$rev" -o "$art/adapter" .
