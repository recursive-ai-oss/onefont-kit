#!/bin/sh
# Starts the built adapter in this process.
dir=$(cd "$(dirname "$0")" && pwd)
art=${KIT_DOTNET_ARTIFACTS:-$dir/../../out/artifacts}
exec "${DOTNET:-dotnet}" "$art/bin/OneFontKitAdapter/release/OneFontKit.Adapter.OneFontCSharp.dll"
