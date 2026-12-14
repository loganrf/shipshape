#!/usr/bin/env bash
# Builds the Shipshape plugin and packages it for Install.
#
#   package.sh              plugin/dist/shipshape.zip, with the manifest as it is in plugin/shipshape.
#   package.sh VERSION      plugin/dist/shipshape-solidcraft-<major.minor>.zip for one SolidCraft
#                           version of plugin/hosts.json (for example 0.64.0). The component is built
#                           with that version's Cargo features, and min_host_version in the
#                           package's plugin.json is set to that version.
#   package.sh --all        One package for each version in plugin/hosts.json.
#
# A zip holds one top-level folder named after the plugin id, with plugin.json, the component and
# the icons. The tests folder stays out: it is for `solidcraft plugin test` only.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = "--all" ]; then
    python3 "$here/hosts.py" check
    for v in $(python3 "$here/hosts.py" list); do "$0" "$v"; done
    exit 0
fi

host="${1:-}"
mkdir -p "$here/dist"
if [ -n "$host" ]; then
    "$here/build.sh" "$host"
    out="$here/dist/shipshape-solidcraft-$(echo "$host" | cut -d. -f1,2).zip"
else
    "$here/build.sh"
    out="$here/dist/shipshape.zip"
fi
rm -f "$out"
python3 - "$here" "$out" "$host" <<'PY'
import json, sys, zipfile
from pathlib import Path
here, out, host = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
pkg = here / "shipshape"
manifest = (pkg / "plugin.json").read_text()
if host:
    # Change only this line: plugin/dialogs.py writes the file small (SolidCraft takes 128 KiB at most).
    import re
    manifest, n = re.subn(r'"min_host_version": "[^"]*"', f'"min_host_version": "{host}"', manifest, count=1)
    assert n == 1 and json.loads(manifest)["min_host_version"] == host
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("shipshape/plugin.json", manifest)
    names = ["shipshape.wasm"]
    names += sorted(str(p.relative_to(pkg)) for p in (pkg / "icons").glob("*.svg"))
    for name in names:
        z.write(pkg / name, f"shipshape/{name}")
PY
echo "packaged ${out#"$here/"}${host:+ (SolidCraft $host or newer)}"
