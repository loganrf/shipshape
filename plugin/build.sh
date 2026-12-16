#!/usr/bin/env bash
# Builds the Shipshape plugin's component into plugin/shipshape/shipshape.wasm.
# Needs Rust with the wasm32-unknown-unknown target, wasm-tools, and marinekit (pip; the tools
# are in marinekit.tools.package since Shipshape 0.8.0).
#
#   build.sh            Build with no host features.
#   build.sh VERSION    Build for one SolidCraft version of plugin/hosts.json (for example 0.64.0),
#                       with the Cargo features that hosts.json gives for it.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m marinekit.tools.package build shipshape "$@"
