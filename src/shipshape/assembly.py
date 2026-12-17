"""Moved to marinekit (Shipshape 0.8.0): ``marinekit.assembly``. This name stays, as the same module."""

import sys

import marinekit.assembly as _module

sys.modules[__name__] = _module
