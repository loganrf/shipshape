#!/usr/bin/env bash
# Builds the spike plugin and packages it as spike/dist/shipshape-spike.zip for Install.
# The zip holds one top-level folder named after the plugin id, with plugin.json and the
# component. The tests folder stays out: it is for `solidcraft plugin test` only.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
"$here/build.sh"
mkdir -p "$here/dist"
rm -f "$here/dist/shipshape-spike.zip"
python3 - "$here" <<'PY'
import sys, zipfile
from pathlib import Path
here = Path(sys.argv[1])
with zipfile.ZipFile(here / "dist" / "shipshape-spike.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for name in ("plugin.json", "shipshape-spike.wasm"):
        z.write(here / "shipshape-spike" / name, f"shipshape-spike/{name}")
PY
echo "packaged spike/dist/shipshape-spike.zip"
