#!/bin/sh
# Starts the built adapter in this process.
dir=$(cd "$(dirname "$0")" && pwd)
art=${KIT_GO_ARTIFACTS:-$dir/../../out/artifacts/onefont-go}
exec "$art/adapter"
