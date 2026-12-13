#!/usr/bin/env bash
# Builds the Shipshape plugin's component into plugin/shipshape/shipshape.wasm.
# Needs Rust with the wasm32-unknown-unknown target, and wasm-tools.
set -euo pipefail
cd "$(dirname "$0")/shipshape-src"
cargo build --release --target wasm32-unknown-unknown
wasm-tools component new target/wasm32-unknown-unknown/release/shipshape_src.wasm \
    -o ../shipshape/shipshape.wasm
echo "built plugin/shipshape/shipshape.wasm"
