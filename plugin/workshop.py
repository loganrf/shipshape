#!/usr/bin/env python3
"""Writes and checks solidcraft-workshop.json, the listing of Shipshape on the SolidCraft Workshop.

The Workshop (https://workshop.solidcraft.io) lists a plugin from its GitHub repository. It reads
solidcraft-workshop.json at the root of the default branch, and the files at the release tag.
The rules are in https://workshop.solidcraft.io/docs/publishing.md. docs/workshop.md has the steps.

Usage:
    workshop.py apply             Set the fields that come from other files: version (plugin.json),
                                  min_app_version (the newest host of hosts.json), the package asset
                                  and permissions (plugin.json). Run it after a version bump.
    workshop.py check             Check the Workshop's rules and that the fields agree with the other
                                  files. Exit 1 on a problem.
    workshop.py check-release DIR Also check that DIR (the release files) has the package asset and
                                  that the asset is the package of the newest host.
    workshop.py asset             The file name of the package asset (shipshape-<version>.zip).

The code is in marinekit (``marinekit.tools.workshop``, Shipshape 0.8.0).
"""

from __future__ import annotations

import sys
from pathlib import Path

from marinekit.tools.workshop import Workshop

ROOT = Path(__file__).resolve().parents[1]
W = Workshop(ROOT, "shipshape", "loganrf/shipshape")
LISTING = W.listing
MANIFEST = W.manifest_path
load = W.load
manifest = W.manifest
asset = W.asset
permissions = W.permissions
licence_of_repo = W.licence_of_repo
apply = W.apply
problems = W.problems
release_problems = W.release_problems


def main(argv: list[str]) -> int:
    return W.main(argv, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
