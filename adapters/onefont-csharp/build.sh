#!/bin/sh
# Builds the adapter against the pinned NuGet packages (Versions.props).
# KIT_DOTNET_ARTIFACTS says where the output goes (default: out/artifacts in the kit);
# DOTNET names the dotnet executable when it is not on PATH.
# KIT_UPDATE_LOCK=1 lets the restore rewrite packages.lock.json (after changing the version).
set -eu
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
dir=$(cd "$(dirname "$0")" && pwd)
art=${KIT_DOTNET_ARTIFACTS:-$dir/../../out/artifacts}
exec "${DOTNET:-dotnet}" build "$dir/OneFontKitAdapter.csproj" -c Release --artifacts-path "$art" \
  --nologo -v quiet -clp:NoSummary -nodeReuse:false -p:UseSharedCompilation=false
