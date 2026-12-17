#!/usr/bin/env python3
"""Reads and checks plugin/hosts.json: the SolidCraft versions that Shipshape supports.

Usage:
    hosts.py check            Check the rules (docs/solidcraft-versions.md). Exit 1 on a problem.
    hosts.py list             One version per line, oldest first.
    hosts.py matrix           The hosts as JSON, for a GitHub Actions matrix.
    hosts.py features VERSION The Cargo features for VERSION, comma-separated (can be empty).
    hosts.py nearest VERSION  The newest host that is not newer than VERSION (the oldest host if all
                              are newer). CI builds the plugin for this host to test a new SolidCraft.
    hosts.py newest           The newest host. Its package is also the release's shipshape-<version>.zip
                              (SolidCraft Workshop and update check; docs/workshop.md).
    hosts.py weeks [DATE]     The weeks that the hosts cover, and the weeks with no host, up to DATE
                              (default: today, UTC).

The code is in marinekit (``marinekit.tools.hosts``, Shipshape 0.8.0).
"""

from __future__ import annotations

import sys
from pathlib import Path

from marinekit.tools import hosts as _hosts
from marinekit.tools.hosts import MAX_HOSTS, minor, problems, week, weeks  # noqa: F401

HOSTS = Path(__file__).resolve().parent / "hosts.json"


def load(path: Path = HOSTS) -> list[dict]:
    return _hosts.load(path)


def main(argv: list[str]) -> int:
    return _hosts.main(argv, HOSTS, __doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
