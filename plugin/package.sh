#!/usr/bin/env bash
# Builds the Shipshape plugin and packages it for Install. The code is in marinekit
# (marinekit.tools.package, Shipshape 0.8.0).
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
cd "$(dirname "$0")/.."
exec python3 -m marinekit.tools.package package shipshape "$@"
