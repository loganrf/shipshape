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
    pkg = here / "shipshape-spike"
    names = ["plugin.json", "shipshape-spike.wasm"]
    names += sorted(str(p.relative_to(pkg)) for p in (pkg / "icons").glob("*.svg"))
    for name in names:
        z.write(pkg / name, f"shipshape-spike/{name}")
PY
echo "packaged spike/dist/shipshape-spike.zip"
