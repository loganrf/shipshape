#!/usr/bin/env bash
# Builds the Shipshape plugin's component into plugin/shipshape/shipshape.wasm.
# Needs Rust with the wasm32-unknown-unknown target, and wasm-tools.
#
#   build.sh            Build with no host features.
#   build.sh VERSION    Build for one SolidCraft version of plugin/hosts.json (for example 0.64.0),
#                       with the Cargo features that hosts.json gives for it.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
features=""
if [ $# -ge 1 ]; then
    features="$(python3 "$here/hosts.py" features "$1")"
fi
cd "$here/shipshape-src"
if [ -n "$features" ]; then
    cargo build --release --target wasm32-unknown-unknown --features "$features"
else
    cargo build --release --target wasm32-unknown-unknown
fi
wasm-tools component new target/wasm32-unknown-unknown/release/shipshape_src.wasm \
    -o ../shipshape/shipshape.wasm
echo "built plugin/shipshape/shipshape.wasm${1:+ for SolidCraft $1}"
