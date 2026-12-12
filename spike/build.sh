#!/usr/bin/env bash
# Builds the spike plugin's component into spike/shipshape-spike/shipshape-spike.wasm.
# Needs Rust with the wasm32-unknown-unknown target, and wasm-tools.
set -euo pipefail
cd "$(dirname "$0")/shipshape-spike-src"
cargo build --release --target wasm32-unknown-unknown
wasm-tools component new target/wasm32-unknown-unknown/release/shipshape_spike_src.wasm \
    -o ../shipshape-spike/shipshape-spike.wasm
echo "built spike/shipshape-spike/shipshape-spike.wasm"
